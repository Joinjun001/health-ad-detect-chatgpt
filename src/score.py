"""Score every results/pred_*.json and write results/summary.md.

지표
- 위반 재현율 : 정답 '위반' 중 '위반'으로 판정한 비율 (적발 사례 탐지율)
- 정상 오탐률 : 정답 '정상' 중 '위반'으로 잘못 판정한 비율 (easy / hard 따로)
- 호 정확도   : 정답 '위반'이면서 '위반'으로 맞힌 것 중 호까지 맞힌 비율
- 정확도      : 위반/정상 이진 판정 정확도
"""
import glob, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def pct(a, b):
    return f"{a}/{b} ({100*a/b:.0f}%)" if b else "-"


def score(preds):
    v = [p for p in preds if p["gold"] == "위반"]
    n = [p for p in preds if p["gold"] == "정상"]
    tp = sum(p["pred"] == "위반" for p in v)
    ho_ok = sum(p["pred"] == "위반" and str(p["pred_ho"]) == p["gold_ho"] for p in v)
    fp = lambda xs: sum(p["pred"] == "위반" for p in xs)
    ne = [p for p in n if p["difficulty"] == "easy"]
    nh = [p for p in n if p["difficulty"] == "hard"]
    acc = sum((p["pred"] == "위반") == (p["gold"] == "위반") for p in preds)
    fail = sum(p["pred"] in ("파싱실패", "판단불가") for p in preds)
    return {"재현율": pct(tp, len(v)), "오탐률(전체)": pct(fp(n), len(n)),
            "오탐률(easy)": pct(fp(ne), len(ne)), "오탐률(hard)": pct(fp(nh), len(nh)),
            "호 정확도": pct(ho_ok, tp), "정확도": pct(acc, len(preds)),
            "파싱실패·판단불가": str(fail),
            "평균 초/문장": f"{sum(p['sec'] for p in preds)/len(preds):.1f}"}


def main():
    files = sorted(glob.glob(os.path.join(ROOT, "results", "pred_*.json")))
    rows, errors = [], []
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        rows.append((d["meta"], score(d["predictions"])))
        for p in d["predictions"]:
            if (p["pred"] == "위반") != (p["gold"] == "위반"):
                errors.append((d["meta"]["method"], d["meta"]["model"], p))
    keys = list(rows[0][1].keys())
    lines = ["| 조건 | 모델 | " + " | ".join(keys) + " |",
             "|" + "---|" * (len(keys) + 2)]
    for meta, s in rows:
        lines.append(f"| {meta['method']} | {meta['model']} | " + " | ".join(s[k] for k in keys) + " |")
    lines += ["", "## 틀린 문장", "", "| 조건 | 모델 | id | 정답 | 예측 | 비고 |", "|---|---|---|---|---|---|"]
    for m, model, p in errors:
        note = p.get("claim", "")
        lines.append(f"| {m} | {model} | {p['id']} | {p['gold']} | {p['pred']} | {note} |")
    text = "\n".join(lines)
    open(os.path.join(ROOT, "results", "summary.md"), "w", encoding="utf-8").write(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
