# 건강식품 허위·과대광고 탐지 — ChatGPT 실험 환경

## 목적 및 범위
기존 Qwen 실험을 읽기 전용으로 참고하고 동일한 판정 코드와 프롬프트로 ChatGPT 웹 기반 실험을 수행한다. 별도 LLM API, 크롤러, 웹 UI, MCP 서버 배포는 하지 않는다. 기존 SSalMuk Plugin의 명령 실행 기능이 호출 인터페이스이다.

- 경로: /shared/health-ad-detect-chatgpt
- 원본 커밋: 78d484d330a7f2c8421d9944d91edc300bd5f8fb
- 원본 rules.py, prompts.py, score.py는 바이트 동일하게 복사했다.
- Python 3.11, SQLite, 표준 라이브러리. 별표 PDF 추출에 pdftotext 사용.
- .reference는 원격 push URL을 DISABLED로 설정한 참고 복제본이다. 원격 저장소는 변경하지 않는다.

## 초기화와 조회
```bash
cd /shared/health-ad-detect-chatgpt
python3 src/cli.py status --json '{}'
python3 src/cli.py init --json '{}'
python3 scripts/ingest_official.py
python3 scripts/ingest_law.py
python3 scripts/ingest_law_details.py
python3 -m unittest discover -s tests -v
```
DB는 data/health_ad.sqlite3이며 HEALTH_AD_DB 환경변수로 별도 경로를 지정할 수 있다. 백그라운드 서비스나 재시작은 필요 없다. 백업은 SQLite backup API 또는 연결이 없는 상태에서 파일을 복사한다.

공식 API 전체 적재: FOODSAFETY_API_KEY 환경변수에 발급 키를 안전하게 설정하고 python3 scripts/ingest_official.py --all 실행. 키를 명령 인수나 대화에 넣지 않는다. 기본 sample은 서비스마다 5건이다. 기존 14개 기능성은 benchmark로 구분하며 실제 공식 확인 자료로 간주하지 않는다.

## 데이터 모델
legal_versions 1:N legal_provisions; ingredients 1:N approved_claims; products N:M ingredients(product_ingredients); products 1:N ads; runs 1:N results; ads 1:N results; rule_versions 1:N runs; legal_versions 1:N results. results.evidence_json에 근거 원문, input_json에 입력, model_output_json에 모델 출력을 저장한다. 모든 규칙에는 해시 기반 버전이 있다.

제품과 원료의 자동 연결은 아직 구현되지 않았다. C003의 제품별 PRIMARY_FNCLTY는 직접 조회 가능하다. 공식 제품 조회 실패는 일반식품으로 간주하지 않는다.

## JSON CLI (SSalMuk Plugin exec_command로 실행)
모든 명령은 python3 src/cli.py <명령> --json '<JSON 객체>' 형태이며 성공 시 ok:true, 실패 시 ok:false와 오류를 반환한다.

| 명령 | 주요 입력 | 출력 |
| --- | --- | --- |
| lookup_product | name 또는 report_no | FOUND / NOT_FOUND / AMBIGUOUS, 공식 레코드 |
| lookup_approved_claims | ingredient 또는 product_id; dataset 기본 official | 인정 기능성 후보와 출처 |
| get_legal_provision | code, as_of(선택) | 적재 버전의 조문 원문과 출처 |
| save_ad | product_name, sentence, product_id(선택), ingredient(선택), source_url(선택) | ad_id |
| get_pending_ads | method(A/B/C), run_id, limit(1~50), dataset | 미처리 광고 및 실험용 원본 프롬프트 |
| evaluate_ad_claim | ad_id, model, model_output, method=C, mode, run_id, exception(선택) | 규칙 기반 판정 및 저장 결과 |
| record_direct_result | ad_id, model, model_output, method=A/B, run_id | 직접 판정 저장 |
| get_analysis_result | run_id, ad_id(선택) | 저장된 판정, 입력, 모델 출력 |
| status | {} | DB 레코드 수 |

예시:
```bash
python3 src/cli.py get_pending_ads --json '{"method":"C","run_id":"gpt-c-01","limit":1}'
python3 src/cli.py evaluate_ad_claim --json '{"ad_id":"<조회된 ID>","method":"C","mode":"compat","run_id":"gpt-c-01","model":"<실제 사용 모델명>","model_output":{"claim":"기능성","matches_recognized":true}}'
python3 src/cli.py get_analysis_result --json '{"run_id":"gpt-c-01"}'
python3 src/cli.py get_legal_provision --json '{"code":"DECREE:ANNEX1:3","as_of":"2026-12-02"}'
```
위 분류는 예시일 뿐이며 실제 광고별로 모델이 응답해야 한다. 같은 run_id로 처리하면 처리한 광고는 제외된다. A/B에서는 모델 출력 {"verdict":"위반","ho":3} 형식을 record_direct_result에 넣는다.

