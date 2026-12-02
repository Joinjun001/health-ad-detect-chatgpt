"""모델 호출과 분리된 오프라인 평가. 정답 원문은 출력하지 않는다."""
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))
import cli,score
p=argparse.ArgumentParser(); p.add_argument("run_id"); a=p.parse_args()
gold=json.loads((cli.ROOT/"data/private/gold.json").read_text())
with cli.connect() as c:
    run=cli.one(c,"SELECT * FROM runs WHERE id=?",(a.run_id,))
    results={r["ad_id"]:r for r in cli.rows(c,"SELECT * FROM results WHERE run_id=?",(a.run_id,))}
if run["mode"]!="compat": raise SystemExit("호환 모드 평가 전용")
preds=[dict(g,pred=results[g["id"]]["verdict"],pred_ho=results[g["id"]]["ho"],sec=0) for g in gold if g["id"] in results]
if not preds: raise SystemExit("평가 결과 없음")
s=score.score(preds); s.pop("평균 초/문장",None)
s["엄격 정확도"]=score.pct(sum(p["pred"]==p["gold"] for p in preds),len(preds))
print(cli.js({"run_id":a.run_id,"model":run["model"],"method":run["method"],"n":len(preds),"expected":len(gold),"complete":len(preds)==len(gold),"metrics":s}))
