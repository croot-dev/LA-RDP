# 구현 기능 및 완료조건 (Definition of Done)

각 기능의 **구현 위치 · 동작 · 완료조건(DoD) · 검증 상태**를 정리한다. 완료조건은 "이 기능이
끝났다고 말하려면 무엇이 참이어야 하는가" 기준이며, 대부분 [TESTING.md](TESTING.md) 의 테스트로 보증된다.

상태 표기: ✅ 완료 · 🔄 부분/후속 · ⬜ 미착수

---

## F1. 모델·사전 준비 (개발 PC 전용)  ✅
**위치**: `convert/prepare_models.py`, `convert/extract_dict.py`, `convert/probe_models.py`

- PP-OCRv5 ONNX 3종(det/cls/rec_korean)을 RapidOCR 공식 배포본에서 다운로드 + SHA256 검증.
- 인식 모델 `inference.yml` 의 `character_dict` 를 추출해 `dicts/korean_v5_dict.txt`(11,945자) 생성.

**완료조건**
- [x] `models/onnx/` 에 det/cls/rec_korean.onnx 존재, SHA256 일치
- [x] dict 글자수 11,945 → 모델 출력 클래스 11,947 = blank+dict+space 와 정합
- [x] 준비 단계 의존성(paddle stack)이 런타임에서 분리(`convert` 그룹)

> 배경·막힌 길은 [DECISIONS.md](DECISIONS.md) D1~D3. **추론 코드는 paddle 을 import 하지 않는다(D4).**

---

## F2. 문서 로더  ✅
**위치**: `docs/loader.py`, `docs/pdf.py`, `docs/office.py`

- PDF: `pypdfium2` 로 페이지를 이미지 렌더(poppler 불필요, 오프라인).
- 이미지: 그대로 1장.
- docx/xlsx/pptx: 네이티브 텍스트 직접 추출 + 문서에 박힌 이미지를 OCR 대상으로 분리.

**완료조건**
- [x] 확장자별 디스패치, 미지원 형식은 명확한 에러
- [x] Office 네이티브 텍스트 + 박힌 이미지 OCR 동시 동작 (DECISIONS 검증)

---

## F3. OCR 엔진 (PP-OCRv5 / ONNX)  ✅
**위치**: `ocr/engine.py`, `detector.py`, `classifier.py`, `recognizer.py`, `utils.py`

- 검출(DB) → (방향분류 180°) → 인식(CTC greedy) 3단계. onnxruntime 전용.

**완료조건**
- [x] 검출 후처리(이진화→윤곽→minAreaRect→unclip)로 회전 텍스트 박스 산출
- [x] CTC 매핑이 dict 와 정합(글자 밀림 없음) — blank/space 인덱스 확정
- [x] `drop_score` 미만 라인 필터, 라인별 (text, score, box) 보존
- [x] 합성 한글/영문 4줄 100% 정확(신뢰도 0.96~0.99), 실제 리포트 PDF 7p/1231줄 검증

---

## F4. 평문 OCR 경로 `process()`  ✅
**위치**: `pipeline.py: DocumentPipeline.process`, `cli.py: main`

- 페이지 전체 OCR → `DocumentOutput`(페이지별 source=ocr|native, text, lines).
- CLI: `.txt` 출력, `--json` 시 라인별 박스/점수 JSON.

**완료조건**
- [x] PDF/이미지/Office glob 입력, 페이지 병합 텍스트 출력
- [x] `--dpi/--no-cls/--threads/--quiet` 옵션 동작

---

## F5. 레이아웃 인식 파싱 `parse()` (PDF)  ✅
**위치**: `pipeline.py: parse/_parse_page`, `layout.py`, `tables.py`, `assets.py`

- 페이지 렌더 → RapidLayout 영역 검출 → 읽기순서 정렬 → 영역별 처리:
  - **table** → 크롭 → RapidTable(+자체 OCR 주입) → HTML/cells + asset PNG
  - **figure** → 크롭 asset PNG + bbox 메타
  - **heading/paragraph** → 크롭 OCR → text + spans
- 레이아웃 미검출 시 페이지 전체 단락 OCR 폴백.

**완료조건**
- [x] `document.json/md`, `chunks.jsonl`, `validation.json`, `assets/` 생성
- [x] 표 블록에 HTML 채워짐 + asset_path 존재
- [x] `validation.json.valid == true`
- [x] block_id 유일성, page_count 정합
- [x] 비-ASCII 경로에서도 asset 저장(cv2.imencode + tofile)

> RapidTable 은 `use_ocr=True` + `ocr_results` 동시 전달해야 HTML 생성 분기에 진입한다(검증 완료).
> 이 덕에 rapidocr 미설치 환경에서도 자체 OCR 결과 주입만으로 안전 동작.

---

## F6. 구조화: semantic unit → chunk → validation → export  ✅
**위치**: `semantic.py`, `chunker.py`, `validator.py`, `export.py`

- block → SemanticUnit: heading 이 `section_path` 갱신, 연속 paragraph 병합(종결어미/페이지·길이 규칙),
  margin(머리말/꼬리말/페이지번호) 제외.
- SemanticUnit → chunk: 슬라이딩 윈도우(경계 탐색), `unit_ids/block_ids/pages/bbox_refs/section_path` 추적 보존.
- validation: page/block/unit/chunk 수, 표·그림·asset 카운트, 누락/중복 검사.
- export: `document.json`(원본), `document.md`(섹션/표/그림), `chunks.jsonl`, `validation.json`.

