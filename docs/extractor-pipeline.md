# ardp-extractor 0.0.2 run 생애주기 — 한 장 순서도

> **1 절은 extractor 가 요청 하나를 받아 콜백을 보낼 때까지만** 자세히 그린 순서도다. 형식별 파서 분기 · OCR · 레이아웃 모델 선택은 3 절의 두 번째 순서도에 따로 있다.
> 각 단계에서 extractor 서버 메모리의 **run 상태**(`RunRegistry`)와 **문서 status**(`document.json` 의 `status`)가 어떻게 바뀌는지 노드마다 표시한다.
>
> 기준: 이미지 `10.240.1.10:3030/ardp/ardp-data-extractor:0.0.2-261027` (digest `sha256:60ed20c9…f5e`, 빌드 2026-10-27, `build_info.json` — component `ardp-extractor` 0.0.2 · design doc `IF-EX-SPEC-001 v0.1.0` · record_version `5.0`).
> 외주 이미지라 소스가 없다. 이미지에는 `.pyc` 144개(Python 3.12)만 있어 **바이트코드에서 되짚어 썼다** — 방법은 [부록 A](#부록-a--이-문서를-만든-방법). 함수 이름 · docstring · 상수 · 분기는 바이트코드에 그대로 남아 있어 대부분 **확정**이다.
> 바이트코드로 끝까지 따라가지 못하고 이름 · 정황에서 읽은 것은 본문에 **(추정)** 으로 표시한다.
> 우리 쪽 계약은 [`contracts/extractor-interface.md`](../contracts/extractor-interface.md) 이고, 부르는 쪽은 [`handler-job-lifecycle.md`](handler-job-lifecycle.md) ④ 전송 레인이다. 둘과 어긋나는 자리는 9 절에 모았다.

---

## 0. 읽는 법

| 모양 | 뜻 |
|---|---|
| `([ ▶ … ])` 초록 | **시작** — 핸들러 전송 센서가 `POST /v1/main/execute` 를 보냄 |
| `([ ■ … ])` 회색 | **끝** — HTTP 응답을 돌려주거나 run 이 끝난 자리 |
| `([ ⛔ … ])` 빨강 | **거절** — 202 를 주지 않고 4xx/5xx 로 돌려보냄 (run 이 생기지 않는다) |
| `[ … ]` 흰 사각형 | **처리** — 함수 호출 |
| `{ … }` 노랑 마름모 | **판단** |
| `[( … )]` 파랑 원통 | **저장** — S3(SeaweedFS) 쓰기 · 지우기 |
| `[/ RUN … /]` 보라 평행사변형 | **run 상태 변경** — extractor 메모리의 `RunRegistry` (`GET /v1/main/{run_id}/status` 가 답하는 값) |
| `{{ DOC … }}` 주황 육각형 | **문서 status 변경** — `document.json` 의 `status` (`success` · `partial` · `failed`) |
| `[[ 단계 … ]]` 청록 | **파이프라인 단계** — `shared.pipeline.STEPS` 의 하나. OpenLineage job `main.extract.<이름>` 이 된다 |
| 점선 테두리 | **바깥** — VLM 서버 · 콜백 받는 핸들러 |
| 실선 화살표 | **곧바로 다음** — 같은 요청 · 같은 run 안에서 이어서 |
| 점선 화살표 | **곧바로 이어지지 않음** — 다른 스레드 · 시간이 지나서 · 오류일 때만 |

레인 번호:
① 접수 (HTTP, 이벤트 루프) · ② 실행 슬롯 · 입력 받기 (워커 스레드) · ③ 파이프라인 11단계 · ④ 판정 · 봉인 · ⑤ 보고 (계보 · 콜백) · Ⓧ 실패 처리 (여러 곳에서 불리므로 한 번만 그린다)

**상태는 두 가지가 따로 움직인다.**

| 노드 | 무엇의 상태 | 값 | 어디서 보나 |
|---|---|---|---|
| 보라 «run 상태» | extractor 가 기억하는 run — `services/runs/status.RunRegistry` | `ACCEPTED` → `RUNNING` → `COMPLETED` · `FAILED` | `GET /v1/main/{run_id}/status`. **재시작하면 잊는다** |
| 주황 «문서 status» | 문서 한 건의 추출 결과 — `ExtractResult.status` | `success` · `partial` · `failed` | `document.json` 의 `status` |

우리 핸들러의 `orc_run.status` 와는 콜백 한 번으로만 이어진다 — 202 를 받으면 핸들러가 `RUNNING`, 콜백 `COMPLETED`/`FAILED` 를 받으면 그대로 옮긴다 (핸들러 문서 `R4` · `R6` · `RF7`).

노드 끝의 작은 글자(`R1` · `D2` · `S3` …)는 아래 「상태 변경 목록」 표의 번호다. R = run 상태, D = 문서 status, S = S3 쓰기.

---

## 1. 한 run — 접수해서 콜백을 보낼 때까지

한 컨테이너는 **한 번에 run 하나만** 처리한다 (`_RUN_LOCK`). 나머지는 202 를 받은 채 `ACCEPTED` 로 줄을 선다 — 429 로 돌려보내지 않는다.
처리는 `fetch` → 파이프라인 11단계 → `artifact_publication` 의 **13단계**이고 `/status` 의 `progress.total` 이 13 이다.
산출물은 단계가 끝날 때마다 **바로 S3 에 올리고**, `extractor_manifest.json` 을 **맨 마지막에** 올려 봉인한다 — 폴더에 manifest 가 있으면 «끝까지 간 run» 이라는 뜻이다.

```mermaid
flowchart TD
    classDef start fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20,font-weight:bold
    classDef stop fill:#eceff1,stroke:#455a64,color:#263238,font-weight:bold
    classDef err fill:#ffebee,stroke:#c62828,color:#b71c1c
    classDef dec fill:#fff8e1,stroke:#f9a825,color:#5d4037
    classDef db fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef doc fill:#fff3e0,stroke:#ef6c00,color:#e65100,font-weight:bold
    classDef run fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c,font-weight:bold
    classDef stg fill:#e0f7fa,stroke:#00838f,color:#006064,font-weight:bold
    classDef ext fill:#f5f5f5,stroke:#616161,color:#212121,stroke-dasharray:4 3

    S(["▶ 시작 — 핸들러 전송 센서가<br/>POST /v1/main/execute<br/>(input_uri · output_uri · callback_url<br/>· parameters.documents 1건)"]):::start

    subgraph Z1["① 접수 — HTTP (이벤트 루프 안, 처리 전에 답한다)"]
        direction TB
        A1{"요청 모양이 맞나? (pydantic)<br/>input_uri 끝 폴더가 UUID<br/>· output_uri 가 job/잡/컴포넌트/run/<br/>· documents 정확히 1건<br/>· callback_url 이 보낼 수 있는 주소"}:::dec
        A1x(["⛔ 422 input_uri_invalid ·<br/>output_uri_invalid · callback_url_invalid ·<br/>parameters_invalid 등<br/>run 이 생기지 않음"]):::err
        A2{"RUN_ADMISSION_CHECK = on ?<br/>(기본 on)"}:::dec
        A3{"입력이 있고 그 형식인가?<br/>(check_input — 파일이면 앞 1KB 서명,<br/>폴더면 객체가 하나라도 있나)"}:::dec
        A3x(["⛔ 404 storage_object_not_found<br/>· 422 input_file_invalid<br/>· 503 storage_unavailable"]):::err
        A4{"쓸 모델 서버가 답하나?<br/>(check_models — GET 주소/models<br/>설명 · 레이아웃 · 순서도 모델<br/>· 답한 서버는 30초 기억)"}:::dec
        A4x(["⛔ 503 model_unavailable<br/>(연결 안 됨 · 5xx · 401/403 · 목록에 없음)"]):::err
        R1[/"run 등록<br/>run 상태: 없음 ➜ ACCEPTED <small>R1</small><br/>같은 run_id 가 있으면 덮어씀"/]:::run
        A5(["■ 202 {code: success, component,<br/>component_version}<br/>«받았다» 일 뿐 «했다» 가 아니다"]):::stop
    end

    subgraph Z2["② 실행 슬롯 · 입력 받기 — 백그라운드 → 워커 스레드"]
        direction TB
        B1["run_module — asyncio.shield<br/>(서버가 취소해도 발행 · 콜백까지 끝낸다)<br/>→ to_thread(_execute)"]
        B2{"_RUN_LOCK 이 비었나?<br/>(컨테이너당 run 1개)"}:::dec
        R2[/"실행 시작 — step = fetch<br/>run 상태: ACCEPTED ➜ RUNNING <small>R2</small><br/>progress 13 중 0"/]:::run
        B3{"입력을 받았나? (fetch_input)<br/>파일 1개, 또는 폴더 맨 위 문서 1개<br/>+ 그 문서가 링크한 그림 (≤200개 · 각 ≤50MiB)"}:::dec
        B4{"입력이 이번 run 의 산출물 이름과<br/>겹치나? (is_run_output)"}:::dec
        B5{"output_uri 에 이미 완전한 번들이 있나?<br/>(extractor_manifest.json 이 있나)<br/>— 첫 업로드 때 확인"}:::dec
        S1[("이전 번들을 .extract-hex/previous/ 로<br/>복사한 뒤 manifest 를 지움<br/>(교체하는 동안 폴더는 «미완») <small>S1</small>")]:::db
        S1b[("이전 실패 잔재(extractor_failure.json 등)<br/>를 지움 <small>S1b</small>")]:::db
    end

    subgraph Z3["③ 파이프라인 — process_document (_EXTRACTION_LOCK · Paddle 모델 캐시 600초)"]
        direction TB
        P1[["document_analysis<br/>확장자 · 크기 · 쪽수 · 암호화로 계획<br/>(plan.json 은 쓰지 않는다)"]]:::stg
        P2[["document_parsing<br/>열리나 확인 → (필요하면) PDF 변환<br/>→ 형식별 파서 — 자세히는 3 절"]]:::stg
        P2d{"열리지 않거나(refusal)<br/>파서가 실패했나?"}:::dec
        D1{{"문서 status: ➜ failed <small>D1</small><br/>블록 0개로 남은 단계를 건너뛰며 끝까지 감"}}:::doc
        P3{"블록이 0개인가?"}:::dec
        D2{{"문서 status: success ➜ partial <small>D2</small><br/>«스캔 문서이거나 내용이 없다»"}}:::doc
        P4[["table_reconstruction · chart_reconstruction<br/>· diagram_reconstruction · section_structure<br/>· image_captioning<br/>(표 이식 · PPTX 차트 · 순서도→Mermaid<br/>· 절 경계 · 그림 설명)"]]:::stg
        V1["VLM 서버 (OpenAI 호환)<br/>레이아웃 · 순서도 · 그림 설명<br/>— 실패해도 그 그림만 비움"]:::ext
        P5[["block_validation<br/>블록마다 green · yellow · red 등급<br/>→ blocks.jsonl · validation_report.json"]]:::stg
        P6[["region_images · markdown_export<br/>· document_export<br/>→ images/ · sections/ · extracted.md<br/>· document.json"]]:::stg
        P7{"red 블록이 하나라도 있나?"}:::dec
        D3{{"문서 status: success ➜ partial <small>D3</small>"}}:::doc
        S2[("단계가 파일을 끝낼 때마다 바로 업로드<br/>(on_artifact — 쓰기 전 스키마 검증 · 원자적 기록)<br/>blocks.jsonl → validation_report.json → images/<br/>→ sections/ → extracted.md → document.json<br/>→ lineage.json <small>S2</small>")]:::db
    end

    subgraph Z4["④ 판정 · 봉인"]
        direction TB
        J1{"문서 status 는?<br/>(_delivered)"}:::dec
        J2{"partial 인데 블록이 있고<br/>RUN_PARTIAL_RESULT = completed ?<br/>(기본 completed)"}:::dec
        J3["step = artifact_publication<br/>콜백용 LineageInfo 를 실제 S3 주소로 다시 계산<br/>(completed_lineage_info)"]
        S3[("extractor_manifest.json 업로드 = 봉인<br/>(파일별 sha256 · bytes 목록, 맨 마지막)<br/>이번에 안 쓴 이전 번들 파일은 지움 <small>S3</small>")]:::db
    end

    subgraph ZX["Ⓧ 실패 처리 — 어느 단계에서 나든"]
        direction TB
        X1["예외를 오류 코드로 (reported_error)<br/>모델 없음 → model_unavailable<br/>· 계약 위반 → extraction_failed<br/>· 디스크 가득 → storage_out_of_space<br/>· 그 밖 → unknown"]
        X2{"S1 에서 이전 번들을<br/>백업해 뒀나?"}:::dec
        S4[("이전 번들을 백업에서 되돌림 <small>S4</small><br/>(되돌리기마저 실패하면 그 오류가<br/>원래 오류를 덮는다)")]:::db
        S5[("올린 파일은 두고<br/>extractor_failure.json 을 씀 <small>S5</small><br/>(manifest 는 쓰지 않는다)")]:::db
    end

    subgraph Z5["⑤ 보고 — 계보 · 콜백"]
        direction TB
        L1["OpenLineage 일괄 전송 (reporter.deliver)<br/>LINEAGE_COLLECTOR_URL 이 있을 때만<br/>— 실패해도 결과는 그대로"]
        R3[/"성공으로 확정 — output_uri = document.json<br/>run 상태: RUNNING ➜ COMPLETED <small>R3</small>"/]:::run
        R4[/"실패로 확정 — error = {error_code, error}<br/>run 상태: RUNNING ➜ FAILED <small>R4</small>"/]:::run
        C1["콜백 POST callback_url (받은 그대로)<br/>{status, status_msg, output_uri,<br/>component, component_version}"]
        H1["핸들러 POST /callback/run_id"]:::ext
        C2{"핸들러 응답은?"}:::dec
        C3["2 · 4 · 8초 뒤 다시<br/>(최대 4회 — CALLBACK_MAX_RETRIES 3)"]
        E1(["■ 끝 — 콜백 전달됨"]):::stop
        E2(["■ 끝 — 콜백 포기 (로그만)<br/>run 상태는 이미 확정돼 바뀌지 않음<br/>→ 핸들러 스윕 120분이 거둔다"]):::stop
        R5[/"끝난 지 600초 뒤 잊음<br/>run 상태: ➜ 없음 (404 run_not_found) <small>R5</small>"/]:::run
    end

    %% ── 흐름 ──
    S --> A1
    A1 -- 아니오 --> A1x
    A1 -- 예 --> A2
    A2 -- off --> R1
    A2 -- on --> A3
    A3 -- 아니오 --> A3x
    A3 -- 예 --> A4
    A4 -- "아니오" --> A4x
    A4 -- "예 · 읽기 타임아웃(기동 중)도 통과" --> R1
    R1 --> A5
    A5 -. "응답 뒤 백그라운드" .-> B1

    B1 --> B2
    B2 -- "아니오 — ACCEPTED 로 대기<br/>60초마다 Still waiting 로그" --> B2
    B2 -- 예 --> R2 --> B3
    B3 -- "아니오 — 없음 · 폴더에 문서 0개/2개 이상" --> X1
    B3 -- 예 --> B4
    B4 -- 예 --> X1
    B4 -- 아니오 --> P1
    P1 --> P2 --> P2d
    P2d -- 예 --> D1 --> P5
    P2d -- 아니오 --> P3
    P3 -- 예 --> D2 --> P5
    P3 -- 아니오 --> P4
    P4 <-. "use_llm" .-> V1
    P4 --> P5 --> P6 --> P7
    P7 -- 예 --> D3 --> J1
    P7 -- 아니오 --> J1
    P2 -. "변환본 · 원문" .-> S2
    P5 -.-> S2
    P6 -.-> S2
    S2 -. "첫 업로드 때" .-> B5
    B5 -- 예 --> S1
    B5 -- 아니오 --> S1b
    P4 -. "예외 (모델 없음 · 첫 3쪽 무응답 등)" .-> X1
    P5 -. "계약 위반 · 디스크 가득" .-> X1

    J1 -- success --> J3
    J1 -- partial --> J2
    J1 -- "failed — refusal 이면 input_file_invalid,<br/>아니면 extraction_failed" --> X1
    J2 -- 예 --> J3
    J2 -- "아니오 — extraction_failed" --> X1
    J3 --> S3 --> L1 --> R3 --> C1

    X1 --> X2
    X2 -- 예 --> S4 --> L1
    X2 -- 아니오 --> S5 --> L1
    L1 -. "실패 경로" .-> R4 --> C1

    C1 --> H1 --> C2
    C2 -- "2xx (already 포함)" --> E1
    C2 -- "4xx — 다시 안 보냄" --> E2
    C2 -- "5xx · 연결 실패 · 10초 초과" --> C3
    C3 -- "남았으면" --> C1
    C3 -- "4회 다 씀" --> E2
    E1 -.-> R5
    E2 -.-> R5

    style Z1 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z2 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z3 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z4 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style ZX fill:#fff5f5,stroke:#e57373,stroke-width:2px,color:#37474f
    style Z5 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
```

### 상태 변경 목록 — 순서도에 나온 것 전부

| 번호 | 무슨 일 | 무엇의 상태 | 전 → 후 | 누가 · 언제 | 코드 |
|---|---|---|---|---|---|
| `R1` | run 등록 | run | 없음 → `ACCEPTED` | 이벤트 루프 — 검증 · 접수 검사를 지나 202 직전 | `services/runs/executions.accept_execution` → `RunRegistry.accept` |
| `R2` | 실행 시작 | run | `ACCEPTED` → `RUNNING` | 워커 스레드 — `_RUN_LOCK` 을 잡은 직후 | `_execute` → `RunTracker.start(13)` |
| (step) | 지금 단계 표시 | run | `step` · `progress.done` 만 바뀜 | 파이프라인 단계가 START/COMPLETE 될 때마다 | `RunTracker.observe` |
| `D1` | 열리지 않음 · 파서 실패 | 문서 | → `failed` | `document_parsing` 안 | `parsers/service.parse_document` |
| `D2` | 블록 0개 | 문서 | `success` → `partial` | `document_parsing` 직후 | `pipeline._process_document` |
| `D3` | red 블록 있음 | 문서 | `success` → `partial` | `block_validation` 등급 뒤, `document_export` 전 | `pipeline._process_document` |
| `S1` | 이전 완전 번들 백업 · manifest 삭제 | S3 | — | 첫 업로드 때, 폴더에 manifest 가 있으면 | `publication.ExtractionPublication._begin` |
| `S1b` | 이전 실패 잔재 삭제 | S3 | — | 첫 업로드 때, manifest 없이 번들 이름 파일이 있으면 | 같음 |
| `S2` | 산출물 업로드 (스트리밍) | S3 | — | 각 파일이 로컬에서 완성되는 즉시 | `ExtractionPublication.upload` ← `output/progress.artifact_ready` |
| `S3` | manifest 업로드 = 봉인 | S3 | — | 판정 통과 뒤 맨 마지막 | `ExtractionPublication.complete` |
| `S4` | 이전 번들 되돌림 | S3 | — | 실패 · 백업이 있을 때 | `ExtractionPublication.fail` → `_restore` |
| `S5` | 실패 기록 | S3 | — | 실패 · 백업이 없을 때 | `ExtractionPublication.fail` → `_failure_record` |
| `R3` | 성공 확정 | run | `RUNNING` → `COMPLETED` | 봉인 · 계보 전송 뒤, 콜백 **전** | `_run_and_report` → `RunTracker.completed` |
| `R4` | 실패 확정 | run | `RUNNING`(또는 `ACCEPTED`) → `FAILED` | 실패 처리 뒤, 콜백 **전** | `_run_and_report` → `RunTracker.failed` |
| `R5` | 잊음 | run | → 없음 | 끝난 지 `RUN_STATUS_RETENTION_SECONDS`(600) 뒤 다음 조회 때 · 재시작 | `RunRegistry._prune` |

- **문서 status 와 콜백 status 는 다르다.** `partial` 이어도 블록이 있으면 기본값(`RUN_PARTIAL_RESULT=completed`)에서 **콜백은 `COMPLETED`** 다 — red 블록이 섞인 문서가 다음 단계로 간다. `failed` 와 블록 0개 `partial` 만 콜백 `FAILED` 다.
- **run 상태는 콜백보다 먼저 확정된다.** 콜백을 4번 다 실패해도 `/status` 는 `COMPLETED`/`FAILED` 를 답한다 — 단 600초 동안만.
- **산출물은 처리와 동시에 올라간다.** 실패한 run 의 폴더에도 그때까지 올린 파일이 남는다. 그 폴더가 «미완» 인 표시는 manifest 가 없고 `extractor_failure.json` 이 있다는 것뿐이다.
- `failed` 문서도 파이프라인은 끝까지 돈다 (블록 0개로 단계마다 `SKIP` 을 남기며 `document.json` 까지 쓴다). 그 뒤 ④ 판정에서 실패로 간다.

---

## 2. 상태 코드

### 2.1 run — `RunRegistry` (`GET /v1/main/{run_id}/status`)

| 상태 | 뜻 | `step` | `progress` (13 중) | 그 밖 |
|---|---|---|---|---|
| `ACCEPTED` | 202 를 줬고 아직 시작 전 — **앞 run 이 끝나기를 기다리는 중 포함** | null | null | |
| `RUNNING` | 처리 중 | `fetch` → 파이프라인 단계 이름(열린 것 중 가장 안쪽) → `artifact_publication` | 0 ~ 12 | |
| `COMPLETED` | 봉인됨 | `artifact_publication` | 13 | `output_uri` = `document.json` 주소 |
| `FAILED` | 실패 | 실패한 단계 (refusal 이면 `document_parsing`) | 그때까지 | `error {error_code, error}` |
| (404) | 모름 — 그런 run 이 없었거나, 끝난 지 600초가 지났거나, 재시작했거나, 다른 인스턴스 | | | `run_not_found` |

`run_id` 는 **`input_uri` 의 마지막 폴더 이름** 이다 (`ExecuteRequest.run_id`). `output_uri` 가 아니다 — 9 절 2번.

### 2.2 문서 — `document.json` 의 `status` → 콜백

| 문서 status | 조건 | 블록 | `RUN_PARTIAL_RESULT` | 콜백 | `error_code` |
|---|---|---|---|---|---|
| `success` | 아래가 아닌 모든 경우 | ≥ 0 | — | `COMPLETED` | — |
| `partial` | red 블록이 하나라도 있음 | > 0 | `completed` (기본) | **`COMPLETED`** | — |
| `partial` | 같음 | > 0 | `failed` | `FAILED` | `extraction_failed` («… : partial») |
| `partial` | 블록 0개 (스캔 PDF 에 OCR 모델이 없을 때 등) | 0 | — | `FAILED` | `extraction_failed` |
| `failed` | 열리지 않음 (다른 형식 · 깨짐 · 암호) | 0 | — | `FAILED` | `input_file_invalid` |
| `failed` | HWP/HWPX 인데 변환본 없음 · 파서 없음 · 파서 예외 | 0 | — | `FAILED` | `extraction_failed` |

### 2.3 블록 등급 — `review.status` (`output/grading.apply_grades`)

| 등급 | 조건 |
|---|---|
| green | `confidence ≥ 0.85` (`ARDP_GREEN_MIN`) **이고** 아래 «green 불가» 가 아님 |
| yellow | `0.5 ≤ confidence` (`ARDP_YELLOW_MIN`) — green 이 못 되는 것 포함 |
| red | `confidence < 0.5` |

- `confidence` 는 점수 세 축(detection · recognition · layout) 의 **최솟값**이다 — «평균이면 한 축의 실패가 다른 축의 성공에 가려진다».
- **green 불가** — `epistemic_status = generated`(VLM 설명 · Mermaid), rows 없는 표, 원본에서 이식한 표(`native_xml_graft`), 그림에서 모델이 읽은 표(`model_reading`), 원본 차트 값을 이식한 차트(`native-chart-graft`). 전부 검수 대상이다.
- 레이아웃 점수는 모델 원점수가 green 경계 미만이어도 **경계값(0.85)으로 올려 기록**한다 (`parsers/pdf._floored`). 원점수는 남지 않는다 — 9 절 8번.

### 2.4 단계 이벤트 — `shared/stages`

| 이벤트 | 언제 | OpenLineage |
|---|---|---|
| `START` | 단계에 들어감 | RunEvent `START` |
| `COMPLETE` | 정상 종료 (`outcome` 은 `success` 또는 `fallback`) | RunEvent `COMPLETE` |
| `FAIL` | `Exception` 으로 빠짐 — 예외는 다시 던진다 | RunEvent `FAIL` |
| `ABORT` | `BaseException`(취소 등) 으로 빠짐 | RunEvent `ABORT` |
| `SKIP` | 조건이 안 맞아 건너뜀 (`reason` 코드) | **RunEvent 없음** — 루트 run 의 `timeline[]` 에 `skipped_entry` 로만 |

`record_fallback(reason)` 은 단계를 실패시키지 않고 `outcome = fallback` 과 사유 코드만 남긴다 (예: `layout_failed:…`, `caption_model_unavailable`, `original_parser_used:converter_unavailable`).

---

## 3. 파이프라인 11단계와 형식별 분기

`shared.pipeline.STEPS` (순서 고정, 확정):

| # | 단계 | 하는 일 | 건너뛰는 조건 (`SKIP` reason) |
|---|---|---|---|
| 1 | `document_analysis` | 계획 — 확장자 · 크기 · 쪽수 · 암호화. PDF 는 쪽마다 `verify_with_ocr` | — |
| 2 | `document_parsing` | 열리나 확인 → PDF 변환(`pdf_conversion`) → 블록 추출(`block_extraction`). 안에 PDF 하위 단계들이 열린다 | — |
| 3 | `table_reconstruction` | 그림 속 표(`ARDP_PICTURE_TABLES=on`) · HWP 원본 표 구조 · 변환 전 원본 표 rows 이식 | `no_blocks` · `no_pdf_conversion` |
| 4 | `chart_reconstruction` | PPTX 원본 차트 값을 변환본 차트 블록에 이식 | `non_pptx_input` · `no_pdf_conversion` · `no_blocks` |
| 5 | `diagram_reconstruction` | 순서도 → Mermaid (VLM) | `generation_disabled` · `no_pictures_to_read` · `no_blocks` |
| 6 | `section_structure` | 절 경계 (`section_rules.json` 의 사다리) + 문서 전체 절 `sec-0000` | — |
| 7 | `image_captioning` | 글자 없는 그림 · 차트 블록의 `text` 를 VLM 설명으로 채움 | `generation_disabled` · `no_blocks` |
| 8 | `block_validation` | 등급 → `blocks.jsonl` · `validation_report.json` | — |
| 9 | `region_images` | 그림 원 바이트 `images/`, PDF 절 크롭 `sections/*.jpg` | `no_blocks` · `non_pdf_input` |
| 10 | `markdown_export` | `extracted.md` | `no_blocks` |
| 11 | `document_export` | `document.json` (출처 · 절 · status) | — |

`document_parsing` 안에서만 열리는 하위 단계: `pdf_conversion` · `block_extraction` · `pdf_text_routing` · `pdf_text_analysis` · `pdf_ocr_extraction` · `pdf_ocr_fill` · `pdf_layout_extraction` · `pdf_layout_detection` · `pdf_heuristic_extraction` (`output/stage_catalog.OPERATIONS` 20개 중 9개). 이것들은 `/status` 의 `progress` 를 세지 않는다 (깊이 0 인 단계만 센다).

### 3.1 `document_parsing` — 형식별 순서도

```mermaid
flowchart TD
    classDef start fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20,font-weight:bold
    classDef stop fill:#eceff1,stroke:#455a64,color:#263238,font-weight:bold
    classDef dec fill:#fff8e1,stroke:#f9a825,color:#5d4037
    classDef doc fill:#fff3e0,stroke:#ef6c00,color:#e65100,font-weight:bold
    classDef stg fill:#e0f7fa,stroke:#00838f,color:#006064,font-weight:bold
    classDef ext fill:#f5f5f5,stroke:#616161,color:#212121,stroke-dasharray:4 3

    I(["▶ 받은 원본 파일 1개"]):::start
    O1{"확장자 · 앞 1KB 서명으로<br/>열리나? (opening.refusal)<br/>PDF는 %PDF- · OOXML/HWPX는 ZIP<br/>· XLS/HWP는 OLE · 암호 플래그"}:::dec
    F1{{"문서 status: failed<br/>source_not_its_format · source_damaged<br/>· source_encrypted → input_file_invalid"}}:::doc
    K{"확장자는?"}:::dec

    subgraph CV["변환 경로 — docx · pptx · hwp · hwpx"]
        direction TB
        C0{"레이아웃 모델이 있나?<br/>(PP-DocLayout-L 또는 레이아웃 VLM)"}:::dec
        C1{"변환기가 있나?<br/>docx · pptx → LibreOffice<br/>hwp · hwpx → rhwp<br/>(이미지에 둘 다 들어 있음)"}:::dec
        C2[["pdf_conversion<br/>soffice --convert-to pdf · rhwp export-pdf<br/>(600초 제한) → converted.pdf"]]:::stg
        C3{"HWP · HWPX 인가?"}:::dec
        C4{"자체 파서로 읽은 글자 · 숫자의<br/>90% 이상이 변환본에 있나?<br/>(글꼴 없으면 rhwp 가 빈 PDF 를 냄)"}:::dec
        C5["변환본 PDF 를 PDF 파서로<br/>→ 원본 표 rows · 차트 · 제목을 뒤에서 이식<br/>(bbox 는 변환본 좌표)"]
        C6{"HWP · HWPX 인가?"}:::dec
        C7["원본 파서로 직접 (DOCX: 줄 주소 L17<br/>· PPTX: 슬라이드 좌표, 노트 빠짐)<br/>outcome = fallback"]
        F2{{"문서 status: failed<br/>«PDF 변환본으로만 읽는다»<br/>→ extraction_failed"}}:::doc
    end

    subgraph PD["PDF 경로 — 원본 PDF · 변환본 PDF"]
        direction TB
        Q0{"원본 PDF 인가?"}:::dec
        Q1[["pdf_text_routing (원본 PDF 만)<br/>쪽마다 텍스트 레이어 글자 수 c 로<br/>c ≥ 20 → direct · c &lt; 20 → OCR<br/>(ARDP_PDF_OCR_FILL=on 기본)"]]:::stg
        Q2[["pdf_ocr_extraction<br/>PP-OCRv6_medium_det<br/>+ korean_PP-OCRv5_mobile_rec<br/>(CPU 쪽당 11~31초)"]]:::stg
        L0{"레이아웃 모델이 있나?"}:::dec
        L1[["pdf_layout_detection<br/>PP-DocLayout-L (23 라벨) 또는<br/>레이아웃 VLM (15 라벨, 쪽당 1회 호출)"]]:::stg
        LV["레이아웃 VLM 서버<br/>첫 3쪽에 하나도 답 못하면<br/>run 전체 model_unavailable"]:::ext
        L2[["pdf_layout_extraction<br/>영역 = 블록, 영역 안 단어를 모음<br/>(OCR 쪽은 OCR 줄이 채움)"]]:::stg
        L3[["pdf_heuristic_extraction<br/>글꼴 크기 휴리스틱 (제목 1.15배 · 60자)<br/>outcome = fallback"]]:::stg
        Q3[["pdf_ocr_fill<br/>텍스트 레이어가 덮지 못한 상자만 OCR<br/>(그림 · 차트 영역 밖, 커버리지 &lt; 0.15)"]]:::stg
    end

    SH["시트 파서 — xlsx · xlsm · xls · csv<br/>시트명 heading → 표 블록 (머리글은 원본이 선언한 것만)<br/>되짚기 축 = 시트 + 셀 범위, 쪽 · bbox 없음"]
    TX["TXT · MD 파서<br/>문단 · # 제목 · 파이프 표 · 그림 링크"]
    UN{{"그 밖 확장자<br/>문서 status: failed (ParserUnavailable)"}}:::doc
    B(["■ 블록 목록 → 다음 단계 (table_reconstruction …)"]):::stop

    I --> O1
    O1 -- "아니오" --> F1
    O1 -- 예 --> K
    K -- "docx · pptx · hwp · hwpx" --> C0
    K -- pdf --> Q0
    K -- "xlsx · xlsm · xls · csv" --> SH --> B
    K -- "txt · md" --> TX --> B
    K -- "그 밖" --> UN

    C0 -- 예 --> C1
    C0 -- 아니오 --> C6
    C1 -- 예 --> C2 --> C3
    C1 -- 아니오 --> C6
    C3 -- 예 --> C4
    C3 -- 아니오 --> C5
    C4 -- 예 --> C5
    C4 -- 아니오 --> C6
    C2 -. "변환 예외" .-> C6
    C6 -- 예 --> F2
    C6 -- 아니오 --> C7 --> B
    C5 --> Q0

    Q0 -- 예 --> Q1
    Q0 -- "아니오 — 변환본" --> L0
    Q1 -- "OCR 쪽이 있음" --> Q2 --> L0
    Q1 -- "전부 direct" --> L0
    L0 -- 예 --> L1
    L1 <-. "LLM_LAYOUT_PROVIDER<br/>= openai_compatible" .-> LV
    L1 --> L2 --> Q3
    L1 -. "예외 — layout_failed" .-> L3
    L0 -- 아니오 --> L3 --> Q3
    Q3 --> B
```

### 3.2 모델 · VLM 이 불리는 조건

| 무엇 | 언제 불리나 | 없거나 실패하면 |
|---|---|---|
| **PP-DocLayout-L** (`/app/models`) | PDF 블록 추출 — 레이아웃 VLM 을 고르지 않았을 때 | 휴리스틱으로 내려감 (`fallback`). **변환 경로 형식은 변환 자체를 안 한다** — HWP/HWPX 는 `failed` |
| **레이아웃 VLM** (`LLM_LAYOUT_*`) | `LLM_LAYOUT_PROVIDER=openai_compatible` 이면 PP-DocLayout-L 을 **대체** | 첫 3쪽 연속 무응답 → run 전체 `model_unavailable`. 그 뒤 실패는 그 쪽만 영역 없음 |
| **PP-OCR** (det + rec) | 원본 PDF 의 OCR 쪽 · 텍스트 레이어가 비는 상자 (`pdf_ocr_fill`) | 그 쪽은 direct 유지 (스캔 PDF 면 블록 0 → `partial` → 콜백 `FAILED`) |
| **표 모델** (PP-LCNet · SLANeXt · RT-DETR) | `ARDP_PICTURE_TABLES=on` 이고 rows 없는 표 영역 (기본 **off**) | 그 표는 rows 없이 남음 |
| **그림 설명 VLM** (`LLM_CAPTION_*`) | `image_captioning` — 글자 없는 image · chart · (못 읽은) diagram 블록 | `text: ""` 로 남김. 사유는 manifest `warnings` 집계에만 |
| **순서도 VLM** (`LLM_DIAGRAM_*` → 없으면 레이아웃 VLM → 없으면 설명 모델) | `diagram` 타입 블록은 항상 · `ARDP_DIAGRAM_MERMAID=titled/on/checked` 면 그림도 (기본 **off**) | 블록은 그대로. 연속 3번 실패하면 남은 그림은 묻지 않음 |

- 그림 설명 · 순서도 · 레이아웃 VLM 호출 실패는 **문서 실패가 아니다** — 레이아웃 VLM 의 «첫 3쪽» 만 예외다.
- 그림 설명은 길이 상한(기본 `context` 모드 800자)을 넘으면 **자르지 않고 버린다**.
- VLM 이 만든 블록은 전부 `epistemic_status = generated`, `source.parser = vlm-caption` · `vlm-flowchart` · `vlm-layout`, `source.model` = 요청한 모델 이름 그대로.

---

## 4. 경우의 수 전부

| # | 상황 | 경로 | run 상태 | 문서 status | 응답 · 결과 |
|---|---|---|---|---|---|
| 1 | 정상 — PDF, 레이아웃 모델 있음 | `A1 → A5 → R2 → P1…P6 → S3 → R3` | ∅ → ACCEPTED → RUNNING → COMPLETED | success | 202 → 콜백 COMPLETED |
| 2 | 요청 모양 틀림 (input_uri 끝이 UUID 아님 · documents 0/2건 · output_uri 가 job/ 규칙 아님) | `A1x` | — | — | 422 `*_invalid` · 핸들러 영구 실패 (4xx) |
| 3 | 입력 파일 없음 (접수 검사 on) | `A3x` | — | — | 404 `storage_object_not_found` |
| 4 | 이름은 .docx 인데 내용이 다른 형식 (접수 검사 on) | `A3x` | — | — | 422 `input_file_invalid` |
| 5 | 모델 서버 연결 안 됨 · 5xx · 401/403 · 모델 목록에 없음 | `A4x` | — | — | 503 `model_unavailable` · 핸들러는 놓아줌(시도로 안 셈) |
| 6 | 모델 서버가 연결은 받고 10초 안에 답 안 함 | `A4 → R1` | ACCEPTED | — | 202 — 기동 중으로 보고 받는다 |
| 7 | S3 가 안 됨 (접수 검사 중) | `A3x` | — | — | 503 `storage_unavailable` · 핸들러는 놓아줌 |
| 8 | 앞 run 이 처리 중 | `B2` 제자리 | ACCEPTED 유지 | — | 202 는 이미 줬음. 9 절 1번 |
| 9 | 202 뒤 입력이 사라짐 · 폴더에 문서가 0개 · 2개 이상 | `B3 → X1 → S5` | → FAILED | — | 콜백 FAILED `storage_object_not_found` · `extraction_failed` |
| 10 | 입력이 output_uri 안의 산출물 이름 | `B4 → X1` | → FAILED | — | 콜백 FAILED `extraction_failed` |
| 11 | 열리지 않음 (깨짐 · 암호 · 다른 형식, 접수 검사 off 이거나 폴더 입력) | `P2d → D1 → J1 → X1` | → FAILED | failed | 콜백 FAILED `input_file_invalid` |
| 12 | 지원 안 하는 확장자 | `P2d → D1 → X1` | → FAILED | failed | 콜백 FAILED `extraction_failed` |
| 13 | HWP/HWPX — 변환 · 글자 대조 통과 | `C2 → C4 → C5` | → COMPLETED | success/partial | 원본 표 구조 이식 |
| 14 | HWP/HWPX — 레이아웃 모델 없음 · rhwp 없음 · 글자 대조 90% 미만 | `C6 → F2 → X1` | → FAILED | failed | 콜백 FAILED `extraction_failed` |
| 15 | DOCX/PPTX — 변환 실패 · 변환기 없음 · 레이아웃 모델 없음 | `C7` | → COMPLETED | success/partial | 원본 파서로 — 좌표 없음 (`fallback`) |
| 16 | 스캔 PDF, OCR 모델 없음 | `P3 → D2 → J1 → X1` | → FAILED | partial (블록 0) | 콜백 FAILED `extraction_failed` |
| 17 | red 블록 있음 (기본 설정) | `P7 → D3 → J2 → J3 → S3` | → COMPLETED | partial | **콜백 COMPLETED** · 로그 «Delivered as partial» |
| 18 | red 블록 있음, `RUN_PARTIAL_RESULT=failed` | `J2 → X1` | → FAILED | partial | 콜백 FAILED `extraction_failed` |
| 19 | 그림 설명 VLM 실패 · 거부 · 너무 김 | `P4` 안 | — | 영향 없음 | 그 블록 `text: ""`, warnings 집계 |
| 20 | 레이아웃 VLM 이 첫 3쪽에 답 못 함 | `P4/P2 → X1` | → FAILED | — | 콜백 FAILED `model_unavailable` |
| 21 | 레이아웃 VLM 이 중간 쪽만 실패 | `L1` 안 | — | 영향 적음 | 그 쪽은 영역 없이 단어만 블록으로 |
| 22 | PP-DocLayout-L 예외 | `L1 → L3` | — | — | 휴리스틱 (`layout_failed:…`) |
| 23 | pdfium 이 어떤 쪽을 못 그림 (SIGTRAP · 300초 초과) | 렌더 워커 | — | — | 그 쪽만 빠짐 (`RenderFailed`), 워커 재시작 |
| 24 | 산출물이 스키마를 어김 | `P5 → X1` | → FAILED | — | 콜백 FAILED `extraction_failed` («does not satisfy its contract»). 그 파일은 디스크에 안 남음 |
| 25 | 로컬 디스크 가득 | `X1` | → FAILED | — | `storage_out_of_space` |
| 26 | 업로드 실패 (S3 403 · 5xx 3회) | `S2 → X1` | → FAILED | — | `storage_access_denied` · `storage_unavailable` |
| 27 | 같은 output_uri 재수행 · 이전 번들 있음 · 성공 | `S1 → … → S3` | → COMPLETED | — | 이번에 안 쓴 이전 파일은 지움 |
| 28 | 같은 output_uri 재수행 · 이전 번들 있음 · 실패 | `S1 → X2 → S4` | → FAILED | — | 이전 번들을 되돌림 — 폴더는 이전 결과 그대로 |
| 29 | 되돌리기마저 실패 | `S4` | → FAILED | — | 콜백 error 가 **되돌리기 오류**로 바뀜. 백업은 `.extract-*/previous/` 에 남음 |
| 30 | 계보 수집기(OpenLineage) 실패 | `L1` | 영향 없음 | — | 로그 «document outcome unchanged» |
| 31 | 콜백 4xx | `C2 → E2` | 그대로 | — | 다시 안 보냄 |
| 32 | 콜백 5xx · 연결 실패 | `C3` | 그대로 | — | 2 · 4 · 8초 뒤 재시도, 4회 뒤 포기 |
| 33 | 콜백 4회 다 실패 | `E2` | 그대로 (600초 뒤 잊음) | — | 핸들러 스윕(`ARDP_EXECUTE_TIMEOUT_MINUTES_EXTRACTOR` 120분)이 FAILED 처리 |
| 34 | 같은 run_id 로 다시 접수 | `R1` | 덮어씀 | — | 이전 run 의 `/status` 는 사라짐 |
| 35 | 처리 중 컨테이너 재시작 | — | 잊음 | — | 콜백 없음. 폴더엔 올린 파일만 (manifest 없음 · 실패 기록 없음). 핸들러 스윕이 거둔다 |
| 36 | 서버 종료 신호 (처리 중) | `B1` shield | 끝까지 감 | — | 이벤트 루프가 살아 있는 한 발행 · 콜백을 끝낸다 |

---

## 5. 산출물 — `output_uri` 밑의 파일

정본은 `output/artifacts.ARTIFACTS` 한 곳이고 **기록 순서가 계약의 일부**다. ★ = authoritative(정본), 나머지는 이 둘에서 다시 만들 수 있는 파생물.

| 순서 | 파일 | 있을 때 | ★ | 스키마 · record_version | LineageInfo role | 내용 |
|---|---|---|---|---|---|---|
| 1 | `converted.pdf` | 변환했을 때 | | — | artifact | 변환본 — 블록 bbox 는 이것의 좌표 |
| 2 | `source.md` | DOCX 등을 변환 없이 읽었을 때 | | — | artifact | 줄 주소(`L17`)가 가리키는 펼친 본문 |
| 3 | `blocks.jsonl` | 항상 | ★ | `block` | artifact | 블록 원장 — 한 줄에 하나 |
| 4 | `validation_report.json` | 항상 | | `validation_report` 3.0 | report | yellow · red 블록만, 최대 500건 (red 먼저) |
| 5 | `images/block-*` | 그림이 있을 때 | | — | artifact (폴더 한 항목) | 파서가 읽은 그림 원 바이트 — 재인코딩 없음 |
| 6 | `sections/sec-*.jpg` | PDF 일 때 | | — | artifact (폴더 한 항목) | 절마다 쪽 크롭을 세로로 이은 JPEG |
| 7 | `extracted.md` | 블록이 있을 때 | | — | artifact | 사람이 읽는 Markdown — `<!-- block-0007 -->` 앵커, 순서도는 mermaid 블록 |
| 8 | `document.json` | 항상 | ★ | `document` **5.0** | **primary** | 출처 · 절 경계 · status · 쪽 수 |
| 9 | `lineage.json` | 항상 | | `lineage_info` | log | 콜백 `status_msg` 와 같은 LineageInfo |
| 10 | `extractor_manifest.json` | **성공만** | | `extractor_manifest` 4.1 | spec | 처리 기록 · 파일별 sha256 · bytes. **맨 마지막 = 봉인** |
| — | `extractor_failure.json` | **실패만** (백업이 없을 때) | | `extractor_failure` 1.0 | — | 실패 단계 · error_code · 남긴 파일 목록 |
| — | `progress.jsonl` | `RUN_PROGRESS_FILE=true` | | — | — | 단계 이벤트 한 줄씩 (S3 는 덧붙이기가 안 돼 매번 전체를 다시 씀) |

- **퇴역 이름** — `plan.json` · `구성명세.json` · `lineage.jsonl` · `source_text.txt` 는 더 쓰지 않는다. 폴더에 있으면 `bundle.prepare` 가 지운다.
- 작업 파일 `ocr_fill.jsonl` · `diagram_readings.jsonl` 은 로컬에만 있고 봉인 · 업로드하지 않는다.
- 콜백 최상위 `output_uri` = `document.json` 의 S3 주소 = `status_msg.document_management.url`.
- `document_id` 는 요청의 `documents[0].document_id` 를 **그대로** 쓴다 (핸들러는 수집 run_id 를 준다). 요청에 없으면 `uuid5(sha256 + 형식)` 으로 만든다.

### 5.1 블록 — `blocks.jsonl` 한 줄

| 필드 | 필수 | 값 |
|---|---|---|
| `block_id` | ✅ | `block-0001` 부터 |
| `type` | ✅ | 13종 — `paragraph` · `heading` · `list_item` · `table` · `image` · `chart` · `diagram` · `caption` · `footnote` · `formula` · `header` · `footer` · `page_number` |
| `text` | ✅ | 글자. diagram 은 Mermaid. 설명을 못 붙인 그림은 `""` |
| `epistemic_status` | ✅ | `extracted`(원문) · `generated`(모델이 만듦) |
| `source` | ✅ | `{parser: "pp-doclayout-L", model?}` — 파서 이름과 판을 하이픈으로 붙인다 |
| `confidence` | ✅ | 0~1, 세 축 점수의 최솟값 |
| `review` | ✅ | `{status: green/yellow/red, reason?}` |
| `page` · `bbox` | | PDF · 변환본 · PPTX — `bbox_space` 는 `document.pages` |
| `location` | | `{sheet, cell_range}` (시트) 또는 `{anchor}` (줄 주소) 또는 `{path}` (MD 그림) |
| `table` | | `{rows, source: ruling_lines/native_xml_graft/native_structure/model_reading, header}` |
| `scores` | | `{detection, recognition, layout}` |
| `parent_id` · `level` · `source_page` | | 캡션 → 대상 · 제목 깊이 · 변환 전 쪽 번호 |

---

## 6. 흐름을 바꾸는 설정 (컨테이너 환경변수)

외주 이미지는 `ARDP_` 접두사를 모른다. 루트 `docker-compose.yml` 의 `extractor.environment` 가 우리 `.env` 키를 이 이름들로 옮긴다.

### 6.1 API · 실행 (`apps/api-server/app/config.APISettings`)

| 키 | 기본 | 어디에 걸리나 |
|---|---|---|
| `RUN_ADMISSION_CHECK` | `on` | `A2` 접수 검사 (입력 · 모델 서버) |
| `RUN_ADMISSION_TIMEOUT_SECONDS` | 10 (≤60) | `A4` `/models` 조회 |
| `RUN_PARTIAL_RESULT` | `completed` | `J2` red 블록이 있는 문서를 넘길지 |
| `RUN_STATUS_RETENTION_SECONDS` | 600 | `R5` `/status` 가 기억하는 시간 |
| `RUN_PROGRESS_FILE` | false | `progress.jsonl` |
| `CALLBACK_TIMEOUT_SECONDS` · `_MAX_RETRIES` · `_RETRY_DELAY_SECONDS` | 10 · 3 (≤3) · 2 (≤2) | `C1` ~ `C3` |
| `STORAGE_TYPE` · `_ENDPOINT_URL` · `_ACCESS_KEY` · `_SECRET_KEY` · `_REGION` | seaweedfs · `http://localhost:8333` · … | S3 접속 (SigV4). 요청 주소의 호스트는 무시하고 **항상 이 엔드포인트**로 간다 |
| `STORAGE_TIMEOUT_SECONDS` · `STORAGE_MAX_ATTEMPTS` | 30 · 3 | S3 호출 (5xx 재시도 0.2 · 0.4초) |
| `PADDLE_MODEL_IDLE_TTL_SECONDS` | 600 | Paddle 예측기를 쉬는 동안 메모리에 두는 시간 |
| `LINEAGE_COLLECTOR_URL` | (빈 값 = 안 보냄) | `L1` |
| `LINEAGE_SCHEMA_BASE_URL` | `http://localhost:8101/v1/schemas/openlineage/4.0` | OpenLineage 이벤트의 `_schemaURL` — 9 절 6번 |
| `LLM_CAPTION_PROVIDER` · `_BASE_URL` · `_MODEL` · `_API_KEY` | `openai_compatible` · 빈 값 | 그림 설명. **비어 있으면 기동 자체가 실패**한다 (`_require_description_endpoint`) |
| `LLM_CAPTION_TIMEOUT_SECONDS` · `_MAX_RETRIES` | 120 · 2 | |
| `LLM_LAYOUT_PROVIDER` · `_BASE_URL` · `_MODEL` | `paddle` | `openai_compatible` 이면 레이아웃 VLM 이 PP-DocLayout-L 을 대체 |
| `LLM_LAYOUT_TIMEOUT_SECONDS` · `_MAX_RETRIES` · `_MAX_TOKENS` · `_CONCURRENCY` · `_RESPONSE_FORMAT` | 300 · 2 · 4000 · 1 (≤32) · none | |
| `LLM_DIAGRAM_BASE_URL` · `_MODEL` | 빈 값 | 둘 다 있거나 둘 다 없어야 한다. 없으면 순서도는 레이아웃 VLM → 설명 모델이 읽는다 |
| `LLM_*_EXTRA_BODY` | `{}` | 요청 본문에 덧붙임 (compose 가 `reasoning_effort: none` 을 넣음) |
| `LLM_TLS_VERIFY` | true | 모든 VLM 역할 공통 (compose 는 off) |
| `ENVIRONMENT` | dev (compose: prod) | 로그 수준 |

### 6.2 파이프라인 (`shared`, `ARDP_` 접두사 — compose 가 따로 넘기지 않으면 기본값)

| 키 | 기본 | 어디에 걸리나 |
|---|---|---|
| `ARDP_GREEN_MIN` · `ARDP_YELLOW_MIN` | 0.85 · 0.5 | 블록 등급 |
| `ARDP_PDF_OCR_FILL` | `on` | `pdf_ocr_fill` (`off` · `on` · `all`) |
| `ARDP_MAX_PAGES` | 없음 | PDF 앞 N쪽만 — **검증용**. 운영에 남아 있으면 뒤쪽이 조용히 빠진다 (경고만) |
| `ARDP_PICTURE_TABLES` | `off` | 그림 속 표 읽기 |
| `ARDP_DIAGRAM_MERMAID` | `off` | 그림도 순서도로 물을지 (`titled` · `on` · `checked`) |
| `ARDP_CAPTION_PROMPT` | `context` | 설명 프롬프트 (`plain` · `context` · `paragraphs`) |
| `ARDP_HWP_TABLES` · `ARDP_HWP_PARAGRAPHS` | `ruling` · `layout` | HWP 원본 구조를 쓸지 |
| `ARDP_DOCX_HEADING_GRAFT` | `off` | Word 제목 스타일 이식 |
| `ARDP_READING_ORDER` · `ARDP_REGION_MERGE` · `ARDP_LAYOUT_RULES` · `ARDP_TABLE_PAIRING` | rows · contained · off · order | PDF 블록 조립 |
| `ARDP_SHEET_VALUES` · `ARDP_CSV_HEADER` | displayed · detect | 시트 |
| `ARDP_MODEL_TIER` · `ARDP_LAYOUT_MODEL` · `ARDP_OCR_*_MODEL` · `ARDP_PADDLE_DEVICE` | standard · — · — · cpu | Paddle 모델 선택 (`paddle_models.json`) |

---

## 7. 오류 코드

| `error_code` | HTTP | 202 전 (응답) | 202 뒤 (콜백) | 뜻 |
|---|---|---|---|---|
| `input_uri_invalid` · `output_uri_invalid` · `callback_url_invalid` · `parameters_invalid` · `required_field_missing` · `request_json_invalid` · `request_body_invalid` · `validation_failed` | 422 | ✅ | | 요청 모양 |
| `storage_object_not_found` | 404 | ✅ 접수 검사 | ✅ fetch | 입력이 없다 |
| `input_file_invalid` | 422 | ✅ 접수 검사 | ✅ refusal | 이름의 형식으로 열리지 않는다 (다른 형식 · 깨짐 · 암호) |
| `model_unavailable` | 503 | ✅ 접수 검사 | ✅ 레이아웃 VLM 첫 3쪽 · 모델 설정 | 모델이 없거나 답하지 않는다 |
| `storage_unavailable` | 503 | ✅ | ✅ | S3 가 안 닿는다 · 5xx |
| `storage_access_denied` | 503 | ✅ | ✅ | S3 403 · 로컬 디스크 읽기 전용 |
| `storage_out_of_space` | 507 | | ✅ | S3 · 로컬 디스크 가득 |
| `extraction_failed` | 422 | | ✅ | 쓸 만한 결과가 없다 (블록 0 · HWP 변환 없음 · 파서 예외 · 계약 위반 · partial+failed 설정) |
| `run_not_found` | 404 | `/status` | | |
| `schema_not_found` | 404 | `/v1/schemas/*` | | |
| `unknown` | 500 | ✅ | ✅ | 분류 못 함 |

모든 비-2xx 본문은 `{component, component_version, code, message, errors: [{field, code, message}]}` 한 모양이다. 상세(`details`)는 로그에만 남는다.
콜백 `FAILED` 의 `status_msg` 는 `{error_code, error, document_management}` JSON 문자열이고, `document_management` 의 `format` · `record_version` · `url` · `file_size` 는 null 이어야 한다 (`RunCallback.validate_failure_info`).

---

## 8. 코드 위치 (이미지 안 `/app` 기준, `.pyc` 만 있음)

| 레인 | 함수 | 파일 |
|---|---|---|
| ① | `execute_module` · `run_status` · `health_check` | `apps/api-server/app/endpoints/v1/runs/{executions,status}.pyc` · `endpoints/health/status.pyc` |
| ① | `ExecuteRequest` · `ExecuteDocument` · `RunCallback` · `RunState` | `apps/api-server/app/schemas/runs/{executions,status}.pyc` |
| ① | `accept_execution` | `apps/api-server/app/services/runs/executions.pyc` |
| ① | `admit` · `check_input` · `check_models` · `endpoints_for` | `apps/api-server/app/services/runs/admission.pyc` |
| ② | `run_module` · `_run_and_report` · `_execute` · `_run_slot` · `_delivered` · `RUN_STEPS` | `apps/api-server/app/services/runs/executions.pyc` |
| ② | `fetch_input` · `is_run_output` · `_document_name` · `_fetch_pictures` | `apps/api-server/app/services/runs/inputs.pyc` |
| ③ | `extract_document` · `_EXTRACTION_LOCK` · `paddle_model_cache` | `apps/api-server/app/services/runs/extraction.pyc` |
| ③ | `process_document` · `_process_document` · `STEPS` | `packages/extractor/shared/pipeline.pyc` |
| ③ | `stage` · `skip_stage` · `record_fallback` · `capture_stages` | `packages/extractor/shared/stages.pyc` |
| ③ | `parse_document` · `REQUIRES_CONVERSION` · `refusal` · `to_pdf` | `packages/extractor/shared/parsers/{service,opening,convert}.pyc` |
| ③ | `PdfParser` · `_ocr_route` · `_parse_with_layout` · `_parse_heuristic` | `packages/extractor/shared/parsers/pdf.pyc` |
| ③ | 형식별 파서 | `packages/extractor/shared/parsers/{docx,pptx,hwp,hwpx,xlsx,xls,csvfile,sheet,txt}.pyc` |
| ③ | `build_plan` · `derive_structure` · `section_rules.json` | `packages/extractor/shared/structure/` |
| ③ | 레이아웃 · OCR · 표 · 렌더 · VLM HTTP | `packages/extractor/shared/inference/{layout,layout_vlm,ocr,table_structure,pdf,pdf_worker,image,diagram_vlm,generation}.pyc` · `paddle_models.json` |
| ③ | 설명 · 순서도 · 그림 속 표 | `packages/extractor/shared/enrichment/{caption,media,diagrams,flowchart,picture_tables}.pyc` |
| ③④ | `ARTIFACTS` · `seal` · `apply_grades` · `build` (validation) | `packages/extractor/shared/output/{artifacts,bundle,grading,validation}.pyc` |
| ④ | `publish_artifacts` · `ExtractionPublication` (`upload` · `complete` · `fail`) | `apps/api-server/app/services/runs/publication.pyc` |
| ④⑤ | `completed_lineage_info` · `failed_document_management` · `document_lineage` | `apps/api-server/app/services/runs/reporting.pyc` |
| ⑤ | `post_callback` | `apps/api-server/app/core/callbacks.pyc` |
| ⑤ | `LineageReporter` · `progress_line` | `apps/api-server/app/services/runs/lineage.pyc` |
| ⑤ | `build_lineage` · `build_lineage_info` · `send_events` · `OPERATIONS` | `packages/extractor/shared/output/{lineage,lineage_info,lineage_transport,stage_catalog}.pyc` |
| 표 | `ErrorCode` · `STATUS_BY_CODE` · 예외 클래스 · `reported_error` | `apps/api-server/app/core/{codes,errors}.pyc` |
| 표 | `RunRegistry` · `RunTracker` | `apps/api-server/app/services/runs/status.pyc` |
| 표 | 산출물 JSON Schema (번들됨) | `packages/extractor/shared/contracts/schemas/**/*.schema.json` — `GET /v1/schemas` 로도 받을 수 있다 |

---

## 9. 우리 쪽과 맞물리는 자리 — 발견한 것 (검토 필요)

1. **줄 선 run 이 핸들러 타임아웃에 걸린다.** (확정 — 양쪽 코드)
   extractor 는 컨테이너당 run 1개를 처리하고 나머지는 202 를 준 채 `ACCEPTED` 로 줄 세운다 — 바쁘다고 429 · 503 을 내지 않는다.
   그런데 핸들러는 `.env` 의 `ARDP_IN_FLIGHT_LIMIT_EXTRACTOR=200` 만큼 한꺼번에 보내고, 202 를 받은 순간부터 `RUNNING` 으로 `ARDP_EXECUTE_TIMEOUT_MINUTES_EXTRACTOR=120` 분을 잰다.
   문서 하나가 3분이면 41번째부터는 줄에서 기다리다 120분을 넘긴다 → 스윕이 `FAILED` 로 접는데(`MAX_ATTEMPT_COUNT=1` 이면 확정), extractor 는 나중에 그 문서를 처리해 산출물을 쓰고 콜백을 보낸다(핸들러는 `already` 로 버림).
   → in-flight 한도를 컨테이너 수 × 1~2 로 낮추거나, 줄 서는 시간을 타임아웃에서 빼려면 `GET /v1/main/{run_id}/status` 의 `ACCEPTED` 를 봐야 한다.
2. **`input_uri` 의 뜻이 다르다.** (동작은 확정, 의도는 추정)
   extractor 는 `input_uri` 를 «이 run 의 폴더 — 마지막 폴더 이름이 run_id, 아무것도 읽지 않는다» 로 정의한다 (`ExecuteRequest.input_uri` 설명). 예시도 `input_uri == output_uri` 다.
   핸들러 `_sender()` 는 0.0.2 용으로 `input_uri` 를 **수집 run 의 출력 폴더**(`job/{잡}/{수집 컴포넌트}/{수집 run_id}/`)로 바꿔 보낸다. 그래서 extractor 가 아는 run_id 는 **추출 run_id 가 아니라 수집 run_id** 다:
   `/status` 의 키 · 로그의 `run_id` · `lineage.json` / 콜백 `status_msg` 의 `document_management.lineage.run_id` 가 전부 수집 run_id 로 찍히고, 같은 레코드의 `job_id`/`component_id`(output_uri 에서 읽음)와 짝이 맞지 않는다.
   같은 수집 결과를 범위 재수행으로 다시 추출하면 run_id 가 같아 extractor 의 `/status` 에서 앞 run 을 덮어쓴다.
   → `semantic_analysis` 처럼 `input_uri = output_uri` 로 보내면 extractor 의 정의와 맞는다. 계약서 `extractor-interface.md` §3.1 의 «0.0.2 전송 형식» 문단도 같이 고쳐야 한다.
3. **계약서(`contracts/extractor-interface.md`)가 0.0.2 와 어긋난 자리.**
   | 계약서 | 0.0.2 실제 |
   |---|---|
   | 경로 `POST /main/execute` | `POST /v1/main/execute` (핸들러는 `/v1` 을 먼저 쳐서 문제없음) |
   | 산출물 6종 — `plan.json` · `구성명세.json` 포함 | 위 5 절 — `plan.json` · `구성명세.json` 은 **퇴역**, `extractor_manifest.json` · `lineage.json` · `converted.pdf` · `source.md` · `images/` · `sections/` 추가 |
   | `document.json` record_version 2.2 · `summary` · `intent` | 5.0 — `summary` · `intent` 없음 (절 요약 모델은 빠짐), `boundary_found` 추가 |
   | 블록 `type` 9종, `review` green ≥ 0.85 | 13종 (`list_item` · `diagram` · `footnote` · `formula` 추가), 경계는 같음 |
   | `/health` → `{status: ok, component, component_version, runs}` | `{code: success, component, component_version, runs: [main]}` — `status` 키 없음 |
   | `parameters` — `ocr_mode` · `dpi` · `max_captions` · `use_llm` · `domain_code` | 읽는 것은 `documents` 하나. 나머지 키는 **무시** (모델에 `extra` 설정 없음 → pydantic 기본 ignore). OCR · 캡션은 환경변수로만 바뀐다 |
   | 지원 형식 pdf · docx · xlsx/xlsm · pptx · hwp/hwpx | + `xls` · `csv` · `txt` · `md` (폴더 입력 — JIRA 내보내기처럼 `issue.md` + `files/`) |
   | «부분 성공은 실패다» | 블록이 있으면 red 가 섞여도 `COMPLETED` (`RUN_PARTIAL_RESULT=completed`) — 2.2 |
   | 오류 코드 `invalid_input` · `unsupported_format` · `no_text_layer` … | 7 절의 코드 — 겹치는 이름이 없다 |
   | LLM 은 ollama `/api/chat` | OpenAI 호환 `/chat/completions` 만 (`LLM_*_BASE_URL` 은 `/v1` 까지) |
4. **실패 폴더에 파일이 남는다.** 산출물을 스트리밍으로 올리므로 실패한 run 의 `output_uri` 에도 `blocks.jsonl` · `document.json` 등이 남고, 표시는 `extractor_failure.json` 하나다. 다음 단계 · 패키저가 «`document.json` 이 있으면 성공» 으로 읽으면 틀린다 — **manifest 유무**로 봐야 한다. 핸들러 콜백의 덮어쓰기 정리(`_prune_old_outputs`)가 `extractor_failure.json` · `.extract-*/` 를 아는지도 확인 필요.
5. **콜백을 놓치면 120분.** 콜백은 최대 4회 · 약 1분 안에 끝나고, 그 뒤 재전송 수단이 없다. extractor 쪽 `/status` 는 600초만 기억한다. 핸들러가 콜백 대신 `/status` 를 물어 거두는 길을 만든다면 그 600초 안이어야 한다.
6. **계보 ID 두 벌.** OpenLineage 루트 `runId` 는 run 마다 새 `uuid4` 다 — 요청 run_id 와 다르다. 수집기에서 잇는 키는 facet 의 `document_id` · 데이터셋 이름(S3 키)이다. 또 `LINEAGE_SCHEMA_BASE_URL` 기본값이 `http://localhost:8101/…` 라 수집기를 붙이면 compose 에 바깥 주소를 넣어야 한다.
7. **HWP/HWPX 는 레이아웃 모델 + rhwp + 한글 글꼴이 모두 있어야 한다.** 이미지에 `/usr/local/bin/rhwp` · LibreOffice · 글꼴 파일 100개가 들어 있다. 셋 중 하나라도 없으면 HWP 는 `failed` 이고 DOCX/PPTX 는 좌표 없는 원본 파서로 내려간다 — **같은 파일이 환경에 따라 다른 모양의 번들**이 된다. 실제로 어느 길로 갔는지는 manifest `processing.parameters` · lineage `steps[].outcome = fallback` 으로만 보인다.
8. **레이아웃 점수 바닥 올림.** PP-DocLayout-L 의 원점수가 0.85 미만이어도 0.85 로 기록한다 (planning.md O-01). 산출물만으로는 레이아웃 모델의 실제 확신도를 되살릴 수 없다 — DCE 전후 비교 같은 품질 실험에서 이 축은 쓸 수 없다.
9. **compose 의 키 중 extractor 가 모르는 것.** `LLM_DIAGRAM_PROVIDER` 는 extractor 설정에 없다 (`extra='ignore'` 라 무시됨 — 순서도 모델은 BASE_URL · MODEL 이 있으면 켜진다). `.env.example` 의 `ARDP_EXTRACTOR_IMAGE` 는 아직 `0.0.1-261023` 이다.
10. **입력 크기 상한이 없다.** 원본은 통째로 메모리에 받고(`get_bytes`), 레이아웃 VLM 병렬(`LLM_LAYOUT_CONCURRENCY > 1`)은 모든 쪽 이미지를 먼저 메모리에 올린다. 수백 쪽 문서와 병렬 설정이 겹치면 메모리 피크를 봐야 한다.
11. **그림 설명 실패가 블록에 남지 않는다.** 설명을 못 붙인 그림은 `text: ""` 이고 사유는 manifest `warnings` 의 집계 한 줄뿐이다. 패키저 QA 가 «빈 그림 블록» 을 셀 때 원인은 manifest 에서 찾아야 한다.

---

## 부록 A — 이 문서를 만든 방법

1. **이미지 꺼내기** — `docker save` 가 이 환경(Docker Desktop · containerd 이미지 스토어)에서 레이어 없이 9.7KB 만 쓰고 끝나서, 컨테이너를 만들어 `docker cp` 로 코드 폴더만 꺼냈다.
   ```bash
   IMG=10.240.1.10:3030/ardp/ardp-data-extractor:0.0.2-261027
   OUT=/mnt/d/lardp/tmp/extractor-0.0.2-261027
   docker image inspect $IMG > $OUT/inspect.json
   docker create --name ext-rev $IMG
   docker export ext-rev | tar tv > $OUT/filelist.txt        # 루트 전체 목록 (45,913줄)
   docker cp ext-rev:/app/apps     $OUT/app/apps             # /app 1.5GB 중 코드는 1.5MB
   docker cp ext-rev:/app/packages $OUT/app/packages
   docker rm ext-rev
   ```
2. **도구 선택** — 요청은 [morluto/rea](https://github.com/morluto/rea) 였지만, REA 의 입력 종류(네이티브 바이너리 · JS/Electron · .NET · APK · PyInstaller · 펌웨어 등)에 **Python `.pyc` 가 없다**. 이미지의 코드는 Cython `.so` 도 PyInstaller 번들도 아닌 순수 바이트코드라 REA 가 붙을 자리가 없어, Python 바이트코드 도구로 바꿨다.
3. **세 가지 보기** — `.pyc` 144개 각각을
   - `pycdc`(Decompyle++) 로 소스 모양 복원 — 137개 성공 · 7개 부분. 3.12 의 비동기 · 데코레이터 · 컴프리헨션은 자주 깨진다.
   - `python3.12 -I` + `marshal` 로 코드 객체마다 이름 · 인자 · **docstring** · 문자열 상수 · 참조 이름 · 지역 변수 목록.
   - `dis` 전체 디스어셈블리 — 분기 · 예외 처리 · 어느 오류를 어디서 던지는지는 이것으로 확인.
   으로 만들고, API 계층 · 파서/구조/계약 · 추론/보강/산출물 세 갈래로 나눠 읽었다. 외주 코드의 docstring 이 매우 자세해서(설계 메모 · 측정값 · 날짜 포함) 의도는 대부분 원문 그대로 확인됐다.
4. **대조** — 우리 쪽 `contracts/extractor-interface.md` · 핸들러 `stages/external.py` `_sender()` · 루트 `docker-compose.yml` · `.env.example` 과 맞춰 9 절을 썼다.
5. **한계** — 실행해 보지 않았다. 런타임에만 정해지는 것(PaddleX 내부 임계값, 실제 처리 시간, VLM 응답 품질)은 이 문서에 없다. 다음 판(0.0.3~)이 오면 같은 절차로 `RUN_STEPS` · `ARTIFACTS` · `ErrorCode` · `APISettings` 네 곳의 차이부터 보면 된다.
