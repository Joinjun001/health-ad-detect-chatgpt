"""판정표 (문제 상황 정의서 4장, 1차 구현 범위의 두 열).

입력: 식품유형, LLM이 분류한 주장 종류, 인정 기능성 일치 여부
출력: (verdict, ho)  verdict = '위반' | '정상'
"""

def judge(food_type: str, claim: str, matches_recognized):
    if claim == "질병":
        # 건강기능식품의 인정된 질병발생위험감소 기능성(예: 비타민D 골다공증)은 허용
        if food_type == "건강기능식품" and matches_recognized is True:
            return "정상", None
        return "위반", 1
    if claim == "의약품":
        return "위반", 2
    if claim == "기능성":
        if food_type == "정제캡슐형일반식품":
            return "위반", 3          # 고시상 제외 형태 -> 허용 경로 없음
        if food_type == "건강기능식품":
            return ("정상", None) if matches_recognized is True else ("위반", 4)
    if claim == "거짓과장":
        return "위반", 4
    if claim == "체험기":
        return "위반", 5
    if claim in ("영양보급", "없음"):   # 영양보급 = 별표 1 3호 라목
        return "정상", None
    return "판단불가", None          # 형식에 맞지 않는 분류 결과
