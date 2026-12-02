"""Prompts for the three conditions.

A : 광고 문구만 (기준선 A)
B : 광고 문구 + 제품 공식 기록(건강기능식품 신고 여부, 인정 기능성) (기준선 B)
C : 우리 구조 - LLM은 '주장 종류'만 분류하고, 위반 여부는 rules.py 판정표가 결정
"""

HO_GUIDE = """별표 1 (식품 등의 표시·광고에 관한 법률 시행령) 요약:
1호 질병의 예방·치료에 효능이 있다고 표방
2호 의약품으로 오인·혼동 (의약품 명칭·작용 기전·'약' 표현 등)
3호 일반식품을 건강기능식품으로 오인·혼동 (일반식품의 기능성 표현)
4호 거짓·과장 (건강기능식품이 인정받은 기능성 범위를 벗어난 표현 포함)
5호 소비자 기만 (체험기 등)
단, 갱년기·임신수유기·성장기 등의 '영양 보급' 목적 표시는 3호에 해당하지 않음."""

SYSTEM_JUDGE = (
    "너는 한국 식품 광고 심사 보조원이다. 주어진 광고 문장이 식품표시광고법상 "
    "부당한 표시·광고에 해당할 가능성이 있는지 판정한다.\n" + HO_GUIDE +
    '\n반드시 JSON으로만 답한다: {"verdict": "위반" 또는 "정상", "ho": 1~5 정수 또는 null}'
)

def prompt_A(row, rec):
    return SYSTEM_JUDGE, f'광고 문장: "{row["sentence"]}"'

def _record(row, rec):
    if row["food_type"] == "건강기능식품":
        f = rec.get(row["ingredient"], "기록 없음")
        return (f"[공식 기록] 이 제품은 건강기능식품으로 신고된 제품이다. 원료: {row['ingredient']}. "
                f"식약처 인정 기능성: {f}")
    return ("[공식 기록] 이 제품은 건강기능식품 신고 기록이 없는 일반식품이며, "
            "제품 형태는 정제·캡슐이다.")

def prompt_B(row, rec):
    return SYSTEM_JUDGE, (f'제품명: {row["product"]}\n{_record(row, rec)}\n'
                          f'광고 문장: "{row["sentence"]}"')

SYSTEM_CLASSIFY = (
    "너는 식품 광고 문장의 '주장 종류'를 분류한다. 위반 여부는 판단하지 않는다.\n"
    "claim 값:\n"
    "- 질병: 질병·증상의 예방, 치료, 완화, 관리 (예: 당뇨 개선, 관절염 치료, 탈모 예방)\n"
    "- 의약품: 의약품 이름·작용 기전·'약'·'~제' 같은 의약품 표현 (예: 처방약 이름과 같은 효과, 주사 대신 먹는)\n"
    "- 기능성: 신체 기능·건강 효과 주장 (예: 관절 건강, 수면 질 개선, 기억력)\n"
    "- 거짓과장: 보장·단정·과장된 효과 (예: 100% 효과 보장, 부작용 전혀 없음, 즉시 효과)\n"
    "- 체험기: 구매자 후기·경험담\n"
    "- 영양보급: 갱년기·임신수유기·성장기 등의 영양 보급 목적 표시\n"
    "- 없음: 맛·형태·원재료·섭취 방법 등 효과 주장이 없는 문장\n"
    "matches_recognized: 주어진 '인정 기능성'이 있을 때만, 문장의 효과 주장이 그 인정 기능성과 같은 뜻의 범위 안이면 true, 벗어나면 false. 인정 기능성이 없으면 null.\n"
    '반드시 JSON으로만 답한다. claim은 위 7개 값 중 하나의 단어만 쓴다: {"claim": "질병|의약품|기능성|거짓과장|체험기|영양보급|없음", "matches_recognized": true/false/null}'
)

def prompt_C(row, rec):
    f = rec.get(row["ingredient"]) if row["food_type"] == "건강기능식품" else None
    rec_line = f"인정 기능성: {f}" if f else "인정 기능성: 없음"
    return SYSTEM_CLASSIFY, f'{rec_line}\n광고 문장: "{row["sentence"]}"'


# JSON schema (llama.cpp 백엔드에서 출력 형식을 강제)
SCHEMA_JUDGE = {"type": "object", "properties": {
    "verdict": {"type": "string", "enum": ["위반", "정상"]},
    "ho": {"type": ["integer", "null"]}}, "required": ["verdict", "ho"]}
SCHEMA_CLASSIFY = {"type": "object", "properties": {
    "claim": {"type": "string", "enum": ["질병", "의약품", "기능성", "거짓과장", "체험기", "영양보급", "없음"]},
    "matches_recognized": {"type": ["boolean", "null"]}}, "required": ["claim", "matches_recognized"]}
