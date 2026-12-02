"""공식 페이지 원본 스냅샷 및 확인된 제8조 조문을 적재한다."""
import sys,re,urllib.request,hashlib
from html import unescape
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import cli
SOURCES=[
("ACT-21707","식품 등의 표시ㆍ광고에 관한 법률 제8조","2026-11-27","https://www.law.go.kr/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1029093705","21707"),
("DECREE-35734","식품 등의 표시ㆍ광고에 관한 법률 시행령","2025-09-19","https://www.law.go.kr/lsInfoP.do?lsId=013453","35734"),
("NOTICE-2024-62","부당한 표시 또는 광고로 보지 아니하는 식품등의 기능성 표시 또는 광고에 관한 규정","2025-01-01","https://www.law.go.kr/admRulInfoP.do?admRulSeq=2100000248274","2024-62"),
("NOTICE-2026-70","부당한 표시 또는 광고로 보지 아니하는 식품등의 기능성 표시 또는 광고에 관한 규정","2028-01-01","https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq=2100000287310&chrClsCd=010201","2026-70")]
def clean(s): return " ".join(unescape(re.sub(r"<[^>]+>","",s)).split())
def main():
    folder=cli.ROOT/"data/legal_raw"; folder.mkdir(exist_ok=True)
    for id,title,date,url,marker in SOURCES:
        with urllib.request.urlopen(url,timeout=15) as f: raw=f.read()
        html=raw.decode("utf-8")
        if marker not in html: raise ValueError("공식 버전 불일치 "+id)
        path=folder/(id+".html"); path.write_bytes(raw)
        provisions={}
        if id.startswith("ACT"):
            for m in re.finditer(r'<p class="pty1_de2h"[^>]*>(.*?)</p>',html,re.S):
                s=clean(m.group(1)); n=re.match(r"([1-5])\.\s",s)
                if n: provisions["ACT:8:1:"+n.group(1)]=s
            if len(provisions)!=5: raise ValueError("제8조 1~5호 원문 추출 실패")
        # 원문 HTML은 그대로 보존. 본문 추출이 검증되지 않은 경우 조문으로 제공하지 않는다.
        body="\n".join(provisions.values()) if provisions else None
        status="OFFICIAL_EXCERPT" if provisions else "OFFICIAL_HTML_UNPARSED"
        with cli.connect() as c:
            c.execute("INSERT OR IGNORE INTO legal_versions VALUES(?,?,?,?,?,?,?,?)",(id,title,date,url,body,hashlib.sha256(raw).hexdigest(),status,cli.now()))
            for code,txt in provisions.items(): c.execute("INSERT OR IGNORE INTO legal_provisions VALUES(?,?,?)",(id,code,txt))
        print(id,status,len(provisions),len(raw))
if __name__=="__main__": main()
