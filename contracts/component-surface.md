# 컴포넌트가 «반드시» 열어야 하는 표면 — extractor · domain-context · packager 공통

오케스트레이터가 일을 보내고, app-api 가 Swagger(`/docs`)에 탭으로 싣고 `/api/v1/<prefix>/*` 로
중계하기 위해 컴포넌트 하나가 제공해야 하는 것의 «전부»다. 여기 적힌 것은 코드가 실제로
검사하는 것이다 — 근거 파일을 줄마다 적었다. 정본은 `contracts/interface.md` §2.2 이고,
이 문서는 그것을 «구현자 체크리스트»로 편 것이다.

## 0. 한눈에

| # | 표면 | 누가 부르나 | 없으면 |
|---|---|---|---|
| 1 | HTTP 로 닿는 주소 하나 (`ARDP_<NAME>_URL`) | 오케스트레이터 · app-api | 아무 일도 안 감 |
| 2 | `GET /health` → **200** | 오케스트레이터 (보내기 «전» 매번) | run 이 `REQUESTED` 에서 영영 안 잡힘 («health 에 안 닿음») |
| 3 | `POST /{module}/execute` → **202** `{accepted: true, component_version}` | 오케스트레이터 | 계약 위반으로 그 배치 중단 |
| 4 | 끝나면 `POST {callback_url}` `{status, status_msg, output_uri, component_version}` | 컴포넌트 → 오케스트레이터 | 타임아웃(`ARDP_EXECUTE_TIMEOUT_MINUTES`, 기본 120)까지 매달렸다 스윕이 재제출 |
| 5 | 산출물을 S3 `output_uri` 밑에 직접 쓴다 (`ARDP_S3_*`) | 컴포넌트 | 콜백의 `output_uri` 가 자리 밖 → 422 |
| 6 | `GET /openapi.json` → **200** JSON, `paths` 객체 포함 | app-api Swagger 취합 | `/docs` 탭이 503 «불러올 수 없습니다» (중계는 됨) |

## 1. 주소

- 컴포넌트는 **포트 하나**로 HTTP 를 연다. 주소는 루트 `.env` 의 `ARDP_<NAME>_URL` 하나다
  (`ARDP_EXTRACTOR_URL=http://stub:9101` · `ARDP_PACKAGER_URL=http://packager:8104`). compose 안이면
  서비스 이름, 밖이면 IP 다. 컴포넌트는 자기 주소를 모른다 — 부르는 쪽이 안다.
- 인증 없음(사내망 전제). `job_id` · `run_id` · `component_id` 는 **본문에 없다** — 신원은
  `callback_url` 과 `output_uri` 의 모양에 들어 있다 (§3).
- app-api 는 `/api/v1/<prefix>/{rest}` 를 GET·POST·PUT·PATCH·DELETE 그대로 중계한다
  (`backend/ardp-app-api/src/gateway/router.py`). 헤더·본문은 그대로 넘어가고
  `content-length` · `content-encoding` 은 다시 계산된다. 타임아웃 `ARDP_OUTSOURCED_TIMEOUT_S`(60).

## 2. `GET /health` — 「받을 수 있는가」

근거: `backend/ardp-app-orchestrator/src/adapters/component.py` `health()` · `HealthReport`.

```
200  { "status": "ok", "component": "ardp-extractor", "component_version": "0.5.3",
       "runs": ["main"] }            ← runs 는 선택
503  { "status": "starting", ... }   ← 떠 있으나 지금은 못 받는다 (큐 가득 · 기동 중)
```

- **200 만 «받을 수 있다»다.** 그 밖의 코드(503 · 429 · 5xx)와 연결 실패는 전부 «지금은 없다»로
  보고 그 배치를 다음 주기로 미룬다. 실패로 세지 않는다.
- `status` · `component` · `component_version` 세 키를 싣는다. `component_version` 은 오케스트레이터가
  `orc_component.version` 에 적는다 — 「어느 코드가 떠 있나」의 정본.
- `runs` 는 선택 필드. 실으면 오케스트레이터가 배포 «전»에 「표가 가리키는 모듈을 실제로 여는가」를
  대조한다(`opens()`). 안 실으면 검사를 건너뛰고, 틀린 표는 실행 시점 404 로 드러난다.
- 「잘 지내는가」가 아니다 — 뒤쪽 의존(S3 · 모델)의 건강을 모아 보여주지 않는다.

## 3. `POST /{module}/execute` — 「받았다」

근거: `contracts/interface.md` §2.2 · `component.py` `execute()` · `adapters/protocol.py`.

