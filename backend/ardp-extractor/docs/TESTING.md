# 테스트 전략 및 검증

테스트는 두 부류로 나뉜다. **계약 테스트**(`test_*.py`)는 산출물 계약·정확성을 보증하고,
**개발 프로브**(`_*.py`)는 모델 API/레이아웃/표를 탐색하던 1회성 스크립트다. 프레임워크는
경량하게 — 각 테스트는 `python tests/<file>.py` 로 단독 실행되며 `assert` 로 검증한다.

```mermaid
flowchart TB
    subgraph CI["상시 실행 (외부 의존 없음)"]
        U["test_xbrl_unit.py<br/>합성 fixture(repo 동봉)"]
        TL["test_text_layer_fastpath.py<br/>합성 born-digital PDF + Fake 엔진"]
    end
    subgraph LOCAL["로컬/모델 필요"]
        P["test_parse_contract.py<br/>샘플 PDF + OCR/레이아웃/표 모델"]
        I["test_xbrl_dart_integration.py<br/>실제 DART 대용량 fixture (없으면 SKIP)"]
    end
    subgraph PROBE["개발 프로브 (_*.py)"]
        PR["make_sample_* / _inspect_* / _probe_* / _verify_imports / _view_page"]
    end
```

---

## 1. `test_xbrl_unit.py` — XBRL 단위 (★ 핵심, 상시)
**fixture**: `tests/fixtures/xbrl_minimal/` (sample.xbrl/.xsd/_pre/_lab-ko) — repo 동봉, 외부 의존 0.
모델 불필요 → CI/다른 개발자 환경에서 항상 재현.

검증 항목:
- **OCR 런타임 독립** — XBRL 파싱 후 `pipe._engine is None` (무거운 OCR 모델 미생성)
- **산출물 11종** 존재: document.json/md, chunks, validation, xbrl_facts/contexts,
  claims/evidence/entities, manifest, source_meta.normalized
- **statement type 컬럼**: 재무상태표=instant → `["2024.12.31","2023.12.31","2022.12.31"]`,
  1-fact 컬럼도 유지(작은 statement 보호)
- **라벨 fallback**: `현금및현금성자산` 행 존재
- **컨텍스트 진단**: selected_contexts 3개 기록
- **expanded QName**: facts 에 concept_prefixed/expanded/local 모두 존재, `{` 로 시작
- **중복 분석**: Assets@C2024 duplicate_count=2·non-conflict, Equity 충돌(700 vs 710)·canonical 1개
- **XBRL 리포트**: xbrl_valid, primary_role_count=1, unit_count=1, unresolved_locator=0,
  duplicate_conflict_count=1
- **claim 추적층**: 숫자형 canonical fact 8개, entity_id=`corp_00000000`,
  predicate 안정형(`ifrs-full:Assets`), claim_group_label/key 결정성, fiscal=`2024Q4`,
  evidence 수=claim 수, entity external_ids.xbrl_identifier 보존

```powershell
uv run python tests/test_xbrl_unit.py
```

---

## 1-b. `test_text_layer_fastpath.py` — 텍스트 레이어 fast-path (★ 상시, URD-OCR-001)
**fixture**: 런타임 생성 합성 born-digital PDF(표준 Helvetica) + Fake 엔진. 모델/폰트 불필요.

검증 항목(완료조건 AC1~AC5 매핑):
- **T1** `text_layer_quality` — 정상/빈문자/`(cid:`깨짐/치환문자 판정
- **T2** `PdfTextExtractor` — 페이지/영역 추출 + 이미지픽셀↔PDF포인트 좌표변환(상/하 구분)
- **T3** `process(auto)` — 텍스트 레이어 사용(`source=text_layer`), OCR 엔진 미초기화(`_engine is None`)
- **T4** `process(force)` — 텍스트 레이어 있어도 OCR 라우팅
- **T5** `process(off)` — 항상 텍스트 레이어 전용(OCR 미호출)

```powershell
uv run python tests/test_text_layer_fastpath.py
```

상세 요청·완료조건·프로세스: [URD/URD-OCR-001-text-layer-fastpath.md](URD/URD-OCR-001-text-layer-fastpath.md)

---

## 2. `test_parse_contract.py` — parse() 출력 계약 (모델 필요)
**입력**: `data/input/2026022007343593K_02_01.pdf` (있어야 실행). OCR/레이아웃/표 모델 필요.

검증 항목:
- document.json/md, chunks.jsonl, validation.json 생성 + `assets/` 에 PNG ≥1
- `validation.valid == true`
- 표 블록 존재 + 표 HTML 채워짐 + asset_path 존재
- 청크 키 계약(11키) 전부 존재

```powershell
uv run python tests/test_parse_contract.py
```

---

## 3. `test_xbrl_dart_integration.py` — 실데이터 회귀 (선택)
**fixture**: `data/input/[SK하이닉스]분기보고서_IFRS(원문XBRL)(...)` — 없으면 **SKIP**(재현성).

검증 항목:
- 본문 8개(연결4/별도4), 재무상태표 컬럼은 날짜형(`~` 없음)·손익/현금흐름은 기간형(`~` 있음)
- facts > 4000, FACT_KEYS 계약 충족, 첫 50개 expanded QName
- 연결 자산총계 fact value=222,828,744,000,000 / unit=KRW / decimals=-6
- EPS 단위(`KRW/shares`) 보존

```powershell
uv run python tests/test_xbrl_dart_integration.py
```

---

## 4. 개발 프로브 / 샘플 생성기 (`_*.py`, `make_sample_*.py`)
정식 계약 테스트가 아니라, 모델 동작·API 형태를 확인하던 보조 스크립트.

| 파일 | 용도 |
|---|---|
| `make_sample_image.py` | 합성 한글/영문 OCR 검증 이미지 생성 |
| `make_sample_pdf.py` | 합성 PDF 생성 |
| `make_sample_office.py` | 합성 docx/xlsx/pptx(텍스트+박힌 이미지) 생성 |
| `_verify_imports.py` | 런타임 의존성 import 가능 확인 |
| `_inspect_api.py` / `_inspect_cfg.py` / `_inspect_all.py` | RapidLayout/RapidTable API·설정 탐색 |
| `_probe_layout.py` / `_probe_table.py` | 레이아웃·표 인식 결과 눈으로 확인 |
| `_inspect_tables.py` / `_view_page.py` | 표 파싱·페이지 렌더 확인 |

---

## 실행 요약

```powershell
# 상시(외부 의존 없음)
uv run python tests/test_xbrl_unit.py

# 모델/샘플 있을 때
uv run python tests/test_parse_contract.py
uv run python tests/test_xbrl_dart_integration.py   # fixture 없으면 SKIP
```

## 누적 검증 결과 (실측, [DECISIONS.md](DECISIONS.md))
- 합성 한글/영문 4줄 OCR 100% 정확(신뢰도 0.96~0.99)
- 실제 증권 리서치 리포트 PDF: 7페이지 / 1231줄, 본문·영문·금액·이메일 정확
- docx/xlsx/pptx: 네이티브 텍스트 + 박힌 이미지 OCR 동시 동작
- DART XBRL(SK하이닉스 분기보고서): 본문 8표 렌더 + facts 4000+ 구조화

## 테스트 공백 (후속 — [ROADMAP.md](ROADMAP.md))
- Office 로더 자동화 계약 테스트 부재(현재 수동/프로브 검증)
- `process()` 경로 회귀 테스트 부재
- pytest 도입·CI 파이프라인 구성 미정(현재 스크립트 직접 실행)
