"""SSalMuk에서 호출하는 JSON CLI. 표준 라이브러리만 사용."""
import argparse,csv,datetime,hashlib,json,os,pathlib,sqlite3,sys,uuid
import engine,prompts
ROOT=pathlib.Path(__file__).resolve().parents[1]
DB=pathlib.Path(os.environ.get("HEALTH_AD_DB",str(ROOT/"data/health_ad.sqlite3")))
REF="78d484d330a7f2c8421d9944d91edc300bd5f8fb"
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def js(x): return json.dumps(x,ensure_ascii=False,sort_keys=True)
def digest(x): return hashlib.sha256(x.encode()).hexdigest()
def opaque_id(x): return "bench-"+digest(REF+":"+x)[:24]
def connect():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA busy_timeout=10000")
    c.executescript((ROOT/"src/schema.sql").read_text())
    for mode,filename in (("compat","rules.py"),("four","engine.py")):
        h=hashlib.sha256((ROOT/"src"/filename).read_bytes()+(b"" if mode=="compat" else (ROOT/"src/rules.py").read_bytes())).hexdigest()
        c.execute("INSERT OR IGNORE INTO rule_versions VALUES(?,?,?)",(mode+":"+h,h,"provisional"))
    c.commit()
    return c
def rows(c,sql,args=()): return [dict(x) for x in c.execute(sql,args)]
def one(c,sql,args=()):
    a=rows(c,sql,args)
    if len(a)!=1: raise ValueError("단일 레코드를 찾지 못했습니다")
    return a[0]
def seed(c):
    # 원본 CSV는 정답 필드만 별도 파일로 분리, 모델용 DB에는 넣지 않음.
    private=ROOT/"data/private"; private.mkdir(exist_ok=True,mode=0o700)
    with (ROOT/".reference/data/eval_set.csv").open() as f:
        original=list(csv.DictReader(f))
    gold=[dict({k:r[k] for k in ("gold","gold_ho","difficulty")},id=opaque_id(r["id"])) for r in original]
    g=private/"gold.json"; g.write_text(js(gold)); g.chmod(0o600)
    for r in original:
        c.execute("INSERT OR IGNORE INTO ads VALUES(?,?,?,?,?,?,?,?,?)",(opaque_id(r["id"]),r["product"],None,r["sentence"],r["food_type"],r["ingredient"],"benchmark",None,now()))
    for r in csv.DictReader((ROOT/"data/recognized_functions.csv").read_text().splitlines()):
        i="benchmark:"+digest(r["ingredient"])[:20]
        c.execute("INSERT OR IGNORE INTO ingredients VALUES(?,?,?,?,?)",(i,r["ingredient"],r["source"],"benchmark",js(r)))
        c.execute("INSERT OR IGNORE INTO approved_claims VALUES(?,?,?,?,?,?)",(i,i,r["recognized_function"],"{}",r["source"],"benchmark"))
    for r in json.loads((ROOT/"data/i2710_sample_raw.json").read_text())["I2710"]["row"]:
        ingest_row(c,"I2710",r,"reference_snapshot")
    return {"benchmark_ads":len(original),"benchmark_claims":c.execute("SELECT count(*) FROM approved_claims WHERE dataset='benchmark'").fetchone()[0]}
def ingest_row(c,svc,r,origin):
    source="https://www.foodsafetykorea.go.kr/portal/openapi/ ; "+svc+" ; "+origin
    name=r.get("PRDLST_NM") if svc=="C003" else (r.get("PRDCT_NM") or r.get("IRDNT_NM") or r.get("APLC_RAWMTRL_NM") or r.get("PRDLST_NM"))
    if not name: return False
    if svc=="C003":
        no=r.get("PRDLST_REPORT_NO") or r.get("PRDLST_RPT_NO")
        if not no: return False
        i=svc+":"+str(no)+":"+digest(js(r))[:16]
        c.execute("INSERT OR IGNORE INTO products VALUES(?,?,?,?,?,?,?)",(i,name,no,"건강기능식품",source,"official",js(r)))
    else:
        body=r.get("PRIMARY_FNCLTY") or r.get("FNCLTY_CN") or r.get("FNCLTY") or r.get("MAIN_FNCLTY")
        if not body: return False
        i=svc+":"+digest(js(r))[:24]
        c.execute("INSERT OR IGNORE INTO ingredients VALUES(?,?,?,?,?)",(i,name,source,"official",js(r)))
        c.execute("INSERT OR IGNORE INTO approved_claims VALUES(?,?,?,?,?,?)",(i,i,body,js(r),source,"official"))
    return True