`{module}` 은 표(`stages/table.py` `PIPELINE`)의 `module_nm` 이다: extractor 는 `main`, domain-context-semantic 은
`semantic_analysis`, domain-context-relation 은 `relation_analysis`, packager 는 `bundling` · `publishing`.

요청 본문 — **네 필드는 모든 컴포넌트가 공통으로 받는다.** 모르는 필드는 무시한다 (거절하지 않는다).

| 필드 | 뜻 | 모양 |
|---|---|---|
| `input_uri` | 읽을 것 | 1-file 단계: `s3://ardp/job/{job}/{component}/{run}/2146252.pdf` (앞 run 의 대표 산출물 «하나»). n-file 단계: `s3://ardp/job/{job}/` (Job 전체 — 무엇을 읽을지는 컴포넌트가 정한다) |
| `output_uri` | 쓸 자리 | `s3://ardp/job/{job}/{component}/{run}/` — **슬래시로 끝나는 프리픽스.** 파일 이름은 컴포넌트가 정한다. 재시도해도 같은 자리라 덮어써도 된다 |
| `callback_url` | 끝나면 부를 곳 | `http://orchestrator-api:3071/callback/{run_id}?a={attempt_seq}&t={token}` — **쿼리까지 받은 그대로.** `a` · `t` 를 해석하지 않는다 |
| `parameters` | Job 의 실행 옵션 | 객체. 사용자가 고른 값 그대로(`destination_connection_id` · `domain_code` …). 해석은 컴포넌트가 |

응답 — **202 만 «받았다»다.**

| 코드 | 뜻 | 오케스트레이터의 처리 |
|---|---|---|
| **202** `{ "accepted": true, "component_version": "…" }` | 받았다. 처리는 뒤에서 | run → `RUNNING`, 콜백을 기다린다 |
| 429 (+`Retry-After`) | 지금은 바쁘다 — 백프레셔 | 실패로 안 센다. 다음 주기에 다시 |
| 503 | 떠 있으나 못 받는다 | 429 와 같다 |
| 404 | 모르는 `{module}` | 표가 틀린 것 — 시끄럽게 드러난다 |
| 200 | ⚠️ 계약 위반 — 「기다렸다」는 뜻 | 배치 중단. 실행 슬롯이 묶이므로 절대 동기로 처리하지 않는다 |
| 202 인데 `accepted: false` | ⚠️ 모순 | 배치 중단 |

- 응답 뒤에 일한다. 오케스트레이터의 슬롯은 202 를 받는 순간 풀린다.
- 산출물은 **S3 에 직접** 쓴다. `ARDP_S3_ENDPOINT` · `ARDP_S3_BUCKET` · `ARDP_S3_ACCESS_KEY` ·
  `ARDP_S3_SECRET_KEY` · `ARDP_S3_REGION` 을 환경으로 받는다. 오케스트레이터 메모리를 지나가지 않는다.
- `input_uri` 에 적힌 것만 읽는다. 저장소를 뒤져 「그럴듯한 이전 결과」를 찾으면 계보가 추정이 된다.

## 4. 콜백 — 「끝났다」

근거: `orchestrator/src/api.py` `POST /callback/{run_id}` (OR-IF-001) · `protocol.py` `CallbackResult`.

```
POST {callback_url}   (받은 그대로)
{ "status": "COMPLETED" | "FAILED",
  "status_msg": "<LINEAGE_INFO 또는 실패 사유>",
  "output_uri": "s3://ardp/job/{job}/{component}/{run}/document.json",
  "component_version": "0.5.3" }
```

| 규칙 | 어기면 |
|---|---|
| `status` 는 **`COMPLETED` · `FAILED` 둘뿐** (대문자) | 422 |
| `COMPLETED` 면 `output_uri` 필수, 그리고 **우리가 준 `output_uri` «밑»** 이어야 한다 | 422 (`우리가 준 자리 밖`) |
| `output_uri` 는 대표 산출물 «하나»의 주소. 나머지는 프리픽스 밑에 있으면 된다 | — |
| `component_version` 을 싣는다 — run 의 `component_version` 에 남고 팩의 `execution` 에 들어간다 | `null` 로 남는다 (거절은 안 함) |
| `status_msg` 는 성공이면 **§4.1 LINEAGE_INFO JSON** — 산출 파일 위치 · 크기 · 해시 · 입력 · 과정 | JSON 이 아니면 문자열로만 보관, 컴포넌트 안 계보가 끊긴다 |
| 콜백 응답 200 `{ok:true}` 또는 200 `{ok:true, outcome:"already"}`(옛 시도의 늦은 콜백) 면 **멈춘다** | — |
| 콜백 응답 4xx 면 **재시도하지 않는다** (요청이 틀린 것). 5xx 면 재시도 | — |

