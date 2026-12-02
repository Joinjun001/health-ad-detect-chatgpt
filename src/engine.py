"""기존 이진 규칙과 별도의 잠정 4단계 규칙."""
import rules
CLAIMS = ("질병","의약품","기능성","거짓과장","체험기","영양보급","없음")
TYPES = ("건강기능식품","정제캡슐형일반식품")
def evaluate(food, claim, match, mode="compat", exception="UNKNOWN", evidence_ready=False):
    if claim not in CLAIMS or (match is not None and type(match) is not bool):
        raise ValueError("주장 또는 기능성 일치 값이 잘못되었습니다")
    if mode == "compat":
        v,h=rules.judge(food,claim,match)
        return v,h,"compat:"+claim
    if mode != "four": raise ValueError("지원하지 않는 모드")
    if food not in TYPES or not evidence_ready:
        return "UNDETERMINED",None,"four:missing_evidence"
    if exception not in ("UNKNOWN","MET","NOT_MET","NOT_APPLICABLE"):
        raise ValueError("예외 상태 오류")
    if exception == "MET" and claim not in ("없음","영양보급"):
        return "REQUIREMENT_CHECK",None,"four:exception_review"
    if food == "건강기능식품" and claim in ("질병","기능성") and match is None:
        return "REQUIREMENT_CHECK",None,"four:match_unknown"
    if claim in ("거짓과장","체험기") and exception == "UNKNOWN":
        return "REQUIREMENT_CHECK",None,"four:context_review"
    v,h=rules.judge(food,claim,match)
    return {"위반":"VIOLATION_CANDIDATE","정상":"WITHIN_APPROVED_SCOPE","판단불가":"UNDETERMINED"}[v],h,"four:"+claim
