"""OCR 및 허용된 원본 파일 수집. 광고 후보는 검토 전 확정하지 않는다."""
import argparse,csv,hashlib,io,json,os,pathlib,re,shutil,subprocess,sys,urllib.parse,urllib.request,uuid,zipfile
import cli
ROOT=cli.ROOT
STORE=ROOT/"data/collection"
MAX=25*1024*1024
EXTS={".png",".jpg",".jpeg",".bmp",".tif",".tiff",".webp"}
def db():
    c=cli.connect(); c.executescript((ROOT/"src/collection.sql").read_text()); return c
def sha(b): return hashlib.sha256(b).hexdigest()
def stable(*xs): return sha("\0".join(xs).encode())
def runtime():
    base=ROOT/".ocr-runtime"; exe=base/"usr/bin/tesseract"; env=dict(os.environ,OMP_THREAD_LIMIT="2")
    if exe.is_file():
        env["LD_LIBRARY_PATH"]=str(base/"usr/lib/x86_64-linux-gnu")
        env["TESSDATA_PREFIX"]=str(base/"usr/share/tesseract-ocr/5/tessdata")
        return str(exe),env
    exe=shutil.which("tesseract")
    if not exe: raise RuntimeError("OCR 미설치: sh scripts/install_ocr.sh")
    return exe,env
def parse_tsv(raw):
    lines={}
    for r in csv.DictReader(io.StringIO(raw),delimiter="\t",quoting=csv.QUOTE_NONE):
        t=(r.get("text") or "").strip()
        if r.get("level")!="5" or not t: continue
        try:
            conf=float(r["conf"]); x,y,w,h=(int(r[k]) for k in ("left","top","width","height"))
        except (ValueError,KeyError): continue
        if conf<0: continue
        key=tuple(r[k] for k in ("page_num","block_num","par_num","line_num"))
        lines.setdefault(key,[]).append((t,x,y,w,h,conf))
    regions=[]
    for words in lines.values():
        x=min(w[1] for w in words); y=min(w[2] for w in words)
        regions.append({"text":" ".join(w[0] for w in words),"x":x,"y":y,
          "width":max(w[1]+w[3] for w in words)-x,"height":max(w[2]+w[4] for w in words)-y,
          "confidence":round(sum(w[5] for w in words)/len(words),2)})
    return regions
def recognize(path,psm=11):
    exe,env=runtime()
    version=subprocess.check_output([exe,"--version"],env=env,text=True,timeout=10).splitlines()[0]
    raw=subprocess.check_output([exe,str(path),"stdout","-l","kor+eng","--psm",str(psm),"tsv"],env=env,text=True,stderr=subprocess.PIPE,timeout=90)
    regions=parse_tsv(raw); text="\n".join(r["text"] for r in regions)
    return version,regions,text
def page(c,url,title,kind,basis):
    if not title.strip() or not basis.strip(): raise ValueError("제목 및 수집 근거 필요")
    if urllib.parse.urlsplit(url).scheme not in ("https","http"): raise ValueError("원본 출처 URL 필요")
    i=stable(url,kind,title)
    c.execute("INSERT OR IGNORE INTO collected_pages VALUES(?,?,?,?,?,?)",(i,url,title,kind,cli.now(),basis))
    return i
def ingest(c,pid,locator,blob,ext,psm):
    if ext not in EXTS or not 0<len(blob)<=MAX: raise ValueError("지원 이미지 또는 크기 범위 아님")
    h=sha(blob); i=stable(pid,locator,h)
    folder=STORE/"images"; folder.mkdir(parents=True,exist_ok=True)
    path=folder/(h+ext)
    if not path.exists(): path.write_bytes(blob)
    c.execute("INSERT OR IGNORE INTO collected_images VALUES(?,?,?,?,?,?)",(i,pid,locator,str(path.relative_to(ROOT)),h,len(blob)))
    config={"language":"kor+eng","psm":psm,"tsv_parser":"v2-no-quote"}
    exe,env=runtime(); version=subprocess.check_output([exe,"--version"],env=env,text=True,timeout=10).splitlines()[0]
    rid=stable(i,version,cli.js(config))
    if c.execute("SELECT 1 FROM ocr_results WHERE id=?",(rid,)).fetchone(): return {"image_id":i,"result_id":rid,"status":"EXISTS"}
    version,regions,text=recognize(path,psm)
    mean=round(sum(r["confidence"] for r in regions)/len(regions),2) if regions else None
    c.execute("INSERT INTO ocr_results VALUES(?,?,?,?,?,?,?,?)",(rid,i,version,cli.js(config),text,mean,"NEEDS_REVIEW" if text else "EMPTY",cli.now()))
    for j,r in enumerate(regions,1):
        c.execute("INSERT INTO ocr_regions VALUES(?,?,?,?,?,?,?,?)",(rid,j,r["text"],r["x"],r["y"],r["width"],r["height"],r["confidence"]))
    return {"image_id":i,"result_id":rid,"status":"NEEDS_REVIEW" if text else "EMPTY","lines":len(regions),"chars":len(text),"mean_confidence":mean}
