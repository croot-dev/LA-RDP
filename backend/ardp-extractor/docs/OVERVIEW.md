# 프로젝트 개요 (pipeline)

내부망(air-gapped, Linux, CPU) 환경에서 동작하는 **문서 OCR · 구조화 파싱 · 재무데이터(XBRL) 추출** 파이프라인.
스캔/이미지 PDF, Office 문서(.docx/.xlsx/.pptx), DART IFRS XBRL 패키지를 입력으로 받아
**검색·RAG·재무분석에 바로 쓰는 구조화 산출물**을 생산한다.

> 이 문서는 전체 그림과 문서 인덱스를 제공한다. 세부는 각 링크 문서를 본다.

## 한 장 요약

| 항목 | 내용 |
|---|---|
| 목적 | 내부망 문서에서 텍스트·표·그림·재무 fact 를 구조화 추출 |
| 추론 런타임 | **onnxruntime 전용** (paddlepaddle 불필요) |
| OCR 모델 | PP-OCRv5 (검출 DB / 방향분류 / 한국어 인식 CTC) → ONNX |
| 레이아웃 | RapidLayout (PP-DocLayoutV3 ONNX) |
| 표 인식 | RapidTable (SLANet+ ONNX) + 자체 OCR 주입 |
| 재무데이터 | DART IFRS XBRL → 자체 lxml 파서(보안 옵션) → fact/claim |
| 언어 | 한국어 + 영어 (dict 11,945자) |
| 배포 환경 | 내부망 Linux, CPU 전용, **재부팅 금지** 개발 PC(Windows) |
| Python | 3.11 고정, uv 관리 |

## 무엇을 하는가 (3개의 진입점)

```mermaid
flowchart LR
    subgraph 입력
        A1["PDF / 이미지"]
        A2["docx / xlsx / pptx"]
        A3["XBRL 패키지<br/>(.xbrl / dir / zip)"]
    end

    A1 --> P1["process()<br/>평문 OCR"]
    A2 --> P1
    A1 --> P2["parse()<br/>레이아웃 인식 파싱"]
    A3 --> P3["parse()→XBRL<br/>재무제표 + fact/claim"]

    P1 --> O1[".txt / .json"]
    P2 --> O2["document.json/md<br/>chunks.jsonl<br/>validation.json<br/>assets/"]
    P3 --> O3["document.json/md + chunks<br/>xbrl_facts/contexts.jsonl<br/>claims/evidence/entities.jsonl<br/>manifest.json"]

    classDef ep fill:#e3f2fd,stroke:#1565c0;
    class P1,P2,P3 ep;
```

1. **`process()`** — 페이지 전체를 OCR 해 라인 텍스트를 뽑는 경량 경로(하위호환).
2. **`parse()` (PDF)** — 레이아웃을 검출해 영역별로 [텍스트=OCR, 표=RapidTable, 그림=크롭]
   처리하고 semantic unit/chunk 로 구조화한다.
3. **`parse()` (XBRL)** — DART IFRS XBRL 을 재무제표 본문 표 + 원천 fact + 추적용 claim 으로 구조화한다.

## 설계 핵심 개념

- **변환과 추론의 분리.** 모델/dict 준비(인터넷 필요, paddle stack)는 개발 PC 의 `convert` 의존성
  그룹으로 격리하고, 배포되는 추론 코드는 onnxruntime 만 쓴다. → [DECISIONS.md](DECISIONS.md) D2·D4.
- **XBRL 은 문서가 아니라 데이터다.** 표(Markdown/HTML)는 사람이 보는 파생물이고, 원천은
  fact 단위(`concept/context/dimension/unit/decimals/nil/value`)로 보존한다. → [ARCHITECTURE.md](ARCHITECTURE.md)
- **chunk=검색 단위, claim=추적 단위.** claim 은 출처·표현과 무관하게 같은 의미를 가리키는
  `claim_group_key` 로 묶여 시계열·충돌 분석을 적재(store) 레이어로 위임한다. → [FEATURES.md](FEATURES.md)
- **결정적(deterministic) 산출물만 per-document 로 만든다.** 시간 버전·충돌·topic 같은
  cross-document 상태는 파이프라인이 만들지 않는다.

## 현재 상태 (요약)

- ✅ OCR 엔진(PP-OCRv5/ONNX) — 검출/방향분류/인식 3단계, 합성·실문서 검증 완료
- ✅ Office/PDF 로더, 평문 OCR 경로(`process`)
- ✅ 레이아웃 인식 파싱(`parse`) — 표/그림/제목/본문 분리, asset 크롭, chunk/validation
- ✅ XBRL 재무제표 파싱 — 본문 표 렌더 + fact/context 산출 + claim/evidence/entity 추적층
- 🔄 미구현/후속 — 자본변동표 매트릭스, 주석(D8) 표, calculation linkbase 검증,
  내부망 Linux 런타임 wheel 오프라인 번들. 상세 → [ROADMAP.md](ROADMAP.md)

세부 기능 표·완료조건은 [FEATURES.md](FEATURES.md), 테스트는 [TESTING.md](TESTING.md) 참고.

## 문서 인덱스

| 문서 | 내용 |
|---|---|
| [OVERVIEW.md](OVERVIEW.md) | (이 문서) 전체 그림 · 개념 · 인덱스 |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 아키텍처 · 데이터 흐름 · 모듈 맵 (mermaid 다이어그램) |
| [FEATURES.md](FEATURES.md) | 구현된 기능 목록 + 각 기능의 완료조건(Definition of Done) |
| [TESTING.md](TESTING.md) | 테스트 전략 · 각 테스트 설명 · 실행법 · 검증 결과 |
| [ROADMAP.md](ROADMAP.md) | TODO · 미구현 · 후속 작업 (P-코드 로드맵) |
| [DECISIONS.md](DECISIONS.md) | 의사결정 기록(ADR) — 막힌 길과 우회 |
| [STRUCTURE.md](STRUCTURE.md) | 구조 분석 경로 검토(PP-StructureV3 vs ONNX 모듈) |
| [../README.md](../README.md) | 설치·실행 사용법(개발 PC 준비 → 내부망 배포) |
