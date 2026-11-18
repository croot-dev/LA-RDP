# `ardp-extractor` 인터페이스 명세 — 오케스트레이터 ↔ extractor

> **대상 독자** — extractor 를 만드는 쪽(로렌)과 그것을 부르는 쪽(LIG 오케스트레이터).
> 공통 규약의 정본은 [`interface.md`](interface.md) §2.2 · [`component-surface.md`](component-surface.md) 이고,
> 이 문서는 그것을 **extractor 한 컴포넌트에 대해** 펼친 것이다. 둘이 어긋나면 공통 규약이 이긴다.
>
> **구현** — 외주 이미지만 받는다. 루트 compose 의 `extractor` 서비스가 `ARDP_EXTRACTOR_IMAGE` 로 띄운다.
> 저장소에 있던 샘플 구현(`backend/ardp-extractor/`)은 2026-10-22 에 지웠다.
>
> **정의서(OAS 3.0.2)** — [`ARDP_Extractor_인터페이스정의서_OAS3.0.2.docx`](ARDP_Extractor_인터페이스정의서_OAS3.0.2.docx) ·
> [`extractor-openapi.yaml`](extractor-openapi.yaml). 만들던 스크립트(`build_spec.py` · `build_docx.py`)는 샘플 구현과
> 함께 지웠다 — 고칠 때는 이 두 파일을 손으로 고친다 (마지막 스크립트: git `d4ea1ec` 의 `backend/ardp-extractor/scripts/`).

| 항목 | 값 |
|---|---|
| 컴포넌트 | `ardp-extractor` (소유: 로렌) |
| 파이프라인 단계 | 2단계 `extract` — connector(1) 다음, domain-context/semantic_analysis(3) 앞 (`stages/table.py`) |
| 여는 모듈 | `main` 하나 · `run_type = 1-file` (문서 1건 = run 1건) |
| 포트 · 주소 | `8101` · `.env` 의 `ARDP_EXTRACTOR_URL` |
| 작성 | 2026-09-17 · 샘플 구현 `stub+extract-sample-0.1.0` 으로 검증 |

---

## 1. 인터페이스 목록

| ModuleID | 이름 | 방향 | Method · 경로 | 요약 |
|---|---|---|---|---|
| `EX-IF-001` | 헬스 체크 | 오케스트레이터 → extractor | `GET /health` | 200 이면 «지금 받을 수 있다» |
| `EX-IF-002` | 추출 요청 | 오케스트레이터 → extractor | `POST /main/execute` | 202 로 접수만. 처리는 뒤에서 |
| `EX-IF-003` | API 명세 | app-api → extractor | `GET /openapi.json` | Swagger `/docs` 의 Extractor 탭 |
| `OR-IF-001` | 완료 콜백 | extractor → 오케스트레이터 | `POST {callback_url}` | 끝나면 결과 · LINEAGE_INFO 를 알린다 |
| — | 산출물 | extractor → S3 | `PUT s3://…/{run}/` | 6종 파일 (§5) |
| — | LLM 호출 (선택) | extractor → ollama | `POST /api/chat` · `/v1/*` | 이미지 해석 · 캡션 (§6) |

```
오케스트레이터                      ardp-extractor                     S3 · ollama
    │ ① GET /health                     │                                  │
    │──────────────────────────────────▶│                                  │
    │◀────────── 200 {status:"ok"} ─────│                                  │
    │ ② POST /main/execute              │                                  │
    │   {input_uri, output_uri,         │                                  │
    │    callback_url, parameters}      │                                  │
    │──────────────────────────────────▶│                                  │
    │◀─ 202 {accepted:true, version} ───│   (연결 끊김)                     │
    │                                   │ GET  input_uri ─────────────────▶│ S3
    │                                   │ POST /api/chat (그림마다, 선택) ─▶│ ollama
    │                                   │ PUT  output_uri/파일 6종 ────────▶│ S3
    │ ③ POST {callback_url}             │                                  │
    │   {status, status_msg,            │                                  │
    │    output_uri, component_version} │                                  │
    │◀──────────────────────────────────│                                  │
    │── 200 {ok:true} ─────────────────▶│                                  │
```

---

## 2. `EX-IF-001` — `GET /health`

「받을 수 있는가」에 답한다. 「뒤쪽(S3 · ollama)이 건강한가」가 아니다.

| 코드 | 뜻 | 오케스트레이터 |
|---|---|---|
| **200** | 받을 수 있다 | 이 배치를 보낸다 |
| 503 | 떠 있으나 못 받는다 (기동 중 · 큐 가득) | 다음 주기로 미룬다 — 실패로 안 센다 |
| 그 밖 · 연결 실패 | 없는 것으로 본다 | 다음 주기로 미룬다 |

```json
200 {
  "status": "ok",
  "component": "ardp-extractor",
  "component_version": "0.5.3",
  "runs": ["main"]
}
```

