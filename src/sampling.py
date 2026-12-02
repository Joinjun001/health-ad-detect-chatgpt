"""표본 수집 및 독립 검토. 모델 판정 결과를 정답 라벨로 쓰지 않는다."""
import argparse,json,sys,urllib.parse
import collection,cli
GOALS={"normal":60,"violation":60}
def db():
    c=collection.db(); c.executescript((cli.ROOT/"src/sampling.sql").read_text()); return c
def add(c,p):
    required=("source_url","source_kind","food_type_hint","claim_text","target_group")
    if any(not isinstance(p.get(k),str) or not p[k].strip() for k in required): raise ValueError("필수 정보 누락")
    if urllib.parse.urlsplit(p["source_url"]).scheme not in ("http","https"): raise ValueError("출처 URL 필요")
    if p["source_kind"] not in ("retail_excerpt","official_enforcement_ocr","official_reference","manual_capture"): raise ValueError("출처 종류 오류")
    i=collection.stable(p["source_url"],p["claim_text"])
    c.execute("INSERT OR IGNORE INTO sample_candidates VALUES(?,?,?,?,?,?,?,?,?,?,?)",(i,p["source_url"],p["source_kind"],p.get("product_name"),p["food_type_hint"],p["claim_text"],p.get("review_no"),p.get("source_locator"),p.get("ocr_result_id"),p["target_group"],cli.now()))
    return i
def sync_ocr(c):
    rs=cli.rows(c,"SELECT o.id,o.text,i.source_locator,p.source_url FROM ocr_results o JOIN collected_images i ON i.id=o.image_id JOIN collected_pages p ON p.id=i.page_id WHERE p.source_kind='official_enforcement' AND length(trim(o.text))>0")
    for r in rs:
        add(c,dict(source_url=r["source_url"],source_kind="official_enforcement_ocr",food_type_hint="unknown",claim_text=r["text"],source_locator=r["source_locator"],ocr_result_id=r["id"],target_group="enforcement_candidate"))
    return len(rs)
def review(c,p):
    if not isinstance(p.get("reviewer"),str) or not p["reviewer"].strip() or not isinstance(p.get("evidence"),str) or not p["evidence"].strip(): raise ValueError("독립 검토자 및 근거 필요")
    if p["label"] in ("normal","violation") and p["food_type"] not in ("health_functional","tablet_capsule_general"): raise ValueError("범위 내 식품유형 확인 필요")
    if p["label"]=="violation" and (type(p.get("ho")) is not int or not 1<=p["ho"]<=5): raise ValueError("위반 호 필요")
    if p["label"]!="violation" and p.get("ho") is not None: raise ValueError("위반 아닌 경우 호 없음")
    c.execute("INSERT INTO sample_reviews VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(candidate_id,reviewer) DO UPDATE SET label=excluded.label,food_type=excluded.food_type,claim_type=excluded.claim_type,ho=excluded.ho,evidence=excluded.evidence,reviewed_at=excluded.reviewed_at",(p["candidate_id"],p["reviewer"],p["label"],p["food_type"],p["claim_type"],p.get("ho"),p["evidence"],cli.now()))
def consensus(c):
    # 두 검토자 이상이 동일 label/food_type/claim/ho에 합의하고 이견이 없을 때만 확정.
    return cli.rows(c,"SELECT candidate_id,min(label) label,min(food_type) food_type,min(claim_type) claim_type,min(ho) ho,count(*) n FROM sample_reviews GROUP BY candidate_id HAVING count(*)>=2 AND count(DISTINCT label||'|'||food_type||'|'||claim_type||'|'||coalesce(ho,0))=1")
def status(c):
    counts=cli.rows(c,"SELECT target_group,source_kind,count(*) n,count(DISTINCT source_url) sources FROM sample_candidates GROUP BY target_group,source_kind")
    a=consensus(c); n={k:sum(x["label"]==k for x in a) for k in GOALS}
    return {"candidate_counts":counts,"confirmed":n,"target":GOALS,"remaining":{k:max(0,GOALS[k]-n[k]) for k in GOALS},"consensus_other":len(a)-sum(n.values())}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("command",choices=["status","sync_ocr","import","review","list"]); ap.add_argument("--file"); ap.add_argument("--json"); ap.add_argument("--limit",type=int,default=20); a=ap.parse_args()
    try:
        with db() as c:
            if a.command=="status": out=status(c)
            elif a.command=="sync_ocr": out={"processed":sync_ocr(c)}
            elif a.command=="import": out={"processed":len([add(c,p) for p in json.load(open(a.file,encoding="utf-8"))])}
            elif a.command=="review": review(c,json.loads(a.json)); out={"saved":True}
            else:
                if not 1<=a.limit<=100: raise ValueError("limit 범위")
                out=cli.rows(c,"SELECT * FROM sample_candidates ORDER BY collected_at,id LIMIT ?",(a.limit,))
        print(cli.js({"ok":True,"result":out}))
    except (ValueError,KeyError,TypeError,OSError,__import__("sqlite3").Error) as e:
        print(cli.js({"ok":False,"error":str(e)})); sys.exit(1)
if __name__=="__main__": main()