**완료조건**
- [x] 청크 키 계약(11키) 모두 존재, char_count 정확
- [x] Markdown 에 표는 파이프 테이블(빈 컬럼이면 코드블록 폴백), 그림은 이미지 링크
- [x] semantic unit/chunk 0개면 validation 에러로 표면화

---

## F7. XBRL 재무제표 파싱 (DART IFRS)  ✅
**위치**: `xbrl.py: XbrlStatements`, `pipeline.py: _parse_xbrl`

- 입력 판별: `.xbrl` 파일 / 패키지 디렉터리 / `.xbrl` 포함 zip(`is_xbrl_input`).
- zip 안전 추출(zip-slip 경로검사 + 256MB 누적 상한), 보안 XMLParser(외부 entity/네트워크 차단).
- prefix→namespace 통합맵으로 **expanded QName 매칭**. units/contexts/facts/labels/roles/presentation 파싱.
- 본문 role(D[2-6]xxxxx) 선택 → statement type별 컬럼 선택 → presentation 트리 walk → TableData 렌더.
- 원천 산출: `xbrl_facts.jsonl`(중복 count/conflict/canonical 포함), `xbrl_contexts.jsonl`.
- XBRL 전용 검증 리포트(`validation.json.xbrl`): fact/context/unit/role 수, 중복·미해결 locator·누락 라벨.

**완료조건**
- [x] OCR 런타임 독립 — XBRL 파싱 중 OCR 엔진 미생성(`pipe._engine is None`)
- [x] 재무상태표=instant 컬럼(날짜형), 손익·현금흐름=duration 컬럼(`~` 기간형)
- [x] 연결/별도 C/S 축 판정, 라벨 fallback 동작
- [x] expanded QName(`{ns}local`) 보존, 중복쌍 count·충돌·canonical 1개
- [x] 실제 DART 패키지(SK하이닉스): 본문 8개(연결4/별도4), facts>4000, 단위·decimals 보존

---

## F8. 의미 추적층: claim / evidence / entity  ✅
**위치**: `claims.py`, `pipeline.py: _parse_xbrl`

- **chunk=검색 단위, claim=추적 단위.** 숫자형 canonical fact → claim + evidence_link.
- `claim_group_key`(v1) = sha256(canonical components). 택소노미 버전(연도) 비의존 정규화:
  - predicate: 안정 패밀리(ifrs-full/dart/…) + localname
  - period: 날짜기반 키(instant=YYYY-MM-DD, duration=START..END) + fiscal 라벨(메타)
  - dimension: 연결/별도 shorthand + 기타 축 정렬결합
- entity: source_meta 힌트 + XBRL 식별자(`corp_<id>`)로 해석. external_ids 보존.
- source_meta 입력 계약 정규화(source_type별 기본 priority, degrade-friendly).

**완료조건**
- [x] 같은 components → 같은 key(결정성), 시계열 매칭 가능한 안정 predicate
- [x] nil/비수치/중복 비-canonical fact 는 claim 제외
- [x] evidence 수 == claim 수, 모든 evidence.claim_id 가 유효 claim 참조
- [x] per-document 산출은 결정적인 것만(version/conflict/topic 은 store 레이어 몫)

---

## F9. 산출물 매니페스트 / 재현성  ✅
**위치**: `pipeline.py: _write_manifest`, `_parse_xbrl`

- `manifest.json`: document_id, 버전(pipeline/schema/claim_group_key), 입력 sha256, source 메타, 산출물 목록.
- `source_meta.normalized.json`: 정규화된 수집 메타.
- `document_id = <slug>-<sha256[:12]>` → 동일 입력 동일 ID(결정성).

**완료조건**
- [x] 모든 XBRL 산출물이 manifest 에 등재, 버전 필드 포함
- [x] sha256 기반 안정 document_id

---

## F10. CLI  ✅
**위치**: `cli.py`

- 기본 커맨드: `python -m pipeline.cli <files...> [--out --json --no-cls --dpi --threads --quiet]`
- `parse` 서브커맨드: `python -m pipeline.cli parse <pdf|xbrl...> [-o --chunk-size --chunk-overlap --source-meta ...]`
- glob 확장, PDF/XBRL 필터, 파일별 실패 격리(continue), 진행상황·메트릭 stderr 출력.

**완료조건**
- [x] PDF·XBRL 혼합 입력 처리, UTF-8 콘솔 재설정
- [x] 파싱 완료 시 page/block/table/figure/chunk 메트릭 요약 출력

---

## 기능 ↔ 완료조건 ↔ 테스트 매트릭스

| 기능 | DoD 보증 테스트 | 상태 |
|---|---|---|
| F3 OCR 엔진 | `make_sample_image` + 수동 검증, `_verify_imports` | ✅ |
| F5 레이아웃 파싱 | `test_parse_contract.py` | ✅ |
| F6 구조화/export | `test_parse_contract.py` (청크 키·표 HTML·asset) | ✅ |
| F7 XBRL 파싱 | `test_xbrl_unit.py`(합성), `test_xbrl_dart_integration.py`(실데이터) | ✅ |
| F8 claim 추적층 | `test_xbrl_unit.py` (claim/evidence/entity) | ✅ |
| F9 매니페스트 | `test_xbrl_unit.py` (산출 파일 존재) | ✅ |

세부 → [TESTING.md](TESTING.md). 미구현·후속은 [ROADMAP.md](ROADMAP.md).