| 필드 | 필수 | 설명 |
|---|---|---|
| `status` | ✅ | `ok` (200) · 그 밖 문자열 (503) |
| `component` | ✅ | `ardp-extractor` 고정 |
| `component_version` | ✅ | 떠 있는 코드의 판. `orc_component.version` 에 기록된다 |
| `runs` | 선택 | 여는 모듈 목록. 실으면 오케스트레이터가 배포 전 «표의 모듈을 여는가»를 대조한다 |
| (추가 필드) | 선택 | `queue_depth` · `llm` 등 자유 — 받는 쪽은 무시한다 |

---

## 3. `EX-IF-002` — `POST /main/execute`

### 3.1 요청

> **extractor 0.0.2 전송 형식 (2026-10-28):** 0.0.2 는 `input_uri` 에 UUID 로 끝나는 폴더를
> 요구하고 원본은 `parameters.documents` 로 받는다 — `[{document_id, uri}]` 정확히 1개, `uri` 는
> 아래 `input_uri` 의 원본 파일, `document_id` 는 수집 run_id. 앞 컴포넌트의 출력이 다음 컴포넌트의
> 입력이므로 핸들러 `stages/external.py` 의 `_sender()` 가 보낼 때 `input_uri` 를 원본 파일의
> 부모, 곧 수집 run 의 출력 폴더(`job/{job_id}/{component_id}/{수집 run_id}/`)로 바꾼다.
> DB 의 입력 주소 · 계보는 원본 파일 그대로 둔다.
> 0.0.1 은 `input_uri` 를 원본 파일로 읽으므로, 이 핸들러는 extractor 0.0.2 와 같이 배포한다.

```json
{
  "input_uri":    "s3://ardp/job/81/3/5b1e…c2/20260710_company_575054000.pdf",
  "output_uri":   "s3://ardp/job/81/4/9a07…11/",
  "callback_url": "http://handler-api:3071/callback/9a07…11?a=1&t=9c1e4a…",
  "parameters":   { "domain_code": "finance" }
}
```

| 필드 | 타입 | 필수 | 규칙 |
|---|---|---|---|
| `input_uri` | string | ✅ | **`s3://` 파일 하나** — 앞 단계(connector) run 의 대표 산출물, 즉 원본 문서. 여기 적힌 것만 읽는다 |
| `output_uri` | string | ✅ | **`s3://` 프리픽스, 슬래시로 끝난다.** 이 run 의 자리. 파일 이름은 extractor 가 정한다 (§5). 재시도도 같은 자리 — 덮어쓴다 |
| `callback_url` | string | ✅ | 끝나면 부를 주소. **쿼리(`a`·`t`)까지 받은 그대로** 부른다. 해석하지 않는다 |
| `parameters` | object | | Job 의 실행 옵션이 그대로 온다. 모르는 키는 무시한다. extractor 가 쓰는 키는 §3.3 |
| (그 밖) | | | 모르는 최상위 필드는 **무시한다** (422 로 거절하지 않는다) |

- 본문에 `job_id` · `run_id` · `component_id` 는 **없다.** 필요하면 `output_uri` 모양
  `s3://ardp/job/{job_id}/{component_id}/{run_id}/` 과 `callback_url` 경로 마지막 세그먼트(`run_id`)에서 읽는다.
- S3 접속은 extractor 가 **환경변수로** 받는다 (§7). 요청에 자격증명이 오지 않는다.
- 입력 형식: 확장자로 판단한다 — `pdf` · `docx` · `xlsx`/`xlsm` · `pptx` · `hwp`/`hwpx` (외주 샘플
  `tools/samples/extractor/*` 기준). **지원하지 않는 형식은 202 로 받고 `FAILED` 콜백** 으로 알린다 —
  400 은 «요청 모양이 틀렸다»에만 쓴다 (다시 보내도 같다는 뜻이라 오케스트레이터가 영구 실패로 닫는다).

### 3.2 응답 — 202 만 «받았다»

| 코드 | 본문 | 뜻 · 오케스트레이터 처리 |
|---|---|---|
| **202** | `{ "accepted": true, "component_version": "0.5.3" }` | 받았다 → run `RUNNING`, 콜백 대기 |
| 400 | `{ "accepted": false, "error": "…" }` | 요청 모양이 틀렸다 (`output_uri` 가 `/` 로 안 끝남 등) → 영구 실패 |
| 404 | `{ "accepted": false, "error": "…", "runs": ["main"] }` | 모르는 모듈 → 표가 틀렸다 |
| 429 | `{ "accepted": false }` + `Retry-After` | 바쁘다 (큐 가득) → 실패로 안 세고 다음 주기 |
| 503 | | 못 받는다 → 429 와 같다 |
| ⚠️ 200 | | **계약 위반** — 처리를 끝낼 때까지 붙잡았다는 뜻. 배치가 중단된다. 절대 동기로 처리하지 않는다 |