### 4.1 `status_msg` = LINEAGE_INFO — **성공 콜백의 필수 규격**

`status_msg` 는 문자열이지만, **성공(`COMPLETED`)이면 아래 모양의 JSON 객체를 직렬화한 문자열**이다.
산출물이 «어디에 · 얼마나 · 무엇으로부터 · 어떤 과정으로» 만들어졌는지를 컴포넌트가 스스로 적는다.
오케스트레이터는 그대로 보관하고(`orc_run.status_msg`), 계보 API 가 `lineage_info` 로 풀어 화면에
싣고, 패키저가 팩의 `modules/<component>/<module>/<run_id>.json` 에 `files · inputs · steps` 로 옮기고
QA 로 대조한다. 실패(`FAILED`)면 사유 문자열이어도 된다.

```json
{
  "outputs": [                                   ← 이 run 이 «놓은» 파일 전부 (필수)
    { "uri": "s3://ardp/job/81/4/<run>/document.json",
      "name": "document.json",                   ← output_uri 프리픽스 밑의 상대 이름
      "bytes": 45120,
      "sha256": "sha256:9f2c…",                  ← 내용 해시. 접두사 sha256: 권장
      "role": "primary" },                       ← primary | artifact | report | spec | log
    { "uri": "…/blocks.jsonl", "name": "blocks.jsonl", "bytes": 310204, "sha256": "sha256:…", "role": "artifact" },
    { "uri": "…/구성명세.json", "name": "구성명세.json", "bytes": 2210, "sha256": "sha256:…", "role": "spec" }
  ],
  "inputs": [                                    ← 실제로 «읽은» 것 (필수)
    { "uri": "s3://ardp/job/81/3/<run>/a.docx", "bytes": 3798, "sha256": "sha256:8ace…" }
  ],
  "steps": [                                     ← 컴포넌트 «안»에서 거친 과정, 순서대로 (필수)
    { "name": "convert",  "tool": "libreoffice/7.6.4",
      "started_at": "2026-09-16T01:02:03+00:00", "ended_at": "2026-09-16T01:02:09+00:00",
      "inputs": ["a.docx"], "outputs": ["converted.pdf"] },
    { "name": "parse",    "tool": "ardp-extractor/extract-0.5.3", "models": ["qwen2.5-7b"],
      "parameters": { "intent_prompt_sha256": "…" },
      "started_at": "…", "ended_at": "…",
      "inputs": ["converted.pdf"], "outputs": ["document.json", "blocks.jsonl"] },
    { "name": "validate", "tool": "ardp-extractor/extract-0.5.3",
      "inputs": ["document.json", "blocks.jsonl"], "outputs": ["validation_report.json"] }
  ],
  "source_hash": "sha256:8ace…",                 ← 1단계(커넥터)만. 옮긴 원본 바이트의 해시 — 팩 provenance 의 뿌리
  "size_bytes": 3798,                            ← 1단계(커넥터)만
  "stub": true                                   ← 대역이면 true. 진짜는 안 적는다
}
```

| 키 | 필수 | 규칙 |
|---|---|---|
| `outputs[]` | ✅ | `output_uri` 프리픽스 밑에 실제로 쓴 파일 **전부**. `uri` 는 절대 S3 주소, `name` 은 프리픽스 밑 상대 이름. `sha256` 은 내용 해시 — 패키저가 다시 재서 다르면 `qa.mismatch`, 적었는데 없으면 `qa.missing` 에 남는다 |
| `outputs[].role` | ✅ | `primary`(대표 — 다음 단계의 `input_uri` 가 되는 것, **정확히 하나**) · `artifact` · `report` · `spec`(구성명세) · `log` |
| `inputs[]` | ✅ | 실제로 읽은 것. `input_uri` 와 그 밑에서 읽은 파일. 해시를 알면 적는다 — 앞 run 의 `outputs[].sha256` 과 같아야 두 run 이 이어진다 |
| `steps[]` | ✅ | 컴포넌트 안의 과정. `name` · `tool`(이름/버전) 필수, `inputs` · `outputs` 는 이 run 의 파일 이름(상대). `models` · `parameters` · 시각은 있으면 적는다. **추정 금지 — 실제로 돈 것만** |
| `source_hash` · `size_bytes` | 1단계만 | 커넥터가 옮긴 원본의 해시 · 크기. `document.json` 의 `source.sha256` 과 같아야 한다 |
| `stub` | 대역만 | `true`. 팩의 `index.stubbed` 와 실행 기록에 그대로 드러난다 |

