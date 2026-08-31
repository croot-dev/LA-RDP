# URD-OCR-001 — 텍스트 레이어 우선(fast-path) 처리

> URD(요청·개발·테스트 관통) ID: **URD-OCR-001**
> 상태: 구현 완료 · 작성일 2026-06-21

## 1. 요청 내용 (배경)

born-digital PDF(워드/PPT를 PDF로 변환한 문서 포함)는 이미 정확한 텍스트 레이어를
가진다. 그런데 기존 파이프라인은 PDF면 무조건 전 페이지를 렌더링해 OCR(검출→각도분류
→인식)했다. 236페이지 디지털 보고서 기준 수십 분이 소요됐고, OCR 오인식까지 더해졌다.

→ **텍스트 레이어가 정상이면 본문은 OCR 없이 그대로 사용**하고, 표·그림은 기존 레이아웃
경로를 유지하며, 추출이 깨진 경우에만 OCR로 폴백한다.

## 2. 완료 조건 (Acceptance Criteria)

| AC | 조건 | 개발 매핑 | 테스트 |
|---|---|---|---|
| AC1 | 텍스트 레이어 품질 판정: 최소 글자수 미만·`(cid:` 포함·치환문자 과다 → 거부 | `docs/pdf.py:text_layer_quality` | T1 |
| AC2 | 영역 위치기반 추출 + 이미지픽셀↔PDF포인트 좌표변환(상/하 영역 구분) | `docs/pdf.py:PdfTextExtractor.region_text/page_text` | T2 |
| AC3 | `auto`: 정상 텍스트 레이어면 OCR 생략(`source=text_layer`), OCR 엔진 미초기화 | `pipeline.py:process` / `_text_ok` | T3 |
| AC4 | `force`: 텍스트 레이어가 있어도 항상 OCR 경로 | `pipeline.py:process` | T4 |
| AC5 | `off`: 항상 텍스트 레이어만 사용(OCR 안 함) | `pipeline.py:process` | T5 |
| AC6 | `parse()` 하이브리드: 본문=텍스트레이어, **표·그림은 기존 유지**, 깨지면 영역 OCR 폴백 | `pipeline.py:_parse_page` / `_region_text_layer` / `_page_text_layer` | 통합 검증 |
| AC7 | 스캔본(텍스트 레이어 없음)은 `auto`에서 자동 OCR — 기존 동작 무회귀 | `pipeline.py:process/_parse_page` | 통합 검증 |
| AC8 | CLI `--ocr-mode {auto,force,off}` 노출(기본 auto) | `cli.py` | 수동 |

## 3. 프로세스 (mermaid)

```mermaid
flowchart TD
    A["PDF 페이지"] --> B{ocr_mode}
    B -->|force| OCR["전체 OCR (검출→분류→인식)"]
    B -->|off| TL["텍스트 레이어 그대로 사용"]
    B -->|auto| Q{"텍스트 레이어 품질<br/>text_layer_quality"}
    Q -->|정상| TL
    Q -->|깨짐/없음| OCR

    subgraph PARSE["parse() 하이브리드 (영역 단위)"]
        R["레이아웃 영역"] --> T{"영역 종류"}
        T -->|표| TAB["RapidTable (이미지 기반) — 유지"]
        T -->|그림| FIG["크롭 저장 — 유지"]
        T -->|본문/제목| H{"영역 텍스트레이어<br/>품질 OK?"}
        H -->|OK| PT["source=pdf_text"]
        H -->|아니오| RO["영역 OCR (source=ocr)"]
    end

    classDef fast fill:#e3f2fd,stroke:#1565c0;
    class TL,PT fast;
```

## 4. 개발 산출물 (변경 파일)

- `src/pipeline/config.py` — `ocr_mode`, `text_layer_min_chars`, `text_layer_max_garbage`
- `src/pipeline/docs/pdf.py` — `text_layer_quality()`, `PdfTextExtractor`
- `src/pipeline/pipeline.py` — `process()`/`_parse_page()` 하이브리드, 헬퍼 `_text_ok`/`_page_text_layer`/`_region_text_layer`
- `src/pipeline/cli.py` — `--ocr-mode` 옵션
- `tests/test_text_layer_fastpath.py` — T1~T5

## 5. 테스트 매핑

`uv run python tests/test_text_layer_fastpath.py` (모델/폰트 불필요 · 상시 실행)

- **T1** `test_text_layer_quality` → AC1
- **T2** `test_extractor` → AC2 (합성 born-digital PDF, 상/하 영역 구분)
- **T3** `test_process_auto` → AC3 (엔진 `_engine is None` 확인)
- **T4** `test_process_force` → AC4 (Fake 엔진 호출 1회)
- **T5** `test_process_off` → AC5

통합 검증(수동·모델 필요): SK하이닉스 236p 디지털 PDF → `auto`에서 전 페이지 `text_layer`,
처리시간 수십 분 → **약 6초**. 스캔 샘플 → `auto`에서 OCR 폴백, `validation.valid=True`.

## 6. 품질 리스크와 완화 (Office→PDF 변환 사용 시)

| 리스크 | 완화 |
|---|---|
| 읽기 순서 뒤섞임(특히 PPTX 다중 텍스트박스) | 영역(블록) 단위 추출로 범위를 좁혀 왜곡 최소화 |
| 표 구조 손실 | 표는 텍스트 레이어로 처리하지 않고 RapidTable 유지(AC6) |
| 이미지 속 글자 누락 | 그림 영역은 크롭 유지, 필요 시 `--ocr-mode force` |
| 폰트/인코딩 깨짐(cid·치환문자) | `text_layer_quality`가 감지 → 해당 단위 OCR 폴백(AC1, AC6) |