### 3.3 `parameters` — extractor 가 읽는 키

| 키 | 타입 | 기본 | 설명 |
|---|---|---|---|
| `domain_code` | string | — | 도메인 (예 `finance`). 의도 분류 · 요약 규칙 선택에 쓴다 |
| `ocr_mode` | enum | `auto` | `auto`(텍스트 레이어 신뢰도로 페이지별 결정) · `force` · `off` |
| `dpi` | integer | 200 | 스캔 페이지 렌더 해상도 |
| `max_captions` | integer | 구현 | VLM 으로 설명을 붙일 그림 수 상한. CPU 서빙 시간 한도 조절용 (§6) |
| `use_llm` | boolean | `true` | `false` 면 ollama 를 부르지 않는다 (캡션 · 요약 생성 생략) |
| `thresholds` | object | 서비스 설정 (`ARDP_GREEN_MIN` 0.85 · `ARDP_YELLOW_MIN` 0.5) | 블록 신뢰도 등급 기준 `{green_min, yellow_min}`. 각각 0~1 이고 `yellow_min < green_min` 이어야 한다. `green_min` 이상이면 green, `yellow_min` 이상이면 yellow, 그 아래는 red. 한쪽만 줘도 되고 빠진 쪽은 서비스 설정을 쓴다. 이 둘 말고 다른 키가 있으면 거절한다. 적용한 값은 `validation_report.json` · `extractor_manifest.json` 과 콜백의 `configuration_snapshot` 에 남는다. **0.0.4 부터 읽는다** (0.0.2 는 무시). **추출에만 온다** — Job 의 `parameters.thresholds` 를 오케스트레이터가 다른 컴포넌트의 요청에서는 뺀다 (`stages/table.py` 의 `own_parameters`) |

> **미정** — 위 키 목록은 샘플과 외주 산출물(`plan.json` · `구성명세.json` 의 `parameters`)에서 뽑은 초안이다.
> 로렌과 확정해 이 표를 고친다. 확정 전까지 extractor 는 모르는 키를 무시하고 기본값으로 돈다.

---

## 4. 완료 콜백 — `POST {callback_url}` (`OR-IF-001`)

### 4.1 본문

```json
성공
{ "status": "COMPLETED",
  "status_msg": "{\"document_management\":{…},\"outputs\":[…],\"inputs\":[…],\"steps\":[…]}",
  "output_uri": "s3://ardp/job/81/4/9a07…11/document.json",
  "component_version": "0.5.3" }

실패
{ "status": "FAILED",
  "status_msg": "{\"error_code\":\"unsupported_format\",\"error\":\"PDF 만 받는다: a.hwp\",\"document_management\":{…}}",
  "output_uri": null,
  "component_version": "0.5.3" }
```

| 필드 | 규칙 | 어기면 |
|---|---|---|
| `status` | `COMPLETED` · `FAILED` 둘뿐 (대문자) | 422 |
| `output_uri` | 성공이면 필수. **`document.json` 의 절대 주소** — 받은 `output_uri` 프리픽스 밑이어야 한다 | 422 «자리 밖» |
| `status_msg` | 성공이면 **LINEAGE_INFO JSON 문자열** (§4.2) — 문서관리 정보 `document_management` 포함. 실패면 `{error_code, error, document_management}` JSON 문자열 (§4.3) | JSON 이 아니면 계보가 끊긴다 (거절은 안 함) |
| `component_version` | `/health` 와 같은 값 | `null` 로 남는다 |

- **부분 성공은 실패다.** 산출물 6종 중 필수(§5)가 없거나 문서를 전혀 못 읽었으면 `FAILED`.
  페이지 일부의 신뢰도가 낮은 것은 실패가 아니다 — `validation_report.json` 에 남긴다.
- 콜백 응답이 **2xx 면 멈춘다** (`{"ok":true,"outcome":"already"}` 포함 — 옛 시도의 늦은 콜백).
  **4xx 면 재시도하지 않는다.** 5xx · 무응답은 짧게 재시도(예 1 · 5 · 25초)하고 포기한다 —
  오래 끊긴 경우는 오케스트레이터 타임아웃 스윕(`ARDP_EXECUTE_TIMEOUT_MINUTES`, 기본 120분)이 재제출한다.
- 처리 중 죽어도 **조용히 끝내지 않는다** — 잡을 수 있는 예외는 전부 `FAILED` 콜백으로 바꾼다.

### 4.2 `status_msg` = LINEAGE_INFO (extractor 판)

규격 정본은 [`component-surface.md` §4.1](component-surface.md). extractor 는 아래 모양을 낸다
(샘플 컨테이너가 실제로 보낸 것을 줄였다).

