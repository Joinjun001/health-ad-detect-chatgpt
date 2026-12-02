"""식품안전나라 공식 샘플 및 발급 키 기반 적재. 키는 출력하지 않는다."""
import argparse, os, sys, json, urllib.request, urllib.parse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import cli
def main():
    p=argparse.ArgumentParser(); p.add_argument("--all",action="store_true"); p.add_argument("--service",choices=["C003","I2710","I-0040"],action="append"); a=p.parse_args()
    key=os.environ.get("FOODSAFETY_API_KEY","sample")
    if a.all and key=="sample": raise SystemExit("전체 조회에는 발급 키 필요")
    for svc in a.service or ["C003","I2710","I-0040"]:
        start=1; size=100 if a.all else 5; total=None; count=skipped=0
        while total is None or start<=total:
            url="https://openapi.foodsafetykorea.go.kr/api/"+urllib.parse.quote(key,safe="")+"/"+svc+"/json/"+str(start)+"/"+str(start+size-1)
            try:
                with urllib.request.urlopen(url,timeout=25) as f: data=json.load(f)[svc]
            except Exception as e: raise SystemExit(svc+": 요청 실패 ("+type(e).__name__+")")
            if data.get("RESULT",{}).get("CODE")!="INFO-000": raise SystemExit(svc+": API 오류")
            total=int(data["total_count"]); batch=data.get("row",[])
            if not batch: break
            with cli.connect() as c:
                for r in batch:
                    if cli.ingest_row(c,svc,r,"live:"+cli.now()[:10]): count+=1
                    else: skipped+=1
            start+=len(batch)
            if not a.all: break
        print(json.dumps({"service":svc,"total_reported":total,"processed":count,"skipped":skipped},ensure_ascii=False))
if __name__=="__main__": main()
