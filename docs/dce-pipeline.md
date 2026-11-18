# ardp-context-engine 0.1.10 (DCE) run 생애주기 — 한 장 순서도

> **DCE 이미지 하나가 모듈 둘을 연다** — `semantic_analysis`(문서 1건의 의미분석)와 `relation_analysis`(문서 N건의 관계분석). 두 모듈은 같은 서버 · 같은 모델 · 같은 저장소를 쓰지만 **실행 슬롯 · 상태 레지스트리 · 단계 · 산출물이 따로**다. 1 절이 의미분석, 3 절이 관계분석 순서도다.
> 각 단계에서 서버 메모리의 **run 상태**(`RunRegistry`)와 **S3 쓰기**, 그리고 결과에서 빠지는 것을 알리는 **경고**(manifest `processing.warnings`)를 노드마다 표시한다.
>
> 기준: 이미지 `10.240.1.10:3030/ardp/ardp-context-engine:0.1.10-261027` (digest `sha256:8c3fffee…ac7e`, 빌드 2026-10-27, buildah 1.45). 이미지 안 이름은 **`ardp-domain-agent`** 다 — `app.__version__ = 0.1.10` 이 component_version · 모든 record_version · 이미지 태그를 겸한다. 패키지 `ardp-domain-agent-api 0.1.10` + `ardp-core` · `ardp-domain` · `ardp-infrastructure` 0.1.0 (uv 빌드, `/app/packages/*` 에서 설치).
> 외주 이미지라 소스가 없다. 코드는 `/app/.venv/lib/python3.12/site-packages/app/` 의 `.pyc` 116개(Python 3.12.16)뿐이라 **바이트코드에서 되짚어 썼다** — 방법은 [부록 A](#부록-a--이-문서를-만든-방법). 함수 이름 · docstring · 상수 · 분기는 바이트코드에 그대로 남아 있어 대부분 **확정**이다. 바이트코드로 끝까지 따라가지 못하고 이름 · 정황에서 읽은 것은 본문에 **(추정)** 으로 표시한다.
> 부르는 쪽은 [`handler-job-lifecycle.md`](handler-job-lifecycle.md) ④ 전송 레인(`stages/external.py`)이고, 앞 단계 산출물은 [`extractor-pipeline.md`](extractor-pipeline.md) 5 절이다. 우리 쪽과 어긋나는 자리는 9 절에 모았다.

---

## 0. 읽는 법

| 모양 | 뜻 |
|---|---|
| `([ ▶ … ])` 초록 | **시작** — 핸들러 전송 센서가 `POST /v1/{모듈}/execute` 를 보냄 |
| `([ ■ … ])` 회색 | **끝** — HTTP 응답을 돌려주거나 run 이 끝난 자리 |
| `([ ⛔ … ])` 빨강 | **거절** — 202 를 주지 않고 4xx/5xx 로 돌려보냄 (run 이 생기지 않는다) |
| `[ … ]` 흰 사각형 | **처리** — 함수 호출 |
| `{ … }` 노랑 마름모 | **판단** |
| `[( … )]` 파랑 원통 | **저장** — S3(SeaweedFS) 쓰기 · 지우기, LanceDB 읽기 |
| `[/ RUN … /]` 보라 평행사변형 | **run 상태 변경** — 서버 메모리의 `RunRegistry` (`GET /v1/{모듈}/{run_id}/status` 가 답하는 값) |
| `{{ ⚠ … }}` 주황 육각형 | **경고 기록** — manifest `processing.warnings[]` 에 남고 run 은 계속 간다 |
| `[[ 단계 … ]]` 청록 | **lineage 단계** — `lineage.json` `steps[].name` 이 된다. `/status` 의 `step` 도 같은 이름 |
| 점선 테두리 | **바깥** — LLM 서버 · 콜백 받는 핸들러 |
| 실선 화살표 | **곧바로 다음** — 같은 요청 · 같은 run 안에서 이어서 |
| 점선 화살표 | **곧바로 이어지지 않음** — 다른 task · 시간이 지나서 · 오류일 때만 |

레인 번호:
① 접수 (HTTP, 이벤트 루프) · ② 실행 슬롯 · 시간 제한 · ③ 분석 단계 · ④ 업로드 · 봉인 · ⑤ 보고 (콜백) · Ⓧ 실패 처리 (여러 곳에서 불리므로 한 번만 그린다)

**상태는 세 가지가 따로 움직인다.**

| 노드 | 무엇의 상태 | 값 | 어디서 보나 |
|---|---|---|---|
| 보라 «run 상태» | 서버가 기억하는 run — `utils/runs.RunRegistry`, 모듈마다 하나 | `ACCEPTED` → `RUNNING` → `COMPLETED` · `FAILED` | `GET /v1/{모듈}/{run_id}/status`. 끝난 지 600초 뒤 잊고, **재시작하면 잊는다** |
| manifest `status` | run 이 어떻게 끝났나 — `semantic_manifest.json` · `relation_manifest.json` | `COMPLETED` · `FAILED` (+ `error`) | **실패한 run 도 manifest 를 쓴다** — 폴더에 manifest 가 있다고 성공이 아니다 (extractor 와 다르다) |
| 주황 «경고» | 결과에서 빠진 것 | `governance_not_found` · `domains_not_found` · `domain_terms_not_found` · `domain_knowledge_not_found` (의미) · `pairs_skipped` (관계) | manifest `processing.warnings[]` |

우리 핸들러의 `orc_run.status` 와는 콜백 한 번으로만 이어진다 — 202 를 받으면 핸들러가 `RUNNING`, 콜백 `COMPLETED`/`FAILED` 를 받으면 그대로 옮긴다 (핸들러 문서 `R4` · `R6` · `RF7`). 콜백 `status_msg` 는 **manifest 전체 JSON**(성공) 또는 `{error_code, error}`(실패)다.

노드 끝의 작은 글자(`R1` · `S2` · `W3` …)는 아래 「상태 변경 목록」 표의 번호다. R = run 상태, S = S3 쓰기, W = 경고.

---

## 1. 의미분석 한 run — 접수해서 콜백을 보낼 때까지

한 컨테이너는 **의미분석 `ANALYSIS_MAX_CONCURRENT_RUNS`(compose 10)건을 동시에** 돌린다. 그보다 많이 오면 **202 를 준 뒤** 백그라운드에서 `TooManyRunsError` 로 바로 실패시키고 콜백 `FAILED` `too_many_runs` 를 보낸다 — 429 가 아니다 (9 절 1번).
처리는 `fetch` → `split` → `brief` → `classify` → `chunks`(chunk 마다 `retrieve` → `enrich` → `analyze`, **모든 chunk 동시**) → `merge` → `propose` → `upload` → `validate` → `record` 의 **10단계**이고, `/status` 의 `progress` 는 chunk 수 기준(`unit: chunks`)이다.
산출물은 `upload` 단계에서 **한꺼번에** 올리고(그 전에는 S3 에 아무것도 쓰지 않는다), `semantic_manifest.json` 을 **맨 마지막에** 올린다. 시간 제한은 **chunk 수 × `ANALYSIS_TIMEOUT_SECONDS_PER_CHUNK`** 를 run 시작부터 잰다.

```mermaid
flowchart TD
    classDef start fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20,font-weight:bold
    classDef stop fill:#eceff1,stroke:#455a64,color:#263238,font-weight:bold
    classDef err fill:#ffebee,stroke:#c62828,color:#b71c1c
    classDef dec fill:#fff8e1,stroke:#f9a825,color:#5d4037
    classDef db fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef warn fill:#fff3e0,stroke:#ef6c00,color:#e65100,font-weight:bold
    classDef run fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c,font-weight:bold
    classDef stg fill:#e0f7fa,stroke:#00838f,color:#006064,font-weight:bold
    classDef ext fill:#f5f5f5,stroke:#616161,color:#212121,stroke-dasharray:4 3

    S(["▶ 시작 — 핸들러 전송 센서가<br/>POST /v1/semantic_analysis/execute<br/>(input_uri = output_uri · callback_url<br/>· parameters.documents 1건 · gov.json 은 output_uri 에 미리 놓음)"]):::start

    subgraph Z1["① 접수 — HTTP (이벤트 루프 안, 처리 전에 답한다)"]
        direction TB
        A1{"요청 모양이 맞나? (pydantic)<br/>input_uri 끝 폴더가 UUID<br/>· callback_url 이 http(s)+host<br/>· documents 정확히 1건<br/>· domain_expert · governance · enrichment · parquet 는 bool (기본 true)"}:::dec
        A1x(["⛔ 422 request_invalid<br/>data = [{field, message}]<br/>run 이 생기지 않음"]):::err
        A2[/"RUN 없음 → ACCEPTED (R1)<br/>statuses.accept(run_id)"/]:::run
        A3["background_tasks.add_task<br/>(run_semantic_execution)"]
        A4(["■ 202 {code: success,<br/>message: Accepted, data: null}"]):::stop
    end

    subgraph Z2["② 실행 슬롯 · 시간 제한 (백그라운드 task)"]
        direction TB
        B1[/"RUN ACCEPTED → RUNNING (R2)<br/>statuses.start · started_at"/]:::run
        B2{"의미분석 run 이 이미<br/>ANALYSIS_MAX_CONCURRENT_RUNS 개?<br/>(RunSlots.hold)"}:::dec
        B2x["TooManyRunsError<br/>→ Ⓧ (too_many_runs)"]:::err
        B3["time_limit(초/chunk, 'chunks') 열기<br/>— chunk 수를 알기 전엔 제한 없음"]
        B4["task_group 열기 — 임베딩 task 를 여기서 돌린다"]
    end

    subgraph Z3["③ 분석 — analyze()"]
        direction TB
        C0{"input_uri · documents[0].uri · output_uri 가<br/>저장소 주소인가? (storage.location)"}:::dec
        C0x["InputUriInvalid · DocumentUriInvalid<br/>· OutputUriInvalid → Ⓧ"]:::err
        C1[["fetch"]]:::stg
        C1a[("문서 폴더에서 document.json ·<br/>blocks.jsonl 읽기 (load_extraction)")]:::db
        C1x["없으면 ExtractionNotFound ·<br/>모양이 다르면 ExtractionInvalid → Ⓧ"]:::err
        C1b{"enrichment ∧ governance ?"}:::dec
        C1c[("output_uri/gov.json 읽기<br/>(load_governance)")]:::db
        C1d{{"⚠ 없으면 governance_not_found (W1)<br/>정책 없이 계속"}}:::warn
        C1e["모양이 다르면<br/>GovernanceInvalid → Ⓧ"]:::err
        C1f[("LanceDB domain 테이블에서<br/>축(axis) 목록 (load_domain_axes)")]:::db
        C1g{{"⚠ 축이 없으면 domains_not_found (W2)<br/>domain 없이 계속"}}:::warn

        C2[["split"]]:::stg
        C2a["check_sections — 섹션이 없는 블록을 가리키면 ExtractionInvalid → Ⓧ"]
        C2b["chunk_by_section — sec-0000 뺀 섹션마다 1 chunk,<br/>ANALYSIS_CHUNK_SIZE(2500자) 넘으면 조각으로"]
        C2c[/"RUN progress.total = chunk 수<br/>시간 제한 = chunk 수 × 초/chunk (run 시작부터)"/]:::run

        C3{"enrichment ∧ domain_expert<br/>∧ chunk > 0 ∧ 임베딩된 지식이 DB 에 있나?<br/>(has_domain_knowledge)"}:::dec
        C3a["chunk 마다 embed task 시작 (동시 5)<br/>→ 임베딩 모델 — EmbeddingFailed 면 Ⓧ"]

        C4[["brief"]]:::stg
        C4a["brief_document — 분석 모델이 앞 3000자 +<br/>chunk 첫 줄 개요로 ≤3줄 브리프<br/>(chunk 0개면 건너뜀)"]
        C4x["BriefFailed → Ⓧ<br/>(analysis_model_unavailable)"]:::err

        C5{"브리프가 있고 축이 있나?"}:::dec
        C5s[["classify"]]:::stg
        C5a["축마다 route_domains — 라우터(결정) 모델에<br/>최상위 domain 부터 하위로 참/거짓 질문<br/>MIN_CHOICE 0.1 · MAX_PICKS 8 · MIN_CONFIRMATION 0.3"]
        C5x["DomainChoiceFailed → Ⓧ<br/>(router_model_unavailable)"]:::err
        C5b[("domain_term 조회 (scope)<br/>· 지식이 scope 에 있나 재확인")]:::db
        C5c{{"⚠ domain_terms_not_found (W3)<br/>⚠ domain_knowledge_not_found (W4)<br/>→ embed task 취소"}}:::warn

        C6[["chunks — 모든 chunk 를 run_all 로 동시에"]]:::stg
        C6a[["retrieve"]]:::stg
        C6a1[("match_domain_terms · embed 결과로<br/>domain_knowledge 벡터검색 (≤10, ≥0.5)")]:::db
        C6b[["enrich"]]:::stg
        C6b1{"parameters.enrichment ?"}:::dec
        C6b2["enrich_chunk → 분석 모델이 풀이를 녹여 다시 씀<br/>실패하면 원문 그대로 + success=false"]
        C6b3["text_as_enrichment — 원문 그대로"]
        C6c[["analyze"]]:::stg
        C6c1["analyze_chunk → 분석 모델이 entity · term · claim<br/>· evidence · field 항목과 관계를 답함<br/>실패하면 섹션의 failed 줄 1개"]
        C6d[/"RUN progress.done += 1"/]:::run

        C7[["merge"]]:::stg
        C7a["조각난 섹션 합치기 · align_types · link_same<br/>· 브리프를 items 첫 줄로 · order 다시 매김"]
        C8[["propose"]]:::stg
        C8a["propose → 분석 모델에 이름 묶음 15개씩<br/>Governance 제안(용어 · 표현 · 규칙) 물음<br/>실패하면 제안 없음 · merge_proposals 로 정책과 중복 제거"]
    end

    subgraph Z4["④ 업로드 · 검증 · 봉인"]
        direction TB
        D1[["upload"]]:::stg
        D1a[("semantic_manifest.json 삭제 (S1)<br/>— 이전 run 의 봉인을 먼저 지운다")]:::db
        D1b[("enrichment.jsonl (S2) · items.jsonl (S3)<br/>· candidates.json (S4)")]:::db
        D1c{"parameters.parquet ?"}:::dec
        D1d[("semantic_tables.zip (S5)")]:::db
        D2[["validate"]]:::stg
        D2a[("validation_report.json (S6)<br/>— 규칙 검사, 모델 안 부름")]:::db
        D3["record"]
        D3a[("lineage.json (S7)")]:::db
        D3b[("semantic_manifest.json (S8)<br/>status = COMPLETED — 봉인")]:::db
    end

    subgraph Z5["⑤ 보고"]
        direction TB
        E1[/"RUN RUNNING → COMPLETED (R3)<br/>output_uri = manifest 주소"/]:::run
        E2["RunCallback {status: COMPLETED,<br/>status_msg: manifest JSON,<br/>output_uri: …/semantic_manifest.json}"]
        E3["POST callback_url — 최대 4회<br/>(2 · 4 · 8 초 간격, 5xx · 연결 실패만 재시도)"]:::ext
        E4(["■ run 끝"]):::stop
    end

    subgraph ZX["Ⓧ 실패 처리 — run_semantic_execution 의 except"]
        direction TB
        X1["log_failure · reported_error<br/>→ RunFailure {error_code, error}"]
        X2[/"RUN → FAILED (R4) + error"/]:::run
        X3{"output_uri 가 저장소 주소인가?"}:::dec
        X4[("lineage.json (S7') ·<br/>semantic_manifest.json status=FAILED (S8')<br/>— 쓰기 실패는 로그만")]:::db
        X5["RunCallback {status: FAILED,<br/>status_msg: {error_code, error},<br/>output_uri: null}"]
        X6["POST callback_url — 같은 재시도"]:::ext
        X7(["■ run 끝"]):::stop
    end

    S --> A1
    A1 -- 아니오 --> A1x
    A1 -- 예 --> A2 --> A3 --> A4
    A3 -.-> B1
    B1 --> B2
    B2 -- 예 --> B2x
    B2 -- 아니오 --> B3 --> B4 --> C0
    C0 -- 아니오 --> C0x
    C0 -- 예 --> C1 --> C1a
    C1a -- 실패 --> C1x
    C1a --> C1b
    C1b -- 예 --> C1c --> C1d
    C1c -- 모양 틀림 --> C1e
    C1b -- 아니오 --> C1f
    C1d --> C1f --> C1g --> C2
    C2 --> C2a --> C2b --> C2c --> C3
    C3 -- 예 --> C3a
    C3 -- 아니오 --> C4
    C3a -.-> C6a1
    C3a --> C4 --> C4a
    C4a -- 실패 --> C4x
    C4a --> C5
    C5 -- 예 --> C5s --> C5a
    C5a -- 실패 --> C5x
    C5a --> C5b --> C5c --> C6
    C5 -- 아니오 --> C6
    C6 --> C6a --> C6a1 --> C6b --> C6b1
    C6b1 -- 예 --> C6b2 --> C6c
    C6b1 -- 아니오 --> C6b3 --> C6c
    C6c --> C6c1 --> C6d
    C6d -- 모든 chunk 끝 --> C7 --> C7a --> C8 --> C8a --> D1
    D1 --> D1a --> D1b --> D1c
    D1c -- 예 --> D1d --> D2
    D1c -- 아니오 --> D2
    D2 --> D2a --> D3 --> D3a --> D3b --> E1 --> E2 --> E3 --> E4

    B2x -.-> X1
    C0x -.-> X1
    C1x -.-> X1
    C1e -.-> X1
    C4x -.-> X1
    C5x -.-> X1
    B3 -. "시간 초과 RunTimedOut<br/>(어느 단계에서든)" .-> X1
    X1 --> X2 --> X3
    X3 -- 예 --> X4 --> X5
    X3 -- 아니오 --> X5
    X5 --> X6 --> X7

    style Z1 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z2 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z3 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z4 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z5 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style ZX fill:#fff5f5,stroke:#e57373,stroke-width:2px,color:#37474f
```

### 상태 변경 목록 — 순서도에 나온 것 전부 (의미분석)

| 번호 | 무슨 일 | 무엇의 상태 | 전 → 후 | 누가 · 언제 | 코드 |
|---|---|---|---|---|---|
| `R1` | run 등록 | run | 없음 → `ACCEPTED` | 이벤트 루프 — 검증을 지나 202 직전 | `endpoints/v1/semantic/executions.execute` → `RunRegistry.accept` |
| `R2` | 실행 시작 | run | `ACCEPTED` → `RUNNING` | 백그라운드 task 첫 줄 — **슬롯을 잡기 전** | `services/semantic/executions.run_semantic_execution` → `RunRegistry.start` |
| (step) | 지금 단계 표시 | run | `step` 만 바뀜 | 단계마다 `tracker.step(이름)` | `RunTracker.step` |
| (units) | chunk 수 확정 | run | `progress {unit: chunks, total, done: 0}` | `split` 뒤 | `RunTracker.units` |
| (done) | chunk 하나 끝 | run | `progress.done += 1` | chunk 의 `analyze` 뒤 | `RunTracker.unit_done` |
| `W1` | gov.json 없음 | 경고 | `governance_not_found` | `fetch` 안, `enrichment ∧ governance` 일 때만 | `analyze` L170 |
| `W2` | domain 테이블에 축 없음 | 경고 | `domains_not_found` | `fetch` 안 | `analyze` L179 |
| `W3` | 문서 domain 에 용어 없음 | 경고 | `domain_terms_not_found` | `classify` 안, `domain_expert ∧ scope` 일 때 | `analyze` L242 |
| `W4` | 문서 domain 에 이 임베딩 모델의 지식 없음 | 경고 | `domain_knowledge_not_found` | `classify` 안 — embed task 를 **취소** | `analyze` L248 |
| `S1` | 이전 manifest 삭제 | S3 | — | `upload` 첫 줄 | `storage.delete(output/semantic_manifest.json)` |
| `S2`~`S5` | 산출물 업로드 | S3 | — | `upload` 안, 차례로 | `write_file` → `upload_lines` · `upload_json` · `upload_tables` |
| `S6` | 검증 보고서 | S3 | — | `validate` | `write_file(validate, validation_report.json)` |
| `S7` | 계보 | S3 | — | `record` | `write_record` → `upload_json(lineage.json)` |
| `S8` | manifest 업로드 = 봉인 | S3 | — | `record` 맨 마지막 | `write_record` → `upload_json(semantic_manifest.json)` |
| `R3` | 성공 확정 | run | `RUNNING` → `COMPLETED` | 봉인 뒤, 콜백 **전** | `RunTracker.completed(manifest 주소)` |
| `R4` | 실패 확정 | run | `RUNNING` → `FAILED` + `error` | except 첫 줄, 실패 기록 · 콜백 **전** | `RunTracker.failed(RunFailure)` |
| `S7'` `S8'` | 실패 기록 | S3 | — | `R4` 뒤, output_uri 가 주소이면 | `write_record(failed_output, failure)` — lineage.json + manifest `status: FAILED` |
| `R5` | 잊음 | run | → 없음 | 끝난 지 `RUN_STATUS_RETENTION_SECONDS`(600) 뒤 다음 조회 때 · 재시작 | `RunRegistry._prune` |

- **실패한 run 도 manifest 를 쓴다** (`S8'`). 폴더에 `semantic_manifest.json` 이 있다는 것만으로 성공이 아니고 **`status` 를 읽어야 한다** — extractor(«manifest 유무 = 끝까지 간 run») 와 반대다. 실패 manifest 의 `files` 에는 그때까지 쓴 파일만 있고, `upload` 전에 실패했으면 `lineage.json` 하나뿐이다.
- **`upload` 전에는 S3 에 아무것도 쓰지 않는다.** `fetch`~`propose` 에서 실패하면 폴더에는 `gov.json`(핸들러가 놓은 것) + `lineage.json` + 실패 manifest 만 남는다. 이전 run 의 `items.jsonl` 등이 있었다면 **그대로 남는다** — `S1` 은 manifest 만 지운다.
- **run 상태는 콜백보다 먼저 확정된다.** 콜백을 4번 다 실패해도 `/status` 는 `COMPLETED`/`FAILED` 를 답한다 — 단 600초 동안만.
- **chunk 하나의 모델 실패는 run 을 실패시키지 않는다.** `enrich` 실패는 원문을 enrichment 로 쓰고 `success: false`, `analyze` 실패는 그 섹션에 `success: false` 줄 하나 — 둘 다 `validation_report.json` 의 `failed` issue 로 집계되고 run 은 `COMPLETED` 다. run 을 실패시키는 모델 오류는 **브리프 · 라우터 · 임베딩** 셋뿐이다.

---

## 2. 상태 코드

### 2.1 run — `RunRegistry` (`GET /v1/semantic_analysis/{run_id}/status` · `GET /v1/relation_analysis/{run_id}/status`)

| 상태 | 뜻 | `step` | `progress` | 그 밖 |
|---|---|---|---|---|
| `ACCEPTED` | 202 를 줬고 백그라운드 task 가 아직 안 돎 (보통 수 ms) | null | null | |
| `RUNNING` | 처리 중 | `fetch` → … → `record` (1 절 · 3 절의 단계 이름) | `{unit: chunks\|pairs, total, done}` — `split`/`select` 뒤에야 생김 | |
| `COMPLETED` | 봉인됨 | `record` | 전부 | `output_uri` = manifest 주소 |
| `FAILED` | 실패 | 실패한 단계 (슬롯 거절이면 null) | 그때까지 | `error {error_code, error}` |
| (404) | 모름 — 그런 run 이 없었거나, 끝난 지 600초가 지났거나, 재시작했거나, 다른 인스턴스 | | | `run_not_found` |

`run_id` 는 **`input_uri` 의 마지막 폴더 이름** 이다 (`last_folder`). 의미분석은 그것이 UUID 여야 하고(검증), 관계분석은 **아무 이름이나** 된다 — 우리 핸들러가 보내는 관계분석 `input_uri` 는 컴포넌트 프리픽스라 run_id 가 컴포넌트 번호가 된다 (9 절 3번). **같은 run_id 로 다시 받으면 앞 run 의 상태를 덮어쓴다** (`RunRegistry.accept`).

### 2.2 manifest `status` → 콜백

| manifest `status` | `error` | 콜백 `status` | 콜백 `status_msg` | 콜백 `output_uri` |
|---|---|---|---|---|
| `COMPLETED` | null | `COMPLETED` | manifest 전체 JSON | `…/semantic_manifest.json` · `…/relation_manifest.json` |
| `FAILED` | `{error_code, error}` | `FAILED` | `{error_code, error}` JSON | null |
| (manifest 못 씀) | — | `FAILED` | 같음 | null |

콜백 본문: `{component: ardp-domain-agent, component_version: 0.1.10, status, status_msg, output_uri}`. `component` 가 **`ardp-domain-agent`** 다 — 우리 카탈로그 이름 `ardp-domain-context-*` 와 다르지만 핸들러는 URL 의 run_id · 토큰으로 식별하므로 영향 없다.

### 2.3 산출물 줄의 `success` — 부분 실패의 표시

| 파일 | 줄 | `success: false` 일 때 | 집계 |
|---|---|---|---|
| `enrichment.jsonl` | 섹션 1줄 | 분석 모델이 enrichment 에 실패 — `enrichment` 에 원문, `error` 에 사유 | `validation_report.json` `totals.enrichment.invalid` · issue `failed` |
| `items.jsonl` | 섹션의 failed 줄 1개 (`type` 없음) | 분석 모델이 의미분석에 실패 — 그 섹션은 항목 0개 | `totals.section.invalid` · issue `failed` |
| `relations.jsonl` | (없음) | 판정 실패는 run 실패다 — 실패 줄은 설계상 있으나 0.1.10 은 쓰지 않는다 | `totals.pair.invalid` 는 항상 0 |

---

## 3. 관계분석 한 run — 접수해서 콜백을 보낼 때까지

한 컨테이너는 **관계분석 `RELATION_MAX_CONCURRENT_RUNS`(compose 10)건을 동시에** 돌린다 — 의미분석과 **별도 슬롯**이다. 처리는 `fetch` → `link` → (`embed` → `select`, 문서 2건 이상일 때만) → `judge` → `upload` → `validate` → `record` 다. `/status` 의 `progress` 는 **판정할 쌍 수** 기준(`unit: pairs`)이고 시간 제한은 **쌍 수 × `RELATION_TIMEOUT_SECONDS_PER_PAIR` + 임베딩에 쓴 초** 를 run 시작부터 잰다. 쌍 판정은 **`LLM_ANALYSIS_MAX_CONCURRENT_REQUESTS`(compose 8)개씩** 동시에 간다.
문서 1건인 run 은 `embed` · `select` · `judge` 를 건너뛰고 **빈 `relations.jsonl` 로 `COMPLETED`** 된다.

```mermaid
flowchart TD
    classDef start fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20,font-weight:bold
    classDef stop fill:#eceff1,stroke:#455a64,color:#263238,font-weight:bold
    classDef err fill:#ffebee,stroke:#c62828,color:#b71c1c
    classDef dec fill:#fff8e1,stroke:#f9a825,color:#5d4037
    classDef db fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef warn fill:#fff3e0,stroke:#ef6c00,color:#e65100,font-weight:bold
    classDef run fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c,font-weight:bold
    classDef stg fill:#e0f7fa,stroke:#00838f,color:#006064,font-weight:bold
    classDef ext fill:#f5f5f5,stroke:#616161,color:#212121,stroke-dasharray:4 3

    S(["▶ 시작 — 배리어가 열리면 핸들러가<br/>POST /v1/relation_analysis/execute<br/>(input_uri = 의미분석 컴포넌트 프리픽스<br/>· documents N건 = 각 문서의 의미분석 폴더)"]):::start

    subgraph Z1["① 접수 — HTTP"]
        direction TB
        A1{"요청 모양이 맞나? (pydantic)<br/>documents ≥ 1 · document_id 중복 없음<br/>· callback_url 이 http(s)+host<br/>(input_uri 끝 폴더는 검사하지 않음)"}:::dec
        A1x(["⛔ 422 request_invalid"]):::err
        A2[/"RUN 없음 → ACCEPTED (R1)<br/>run_id = input_uri 끝 폴더"/]:::run
        A3["background_tasks.add_task<br/>(run_relation_execution)"]
        A4(["■ 202 {code: success, message: Accepted}"]):::stop
    end

    subgraph Z2["② 실행 슬롯 · 시간 제한"]
        direction TB
        B1[/"RUN ACCEPTED → RUNNING (R2)"/]:::run
        B2{"관계분석 run 이 이미<br/>RELATION_MAX_CONCURRENT_RUNS 개?"}:::dec
        B2x["TooManyRunsError<br/>→ Ⓧ (too_many_runs)"]:::err
        B3["time_limit(초/쌍, 'pairs') 열기<br/>— 쌍 수를 알기 전엔 제한 없음"]
    end

    subgraph Z3["③ 분석 — _relate()"]
        direction TB
        C0{"input_uri · output_uri 가 저장소 주소인가?"}:::dec
        C0x["InputUriInvalid · OutputUriInvalid → Ⓧ"]:::err
        C1[["fetch"]]:::stg
        C1a[("문서마다 items.jsonl 읽기 — 8건씩 스레드에서<br/>(read_summary: 브리프 · 진술 · 이름만 들고 있음)")]:::db
        C1x["없으면 SemanticResultsNotFound ·<br/>첫 줄이 브리프가 아니거나 doc_id 가 다르거나<br/>옛 형식이면 SemanticResultsInvalid → Ⓧ"]:::err
        C2[["link"]]:::stg
        C2a["shared_things — 두 문서가 함께 쓰는 드문 이름<br/>(진술을 말한 이 · 1/3 넘게 나오는 이름은 제외)"]
        C3{"문서가 2건 이상인가?"}:::dec
        C4[["embed"]]:::stg
        C4a["embed_documents → 임베딩 모델에 브리프 + 진술<br/>(말한 이 이름은 지움, 32개씩)"]:::ext
        C4x["EmbeddingFailed → Ⓧ<br/>(개수 · 차원이 다르게 와도)"]:::err
        C5[["select"]]:::stg
        C5a[("LanceDB domain 트리 → domain_profile<br/>(브리프가 적은 domain 중 가장 세부)")]:::db
        C5b["StatementMatches — 진술마다 다른 문서의 가장 가까운 진술<br/>choose_pairs — 진술 유사도 ≥ 0.65 · 드문 이름 공유<br/>· 문서마다 가까운 3건 · RRF(k=60) → ≤ RELATION_MAX_PAIRS(2000)"]
        C5c[/"RUN progress.total = 판정할 쌍 수<br/>시간 제한 = 쌍 수 × 초/쌍 + 임베딩 초"/]:::run
        C5d{{"⚠ 후보 > max_pairs 면 pairs_skipped (W1)<br/>— manifest 에만 (lineage 아님)"}}:::warn
        C6[["judge — 쌍마다, LLM_ANALYSIS_MAX_CONCURRENT_REQUESTS 개씩"]]:::stg
        C6a[("prepare: 두 문서 items.jsonl 다시 읽기<br/>sha256 이 fetch 때와 다르면<br/>SemanticResultsInvalid → Ⓧ")]:::db
        C6b["focus_pair — 문서마다 진술 ≤ RELATION_MAX_STATEMENTS(40)<br/>· 글자 ≤ RELATION_MAX_CHARS(10000)"]
        C6c["judge_pair → 분석 모델<br/>(temperature 0 · max_tokens LLM_RELATION_MAX_TOKENS 4096)<br/>근거 없는 관계는 rejected 로"]:::ext
        C6x["거절 · 잘림 · 4xx(429 제외) → JudgmentRejected<br/>그 밖 → JudgmentFailed → Ⓧ<br/>(한 쌍 실패 = run 실패)"]:::err
        C6d[/"RUN progress.done += 1"/]:::run
        C7["시간 제한 해제 (이미 지났으면 RunTimedOut → Ⓧ)<br/>· 쌍 lineage · relations.jsonl 줄 정렬"]
    end

    subgraph Z4["④ 업로드 · 검증 · 봉인"]
        direction TB
        D1[["upload"]]:::stg
        D1a[("relation_manifest.json 삭제 (S1)")]:::db
        D1b[("relations.jsonl (S2)")]:::db
        D1c{"parameters.parquet ?"}:::dec
        D1d[("relation_tables.zip (S3)")]:::db
        D2[["validate"]]:::stg
        D2a[("validation_report.json (S4)<br/>— 이유가 a3 · B 같은 입력 이름표를 쓰면 issue")]:::db
        D3["record"]
        D3a[("lineage.json (S5)")]:::db
        D3b[("relation_manifest.json (S6)<br/>status = COMPLETED — 봉인")]:::db
    end

    subgraph Z5["⑤ 보고"]
        direction TB
        E1[/"RUN RUNNING → COMPLETED (R3)"/]:::run
        E2["RunCallback {status: COMPLETED,<br/>status_msg: manifest JSON,<br/>output_uri: …/relation_manifest.json}"]
        E3["POST callback_url — 최대 4회"]:::ext
        E4(["■ run 끝"]):::stop
    end

    subgraph ZX["Ⓧ 실패 처리"]
        direction TB
        X1["log_failure · reported_error → RunFailure"]
        X2[/"RUN → FAILED (R4) + error"/]:::run
        X3[("output_uri 가 주소이면<br/>lineage.json (S5') · relation_manifest.json<br/>status=FAILED (S6')")]:::db
        X4["RunCallback {status: FAILED,<br/>status_msg: {error_code, error}, output_uri: null}"]
        X5["POST callback_url"]:::ext
        X6(["■ run 끝"]):::stop
    end

    S --> A1
    A1 -- 아니오 --> A1x
    A1 -- 예 --> A2 --> A3 --> A4
    A3 -.-> B1 --> B2
    B2 -- 예 --> B2x
    B2 -- 아니오 --> B3 --> C0
    C0 -- 아니오 --> C0x
    C0 -- 예 --> C1 --> C1a
    C1a -- 실패 --> C1x
    C1a --> C2 --> C2a --> C3
    C3 -- 아니오: 쌍 0개 --> D1
    C3 -- 예 --> C4 --> C4a
    C4a -- 실패 --> C4x
    C4a --> C5 --> C5a --> C5b --> C5c --> C5d --> C6
    C6 --> C6a --> C6b --> C6c
    C6c -- 실패 --> C6x
    C6c --> C6d
    C6d -- 모든 쌍 끝 --> C7 --> D1
    D1 --> D1a --> D1b --> D1c
    D1c -- 예 --> D1d --> D2
    D1c -- 아니오 --> D2
    D2 --> D2a --> D3 --> D3a --> D3b --> E1 --> E2 --> E3 --> E4

    B2x -.-> X1
    C0x -.-> X1
    C1x -.-> X1
    C4x -.-> X1
    C6x -.-> X1
    B3 -. "시간 초과 RunTimedOut" .-> X1
    X1 --> X2 --> X3 --> X4 --> X5 --> X6

    style Z1 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z2 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z3 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z4 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z5 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style ZX fill:#fff5f5,stroke:#e57373,stroke-width:2px,color:#37474f
```

### 상태 변경 목록 (관계분석) — 의미분석과 다른 것만

| 번호 | 무슨 일 | 누가 · 언제 | 코드 |
|---|---|---|---|
| `R1` `R2` `R3` `R4` `R5` | 같음 — 레지스트리만 `relation_statuses` (`unit: pairs`) | | `services/relation/executions.run_relation_execution` |
| (units) | 쌍 수 확정 — `select` 뒤. 문서 1건이면 `progress` 가 **생기지 않는다** | | `RunTracker.units(len(judged))` |
| `W1` | `pairs_skipped` — 후보가 `RELATION_MAX_PAIRS` 를 넘어 낮은 점수를 판정하지 않음 | `record` 에서 manifest 를 만들 때 계산 | `_warnings` |
| `S1` | `relation_manifest.json` 삭제 | `upload` 첫 줄 | `storage.delete` |
| `S2` `S3` | `relations.jsonl` · `relation_tables.zip` | `upload` | `write` |
| `S4` | `validation_report.json` | `validate` | `write` |
| `S5` `S6` | `lineage.json` · `relation_manifest.json` | `record` | `_write_record` |
| `S5'` `S6'` | 실패 기록 — lineage + manifest `status: FAILED` | `R4` 뒤 | `_record_failure` (쓰기 실패는 로그만) |

- **한 쌍의 판정 실패가 run 전체를 실패시킨다** (`JudgmentFailedError` docstring: «그 쌍의 관계가 빠진 결과가 되므로»). 그리고 `JudgmentRejectedError`(모델이 거절 · 답이 `LLM_RELATION_MAX_TOKENS` 에서 잘림 · 429 아닌 4xx)는 «같은 실행은 다시 보내도 실패한다» 고 코드가 스스로 적고 있다 — 핸들러의 재시도 3회가 헛돈다 (9 절 5번).
- **쌍을 판정하는 동안 두 문서를 다시 읽는다** (`prepare`). `fetch` 때의 sha256 과 다르면 `semantic_results_invalid` 로 실패한다 — 관계분석이 도는 동안 의미분석 run 을 재수행하면 안 된다.
- `relations.jsonl` 의 `source_id` · `target_id` 는 **문서 ID**(`source_type: document`)이고, `evidence[]` 가 두 문서의 `item_id` 다. 섹션 단위(`NodeType: section`)는 스키마에만 있고 0.1.10 은 쓰지 않는다.

---

## 4. 경우의 수 전부

### 4.1 의미분석 — `parameters` 네 플래그와 저장소 · DB 상태

`parameters` 의 `domain_expert` · `governance` · `enrichment` · `parquet` (모두 기본 true) 와 환경(gov.json 유무 · LanceDB 상태 · chunk 수)이 흐름을 가른다. `enrichment: false` 는 `governance` · `domain_expert` 를 **모두 false 로 만든다** (코드 L164 · L197: `uses_governance = enrichment and governance`, `uses_domain_expert = enrichment and domain_expert`).

| # | enrichment | governance | domain_expert | gov.json | DB domain 축 | 문서 domain 의 용어 · 지식 | 흐름 | 경고 | 모델 호출 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | true | true | true | 있음 | 있음 | 둘 다 있음 | 전부 — 정책 · domain · 용어 · 지식 · enrichment · 제안 | 없음 | 브리프 1 · 라우터 축×깊이 · 임베딩 chunk 수 · enrich chunk 수 · analyze chunk 수 · 제안 ⌈묶음/15⌉ |
| 2 | true | true | true | **없음** | 있음 | 있음 | 정책 없이. `candidates.json` 은 정책과 비교 없이 전부 새 제안 | `W1` | 같음 |
| 3 | true | true | true | 있음 | **없음** (domain 테이블 비었거나 없음) | — | `classify` 건너뜀. domain 없음 → 용어 · 지식 검색 없음. 제안은 «어느 domain 에도 두지 않음» | `W2` | 라우터 · 임베딩 0 |
| 4 | true | true | true | 있음 | 있음 | 용어 없음 | 용어 없이 enrichment · 분석 | `W3` | 같음 |
| 5 | true | true | true | 있음 | 있음 | 지식 없음 (또는 다른 임베딩 모델로만) | 임베딩 task 취소, 지식 없이 | `W4` | 임베딩 0 |
| 6 | true | true | **false** | 있음 | 있음 | — | domain 은 찾되(classify 함) 용어 · 지식은 읽지 않음. `scope` 는 있으나 `vocabulary=[]` | 없음 (W3 · W4 는 `uses_domain_expert` 일 때만) | 임베딩 0 |
| 7 | true | **false** | true | 있음 | 있음 | 있음 | gov.json 을 **읽지 않음** — 2번과 같되 경고 없음 | 없음 | 같음 |
| 8 | **false** | (무시) | (무시) | (무시) | 있음 | (무시) | gov.json · 용어 · 지식 모두 안 읽음. `enrichment.jsonl` = 원문 그대로 (`expansion_ratio 1.0`). classify 는 **한다**. 분석은 원문으로 | 없음 | 브리프 · 라우터 · analyze · 제안 |
| 9 | — | — | — | — | — | — | **chunk 0개** (sec-0000 뺀 섹션에 글이 없음): 브리프 · classify · chunks 모두 건너뜀. `items.jsonl` 빈 파일, `COMPLETED` | 그때의 W1 · W2 | 없음 |
| 10 | — | — | — | — | — | — | `parquet: false` — `semantic_tables.zip` 만 빠짐 | | |

브리프가 빈 글이면(`document_brief` falsy) `classify` 를 건너뛴다 — 단 `brief_document` 는 «한 줄도 답하지 않으면» `BriefFailedError` 로 run 을 **실패**시키므로, chunk 가 있는데 브리프가 비는 경우는 없다.

### 4.2 관계분석 — 문서 수와 쌍 선택

| # | 문서 수 | 후보 쌍 | 흐름 | 결과 |
|---|---|---|---|---|
| 1 | 1 | 0 | `fetch` · `link` · `upload` · `validate` · `record` | 빈 `relations.jsonl`, `pairs {total 0, candidates 0, judged 0}`, `progress` 없음, `COMPLETED` |
| 2 | N ≥ 2 | 진술 유사도 ≥ `RELATION_MIN_STATEMENT_SIMILARITY`(0.65) 이거나 드문 이름을 공유하거나 문서마다 가까운 `RELATION_NEAREST_DOCUMENTS`(3)건 | 전부 | `pairs {total: N(N-1)/2, candidates, judged}` |
| 3 | N | 후보 > `RELATION_MAX_PAIRS`(2000) | 점수 높은 2000쌍만 판정 | `W1 pairs_skipped` |
| 4 | N | 어느 한 쌍의 판정 실패 | 즉시 run 실패 — 다른 쌍의 답은 버림 | `FAILED` `analysis_model_unavailable` · `analysis_request_rejected` |
| 5 | N | 판정 중 어느 문서의 `items.jsonl` 이 바뀜 | 그 쌍의 `prepare` 에서 실패 | `FAILED` `semantic_results_invalid` («it changed after the run read it») |

판정 입력(`focus_pair`)은 문서마다 **진술 ≤ 40개 · 글자 ≤ 10,000** 이고 이름 ≤ 20 · domain ≤ 10 을 힌트로 붙인다 (`RELATION_MAX_STATEMENTS` · `RELATION_MAX_CHARS`). 모델이 답한 관계는 `evidence` 가 **양쪽 문서의 항목**을 가리켜야 남고(맥락 관계 `partially_overlaps` · `contradicts` 는 어느 항목이든, 나머지는 claim · evidence), 아니면 `rejected` 로 `validation_report.json` 의 `invalid_relation` 이 된다.

---

## 5. 산출물 — `output_uri` 밑의 파일

### 5.1 의미분석 (`output_uri` = run 폴더, 핸들러가 `gov.json` 을 미리 놓는 곳)

| 파일 | 역할 (`role`) | 한 줄 / 내용 | 쓰는 단계 | 실패 run |
|---|---|---|---|---|
| `enrichment.jsonl` | `enrichment` | 섹션마다 1줄 `{document_id, sec_id, domain_cds[{domain_axis, domain_cd}], text, enrichment, success, error, source_ids[{source_type: block\|de_term\|de_knowledge\|gm_term, source_id}], expansion_ratio}` | `upload` | 없음 |
| `items.jsonl` | `items` (**primary**) | 1줄째 **브리프** `{type: brief, text}`, 그 뒤 항목 `{item_id (UUID7), doc_id, sec_id, domain_cds, order, success, error, type: entity\|term\|claim\|evidence\|field, text, alias[], description, asserted_at, relations[{predicate, target_type: item\|gm_term\|de_term, target_id}], sources[{source_type, source_id, location{page, bbox, sheet, cell_range, anchor}}]}`. 섹션이 실패하면 그 섹션의 `success: false` 줄 1개 | `upload` | 없음 |
| `candidates.json` | `candidates` | `{format: ardp.governance.proposals/1, batch_id, base_policy_version, proposed_by: "ardp-domain-agent 0.1.10", terms[], expressions[], rules[]}` — 정책에 이미 있는 것은 뺀 묶음. `evidence[].ref_type` 은 `block` 만. `rule_policy` 는 `STANDARD\|SECURITY`, `rule_type` 은 `FORMAT\|REQUIRED` 만 | `upload` | 없음 |
| `semantic_tables.zip` | `tables` | `semantic/` 폴더의 Parquet — documents · sections · items · relations · names · terms 표 (lance-graph 입력) | `upload` (`parquet` 일 때) | 없음 |
| `validation_report.json` | `validation` (**report**) | `{record_version, document_id, created_at, model, success, error, status, totals{enrichment\|section\|item: {targets, valid, invalid, unchecked}}, issues[{kind, sec_id, item_id, code: failed\|invalid_note\|invalid_term\|unstated_time\|duplicate_item\|invalid_relation, method: rule, reason, block_ids, item_ids}]}` | `validate` | 없음 |
| `lineage.json` | `lineage` | `{started_at, ended_at, duration_ms, document_management (extractor 의 lineage 를 이어받음), inputs[], outputs[], steps[]}` — `steps[]` 는 `fetch` · `split` · `brief` · `classify`(+ `domains[{…, confirmation}]`) · `chunks{chunks[{chunk, steps[retrieve, enrich, analyze]}]}` · `merge` · `propose` · `upload` · `validate` | `record` | **있음** (그때까지의 단계) |
| `semantic_manifest.json` | `manifest` | `{record_version: 0.1.10, status, error, doc_id, document, analysis_type: document, chunk_type: section, parameters{domain_expert, governance, enrichment, parquet}, embedding_model, router_model, analysis_model, processing{started_at, ended_at, warnings[{code, message}]}, chunks[{order, id, items[{item_id, type}]}], files[{name, role, sha256, bytes}]}` | `record` 맨 마지막 | **있음** (`status: FAILED`) |

`items.jsonl` 의 `relations[].predicate`: `same_as` · `about` · `asserted_by` · `supports` · `refutes` · `qualifies` · `answers` · `repeats` · `contradicts`. 모델이 답한 관계 중 **성립하지 않는 것**(없는 key · 자기 자신 · 주지 않은 용어 · 타입이 안 맞는 predicate)은 빼고 `validation_report.json` `invalid_relation` 에 남긴다 (`_own_relations` · `_relates`).

### 5.2 관계분석 (`output_uri` = run 폴더)

| 파일 | 역할 | 내용 | 실패 run |
|---|---|---|---|
| `relations.jsonl` | `relations` (**primary**) | 쌍마다 답한 관계 `{relation_id (UUID7), success, error, predicate: repeats\|partially_overlaps\|supports\|refutes\|qualifies\|contradicts\|subsumes, source_type: document, source_id, target_type: document, target_id, evidence[{doc_id, item_id}], reason}` — 요청의 문서 순서(앞 문서가 `a`)로 정렬 | 없음 |
| `relation_tables.zip` | `tables` | `relation/` 의 Parquet 1표 — 문서 간 간선 | 없음 |
| `validation_report.json` | `validation` | `{…, totals{pair, relation}, issues[{kind, doc_ids, relation_id, code: failed\|invalid_relation\|reason_cites_keys, reason}]}` | 없음 |
| `lineage.json` | `lineage` | `steps[]` = `fetch` · `link` · `embed` · `select` · `judge{first_answer_ms, pairs[{doc_ids, rank, score, statements, names, domains, brief, statements_read, duration_ms, success}]}` · `upload` · `validate` | **있음** |
| `relation_manifest.json` | `manifest` | `{record_version, status, error, doc_ids[], embedding_model, analysis_model, processing{…, warnings}, pairs{total, candidates, judged}, relations{predicate: 개수}, files[]}` | **있음** (`status: FAILED`) |

### 5.3 읽는 것 — 입력 계약

| 모듈 | 어디서 | 무엇 | 없으면 · 틀리면 |
|---|---|---|---|
| 의미 | `documents[0].uri` (extractor run 폴더) | `document.json` 의 `sections[{section_id, title, block_range}]` · `blocks.jsonl` 의 `{block_id, type, text, extracted, epistemic_status, page, bbox, location}` — **그 밖 필드는 무시** | `extraction_not_found` (404) · `extraction_invalid` (422) |
| 의미 | `output_uri/gov.json` | `{format, policy_version, sealed_at, terms[{term_id, term_nm, domain_cd, description, parent_term_id}], rules[], expressions[]}` — `terms[].domain_cd` 는 **`IND-` · `TEC-` · `BFN-` 접두사 형식만** (`split_domain_cd`) | 없으면 W1 · 틀리면 `governance_invalid` (422) |
| 의미 | LanceDB `DOMAIN_EXPERT_PATH` | `domain` · `domain_term` · `domain_knowledge` 테이블 (`sync_domain_tables` 가 기동 때 스키마 · 색인을 맞춤) | 테이블 없으면 W2~W4, 저장소가 안 닿으면 `database_unavailable` (503) — **기동 실패** |
| 관계 | `documents[].uri` (의미분석 run 폴더) | `items.jsonl` — 첫 줄 브리프 · `doc_id` 가 요청의 `document_id` 와 같아야 · record_version 이 지금 것 | `semantic_results_not_found` (404) · `semantic_results_invalid` (422) |

---

## 6. 흐름을 바꾸는 설정 (컨테이너 환경변수)

이미지는 **`ARDP_` 접두사를 모른다** — compose 의 `environment:` 가 번역한다. 모든 설정 클래스가 `extra='ignore'` 라 모르는 키는 조용히 무시된다. 비어 있는 값(`""`)은 `env_ignore_empty=True` 인 `ANALYSIS_` · `RELATION_` · `RUN_STATUS_` 에서만 «없음» 이고, 나머지는 빈 문자열이 **값**이다.

### 6.1 실행 · 시간 (`config.AnalysisSettings` · `RelationSettings` · `RunStatusSettings`)

| 변수 | 기본 | compose | 뜻 |
|---|---|---|---|
| `ANALYSIS_MAX_CONCURRENT_RUNS` | 5 | **10** | 의미분석 동시 run. 넘으면 202 뒤 `too_many_runs` 실패 |
| `ANALYSIS_TIMEOUT_SECONDS_PER_CHUNK` | 90 | **120** | chunk 마다 주는 초 — 합이 run 전체의 제한 |
| `ANALYSIS_CHUNK_SIZE` | 2500 (≥1000) | 2500 | 섹션을 자르는 글자 수 |
| `RELATION_MAX_CONCURRENT_RUNS` | 5 | **10** | 관계분석 동시 run |
| `RELATION_TIMEOUT_SECONDS_PER_PAIR` | 60 | **90** | 쌍마다 주는 초 (+ 임베딩에 쓴 초) |
| `RELATION_MIN_STATEMENT_SIMILARITY` | 0.65 | — | 쌍 후보 · 판정 입력의 진술 유사도 문턱 |
| `RELATION_NEAREST_DOCUMENTS` | 3 | — | 문서마다 점수와 무관하게 넣는 가까운 문서 수 |
| `RELATION_MAX_PAIRS` | 2000 | — | 판정 상한 (넘으면 `pairs_skipped`) |
| `RELATION_MAX_STATEMENTS` · `RELATION_MAX_CHARS` | 40 · 10000 | — | 판정 입력에 넣는 문서당 진술 수 · 글자 수 |
| `LLM_RELATION_TEMPERATURE` · `LLM_RELATION_MAX_TOKENS` | 0 · **4096** | — | 판정 요청의 샘플링 · 답 상한. **`LLM_ANALYSIS_MAX_TOKENS` 와 별개**다 (9 절 5번) |
| `RUN_STATUS_RETENTION_SECONDS` | 600 | — | 끝난 run 의 `/status` 보존 |
| `CALLBACK_TIMEOUT_SECONDS` · `CALLBACK_MAX_RETRIES` · `CALLBACK_RETRY_DELAY_SECONDS` | 10 · 3 (≤3) · 2 | — | 콜백 — 총 4회, 간격 2·4·8초 (지수) |
| `DOMAIN_EXPERT_NEAREST_KNOWLEDGE` · `DOMAIN_EXPERT_MIN_SIMILARITY` | 10 · 0.5 | — | chunk 마다 넣는 지식 수 · 유사도 문턱 |
| `ENVIRONMENT` · `LOG_LEVEL` · `CORS_ORIGINS` | local · (dev/local 이면 DEBUG) · [] | prod | |

### 6.2 모델 (`LLM_EMBEDDING_*` · `LLM_ROUTER_*` · `LLM_ANALYSIS_*`)

| 역할 | `*_PROVIDER` 가능값 | 쓰는 설정 | compose |
|---|---|---|---|
| `LLM_EMBEDDING_` | `ollama` · `vllm` | `BASE_URL` · `MODEL` · `TIMEOUT_SECONDS` · `VERIFY_TLS` (+ vllm `API_KEY`) | ollama `Qwen3-Embedding-4B-Q4_K_M` @ vessl 31277, 120s |
| `LLM_ROUTER_` | **`api` 만** (laya-serve 결정 모델 `domain-orchestrator`; 다른 provider 면 기동 실패) | `BASE_URL` · `MODEL` · `TIMEOUT_SECONDS` · `MAX_CONCURRENT_REQUESTS` · `MAX_LEN`(≤8192) · `VERIFY_TLS` | api @ vessl 30355, 120s, 동시 8, 8192 |
| `LLM_ANALYSIS_` | `vllm` · `ollama` · `claude_subscription` · `chatgpt_subscription` (`api` 는 거부) | vllm: `BASE_URL` · `MODEL` · `API_KEY` · `TIMEOUT_SECONDS` · `TEMPERATURE` · `TOP_P` · `TOP_K` · `MAX_TOKENS` · `SEED` · `ENABLE_THINKING` · `STREAM`(기본 true) · `VERIFY_TLS`; 공통 `MAX_CONCURRENT_REQUESTS`(4) | vllm `Qwen/Qwen3.8-27B-FP8` @ vessl 31923, 600s, 동시 **8**, max_tokens 16384, thinking off |

분석 모델은 **모든 run 이 요청 한도(`LLM_ANALYSIS_MAX_CONCURRENT_REQUESTS`)를 나눠 쓴다** (`PriorityLimiter`). 기다리는 요청은 **(run 시작 시각, 단계, −글자 수)** 순으로 — 먼저 시작한 run 이 먼저, 같은 run 안에서는 `brief` → `analyze` → `enrich` → `propose` 순(이미 enrichment 된 chunk 의 분석을 새 enrichment 보다 먼저) — 슬롯을 받는다. 그 위에 `RetryingModel`(5회, 2초부터) 이 «서버가 받지 못한 요청» 을 다시 보낸다. 임베딩 모델은 chunk 마다 `asyncio.Semaphore(5)`, 라우터는 자기 `MAX_CONCURRENT_REQUESTS` 다.

### 6.3 저장소 · DB (`STORAGE_*` · `DATABASE_*`)

| 변수 | 뜻 | compose |
|---|---|---|
| `STORAGE_PROVIDER` | `s3`(기본) · `gcs` | (기본) |
| `STORAGE_ENDPOINT_URL` · `ACCESS_KEY` · `SECRET_KEY` · `SESSION_TOKEN` · `REGION` · `TIMEOUT_SECONDS`(30) · `MAX_ATTEMPTS`(3) | S3 — 키는 둘 다 있거나 둘 다 없어야 (아니면 기동 실패) | SeaweedFS |
| `DATABASE_PROVIDER` | `lancedb` 만 | lancedb |
| `DOMAIN_EXPERT_PATH` | LanceDB 경로 (로컬 디렉터리 · `s3://…`) | `s3://ardp/component/domain-agent/db/expert` |
| `DATABASE_ENDPOINT_URL` · `ACCESS_KEY` · `SECRET_KEY` · `REGION` · `TIMEOUT_SECONDS` | LanceDB 가 S3 에 있을 때 | SeaweedFS |
| `PACK_CACHE_DIR` | 이미지 ENV `/app/.cache/ardpacks` — 0.1.10 의 `app/` 코드는 읽지 않는다 (`ardp_domain` 패키지의 expert pack 용, **추정**) | |

**compose 가 넘기지만 이미지가 모르는 키**: 없음 — 6.1 · 6.2 · 6.3 의 모든 compose 키가 설정 클래스에 있다. 반대로 **이미지가 읽지만 compose 가 안 주는 것** 중 뜻이 있는 것: `LLM_RELATION_MAX_TOKENS`(4096) · `RELATION_MAX_PAIRS`(2000) · `CALLBACK_*`.

---

## 7. 오류 코드

`core/codes.ResponseCode` 전부. HTTP 상태는 `/execute` · `/status` 가 거절할 때의 것이고, run 이 시작된 뒤의 실패는 콜백 `FAILED` 의 `status_msg.error_code` 로만 온다. `GET /v1/response_code` 가 같은 표를 답한다.

| `error_code` | HTTP | 언제 | 어디서 (코드) | 재시도하면 |
|---|---|---|---|---|
| `success` | 200/202 | | | |
| `request_invalid` | 422 | 요청 필드가 빠지거나 틀림 — `data[{field, message}]` | pydantic → `error_handlers._request_invalid` | 요청을 고쳐야 |
| `not_found` · `method_not_allowed` | 404 · 405 | 없는 경로 · 메서드 | starlette | |
| `internal_error` | 500 | 그 밖의 예외 — 본문은 «An unexpected error occurred», 사유는 서버 로그에만 | `_failed` | |
| `too_many_runs` | 503 | 그 모듈의 동시 run 이 `*_MAX_CONCURRENT_RUNS` 에 참. **202 뒤 콜백으로** 온다 | `RunSlots.hold` | 하나가 끝난 뒤 |
| `run_timed_out` | 504 | chunk 수 × 초 (의미) · 쌍 수 × 초 + 임베딩 초 (관계) 를 run 시작부터 넘김 | `time_limit` | 같은 입력이면 같은 결과일 가능성 |
| `run_not_found` | 404 | `/status` 의 run_id 를 모름 (없었거나 600초 지남 · 재시작) | `services/runs.run_status` | |
| `input_uri_invalid` · `output_uri_invalid` · `document_uri_invalid` | 400 | 저장소 주소가 아님 (`s3://` 버킷 아님 등) | `check_location` / `_relate` | 요청 |
| `extraction_not_found` | 404 | 문서 폴더에 `document.json` · `blocks.jsonl` 없음 | `load_extraction` | extractor 를 봐야 |
| `extraction_invalid` | 422 | 두 파일이 extractor 형식이 아님 · 섹션이 없는 블록을 가리킴 | `load_extraction` · `check_sections` | |
| `governance_invalid` | 422 | `gov.json` 이 정책 형식이 아님 (접두사 없는 `domain_cd` 포함) | `load_governance` | governance 판을 봐야 |
| `semantic_results_not_found` | 404 | 문서 폴더에 `items.jsonl` 없음 (관계) | `read_document` | |
| `semantic_results_invalid` | 422 | `items.jsonl` 이 옛 형식 · 다른 문서 · **판정 중 바뀜** | `read_document` · `prepare` | 의미분석을 다시 |
| `storage_unavailable` | 503 | S3 가 안 닿거나 거부 | `shared.infrastructure.storage` | |
| `database_unavailable` | 503 | LanceDB 밑 저장소가 안 닿음 | `shared.infrastructure.database.lancedb` | |
| `router_model_unavailable` | 503 | 라우터가 domain 질문에 답 못 함 (`classify`) | `DomainChoiceFailedError` | |
| `analysis_model_unavailable` | 503 | 브리프 실패 (의미) · 쌍 판정 실패 (관계) | `BriefFailedError` · `JudgmentFailedError` | |
| `analysis_request_rejected` | 422 | 판정 요청 거절 · 답이 `LLM_RELATION_MAX_TOKENS` 에서 잘림 · 429 아닌 4xx (관계) | `JudgmentRejectedError` | **같은 입력은 또 실패** |
| `embedding_model_unavailable` | 503 | 지식 질의 임베딩 실패 (의미) · 브리프/진술 임베딩 실패 또는 개수 · 차원이 다름 (관계) | `EmbeddingFailedError` | |
| `import_uri_invalid` · `export_not_found` · `export_invalid` | 400 · 404 · 422 | `/v1/imports/*` (expert-builder 내보내기 들여오기) — 파이프라인 밖 | `services/imports` | |
| `schema_not_found` | 404 | `GET /v1/schemas/{analysis}/{file}` | `services/output_schemas` | |

`SERVER_FAILURES` = {internal_error, run_timed_out, storage_unavailable, database_unavailable, router/analysis/embedding_model_unavailable, analysis_request_rejected} 는 로그에 **ERROR + traceback**, 나머지는 WARNING 이다.

---

## 8. 코드 위치 (이미지 안 `/app/.venv/lib/python3.12/site-packages/app` 기준, `.pyc` 만 있음)

`/app` 자체에는 `.venv` 와 `.cache/ardpacks` 뿐이고 코드는 **site-packages 에 패키지로 설치**돼 있다. 라이브러리 `shared/infrastructure`(저장소 · LanceDB · LLM 클라이언트)는 같은 site-packages 의 `shared/` 다. 이미지 CMD 는 `uvicorn app.main:app --port 8103` 이고 compose 가 **8102** 로 덮어쓴다.

| 자리 | 모듈 | 무엇 |
|---|---|---|
| 진입 | `main.py` | `lifespan` — 저장소 · LanceDB(`sync_domain_tables`) · 임베딩 · 라우터 · 분석 모델을 열고 `RunSlots` × 2 · `RunRegistry` × 2 를 `app.state` 에 둠. 하나라도 실패하면 **기동 실패** |
| 설정 | `config.py` | 6 절의 모든 `BaseSettings` |
| 라우트 | `endpoints/v1/__init__.py` | `/v1/imports` · `/v1/semantic_analysis` · `/v1/relation_analysis` · `/v1/schemas` · `/v1/response_code` · `/v1/info`; `/health` 는 `endpoints/health.py` |
| 접수 | `endpoints/v1/{semantic,relation}/executions.py` | `execute` (202) · `status` |
| 의미 run | `services/semantic/executions.py` | `run_semantic_execution` → `analyze` → `process`(chunk) · `merge_sections` · `write_file` · `write_record` — **1 절 전부** |
| 의미 단계 | `services/semantic/extraction.py` · `governance.py` · `chunks.py` · `domain_expert.py` · `domain_router.py` · `brief.py` · `enrichment.py` · `analysis.py` · `relations.py` · `proposals.py` · `candidates.py` · `validation.py` · `tables.py` · `lineage.py` · `manifest.py` | 단계 이름 그대로 |
| 관계 run | `services/relation/executions.py` | `run_relation_execution` → `_relate` → `prepare` · `judge` · `_write_record` · `_record_failure` · `_warnings` — **3 절 전부** |
| 관계 단계 | `services/relation/fetch.py` · `things.py` · `similarity.py` · `pairs.py` · `matches.py` · `focus.py` · `judgment.py` · `validation.py` · `tables.py` · `lineage.py` · `manifest.py` | |
| 동시성 | `utils/concurrency.py` | `RunSlots`(슬롯) · `time_limit`(제한) · `PriorityLimiter`(모델 요청 우선순위) · `run_all` · `run_each` · `task_group` |
| 상태 | `utils/runs.py` · `services/runs.py` | `RunRegistry` · `RunTracker` · 404 |
| 모델 | `integrations/llm.py` | `open_embedding_model` · `open_router_model`(api 만) · `open_analysis_model`(Retrying + PriorityLimiter) |
| 저장소 · DB | `integrations/storage.py` · `database.py` | provider 선택 · `TABLES` 스키마(`domain` · `domain_knowledge` · `domain_term`, 임베딩 2560차원) |
| 콜백 | `integrations/callbacks.py` | `post_callback` |
| 오류 | `core/codes.py` · `core/errors.py` · `core/error_handlers.py` | 7 절 |
| 프롬프트 | `prompts.py` | 모델에 보내는 지시문 (131줄 복원) — 이 문서는 다루지 않음 |
| 계약 | `schemas/runs.py` · `schemas/{semantic,relation}/*.py` | 요청 · 콜백 · 산출물 pydantic 모델. `GET /v1/schemas` 가 JSON Schema 로 내준다 |
| 밖 | `/v1/imports/domain` · `/v1/imports/expert` | expert-builder 의 Lance 내보내기(zip) 를 LanceDB 에 upsert/replace — **파이프라인이 부르지 않는다** |

---

## 9. 우리 쪽과 맞물리는 자리 — 발견한 것 (검토 필요)

1. **in-flight 한도가 컨테이너 슬롯의 2배다 — 11번째부터 즉시 실패한다.** (확정 — 양쪽 코드)
   핸들러는 `ARDP_IN_FLIGHT_LIMIT_DCE=20` 건을 한꺼번에 보내고, DCE 는 **202 를 준 뒤** `ANALYSIS_MAX_CONCURRENT_RUNS=10`(compose) 을 넘는 run 을 `RunSlots.hold` 에서 `TooManyRunsError` 로 실패시켜 콜백 `FAILED too_many_runs` 를 보낸다 — 429 가 아니라서 핸들러의 `Overloaded` 백프레셔(배치 중단 · Retry-After)가 **작동하지 않고**, 실패 콜백은 시도 1회로 세어 `max_attempt_count=3` 안에서 백오프 뒤 다시 보낸다. 11~20번째 run 은 매번 슬롯이 비기를 운에 맡긴다.
   → `ARDP_IN_FLIGHT_LIMIT_DCE` 를 `ANALYSIS_MAX_CONCURRENT_RUNS`(의미) 이하로. 관계분석은 배리어라 Job 당 1건이지만 같은 키 `dce` 로 한도를 읽으므로 Job 이 10개 넘게 동시에 열리면 같은 일이 난다. 콜백의 `error_code == too_many_runs` 를 `Transient` 로 다루는 길도 있다.
2. **실행 타임아웃의 기준이 다르다.** (확정)
   핸들러 `ARDP_EXECUTE_TIMEOUT_MINUTES_DCE=120` 은 고정이고, DCE 는 **chunk 수 × 120초** (의미) · **쌍 수 × 90초 + 임베딩 초** (관계)다. 의미분석은 chunk 61개부터, 관계분석은 쌍 81개부터 DCE 의 자체 제한이 핸들러 제한을 넘는다 — 그때 핸들러가 먼저 `FAILED` 로 접고, DCE 는 뒤에 콜백을 보내 `already` 로 버려진다 (extractor 와 같은 모양). 반대로 chunk 가 적으면 DCE 가 먼저 `run_timed_out` 으로 끝낸다.
   한편 compose 는 `LLM_ANALYSIS_TIMEOUT_SECONDS=600`(스트리밍이라 «chunk 사이 최대 600초») 이고 분석 모델 요청은 **모든 run 이 동시 8개를 나눠 쓴다**. run 10개 × chunk 20개면 요청 200개가 8개 슬롯을 기다리므로, 한 chunk 에 120초를 줘도 **기다리는 시간이 제한에 들어간다** (제한은 run 시작부터 잰다). 큰 문서가 섞이면 작은 문서까지 `run_timed_out` 이 날 수 있다.
   → `ANALYSIS_TIMEOUT_SECONDS_PER_CHUNK` 를 동시 run 수 · 요청 슬롯 수와 함께 정하고, 핸들러 제한을 «chunk 수 기반» 으로 바꿀 수 없다면 넉넉히.
3. **관계분석의 run_id 가 컴포넌트 번호다.** (확정 — `_barrier_input` + `last_folder`)
   핸들러는 관계분석 `input_uri` 로 의미분석 컴포넌트 프리픽스 `s3://ardp/jobs/{job}/{의미 component_id}/` 를 보낸다 (`stages.documents=True` 인 n-file 단계). DCE 는 `input_uri` 의 **마지막 폴더** 를 run_id 로 쓰므로 **모든 Job 의 관계분석 run_id 가 같은 번호**(예 `5`)가 된다: `/status` 가 Job 끼리 덮어쓰고(`RunRegistry.accept` 는 같은 run_id 를 대체), 로그 `run_id` 도 그 번호다. DCE 의 요청 예시 자체가 `s3://ardp/job/22/5/` 라 **설계가 그렇다** — 우리가 run 폴더를 넘기면 DCE 정의(«의미분석 단계의 폴더»)와 어긋난다.
   → 콜백은 URL 로 식별되므로 동작에는 지장 없다. `/status` 를 쓰려면 관계분석만 `input_uri` 끝에 run_id 폴더를 붙이는 식의 합의가 필요하다 (DCE 는 관계분석 `input_uri` 를 읽지 않는다 — 주소인지만 본다).
4. **실패한 run 의 폴더에 manifest 가 있다.** (확정)
   extractor 와 반대로 DCE 는 실패해도 `lineage.json` + `*_manifest.json`(`status: FAILED`) 을 쓴다. 패키저 · 관계분석 · 제안 가져오기가 «manifest 가 있으면 성공» 으로 읽으면 틀린다 — **`status` 를 봐야 한다**. 또 `upload` 는 manifest 만 지우고 시작하므로, 재수행이 `fetch`~`propose` 에서 실패하면 **이전 성공 run 의 `items.jsonl` 이 실패 manifest 옆에 그대로 남는다**. 핸들러의 덮어쓰기 정리(`_prune_old_outputs`)가 DCE 폴더도 다루는지 확인 필요.
5. **관계 판정의 답 상한이 4096 이고 compose 는 모른다.** (확정)
   `LLM_RELATION_MAX_TOKENS` 기본 4096 은 `LLM_ANALYSIS_MAX_TOKENS=16384` 와 **별개**다. 답이 4096 에서 잘리면 `JudgmentRejectedError` → run `FAILED analysis_request_rejected` 이고, 코드 docstring 대로 «같은 실행은 다시 보내도 실패한다» — 핸들러는 그래도 3회 보낸다. 진술 40개 × 2 문서의 관계를 reasoning 없이 답하는 데 4096 이 모자랄지는 **실행해 봐야** 안다.
   → compose 에 `LLM_RELATION_MAX_TOKENS` 를 명시하고, 콜백 `error_code == analysis_request_rejected` 는 `permanent` 로 접는 쪽이 맞다. `LLM_ANALYSIS_ENABLE_THINKING=false` 는 판정에도 적용된다.
6. **한 쌍의 실패가 Job 의 관계분석 전체를 실패시킨다.** (확정 — 설계)
   `judge` 는 `run_each` 라 한 쌍이 실패하면 나머지를 취소하고 run 이 `FAILED` 다. 쌍 2000개 중 하나가 모델 오류를 만나면 그때까지의 판정은 버려지고 `relations.jsonl` 은 쓰이지 않는다. `validation_report.json` 의 `pairs_failed` 경고 코드와 `Relation.success=false` 줄이 스키마에 있지만 0.1.10 은 쓰지 않는다 — 다음 판에서 «실패한 쌍은 줄로 남기고 계속» 으로 바뀔 자리로 보인다 (**추정**).
7. **`gov.json` 의 `domain_cd` 는 접두사 형식이어야 한다.** (확정)
   `terms[].domain_cd` 가 `IND-` · `TEC-` · `BFN-` + 코드가 아니면 `governance_invalid` 로 **run 이 실패**한다 (`GovernanceTerm._names_a_domain`). `governance-policy-exchange.md` 는 그 형식을 정본으로 적었고 접두사 없는 옛 용어는 INACTIVE 로 내렸다 — 판 스냅샷이 INACTIVE 를 정말 빼는지 한 번 확인. `rules[]` · `expressions[]` 의 `domain_cd` 는 검사하지 않는다.
8. **`candidates.json` 의 코드값이 governance 의 부분집합이다.** (확정)
   DCE 가 내는 `rule_policy` 는 `STANDARD` · `SECURITY`(governance 는 + `QUALITY`), `rule_type` 은 `FORMAT` · `REQUIRED`(governance 는 + `ENUM` · `RANGE` · `RELATION`), `evidence[].ref_type` 은 `block` 뿐이다. `proposal_import` 쪽은 넓은 집합을 받으니 문제없고, `base_policy_version` 은 gov.json 이 없던 run 이면 비어 있다. `batch_id` 는 DCE 가 새 UUID7 을 만든다 — 교환 형식 문서의 «파이프라인 안이면 run_id 를 쓴다» 와 **다르다** (저장되는 `source_ref` 가 run 과 안 이어짐).
9. **`.env.example` 의 이미지 태그가 두 판 뒤다.** `ARDP_DCE_IMAGE=…:0.1.8-261023` 인데 이 문서는 0.1.10-261027 기준이다. 0.1.8 → 0.1.10 사이 차이는 이 문서에 없다.
10. **콜백 `status_msg` 가 manifest 전체다.** 성공 콜백의 `status_msg` 는 `semantic_manifest.json` 통째(chunk 마다 항목 목록 포함)라 큰 문서는 수백 KB 가 될 수 있다. 핸들러는 `orc_run.status_msg`(text) 에 그대로 저장하고 실패 때만 4000자로 자른다 — 화면 · 조회에서 무겁다면 저장 때 `files` · `processing` 만 남기는 것을 고려.
11. **기동 의존이 세 군데다.** `lifespan` 이 S3 · LanceDB(`DOMAIN_EXPERT_PATH` 의 S3) · 임베딩 · 라우터 · 분석 모델 클라이언트를 모두 열고 **LanceDB 테이블 스키마를 맞춘 뒤** 뜬다. compose 는 `seaweedfs` 만 기다리고 vessl 쪽은 `extra_hosts` 로만 이어 두었다 — 모델 서버가 내려가 있어도 클라이언트 생성만 하므로 기동은 되지만(**추정** — `vllm_model` 이 연결을 시험하는지는 `shared/` 바이트코드 밖), 첫 run 이 `*_model_unavailable` 로 실패한다. `/health` 는 «저장소 · DB · 모델에 닿지 않고» 답하므로 **헬스체크로는 모델 장애를 못 본다**.
12. **`/health` 응답 모양.** `{code: success, message: OK, data: {component: ardp-domain-agent, runs: [semantic_analysis, relation_analysis]}}` — extractor(`runs: [main]`) 와 같은 봉투다. `component` 이름이 카탈로그의 `ardp-domain-context-*` 와 다르다는 것만 기억.

---

## 부록 A — 이 문서를 만든 방법

1. **이미지 꺼내기** — extractor 때와 같이 `docker save` 대신 컨테이너를 만들어 `docker cp` 로 꺼냈다. `/app` 에는 코드가 없어서(`.venv` · `.cache` 뿐) `docker export | tar tv` 의 파일 목록으로 자리를 찾았다 — `/app/.venv/lib/python3.12/site-packages/app/` 116개 `.pyc` (638KB) 와 `ardp_*.dist-info` 4개.
   ```bash
   IMG=10.240.1.10:3030/ardp/ardp-context-engine:0.1.10-261027
   OUT=/mnt/d/lardp/tmp/dce-0.1.10-261027
   SP=/app/.venv/lib/python3.12/site-packages
   docker image inspect $IMG > $OUT/inspect.json
   docker create --name dce-rev $IMG
   docker export dce-rev | tar tv > $OUT/filelist.txt        # 루트 전체 목록 (21,567줄)
   docker cp dce-rev:$SP/app $OUT/app/app
   for d in ardp_core-0.1.0 ardp_domain-0.1.0 ardp_domain_agent_api-0.1.10 ardp_infrastructure-0.1.0; do
     docker cp dce-rev:$SP/$d.dist-info $OUT/app/$d.dist-info; done
   docker rm dce-rev
   ```
2. **세 가지 보기** — `.pyc` 116개 각각을
   - `pycdc`(Decompyle++) 로 소스 모양 복원 — 113개 성공 · 3개 부분. 단 **비동기 함수 본문은 전부 `pass`** 로 비고(`RETURN_GENERATOR` 미지원), pydantic 클래스 본문의 `Field(...)` 가 자주 섞여 나온다. 계약 모델 · 상수 · 동기 함수는 이것으로 읽었다.
   - `python3.12 -I` + `marshal` 로 코드 객체마다 이름 · 인자 · **docstring** · 문자열 상수 · 참조 이름 · 지역 변수 목록 (`dump_pyc.py`).
   - `dis` 전체 디스어셈블리를 **소스 줄마다 토큰 한 줄**로 접은 것(`condense.py`) — `run_semantic_execution` · `analyze` · `process` · `_relate` · `judge_pair` · `post_callback` · `lifespan` 같은 비동기 본문의 분기 · 예외 · 호출 순서는 전부 이것으로 확인했다. 1 절 · 3 절의 순서도와 4 절의 경우의 수는 이 보기에서 나왔다.
   외주 코드의 docstring 이 한국어 · 영어로 매우 자세해서(설계 이유 · 한계까지) 의도는 대부분 원문 그대로 확인됐다.
3. **대조** — 루트 `docker-compose.yml` 의 `domain-context` 블록 · `.env.example` · 핸들러 `stages/external.py`(`work()` 의 DCE 분기 · `_documents` · `_barrier_input` · `_deliver_policy`) · `stages/table.py`(`PIPELINE`) · `adapters/transitions.py`(`settle` · `fail`) · `contracts/governance-policy-exchange.md` 와 맞춰 9 절을 썼다.
4. **한계** — 실행해 보지 않았다. 런타임에만 정해지는 것(실제 chunk 당 처리 시간, 모델 답의 품질 · 길이, LanceDB 검색 지연, `shared/infrastructure` 클라이언트의 재시도 세부)은 이 문서에 없다. `prompts.py`(모델 지시문)와 `/v1/imports`(expert-builder 들여오기)는 범위 밖으로 두었다. 다음 판(0.1.11~)이 오면 같은 절차로 `config.py` · `core/codes.py` · `services/{semantic,relation}/executions.py` 의 단계 이름 · `schemas/*/manifest.py` 네 곳의 차이부터 보면 된다.