```json
{
  "document_management": {                      ← 문서관리 정보 (§4.2.1)
    "design_doc_id": "IF-EX-SPEC-001",
    "design_doc_version": "0.1.0",
    "format": "application/json",
    "record_version": "2.2",
    "url": "s3://ardp/job/81/4/9a07…11/document.json",
    "file_size": 5243,
    "lineage": {
      "job_id": 81, "component_id": 4, "run_id": "9a07…11",
      "source_uri": "s3://ardp/job/81/3/5b1e…c2/20260710_company_575054000.pdf",
      "source_format": "application/pdf", "source_size": 543315,
      "source_sha256": "sha256:f92dc4ee886a007f57324e2b324f47f1d6d5777a83c7274b8c5ab22b9c1d4d3e",
      "steps": ["fetch", "parse", "caption", "export", "validate"],
      "file_count": 6, "total_size": 642915
    }
  },
  "outputs": [
    { "uri": "s3://ardp/job/81/4/9a07…11/document.json",  "name": "document.json",  "bytes": 5243,   "sha256": "sha256:…", "role": "primary" },
    { "uri": "…/blocks.jsonl",           "name": "blocks.jsonl",           "bytes": 293939, "sha256": "sha256:…", "role": "artifact" },
    { "uri": "…/extracted.md",           "name": "extracted.md",           "bytes": 13899,  "sha256": "sha256:…", "role": "artifact" },
    { "uri": "…/plan.json",              "name": "plan.json",              "bytes": 1242,   "sha256": "sha256:…", "role": "artifact" },
    { "uri": "…/validation_report.json", "name": "validation_report.json", "bytes": 324035, "sha256": "sha256:…", "role": "report" },
    { "uri": "…/구성명세.json",           "name": "구성명세.json",           "bytes": 2148,   "sha256": "sha256:…", "role": "spec" }
  ],
  "inputs": [
    { "uri": "s3://ardp/job/81/3/5b1e…c2/20260710_company_575054000.pdf", "bytes": 543315,
      "sha256": "sha256:f92dc4ee886a007f57324e2b324f47f1d6d5777a83c7274b8c5ab22b9c1d4d3e" }
  ],
  "steps": [
    { "name": "fetch",    "tool": "ardp-extractor/0.5.3", "inputs": ["s3://…/20260710_company_575054000.pdf"], "outputs": ["20260710_company_575054000.pdf"], "started_at": "…", "ended_at": "…" },
    { "name": "parse",    "tool": "ardp-extractor/extract-0.5.3", "models": ["PP-DocLayout-L"], "inputs": ["20260710_company_575054000.pdf"], "outputs": ["blocks.jsonl"], "started_at": "…", "ended_at": "…" },
    { "name": "caption",  "tool": "ollama/api-chat", "models": ["hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M"], "parameters": {"max_captions": 2}, "inputs": ["blocks.jsonl"], "outputs": ["blocks.jsonl"], "started_at": "…", "ended_at": "…" },
    { "name": "export",   "tool": "ardp-extractor/extract-0.5.3", "inputs": ["blocks.jsonl"], "outputs": ["plan.json", "blocks.jsonl", "extracted.md", "document.json"] },
    { "name": "validate", "tool": "ardp-extractor/extract-0.5.3", "inputs": ["blocks.jsonl"], "outputs": ["validation_report.json", "구성명세.json"] }
  ]
}
```

| 규칙 | 이유 |
|---|---|
| `outputs` 는 `output_uri` 밑에 쓴 파일 **전부**, `role: primary` 는 `document.json` **하나** | 패키저가 다시 해시를 재 `qa.mismatch` · `qa.missing` 을 낸다 |
| 최상위 `output_uri` == `outputs[role=primary].uri` | 오케스트레이터는 `status_msg` 를 해석하지 않고 최상위로 다음 run 을 연다 |
| `inputs[].sha256` == 입력 바이트의 해시 == `document.json` 의 `source.sha256` == connector 콜백의 `source_hash` | 이 세 값이 같아야 잡 계보와 컴포넌트 안 계보가 이어진다 (`OR-IF-014`) |
| `steps` 는 **실제로 돈 것만**, 순서대로. LLM 을 불렀으면 `models` 에 **요청에 쓴 태그 그대로** | 같은 코드 · 다른 모델이 다른 결과를 낸다 — 계보에서 구분돼야 한다 |
| `stub: true` 는 대역만 | 진짜 extractor 는 적지 않는다 |
| `outputs[]` · `inputs[]` 에 `format`(media type)을 싣는다 | 형식을 확장자로 추정하지 않게 |

#### 4.2.1 문서관리 정보 — `status_msg.document_management`

산출물이 «어느 설계 문서의 어느 판으로 · 어떤 형식으로 · 어디에 · 얼마만큼 · 무엇으로부터» 만들어졌는지.
정의서(`ARDP_Extractor_인터페이스정의서_OAS3.0.2.docx` 7.2 · `extractor-openapi.yaml` `DocumentManagement`)와 같다.