def import_files(c,args):
    pid=page(c,args.url,args.title,args.kind,args.basis); outcomes=[]
    for filename in args.files:
        p=pathlib.Path(filename).resolve()
        if p.stat().st_size>MAX: raise ValueError("파일 크기 제한")
        if p.suffix.lower()==".hwpx":
            with zipfile.ZipFile(p) as z:
                members=[m for m in z.infolist() if m.filename.startswith("BinData/") and pathlib.Path(m.filename).suffix.lower() in EXTS]
                if len(members)>100 or sum(m.file_size for m in members)>100*1024*1024: raise ValueError("압축 이미지 제한")
                sources=[(p.name+"#"+m.filename,z.read(m),pathlib.Path(m.filename).suffix.lower()) for m in members if m.file_size<=MAX]
        else: sources=[(p.name,p.read_bytes(),p.suffix.lower())]
        for loc,b,ext in sources:
            try:
                with c: result=ingest(c,pid,loc,b,ext,args.psm)
                outcomes.append(result)
            except (ValueError,RuntimeError,subprocess.SubprocessError) as e:
                outcomes.append({"locator":loc,"status":"ERROR","error":type(e).__name__})
    c.execute("INSERT INTO collection_jobs VALUES(?,?,?,?,?)",(str(uuid.uuid4()),pid,"PARTIAL" if any(x["status"]=="ERROR" for x in outcomes) else "DONE",cli.js(outcomes),cli.now()))
    return {"page_id":pid,"images":outcomes}
def promote(c,p):
    # 원문 전체 또는 검토자가 확정한 문장만 기존 분석 테이블에 저장.
    r=cli.one(c,"SELECT o.*,p.source_url FROM ocr_results o JOIN collected_images i ON i.id=o.image_id JOIN collected_pages p ON p.id=i.page_id WHERE o.id=?",(p["result_id"],))
    sentence=p.get("sentence") or r["text"]
    if not sentence.strip(): raise ValueError("빈 OCR")
    if not p.get("reviewed"): raise ValueError("OCR 검토 후 reviewed=true 필요")
    if not isinstance(p.get("product_name"),str) or not p["product_name"].strip(): raise ValueError("제품명 필요; 미식별 시 '미식별' 명시")
    aid="ocr-"+stable(r["id"],sentence)[:24]
    prior=c.execute("SELECT 1 FROM ocr_ad_links WHERE ad_id=?",(aid,)).fetchone()
    if prior: return {"ad_id":aid,"status":"EXISTS"}
    ad=cli.dispatch(c,"save_ad",{"id":aid,"sentence":sentence,"product_name":p["product_name"],"product_id":p.get("product_id"),"source_url":r["source_url"]})
    c.execute("INSERT INTO ocr_ad_links VALUES(?,?,?)",(aid,r["id"],"REVIEWED"))
    return ad
def main():
    ap=argparse.ArgumentParser(); sub=ap.add_subparsers(dest="cmd",required=True)
    a=sub.add_parser("import"); a.add_argument("--url",required=True); a.add_argument("--title",required=True); a.add_argument("--kind",choices=["official_enforcement","seller_permission","manual_capture"],required=True); a.add_argument("--basis",required=True); a.add_argument("--psm",type=int,choices=[3,6,11,12],default=11); a.add_argument("files",nargs="+")
    sub.add_parser("status")
    a=sub.add_parser("list"); a.add_argument("--limit",type=int,default=20)
    a=sub.add_parser("promote"); a.add_argument("--json",required=True)
    args=ap.parse_args()
    try:
        with db() as c:
            if args.cmd=="import": out=import_files(c,args)
            elif args.cmd=="status": out={t:c.execute("SELECT count(*) FROM "+t).fetchone()[0] for t in ("collected_pages","collected_images","ocr_results","ocr_regions","collection_jobs","ocr_ad_links")}
            elif args.cmd=="list":
                if not 1<=args.limit<=100: raise ValueError("limit 1~100")
                out=cli.rows(c,"SELECT o.id,o.text,o.mean_confidence,o.status,i.path,i.source_locator,p.source_url,p.source_kind FROM ocr_results o JOIN collected_images i ON i.id=o.image_id JOIN collected_pages p ON p.id=i.page_id ORDER BY i.source_locator LIMIT ?",(args.limit,))
            else: out=promote(c,json.loads(args.json))
        print(cli.js({"ok":True,"result":out}))
    except (ValueError,KeyError,RuntimeError,OSError,zipfile.BadZipFile) as e:
        print(cli.js({"ok":False,"error":str(e)})); sys.exit(1)
if __name__=="__main__": main()
