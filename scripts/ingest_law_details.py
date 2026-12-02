"""시행령 별표 1 및 고시 본문 원문을 추가 적재한다."""
import sys,re,urllib.request,hashlib,subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import cli
from ingest_law import clean
FOLDER=cli.ROOT/"data/legal_raw"
def fetch(url,path):
    with urllib.request.urlopen(url,timeout=20) as f: b=f.read()
    path.write_bytes(b); return b
def main():
    url="https://www.law.go.kr/LSW/flDownload.do?gubun=&flSeq=155768811&bylClsCd=110201"
    path=FOLDER/"DECREE-35734-annex1.pdf"; raw=fetch(url,path)
    if not raw.startswith(b"%PDF"): raise ValueError("PDF 아님")
    body=subprocess.check_output(["pdftotext","-layout",str(path),"-"],text=True)
    (FOLDER/"DECREE-35734-annex1.txt").write_text(body)
    sections=re.split(r"(?m)^\s*([1-8])\.\s+",body.split("비고")[0])
    pairs=list(zip(sections[1::2],sections[2::2]))
    if [n for n,_ in pairs]!=list("12345678"): raise ValueError("별표 호 분리 실패")
    with cli.connect() as c:
        c.execute("INSERT OR IGNORE INTO legal_versions VALUES(?,?,?,?,?,?,?,?)",("DECREE-35734-ANNEX1","시행령 별표 1 (2023-12-26 개정)","2025-09-19",url,body,hashlib.sha256(raw).hexdigest(),"OFFICIAL_PDF_EXTRACT",cli.now()))
        for n,t in pairs: c.execute("INSERT OR IGNORE INTO legal_provisions VALUES(?,?,?)",("DECREE-35734-ANNEX1","DECREE:ANNEX1:"+n,n+". "+t.strip()))
        if "비고" in body: c.execute("INSERT OR IGNORE INTO legal_provisions VALUES(?,?,?)",("DECREE-35734-ANNEX1","DECREE:ANNEX1:NOTE","비고"+body.split("비고",1)[1]))
    for id,seq in (("NOTICE-2024-62","2100000248274"),("NOTICE-2026-70","2100000287310")):
        url="https://www.law.go.kr/admRulLsInfoR.do?admRulSeq="+seq
        raw=fetch(url,FOLDER/(id+"-body.html")); html=raw.decode("utf-8")
        pars=[clean(x) for x in re.findall(r'<p class="pty1[^"]*"[^>]*>(.*?)</p>',html,re.S)]
        starts=[i for i,t in enumerate(pars) if re.match(r"제\d+조\(",t)]
        if not starts: raise ValueError("본문 파싱 실패 "+id)
        with cli.connect() as c:
            c.execute("UPDATE legal_versions SET body=?, sha256=?, source_url=?, status=? WHERE id=?",("\n".join(pars),hashlib.sha256(raw).hexdigest(),url,"OFFICIAL_HTML_EXTRACT",id))
            for i,end in zip(starts,starts[1:]+[len(pars)]):
                n=re.match(r"제(\d+)조",pars[i]).group(1)
                c.execute("INSERT OR IGNORE INTO legal_provisions VALUES(?,?,?)",(id,"NOTICE:"+n,"\n".join(pars[i:end])))
        print(id,len(starts))
    print("별표 1",len(pairs),"개 호 및 비고")
if __name__=="__main__": main()