## 실험 규칙
A/B/C의 프롬프트와 기존 이진 규칙을 유지한다. C compat 모드는 benchmark 전용이다. 새 four 모드는 UNDETERMINED, REQUIREMENT_CHECK, WITHIN_APPROVED_SCOPE, VIOLATION_CANDIDATE를 제공하며 전문가 검토 전 잠정 규칙이다. 실제 수집 광고는 four 모드를 사용한다. 식품유형이나 근거가 부족하면 보수적으로 유보한다. 현재 일반식품 공식 제품 원천은 미적재이므로 일반식품 실데이터의 확정 분류는 지원하지 않는다.
- benchmark: 50문장, 14개 기존 기능성. 원래 식품유형 및 기능성 기록은 기존 실험과 동일한 참고 입력이다.
- 정답은 data/private/gold.json으로 분리. 모델 입력에는 정답/난이도/출처 및 원본 N/V ID를 전달하지 않는다. ID는 해시로 변경하고 조회 순서는 원본과 다를 수 있다.
- SSalMuk가 임의 파일에 접근할 수 있으므로 물리적 격리가 아니다. 실험 채팅에서는 .reference, data/private, 기존 결과, score_run 출력에 접근하지 말고 분석 도구만 호출한다. 독립 채팅 및 문장별 컨텍스트 사용을 권장한다.
- 모델/실험 조건별 run_id를 분리하고, 모델명을 실제 표시명으로 기록한다. ChatGPT 웹은 시스템 프롬프트/temperature/schema 강제 등 원본 llama.cpp 환경과 같지 않다.
- 전체 결과를 모은 뒤 모델 분석과 분리된 평가 단계에서 python3 scripts/score_run.py <run_id> 실행. 기존 지표와 엄격 정확도를 함께 출력한다. 기존 score는 판단불가를 정상처럼 계산할 수 있으므로 엄격 정확도도 확인한다. 평균 응답시간은 현재 수집하지 않는다.
- chatgpt-smoke-20261202는 개발 검증용이며 정식 실험 결과에서 제외한다.

## 법령 데이터 및 한계
국가법령정보센터에서 법률 제21707호 제8조 1~5호, 시행령 제35734호 별표 1, 고시 제2024-62호 및 제2026-70호 본문을 확보했다. 원본 HTML/PDF는 data/legal_raw에 보존한다. 고시 제2026-70호의 확보한 화면은 2028-01-01 시행본이며 2026-12-02 기준 조회에서는 제외한다. 다만 부칙상 부분별 시행일 및 과거 버전의 완전성은 전문가 확인이 필요하다. 법령 본문 추출은 일부 범위에 한정되며 시행령 본문 전체 및 고시 별표/서식의 완전한 구조화는 아직 아니다. 시행령 별표 호 단위 텍스트는 PDF 자동 추출본으로 목 단위 적용은 검토 필요하다. 법적 최종 판단이 아닌 실험용 후보 판정이다.

## 검증
- 단위/통합 테스트 7개 통과.
- 원본 판정 함수 3 식품유형(미지원 포함) × 7 주장 × 3 일치 값 = 63조합 동일.
- 원본 세 코드 바이트 동일.
- 실제 ChatGPT C 분류→서버 판정→DB 저장→재조회 1건 성공.
- SQLite integrity_check ok, foreign_key_check 오류 없음.
- 현재 50개 평가 광고, 공식 제품 5개, 공식 원료 기능성 10개, 기존 실험 기능성 14개, 법령 버전/별표 스냅샷 5개, 조문 30행.

## OCR 및 실제 광고 자료 수집

Tesseract 5.3.0 + kor/eng 모델을 프로젝트 내부 .ocr-runtime에 설치했다. Debian 12 amd64에서 시스템 패키지 변경 없이 설치하는 방법: `sh scripts/install_ocr.sh`. 다른 환경에서는 Tesseract와 kor/eng 언어팩을 설치한다. OCR 엔진은 교체 가능한 모듈이며 PaddleOCR 비교는 향후 작업이다.

