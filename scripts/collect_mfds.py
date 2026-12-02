"""식약처 공식 보도자료 첨부 원본을 소량 수집하는 재현 스크립트."""
import pathlib,sys,urllib.request,zipfile
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"src"))
import collection
from types import SimpleNamespace
PAGE="https://www.mfds.go.kr/brd/m_99/view.do?seq=50051"
FILE="https://www.mfds.go.kr/brd/m_99/down.do?brd_id=ntc0021&seq=50051&data_tp=A&file_seq=1"
def main():
    import argparse
    ap=argparse.ArgumentParser(); ap.add_argument("--seq",choices=["50051","50078"],default="50051"); a=ap.parse_args()
    page=PAGE.replace("50051",a.seq); file=FILE.replace("50051",a.seq)
    title={"50051":"식약처 2026-06-05 온라인 부당광고 적발 보도자료","50078":"식약처 2026-06-15 온라인 부당광고 합동점검 보도자료"}[a.seq]
    p=collection.STORE/("inbox/mfds-"+a.seq+".hwpx"); p.parent.mkdir(parents=True,exist_ok=True)
    if not p.exists():
        with urllib.request.urlopen(file,timeout=30) as f: b=f.read(collection.MAX+1)
        if len(b)>collection.MAX or b[:2]!=b"PK": raise ValueError("HWPX 응답 오류")
        p.write_bytes(b)
    args=SimpleNamespace(url=page,title=title,kind="official_enforcement",basis="공개 보도자료의 첨부 이미지; 연구용 로컬 보관, 재배포 금지",files=[str(p)],psm=11)
    with collection.db() as c: out=collection.import_files(c,args)
    print(collection.cli.js(out))
if __name__=="__main__": main()