- 콜백 최상위 `output_uri` 는 **`outputs` 중 `role: primary` 의 `uri` 와 같은 값**이다. 둘을 따로 두는
  이유: 오케스트레이터는 `status_msg` 를 해석하지 않고 최상위 `output_uri` 로만 다음 run 을 연다.
- 모르는 키는 그대로 보관된다 — 컴포넌트 고유 정보(`sample` · `note` …)를 더 실어도 된다.
- JSON 이 아니면 계보 API 의 `lineage_info` 는 `null` 이고, 팩의 모듈 기록에 `steps` · `inputs` 가 비며
  QA 는 S3 에 실제로 놓인 파일만으로 돈다. 즉 «있으면 더 정확, 없어도 안 죽는다» — 하지만
  **리니지가 컴포넌트 안까지 이어지려면 반드시 실어야 한다.**
- 지금 이 모양대로 내는 것: 커넥터(`source_hash` · `size_bytes`), 대역(`tools/fake_processor.py`).

## 5. `GET /openapi.json` — Swagger 탭

근거: `backend/ardp-app-api/src/swagger.py` `SwaggerSpecs._fetch` · `gateway/config.py`.

- app-api 는 `{ARDP_<NAME>_URL}/openapi.json` 을 **1.5 초**(`ARDP_COMPONENT_SPEC_TIMEOUT_S`) 안에 200 으로
  받아야 하고, 본문은 JSON 객체이며 `paths` 가 객체여야 한다. 아니면 그 탭은 503 이고 60 초
  (`ARDP_COMPONENT_SPEC_CACHE_TTL_S`) 뒤 다시 시도한다. **중계 자체는 영향 없다.**
- `servers` 는 app-api 가 `/api/v1/<prefix>` 로 덮어쓴다 — 컴포넌트가 적은 값은 버려진다.
- FastAPI 면 공짜다. 다른 스택이면 손으로 적어도 된다 — 대역이 그렇게 한다
  (`tools/fake_processor.py` `_openapi()`). 제목에 무엇이 서 있는지(진짜 · 대역) 적는다.
- 탭에 실리려면 app-api 의 중계 표(`gateway/config.py` `_COMPONENT_FIELDS`)에 한 줄과 `.env` 의
  `ARDP_<NAME>_PREFIX` 가 있어야 한다. 지금: connector · governance · packager · extractor ·
  domain-context-semantic · domain-context-relation · orchestrator.

## 6. 하지 않아도 되는 것 · 하면 안 되는 것

- DB 를 열지 않는다. `orc_*` · `con_*` 테이블을 읽지 않는다. 계보가 필요하면 `GET /jobs/{job_id}/lineage/…`
  (OR-IF-014) 를 HTTP 로 읽는다.
- 예외는 `ardp-packager` 다. 봉인 대상이 수만 건이라 계보 API 의 상한을 넘으므로 `ardp.orc_job` ·
  `orc_run` · `orc_component_module` · `orc_component` · `orc_run_edge` 를, 발행할 때는 `orc_job_connection` 을 읽기 전용으로 직접 조회한다
  (`docs/superpowers/specs/2026-10-13-packager-bundling-design.md` §3). 읽는 컬럼은
  `backend/ardp-packager/src/db.py` 의 `REQUIRED_COLUMNS` 이고, 패키저 `doctor` 가 그 존재를 확인한다.
- `callback_url` 의 `a` · `t` 를 만들거나 바꾸지 않는다. 경로의 마지막 세그먼트가 `run_id` 라는 것만 안다.
- `input_uri` 밖을 읽지 않는다. `output_uri` 밖에 쓰지 않는다.
- 같은 `output_uri` 로 두 번 와도 안전해야 한다 — 스윕이 재제출한다. 멱등키는 없다, 자리가 곧 키다.

## 7. 지금 어떻게 확인하나

```bash
curl -s $URL/health                       # 200 · runs 에 표의 모듈이 있는가
curl -s $URL/openapi.json | jq .paths     # /health · /{module}/execute 가 보이는가
curl -s -X POST $URL/main/execute -H 'content-type: application/json' -d '{
  "input_uri":"s3://ardp/job/1/3/<run>/a.docx","output_uri":"s3://ardp/job/1/4/<run>/",
  "callback_url":"http://orchestrator-api:3071/callback/<run>?a=1&t=x","parameters":{}}'
                                          # 202 {accepted:true, component_version}
```
끝까지 붙는지는 Job 하나를 돌리고 `python3 tools/lineage_check.py <job_id>` — 그 컴포넌트 단계가
`COMPLETED` 이고 `component_version` 이 찍혀 있으면 계약을 지킨 것이다 (`docs/running.md` §3).