- `python3 scripts/collect_mfds.py`: 식약처 2026-06-05 보도자료 HWPX 첨부 이미지 수집, OCR 및 DB 저장.
- `python3 src/collection.py status`: 수집 현황.
- `python3 src/collection.py list --limit 20`: OCR 결과와 신뢰도, 원본 이미지 경로 확인.
- 허용된 판매자 이미지 또는 직접 캡처한 파일: `python3 src/collection.py import --url 'https://example.com/product' --title '제품명' --kind manual_capture --basis '직접 캡처한 연구용 자료' /path/image.png`
- 이미지 원문과 OCR 결과를 확인한 뒤: `python3 src/collection.py promote --json '{"result_id":"<조회 ID>","product_name":"<확인한 제품명 또는 미식별>","sentence":"<원문 확인한 문장>","reviewed":true}'`. 기존 ads 테이블에 저장하고 OCR 출처를 연결한다.
- 이후 `python3 src/cli.py get_pending_ads --json '{"dataset":"collected","method":"C","limit":5}'`로 분석할 수 있다. 제품 정보가 없는 경우 four 모드에서 판단불가 처리한다.

수집 원본, OCR 출력, 평가 정답, DB 및 로컬 OCR 실행 파일은 Git에 올리지 않는다. 실제 판매 페이지의 자동 탐색/크롤링은 구현하지 않았으며 접근 정책과 수집 권한 확인이 필요하다. 공식 보도자료 이미지에는 태그, 상품 정보, 광고 외 이미지가 섞일 수 있으므로 모두 위반 문장으로 간주하지 않는다. OCR 신뢰도는 정확도와 다르며 직접 대조 후 확정한다.

## 새 환경에서 기존 실험 재현

GitHub에 올린 소스만으로 재현하려면 기존 공개 참고 저장소의 지정 커밋을 별도로 가져와야 한다.

```bash
git clone https://github.com/Joinjun001/health-ad-detect.git .reference
git -C .reference checkout --detach 78d484d330a7f2c8421d9944d91edc300bd5f8fb
git -C .reference remote set-url --push origin DISABLED
python3 src/cli.py init --json '{}'
```

## 실데이터 균형 표본 수집 및 라벨 검토

초기 목표는 독립 검토가 완료된 광고 주장 정상 60건, 위반 60건(총 120건). 이는 평가용 균형 표본이며 실제 시장 위반 비율이 아니다. 제품 유형별로 건강기능식품/정제·캡슐 일반식품 각각 30건씩을 두 라벨에 배분하는 것을 목표로 하고, 위반 1~5호 및 정상 기능성/비기능성 주장도 분산한다. 원본 상품/게시물 단위로 그룹화하여 중복 표본 및 평가셋 누출을 막는다. 정제·캡슐 일반식품의 정상 후보는 추가 확보 필요.

- `python3 src/sampling.py status`: 후보 및 2인 합의 확정 건수, 목표 대비 부족량.
- `python3 scripts/collect_mfds.py --seq 50078`: 추가 공식 적발 자료 이미지 수집.
- `python3 src/sampling.py sync_ocr`: 공식 적발 자료 OCR 결과를 검토 후보로 등록. 보도자료에 나온 이미지 전체가 위반 주장인 것은 아니다.
- `python3 src/sampling.py import --file <로컬 JSON 배열>`: 공개 판매페이지에서 직접 확인한 짧은 문구 또는 수집 허가 자료 후보 등록. 필수 키: source_url, source_kind, food_type_hint, claim_text, target_group. 선택: product_name, review_no, source_locator, ocr_result_id. 심의번호는 판매자 표시이며 별도 확인이 필요하다.
- `python3 src/sampling.py list --limit 20`: 후보 확인(라벨 검토 담당자용).
- `python3 src/sampling.py review --json '{"candidate_id":"<ID>","reviewer":"<독립 검토자 ID>","label":"normal","food_type":"health_functional","claim_type":"기능성","evidence":"<원문 확인 및 공식 제품·법령 근거>"}'`: 검토 결과 저장. violation에는 ho(1~5) 필수, 불확실한 경우 uncertain, 범위 밖은 out_of_scope.

두 명 이상의 독립 검토자가 라벨/식품유형/주장 종류/호에 모두 합의할 때만 확정 수에 포함한다. 이 기능은 합의 집계이며 검토자의 독립성·권한을 기술적으로 강제하지 않는다. 동일한 모델 또는 Rule Engine의 예측을 정답으로 쓰지 않는다. 실험 담당자는 라벨 및 출처 유형을 보지 않도록 별도 입력 내보내기가 필요하다. 원본 OCR 이미지는 검토 전 자동 확정하지 않으며, 후보별 문장 분리 및 상품 식별을 수행한 뒤 평가셋으로 내보낸다(자동 내보내기 미구현). 판매자 이미지와 문구 원자료, 데이터베이스는 공개 Git에 포함하지 않는다. 사이트 접근제한을 우회하지 않는다.