| 관리 항목 | 키 | 타입 | 성공 시 | 실패 시 |
|---|---|---|---|---|
| 모듈설계문서 번호 | `design_doc_id` | string | `IF-EX-SPEC-001` — 인터페이스 정의서 문서 번호 | 같음 |
| 모듈설계문서 버전 | `design_doc_version` | string | `0.1.0` — 정의서 판(`info.version`). 코드 `src/version.py` `DESIGN_DOC_VERSION` | 같음 |
| 형식 | `format` · `record_version` | string | 대표 산출물 media type `application/json` · `document.json` 스키마 판 `2.2` | null |
| url | `url` | string | 대표 산출물 주소 — 콜백 최상위 `output_uri` 와 같다 | null |
| 파일 크기 | `file_size` | integer | 대표 산출물 bytes — `outputs[role=primary].bytes` 와 같다 | null |
| lineage | `lineage` | object | `job_id` · `component_id` · `run_id`(output_uri 모양에서 읽음, 모양이 다르면 null) · `source_uri` · `source_format` · `source_size` · `source_sha256` · `steps` · `file_count` · `total_size` | 관리 ID · `source_uri` 만 |

- 설계 문서 판을 올리면(인터페이스가 바뀌면) `DESIGN_DOC_VERSION` 도 같이 올린다 — 산출물마다 «어느 규격으로 만든 것인지»가 남는다.
- 외주 구현도 같은 키를 낸다. 값의 출처만 다르다.

### 4.3 실패 — `error_code`