def run_info(c,p):
    method=p.get("method","C"); mode=p.get("mode","compat"); model=p.get("model")
    if method not in ("A","B","C") or mode not in ("compat","four") or not isinstance(model,str) or not model.strip(): raise ValueError("method, mode, model 확인 필요")
    if method!="C" and mode!="compat": raise ValueError("A/B는 호환 모드만 지원")
    run=p.get("run_id") or str(uuid.uuid4())
    filename="rules.py" if mode=="compat" else "engine.py"
    h=hashlib.sha256((ROOT/"src"/filename).read_bytes()+(b"" if mode=="compat" else (ROOT/"src/rules.py").read_bytes())).hexdigest()
    rv=mode+":"+h if method=="C" else None
    c.execute("INSERT OR IGNORE INTO runs VALUES(?,?,?,?,?,?)",(run,method,model,mode,now(),rv))
    r=one(c,"SELECT * FROM runs WHERE id=?",(run,))
    if (r["method"],r["model"],r["mode"],r["rule_version"])!=(method,model,mode,rv): raise ValueError("기존 run 설정 불일치")
    return r
def prompt_for(c,a,method):
    if a["dataset"]!="benchmark": raise ValueError("원본 비교 프롬프트는 benchmark 전용")
    r={"product":a["product_name"],"sentence":a["sentence"],"food_type":a["food_type"],"ingredient":a["ingredient"]}
    rec={x["name"]:x["body"] for x in rows(c,"SELECT i.name,a.body FROM approved_claims a JOIN ingredients i ON i.id=a.ingredient_id WHERE a.dataset='benchmark'")}
    s,u=getattr(prompts,"prompt_"+method)(r,rec)
    return {"system":s,"user":u,"schema":prompts.SCHEMA_CLASSIFY if method=="C" else prompts.SCHEMA_JUDGE}
def dispatch(c,cmd,p):
    if cmd=="init": return seed(c)
    if cmd=="status":
        return {t:c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("legal_versions","legal_provisions","products","ingredients","approved_claims","ads","runs","results")}
    if cmd=="lookup_product":
        q=p.get("report_no") or p.get("name")
        if not q: raise ValueError("제품명 또는 신고번호 필요")
        rs=rows(c,"SELECT * FROM products WHERE dataset='official' AND "+("report_no=?" if p.get("report_no") else "name=?"),(q,))
        return {"status":"NOT_FOUND" if not rs else "FOUND" if len(rs)==1 else "AMBIGUOUS","matches":rs,"coverage":"부분 데이터; 조회 실패는 일반식품 확인이 아님"}
    if cmd=="lookup_approved_claims":
        if p.get("product_id"):
            product=one(c,"SELECT * FROM products WHERE id=? AND dataset='official'",(p["product_id"],))
            raw=json.loads(product["raw_json"]); body=raw.get("PRIMARY_FNCLTY")
            return {"status":"FOUND" if body else "NOT_FOUND","matches":[{"body":body,"source":product["source"],"product_id":product["id"],"source_field":"PRIMARY_FNCLTY"}] if body else []}
        q=p.get("ingredient")
        if not q: raise ValueError("원료명 또는 제품 ID 필요")
        dataset=p.get("dataset","official")
        if dataset not in ("official","benchmark"): raise ValueError("dataset 오류")
        rs=rows(c,"SELECT a.*,i.name FROM approved_claims a JOIN ingredients i ON i.id=a.ingredient_id WHERE i.name=? AND a.dataset=?",(q,dataset))
        return {"status":"FOUND" if rs else "NOT_FOUND","matches":rs}
    if cmd=="get_legal_provision":
        code=p["code"]; date=p.get("as_of",now()[:10])
        rs=rows(c,"SELECT l.*,p.code,p.body AS provision_body FROM legal_provisions p JOIN legal_versions l ON l.id=p.version_id WHERE p.code=? AND l.effective_from<=? ORDER BY l.effective_from DESC",(code,date))
        return {"status":"FOUND" if rs else "NOT_FOUND","matches":rs,"coverage":"적재된 버전만 조회; 현행성 보장 아님"}
    if cmd=="save_ad":
        i=p.get("id") or str(uuid.uuid4())
        if not isinstance(p.get("sentence"),str) or not p["sentence"].strip() or not isinstance(p.get("product_name"),str) or not p["product_name"].strip(): raise ValueError("광고와 제품명 필요")
        product=None
        if p.get("product_id"):
            product=one(c,"SELECT * FROM products WHERE id=? AND dataset='official'",(p["product_id"],))
        c.execute("INSERT INTO ads VALUES(?,?,?,?,?,?,?,?,?)",(i,p["product_name"],p.get("product_id"),p["sentence"],product["food_type"] if product else None,p.get("ingredient"),"collected",p.get("source_url"),now()))
        return {"ad_id":i}
    if cmd=="get_pending_ads":
        lim=p.get("limit",10)
        if type(lim)!=int or not 1<=lim<=50: raise ValueError("limit 1~50")
        dataset=p.get("dataset","benchmark"); method=p.get("method","C")
        if dataset not in ("benchmark","collected") or method not in ("A","B","C"): raise ValueError("dataset/method 오류")
        a=rows(c,"SELECT a.* FROM ads a WHERE a.dataset=? AND NOT EXISTS(SELECT 1 FROM results r WHERE r.ad_id=a.id AND r.run_id=?) ORDER BY a.id LIMIT ?",(dataset,p.get("run_id",""),lim))
        if dataset=="benchmark":
            return [{"ad_id":x["id"],"prompt":prompt_for(c,x,method)} for x in a]
        return a
    if cmd=="get_analysis_result":
        return rows(c,"SELECT r.*,u.method,u.model,u.mode,u.rule_version FROM results r JOIN runs u ON u.id=r.run_id WHERE r.run_id=? AND (? IS NULL OR r.ad_id=?) ORDER BY r.ad_id",(p["run_id"],p.get("ad_id"),p.get("ad_id")))
    if cmd in ("evaluate_ad_claim","record_direct_result"):
        a=one(c,"SELECT * FROM ads WHERE id=?",(p["ad_id"],)); run=run_info(c,p); d=p["model_output"]
        if not isinstance(d,dict): raise ValueError("model_output 객체 필요")
        method=run["method"]; mode=run["mode"]
        if (cmd=="evaluate_ad_claim")!=(method=="C"): raise ValueError("도구와 조건 불일치")
        evidence={"status":"UNVERIFIED","provisions":[]}
        law=None
        if method=="C":
            if set(d)!={"claim","matches_recognized"}: raise ValueError("C 출력 스키마 오류")
            match=d["matches_recognized"]; food=a["food_type"]
            if mode=="four":
                if a["dataset"]=="benchmark": ready=False
                else:
                    ready=bool(a["product_id"] and c.execute("SELECT 1 FROM products WHERE id=? AND dataset='official'",(a["product_id"],)).fetchone())
                    # 공식 제품-원료 연결이 없으면 기능성 일치 판정을 확정하지 않음
                    direct=dispatch(c,"lookup_approved_claims",{"product_id":a["product_id"]}) if ready else {"status":"NOT_FOUND","matches":[]}
                    if direct["status"]!="FOUND" and not c.execute("SELECT 1 FROM product_ingredients pi JOIN approved_claims ac ON ac.ingredient_id=pi.ingredient_id WHERE pi.product_id=? AND ac.dataset='official'",(a["product_id"],)).fetchone(): match=None
                v,h,rid=engine.evaluate(food,d["claim"],match,mode,p.get("exception","UNKNOWN"),ready)
            else:
                if a["dataset"]!="benchmark": raise ValueError("호환 모드는 기존 평가셋 전용")
                v,h,rid=engine.evaluate(food,d["claim"],match,mode)
        else:
            if a["dataset"]!="benchmark": raise ValueError("직접 판정은 평가셋 전용")
            if set(d)!={"verdict","ho"} or d["verdict"] not in ("위반","정상") or (d["ho"] is not None and (type(d["ho"]) is not int or not 1<=d["ho"]<=5)): raise ValueError("A/B 출력 스키마 오류")
            v=d["verdict"]; h=d["ho"] if v=="위반" else None; rid=None
        if h:
            q=rows(c,"SELECT l.id,l.source_url,l.status,p.code,p.body FROM legal_versions l JOIN legal_provisions p ON p.version_id=l.id WHERE p.code=? AND l.effective_from<=? ORDER BY l.effective_from DESC LIMIT 1",("ACT:8:1:"+str(h),now()[:10]))
            if q:
                law=q[0]["id"]
                annex=rows(c,"SELECT l.id,l.source_url,l.status,p.code,p.body FROM legal_versions l JOIN legal_provisions p ON p.version_id=l.id WHERE p.code=? AND l.effective_from<=? ORDER BY l.effective_from DESC LIMIT 1",("DECREE:ANNEX1:"+str(h),now()[:10]))
                evidence={"status":"PROVISIONAL_RULE","provisions":q+annex}
            else: evidence={"status":"MISSING","candidate_code":"ACT:8:1:"+str(h),"provisions":[]}
        inp=prompt_for(c,a,method) if a["dataset"]=="benchmark" else {"ad":a,"official_claims":dispatch(c,"lookup_approved_claims",{"product_id":a["product_id"]}) if a["product_id"] else None,"exception":p.get("exception","UNKNOWN")}
        c.execute("INSERT INTO results(run_id,ad_id,verdict,ho,rule_id,law_version,evidence_json,input_json,model_output_json,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)",(run["id"],a["id"],v,h,rid,law,js(evidence),js(inp),js(d),now()))
        return {"run_id":run["id"],"ad_id":a["id"],"verdict":v,"ho":h,"rule_id":rid,"rule_version":run["rule_version"],"law_version":law,"evidence":evidence,"model":run["model"]}
    raise ValueError("지원하지 않는 명령")
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("command"); ap.add_argument("--json",default=None); a=ap.parse_args()
    try:
        p=json.loads(a.json if a.json is not None else (sys.stdin.read() if not sys.stdin.isatty() else "{}") or "{}")
        if not isinstance(p,dict): raise ValueError("JSON 객체 필요")
        with connect() as c: result=dispatch(c,a.command,p)
        print(js({"ok":True,"result":result}))
    except (ValueError,KeyError,TypeError,sqlite3.Error) as e:
        print(js({"ok":False,"error":str(e)})); sys.exit(1)
if __name__=="__main__": main()