| `error_code` | 뜻 |
|---|---|
| `invalid_input` | input_uri 가 받는 모양이 아니다 (s3:// 아님 · 로컬 경로 비허용) |
| `input_not_found` | input_uri 에 파일이 없다 |
| `input_unreadable` | 입력을 읽지 못했다 (S3 권한 · 연결) |
| `unsupported_format` | 지원하지 않는 형식 — 샘플 구현은 PDF 만 |
| `corrupt_input` | PDF 로 열리지 않는다 (깨진 파일) |
| `no_text_layer` | 텍스트를 한 줄도 못 읽었다 — 스캔본(OCR 필요) · 깨진 입력 |
| `storage_failed` | 산출물을 output_uri 에 쓰지 못했다 |
| `unknown` | 분류하지 못함 |

그림 캡션(ollama) 실패는 `error_code` 가 아니다 — 문서는 성공이고 그 그림 블록의 `review` 에 사유가 남는다.

---

## 5. 산출물 — `output_uri` 밑의 파일 6종

이름은 **고정**이다 (다음 단계 · 패키저가 이름으로 찾는다). 하위 폴더(예 `assets/…`)를 더 써도 되고,
쓰면 `outputs` 에 전부 싣는다. 모양의 기준은 외주 산출물 `tools/samples/extractor/*`(record_version 2.x).

| 파일 | 필수 | LINEAGE role | 구성명세 role · authoritative | 내용 |
|---|---|---|---|---|
| `document.json` | ✅ | **primary** | `document` · ✅ | 문서 한 건의 구조 — source · pages · sections · summary |
| `blocks.jsonl` | ✅ | artifact | `blocks` · ✅ | 블록 한 줄 하나 — 텍스트 · 위치 · 신뢰도 · 출처 |
| `extracted.md` | ✅ | artifact | `markdown` · — | 사람이 읽는 Markdown (파생물) |
| `plan.json` | | artifact | `plan` · — | 페이지별 처리 계획 (direct · OCR 등) |
| `validation_report.json` | ✅ | report | `validation` · — | 블록별 green/yellow/red 판정 |
| `구성명세.json` | ✅ | spec | `manifest` · — | 이 run 의 처리 기록 · 파일 목록과 해시 |

`authoritative: true` 는 «정본» — 나머지는 이 둘에서 다시 만들 수 있는 파생물이다.

### 5.1 `document.json` (record_version `2.2`)

```json
{
  "record_version": "2.2",
  "doc_id": "20260710_company_575054000",
  "safe_prefix": "20260710_company_575054000",
  "source":  { "file": "20260710_company_575054000.pdf", "format": "pdf", "sha256": "f92dc4ee…" },
  "status":  "success",
  "pages":   { "count": 5, "bbox_space": "pdf_points" },
  "sections": [
    { "sec_id": "sec-0000", "title": "병목 해소되며 가이던스 상향",
      "block_range": ["block-0008", "block-0012"],
      "intent": { "status": "no_signal", "label": null, "signals": [],
                  "hypothesis": { "label": "가이던스를 상향시킨다", "epistemic_status": "generated" } } }
  ],
  "summary": [
    { "sec_id": "sec-0000", "lines": ["…"], "method": "generated",
      "evidence_block_ids": ["block-0009"], "truncated": false, "used_generated": false }
  ]
}
```

| 필드 | 규칙 |
|---|---|
| `doc_id` | 입력 파일 이름에서 확장자를 뗀 것 |
| `source.sha256` | 입력 바이트의 sha256 (접두사 없음) — §4.2 의 연결 고리 |
| `status` | `success` 가 아니면 콜백도 `FAILED` 여야 한다 |
| `sections[].block_range` | `blocks.jsonl` 의 `block_id` 두 개 (시작 · 끝) |
| `summary[].method` | `generated`(LLM) · `extractive` · `title_only` — LLM 이 만든 줄은 반드시 `generated` |

### 5.2 `blocks.jsonl` — 한 줄에 블록 하나

```json
{"block_id":"block-0016","type":"chart","text":"( 원 ) HD 현대일렉트릭 …","page":1,"bbox":[34.5,481.3,196.3,588.2],
 "epistemic_status":"extracted","source":{"parser":"pp-doclayout-L","model":"PP-DocLayout-L"},
 "confidence":0.93,"review":{"status":"green"}}
{"block_id":"block-0056","type":"caption","text":"… 상대수익률을 나타내는 그래프입니다.","page":1,"bbox":[34.5,481.3,196.3,588.2],
 "epistemic_status":"generated","source":{"parser":"vlm-caption-0.1.0","model":"hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M"},
 "confidence":0.6,"review":{"status":"yellow","reason":"VLM 이 만든 설명이다 — 원문이 아니다"},"parent_id":"block-0016"}
```

| 필드 | 필수 | 규칙 |
|---|---|---|
| `block_id` | ✅ | `block-0001` 부터. 문서 안에서 유일 |
| `type` | ✅ | `heading` · `paragraph` · `table` · `figure` · `chart` · `caption` · `header` · `footer` · `page_number` |
| `text` · `page` · `bbox` | ✅ | `bbox` 는 `[x0, y0, x1, y1]`, 좌표계는 `document.pages.bbox_space` (PDF 는 좌상단 원점 point) |
| `epistemic_status` | ✅ | `extracted`(원문에서 읽음) · `generated`(모델이 만듦) — **LLM 출력은 반드시 `generated`** |
| `source.parser` · `source.model` | ✅ | 무엇으로 만들었나. LLM 이면 모델 태그 그대로 |
| `confidence` · `review` | ✅ | `review.status` 는 green(≥0.85) · yellow(≥0.5) · red, 아니면 `reason` |
| `parent_id` | | 캡션 → 그림처럼 딸린 블록 |
| `level` | | heading 의 깊이 |

### 5.3 `validation_report.json` · `plan.json` · `구성명세.json`

- `validation_report.json` — `thresholds` · `totals{blocks, green, yellow, red}` · `items[]{block_id, status, reason, confidence, locator{kind:"page_bbox", page, bbox}}`. `derived_from: "blocks.jsonl"`.
- `plan.json` — `input{file, format, bytes, page_count, encrypted}` · `structure{strategy, fallbacks}` · `parameters` · `units[]{page, mode, reason, tasks}`.
- `구성명세.json` — `processing{pipeline_version, started_at, ended_at, parameters, models[], warnings[], routing[]}` ·
  `files[]{name, role, authoritative, sha256, bytes}` (자기 자신은 `sha256`·`bytes` 가 `null`).
  **`processing.models` 에 LLM 태그를 적는다** — 계보 `steps[].models` 와 같은 값.

---

## 6. LLM 서빙 사용 (ollama) — 선택

extractor 가 이미지 해석 · 캡션 · 요약에 LLM 을 쓰면 루트 compose 의 `ollama` (프로파일 `llm`,
[`infra/README.md`](../infra/README.md) 8절)를 부른다. 인증이 없고 사내망 전용이다.

| 항목 | 값 |
|---|---|
| 주소 | compose 안 `http://ollama:11434` · 밖 `http://10.240.1.10:11434` — extractor 설정 키로 받는다 (`ARDP_OLLAMA_URL`) |
| API | 네이티브 `POST /api/chat` (`images`: base64 배열) 또는 OpenAI 호환 `/v1/chat/completions` |
| VLM — 이미지 속 값 파싱 | `qwen3-vl:4b-instruct-q4_K_M` (`ARDP_OLLAMA_MODEL_VLM`) |
| 캡션 — 이미지 설명 | `hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M` (`ARDP_OLLAMA_MODEL_CAPTION`) |
| 모델 이름 | 요청의 `"model"` 은 `.env` 태그와 **같은 문자열** — 다르면 404 |
| 동시성 | 모델당 요청 1개 (`NUM_PARALLEL=1`) — 넘치면 ollama 가 줄 세운다 |

**이 서버(10.240.1.10, Xeon E5-2630 v3 · CPU 전용)에서 잰 값** — 2026-09-17, 640×300 표 이미지 1장:

| | qwen3-vl 4B | CapRL-3B |
|---|---|---|
| 모델 적재 (처음 한 번) | 8.9초 | 5.6초 |
| 프롬프트 처리 (이미지 약 1,060 토큰) | 24.9초 | 29.5초 |
| 생성 | 10~11 tok/s | 14 tok/s |
| **새 이미지 1장** | **약 31초** | **약 36초** |

- 그림 수 × 30~40초가 run 처리 시간에 그대로 더해진다. 큰 이미지(페이지 전체 스캔)는 이미지 토큰이
  수천이 되어 장당 수 분이 걸린다 — **잘라서 · 줄여서 보내고, 장 수 상한(`max_captions`)을 둔다.**
- LLM 호출 실패는 **문서 실패가 아니다** — 그 블록의 `review` 에 사유를 남기고 계속한다.
  (의도 분류 · 요약처럼 필수 산출물을 LLM 이 만든다면 그때는 실패로 본다 — **미정**, 로렌과 확정)
- CapRL 은 HF GGUF 라서 비전 모듈(mmproj)이 안 붙으면 **에러 없이 이미지를 무시한다.** 이 서버에서는
  `ollama show` 의 Capabilities 에 `vision` 이 있고, 표 값을 정확히 읽는 것까지 확인했다.

---

## 7. 환경변수 — extractor 컨테이너가 읽는 것

| 키 | 필수 | 예 | 설명 |
|---|---|---|---|
| `ARDP_EXTRACTOR_PORT` | | `8101` | 여는 포트 |
| `ARDP_EXTRACTOR_QUEUE_MAX` | | `8` | 대기열 길이 — 처리는 워커 하나가 순서대로. 차면 429 · health 503 |
| `ARDP_EXTRACTOR_ALLOW_LOCAL_PATHS` | | `false` | **샘플 전용** — true 면 컨테이너 안 절대경로 입출력을 받는다 |
| `ARDP_S3_ENDPOINT` | ✅ | `http://seaweedfs:8333` | S3 게이트웨이 |
| `ARDP_S3_ACCESS_KEY` · `ARDP_S3_SECRET_KEY` | ✅ | | |
| `ARDP_S3_REGION` | | `us-east-1` | |
| `ARDP_OLLAMA_URL` | LLM 쓸 때 | `http://ollama:11434` | 비어 있으면 LLM 을 부르지 않는다 |
| `ARDP_OLLAMA_MODEL_VLM` · `ARDP_OLLAMA_MODEL_CAPTION` | LLM 쓸 때 | §6 | 태그 |
| `ARDP_LOG_LEVEL` | | `INFO` | |

오케스트레이터 쪽은 `.env` 의 `ARDP_EXTRACTOR_URL=http://extractor:8101` 한 줄이 교체 지점이다.

---

## 8. 지켜야 할 것 · 하면 안 되는 것

- **202 뒤에 일한다.** 요청 처리 중 파싱을 끝까지 기다리지 않는다.
- **멱등** — 같은 `output_uri` 로 두 번 와도 안전하다 (덮어쓴다). 멱등 키는 없다, 자리가 곧 키다.
- `input_uri` 밖을 읽지 않고 `output_uri` 밖에 쓰지 않는다. 「그럴듯한 이전 결과」를 찾지 않는다.
- DB 를 열지 않는다. `callback_url` 의 `a` · `t` 를 만들거나 바꾸지 않는다.
- 모르는 요청 필드 · `parameters` 키는 무시한다.
- 컨테이너는 형제(ollama · S3)가 없어도 **뜬다** — 기동 시 연결을 시도하다 죽지 않는다.

---

## 9. 옛 납품 코드와의 차이 — 외주가 맞춰야 할 것

2026-09-17 까지 `backend/ardp-extractor` 에 있던 납품 코드(git `81929c8`, `src/pipeline/service/`)를
이 문서와 대조한 결과다. 그 코드는 같은 날 샘플 구현으로 교체됐다 — 외주 이미지가 오면 이 표로 확인한다.

| # | 항목 | 현재 코드 | 이 명세 |
|---|---|---|---|
| 1 | 입출력 주소 스킴 | `http(s)` 만 허용 — `s3://` 는 **400** (`app.py` `ALLOWED_SCHEMES`) | `s3://` (2026-09-03 결정) |
| 2 | S3 접근 | 없음 — filer 에 HTTP GET/PUT (`storage.py`) | boto3 등으로 `ARDP_S3_*` 직접 |
| 3 | 콜백 `status_msg` | `"model=PP-OCRv5-ko"` 문자열 | LINEAGE_INFO JSON (§4.2) |
| 4 | 실패 `status_msg` | `"ValueError: …"` 문자열 | `{error_code, error}` JSON 권장 |
| 5 | 산출물 이름 | `document.json` · `document.md` · `chunks.jsonl` · `validation.json` · `assets/` | §5 의 6종 (`extracted.md` · `blocks.jsonl` · `validation_report.json` · `plan.json` · `구성명세.json`) |
| 6 | `document.json` | DocumentResult 원본 | record_version 2.2 — `source.sha256` 필수 |
| 7 | LLM | 없음 (ONNX OCR 만) | 외주 샘플 산출물은 Qwen2.5-VL · Qwen3 사용 → ollama 태그로 (§6) |
| 8 | 콜백 추가 필드 | `model_version` | 허용 (받는 쪽이 무시). 계보에는 `steps[].models` 로 |

그대로 좋은 것: `/health` 의 `runs` · 큐가 차면 429/503 · 모르는 모듈 404 · 202 즉시 응답 · 4xx 콜백 재시도 안 함.

---

## 10. 확인하는 방법

```bash
# 루트 compose 로 기동 (ollama 는 make llm-up — 떠 있으면 캡션도 돈다)
docker compose --env-file .env up -d --build extractor
docker compose exec extractor python -m src doctor     # 설정 · S3 · ollama
docker compose exec extractor python -m src demo       # 동봉 PDF → 산출물 6종 (S3 · LLM 없이)

curl -s localhost:8101/health
curl -s localhost:8101/openapi.json | jq '.paths | keys'

# 계약 그대로 (s3://) — 202 가 오고, 콜백이 callback_url 로 간다
curl -s -X POST localhost:8101/main/execute -H 'content-type: application/json' -d '{
  "input_uri":  "s3://ardp/sample-test/job/0/3/run-sample/20260710_company_575054000.pdf",
  "output_uri": "s3://ardp/sample-test/job/0/4/run-sample/",
  "callback_url": "http://<콜백 받을 곳>/callback/run-sample?a=1&t=x",
  "parameters": { "max_captions": 1 } }'

# 샘플 전용 — 로컬 경로 (계약 밖. .env 에 ARDP_EXTRACTOR_ALLOW_LOCAL_PATHS=true, 그 폴더를 컨테이너에 마운트)
curl -s -X POST localhost:8101/main/execute -H 'content-type: application/json' -d '{
  "input_uri": "/path/to/dir/a.pdf", "output_uri": "/path/to/dir/sampleoutput/", "callback_url": "" }'
```

잡 전체로 붙여 보려면 Job 하나를 돌린 뒤 `python3 tools/lineage_check.py <job_id>` (`docs/running.md` §3).

**샘플로 확인한 것 (2026-09-17)** — 5쪽 PDF(543KB): 202 즉시 · 처리 20초(캡션 1장 포함, 모델이 이미
올라와 있을 때) · 산출물 6종 · 콜백 200 · `inputs[].sha256` == `document.source.sha256` == 외주 산출물의 값 ·
`s3://` 와 로컬 경로 둘 다. 404(모르는 모듈) · 400(`/` 없는 프리픽스)도 확인.

**잡 전체로 확인한 것 (Job 87, 2026-09-17)** — FTP 원천 → connector → **extractor 샘플** → domain-agent·packager(대역)
6단계가 전부 `COMPLETED`, 간선 `1→2→3→4→5→6`. 오케스트레이터가 콜백을 `outcome: completed` 로 받았고
계보 API(`/jobs/87/lineage/components/ardp-extractor`)의 `lineage_info` 에 outputs 6종 · steps(caption 모델 포함)가
풀려 나온다. connector `source_hash` == extractor `inputs[].sha256` == `document.source.sha256` (`sha256:f92dc4ee…`).

> 그 과정에서 찾은 connector 버그 — FTP 수집이 `TYPE I` 없이 `RETR` 해서 바이너리가 ASCII 모드로 깨졌다
> (LF → CRLF, 543,315B → 551,424B). Job 86 은 깨진 PDF 를 받아 블록 0개였다. `drivers/ftp.py` 에서 고쳤다.
> extractor 는 `source_hash` 를 받지 않아 스스로 대조할 수 없다. **connector `source_hash` 와 extractor
> `inputs[].sha256` 을 대조하는 자리(패키저 QA 또는 오케스트레이터 콜백 수신)가 있으면 이런 사고를 잡는다** — 미정.

---

## 11. 미정

| 항목 | 누구와 |
|---|---|
| `parameters` 키 확정 (§3.3) | 로렌 |
| LLM 이 만드는 필수 산출물(의도 · 요약) 실패 시 run 실패 여부 (§6) | 로렌 |
| 지원 형식별 `document.json` 차이 (xlsm · hwp — `pages` 가 없는 형식의 `bbox_space`) | 로렌 |
| 처리 시간 상한 — 오케스트레이터 `ARDP_EXECUTE_TIMEOUT_MINUTES`(120) 안에 드는가, CPU LLM 기준 | LIG · 로렌 |
| `chunks.jsonl` · 임베딩 — 컴포넌트 지도상 extractor 의 일(«파싱·청크·임베딩»)인데 외주 산출물에 없다 | LIG · 로렌 |
