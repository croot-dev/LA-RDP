# `ardp-app-orchestrator` — 작업계획서

> **작업지시서** — 아직 없다 (화면 ID 뿌리가 없다 · 아래 「작업 ID 를 못 붙인 이유」)
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) §2.2 · §7
> **결과** — [`result.md`](result.md)
>
> ⚠️ **아래 `DAGT-01`~`05` 는 «제출 + 벌크 폴링» 계약 위에서 세운 계획이다.**
> 2026-08-25 에 계약이 **`execute` + 콜백**으로 바뀌었다.
> **지우지 않는다** — 무엇이 왜 바뀌었는지가 diff 로 보여야 한다.
> **지금 실행하는 계획은 맨 아래 [「개정 r3」](#개정-r3--관리-id-3개를-계약대로-2026-08-26) 다.**

**목표는 하나다 — Dagster 의 파이프라인 기능(잡 · 센서 · 스케줄 · 재시도 · 백필 ·
GraphQL 조작면)을 지금 아키텍처 «위에» 배선으로만 얹는다.**
`stages/` 와 `adapters/` 는 한 줄도 고치지 않는다. 고쳐야 한다면 그것은 배선이
아니라 설계가 바뀐 것이고, 그때는 이 계획서가 아니라 ADR 을 고친다.

---

## 지금 서 있는 자리

| | 있는 것 | 없는 것 |
|---|---|---|
| 전이 로직 | `stages/table.py`(표 6줄) · `stages/runner.py`(선점 프로토콜) | 단계별 `work` — 「파일 하나로 무엇을 하는가」 |
| 바깥 | `adapters/component.py`(HTTP) · `adapters/transitions.py`(SQL) | — |
| 배선 | `definitions.py` — **executor 선언뿐** | 잡 · 센서 · 스케줄 (drift O-1) |
| 저장소 | `transitions.py` 가 `ardp.pipeline_file` 을 쓴다 | **그 테이블의 DDL** (drift O-12) |
| 조작면 | — | GraphQL 로 부르는 손잡이 |

`make ui` → Dagster 는 뜨고 잡 목록이 비어 있다. **그것이 지금의 정상 상태다.**
`tools/dagsterctl.py ls` 가 그 사실을 그대로 보여준다.

---

## 작업 ID 를 못 붙인 이유

작업 ID 규칙은 `화면 ID + 컴포넌트 + 순번`인데(`ARDP-CN-001-001-CONN-01`),
**이 컴포넌트를 직접 부르는 화면이 화면설계서에 없다.** 화면의 Job 생성·조회는
`ardp-app-api` 가 중계하기로 되어 있고, 그 중계 대상 API 가 아직 없다.

그래서 이 계획서는 임시로 `DAGT-01`… 을 쓴다. **접두사를 지어내지 않는다** —
지어내면 그것이 화면 ID 인 척하게 되고, 다음 사람이 화면설계서에서 그것을 찾다가
없다는 것을 알게 된다. 뿌리를 정하는 것은 회의 안건이다.

> **r3 부터는 `OR-*` 를 쓴다** (2026-08-26). `interface.md` §3 이 제목 형식을
> 고정했고 IF-ID 접두사(`OR-IF-*`)와 맞췄다. `DAGT-*` 는 그대로 둔다.

---

## 순서 — 왜 이 순서인가

```
DAGT-01  schema/           ←  없으면 배선을 켜는 순간 첫 SQL 에서 죽는다
DAGT-02  stages/external.py    제출 · 폴링 work (엔진을 모른다)
DAGT-03  stages/discover.py    job_file → pipeline_file 등록
DAGT-04  definitions.py        배선 — op 6 · job 6 · 센서 2
DAGT-05  tools/dagsterctl.py   GraphQL 조작면            ← **먼저 냈다**
```

`DAGT-05` 를 앞당긴 이유는 **그것만 앞의 넷에 의존하지 않기** 때문이다. 배선이
비어 있어도 「무엇이 로드됐는가」를 물을 수 있고, 배선이 생기는 순간 같은 손잡이로
바로 돌릴 수 있다. 조작면을 마지막에 만들면 배선을 만드는 내내 UI 를 손으로 눌러야 한다.

---

## DAGT-01 · `schema/` — 소유한 네 테이블의 DDL

## DAGT-02 · `stages/external.py` — 제출과 폴링

## DAGT-03 · `stages/discover.py` — 등록

## DAGT-04 · `definitions.py` — 배선

> 🔴 **위 넷의 본문이 2026-08-26 에 유실됐다.**
> `cat >>` 로 r3 를 덧붙이려던 명령이 append 가 아니라 파일 앞쪽에 덮어썼다.
> 이 파일은 git 에 없던(untracked) 상태라 되돌릴 사본이 없다.
>
> **제목과 순서는 위 「순서」 절이 그대로 갖고 있고, 넷이 «실제로 어떻게 됐는지»는
> [`result.md`](result.md) 의 `DAGT-*` 항목이 정본이다** — 계획서가 아니라 결과서가
> 그 답을 갖는 구조라, 잃은 것은 「그때 어떻게 하려 했는가」의 서술이다.
>
> **지어내서 채우지 않는다.** 없는 것을 있는 척하면 다음 사람이 그것을 근거로 읽는다.
> 복원이 필요하면 회의에서 정한다 ([result.md O-19](result.md)).

아래는 `DAGT-04` 표의 **살아남은 뒷부분**이다 (첫 행이 잘려 있다).

| 정한 것 | 왜 |
|---|---|
| `pool=` 은 담당 컴포넌트 이름 | 풀 미지정 단위는 동시성 상한 «밖에서» 돈다 |
| `config_schema` · `RunConfig` 를 쓰지 않는다 | 설정의 소스는 루트 `.env` 하나다 (규칙 2). Dagster 설정과 섞으면 진실이 둘이 된다 |
| 센서 둘 — 대기열 센서 · 폴링 센서 | 자동 구체화(`AutomationCondition`)를 쓰지 않는 이유와 같다 — 비용이 조용히 새는 지점은 명시적으로 켠다 |
| 센서 기본값 `STOPPED` | `dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되지 않게 한다. **켜는 것은 `dagsterctl sensor on`** — 그것이 GraphQL 조작면의 첫 사용처다 (O-7 은 이 결정으로 닫힌다) |
| 훅(`@success_hook`)을 쓰지 않는다 | 알림을 훅으로 보내면 오케스트레이터가 통신 채널을 알게 된다 |

**Dagster 에서 «실제로» 얻는 것** — 아래가 이 작업의 값이다.

| 기능 | 어디에 쓰나 |
|---|---|
| 잡 · 런 이력 | 「어느 런이 이 전이를 했나」가 `pipeline_file_event.dagster_run_ref` 로 남는다 (계보의 정본은 여전히 DB) |
| 센서 | 상태별 대기열이 비지 않았을 때만 런을 띄운다 — 빈 폴링이 사라진다 |
| 풀 / 동시성 | `per_connection` 단계가 소스 세션 상한을 넘지 않게 한다 |
| 재시도 · 백필 | 런 단위 재실행. **파일 단위 재시도는 우리 것이다**(`attempt_count`) — 두 겹을 섞지 않는다 |
| GraphQL | 아래 |

## DAGT-05 · `tools/dagsterctl.py` — GraphQL 조작면 ✅ 이번에 냈다

```bash
python tools/dagsterctl.py ls                 # 로케이션 · 잡 · 센서 · 스케줄
python tools/dagsterctl.py run extract_submit  # → runId
python tools/dagsterctl.py runs --limit 20
python tools/dagsterctl.py status <runId>
python tools/dagsterctl.py cancel <runId>
python tools/dagsterctl.py sensor on poll_sensor
python tools/dagsterctl.py probe               # 이 서버가 실제로 받는 인자 이름
python tools/dagsterctl.py raw q.graphql       # 임의 쿼리
```

| 하고 싶은 것 | GraphQL |
|---|---|
| 무엇이 로드됐나 | `repositoriesOrError { … nodes { location { name } jobs { name } sensors { name sensorState { status } } } }` |
| 잡 실행 | `launchRun(executionParams: { selector: { repositoryLocationName, repositoryName, jobName }, mode: "default", runConfigData: {} })` |
| 런 조회 | `runsOrError(limit:) { … on Runs { results { runId status jobName } } }` |
| 런 중단 | `terminateRun(runId:)` |
| 센서 on/off | `startSensor(sensorSelector:)` · `stopSensor(…)` — **인자가 버전마다 다르다** |

**정한 것 셋**

1. **`backend/` 밖에 둔다.** 조작면은 엔진을 안다 — 규칙 3 은 「엔진을 아는 곳은
   배선뿐」이고 `test_03` 은 `backend/` 안을 검사한다. 안으로 들어오는 순간 그 규칙이
   문장으로만 남는다.
2. **`ardp-app-api` 는 GraphQL 을 부르지 않는다.** 화면이 Job 을 만들고 보는 길은
   `/jobs/definitions/*`(O-4)이고, 그 뒤에서 오케스트레이터가 자기 배선을 켠다.
   중계를 GraphQL 로 바꾸면 dagster 가 API 계층으로 새고, 엔진 교체가 「배선 다시 쓰기」가
   아니라 「API 다시 쓰기」가 된다.
3. **표준 라이브러리만 쓴다.** `dagster_graphql` 클라이언트를 쓰면 운영 손잡이가
   「어느 venv 에 dagster 가 깔렸는가」에 묶인다. 그리고 `stopSensor` 처럼 버전에 따라
   인자가 달라지는 것은 **introspection 으로 서버에 직접 묻는다** — 추측해서 한쪽만
   적어 두면 업그레이드 날 조용히 깨진다.

---

## 회의 안건 — **코드 전에 정해야 하는 것**

### ① `ingest` 는 동기인가 비동기인가

| | |
|---|---|
| **계약은** | §2.2 — 모든 컴포넌트가 `POST /jobs` → `job_ref` → `POST /jobs/status`. **비동기다** |
| **상태표는** | `ingest: DISCOVERED → INGESTED` 한 걸음. `INGEST_SUBMITTED` 가 **없다**. `consumes_budget=False`(in-flight 예산을 안 쓴다) · `per_connection=True`(소스 세션 상한) 는 **동기**를 가리킨다 |
| **고르면** | (가) 동기 — `submit` 뒤 같은 런에서 짧게 폴링. 구현이 작고 상태가 안 늘지만 **런 슬롯을 점유한다** (대용량 파일 하나가 그 런의 나머지를 막는다) · (나) 비동기 — `INGEST_SUBMITTED` 를 신설. 상태 하나·단계 하나가 늘고 DDL·전이표·테스트가 같이 는다 |
| **이 계획서의 가정** | 없다. **정해질 때까지 `ingest` 의 work 를 쓰지 않는다** — 지어서 넣으면 그것이 계약이 된다 |

### ② 폴링 페이로드가 계약과 다르다

| | 계약 §2.2 | 코드 (`adapters/component.py`) |
|---|---|---|
| 요청 | `{"job_refs": [...]}` | `{"job_ids": [...]}` |
| 응답 | `{"runs": [...]}` | `{"jobs": [...]}` |
| 상태값 | `SUBMITTED` · `RUNNING` · `DONE` · `FAILED` | `running` · `succeeded` · `failed` |

**외주가 붙기 전에 한쪽으로 맞춰야 한다.** 붙은 뒤에 고치면 그때는 우리 문제가
아니라 협상이 된다. 정본은 `interface.md` 이므로 코드가 따라가는 것이 기본값이지만,
`SUBMITTED` 가 응답 상태로 필요한지(제출 응답이 이미 그 사실을 말한다)는 같이 본다.
→ result.md **O-11**

### ③ `ARDP_ORCHESTRATOR_URL` 이 Dagster UI 를 가리킨다

`.env` 의 `ARDP_ORCHESTRATOR_URL=http://localhost:3070` 을 `ardp-app-api` 의 게이트웨이가
`/jobs/definitions/*` 의 중계 대상으로 쓴다. **Dagster 는 그 경로를 열지 않는다 — 지금 404 다.**
O-4 의 REST 표면이 서면 그 주소는 서로 다른 두 프로세스를 가리키게 되므로,
키를 둘로 가를지(`…_URL` · `…_UI_URL`) 지금 정한다.
→ result.md **O-10**

### ④ 남은 것

- 센서 기본값(O-7) — 이 계획서는 `STOPPED` + GraphQL 로 켜기로 제안한다
- `dagster/` 폴더 분할(O-8) — 지금은 비용 0 이지만 파일이 안 자랐다
- 작업 ID 뿌리 — 위 「작업 ID 를 못 붙인 이유」

---

## 무엇이 있으면 「됐다」인가

| 확인 | 방법 |
|---|---|
| 정의가 로드된다 | `python -m ardp.app.orchestrator doctor` → 잡 6개 · 센서 2개 |
| 규칙 3 이 살아 있다 | `make test-architecture` — `test_03` 초록, **`test_09` 의 검사 넷이 skip 이 아니라 초록** |
| 엔진 없이 돈다 | 배선을 걷고 `stages/runner.run_stage()` 를 그냥 부른다 |
| GraphQL 로 돈다 | `dagsterctl ls` → 잡 6개, `dagsterctl run extract_poll` → runId, `dagsterctl runs` 에 남는다 |
| 계보가 남는다 | 그 런 뒤 `pipeline_file_event` 에 `dagster_run_ref` 가 찍힌 행이 있다 |

---

# 개정 r2 — 컨테이너는 프로세서다 (2026-08-25)

> **근거** — ADR 0015(폐기됨) ·
> [`contracts/interface.md`](../../../contracts/interface.md) 0.5 (§2.2 · §7)
> **위 `DAGT-01`~`05` 를 고치지 않고 새 번호로 insert 한다.**

## 무엇이 뒤집혔나

| | r1 (0.4 계약) | **r2 (0.5 계약)** |
|---|---|---|
| 표면 | `POST /jobs` → `job_ref` · `POST /jobs/status` 벌크 | **`POST /execute` → 202** · 끝나면 컨테이너가 콜백 |
| 신원 | 컴포넌트가 발급한 `job_ref` | **우리가 발급한 `run_id`** — `callback_url` 경로에 실린다 |
| 끝을 아는 법 | 우리가 **묻는다** (폴링 센서) | 컨테이너가 **알린다** (콜백) |
| 유실 복구 | 다음 폴링 주기 | **타임아웃 스윕** — 되돌리면 제출 대기열이 된다 |
| 새 표면 | 없음 | **오케스트레이터가 HTTP 를 «연다»** (:3071) |
| 저장 | `pipeline_file.*_job_ref` 컬럼 | **`ardp.pipeline_run` 테이블** |

**r1 의 「`stages/`·`adapters/` 를 한 줄도 고치지 않는다」는 여기서 깨진다.**
그 문장은 「배선만 얹는다」는 뜻이었고, 지금은 **설계가 바뀌었다** — 그래서
계획서가 아니라 ADR 을 먼저 고쳤다(0015). 순서를 지킨 것이지 예외가 아니다.

## 순서

```
DAGT-06  schema/001_init.sql       ← 다섯 테이블. 없으면 첫 SQL 에서 죽는다
DAGT-07  adapters/protocol.py      계약을 파이썬으로
DAGT-08  adapters/component.py     execute() · poll() 삭제
DAGT-09  state.py                  PipelineRun · RunStatus
DAGT-10  adapters/transitions.py   open_run · settle_run · abort_run · expired_runs
DAGT-11  api.py (:3071)            콜백 수신          ← 여기서 이미 끝까지 돈다
DAGT-12  stages/table.py           extract_poll → extract_settle
DAGT-13  stages/external.py        submit_work · sweep_work   (+ uri.py 프리픽스)
DAGT-14  definitions.py            배선 — 대기열 센서 + 스윕 스케줄
```

`DAGT-11` 뒤에 `tools/fake_processor.py` 로 **한 바퀴가 돈다.** 배선(`DAGT-14`) 없이도
`stages/runner.run_stage()` 를 직접 불러 확인할 수 있어야 한다 — 그것이 규칙 3 의 실체다.

## DAGT-06 · `schema/001_init.sql` — 소유한 **다섯** 테이블

r1 의 `DAGT-01` 에 **`pipeline_run` 이 는다.** 나머지 넷의 근거는 그대로다.

```sql
CREATE TABLE ardp.pipeline_run (
    run_id            uuid PRIMARY KEY,
    job_id            bigint      NOT NULL,
    file_id           bigint      NOT NULL REFERENCES ardp.pipeline_file(file_id),
    component_id      text        NOT NULL,     -- CONN · EXTR · DAGT · GVNC · PACK
    step              text        NOT NULL,     -- extract · analyze …
    status            text        NOT NULL,     -- REQUESTED · RUNNING · COMPLETED · FAILED · ABORTED
    input_uri         text        NOT NULL,
    output_uri        text        NOT NULL,     -- «프리픽스». 우리가 정해 넘긴 자리
    callback_token    text        NOT NULL,
    attempt           int         NOT NULL DEFAULT 1,
    component_version text,
    model_version     text,
    error             text,
    requested_at      timestamptz NOT NULL DEFAULT now(),
    running_at        timestamptz,
    settled_at        timestamptz
);
CREATE INDEX ON ardp.pipeline_run (status, requested_at);           -- 스윕
CREATE UNIQUE INDEX ON ardp.pipeline_run (file_id, step)
    WHERE status IN ('REQUESTED','RUNNING');                        -- 중복 제출 금지
```

| 정한 것 | 왜 |
|---|---|
| **부분 유니크 인덱스가 중복 제출을 막는다** | 선점(`claimed_at`)이 실패해도 DB 가 마지막 방어선이 된다. 외주 비용이 2배가 되는 사고라 코드로만 막지 않는다 |
| `pipeline_file` 에 **`extract_job_ref`·`analyze_job_ref` 를 만들지 않는다** | 살아 있는 run 은 위 인덱스로 하나뿐이라 조회가 된다. 컬럼으로 두면 단계마다 두 개씩 늘고 재시도 이력이 덮인다 |
| `output_uri` 를 run 에 **적어 둔다** | 콜백이 돌려준 주소가 «우리가 준 자리 밑»인지 검사하려면 그때 준 값이 필요하다 |
| `attempt` 는 run 의 것, `attempt_count` 는 파일의 것 | 앞엣것은 기록, 뒤엣것은 격리 판정. 섞으면 「이 파일이 몇 번 죽었나」가 흐려진다 |

## DAGT-07 · `adapters/protocol.py` — 계약을 파이썬으로

| 없어지는 것 | 생기는 것 |
|---|---|
| `JobSubmission` · `JobTicket` · `JobReport` · `JobState` · `POLL_CHUNK_MAX` | `ExecuteRequest`(`input_uri`·`output_uri`·`callback_url`·`parameters`) · `ExecuteAccepted`(`component_version`) · `CallbackResult`(`success`·`output_uri`·`component_version`·`model_version`·`error`) |

- `__post_init__` 의 「`output_uri` 가 없으면 터진다」는 **유지한다** — 산출물 자리를
  우리가 정한다는 규칙의 마지막 방어선이다.
- `RunState` 를 여기 두지 않는다. 그것은 **우리 상태**라 `state.py` 의 것이다.
  계약에는 `success: bool` 하나뿐이다.

## DAGT-08 · `adapters/component.py` — `execute()`

- `submit()` → `execute(ExecuteRequest) -> ExecuteAccepted`. **202 가 아니면 `ContractViolation`** —
  200 을 주는 컴포넌트는 「기다렸다」는 뜻이고, 그러면 계약을 오해한 것이다.
- `poll()` **삭제.** `POLL_CHUNK_MAX` 도 같이.
- `health()` · `Transient` · `Overloaded` · `ComponentUnreachable` · `budget()` 는 **그대로.**
  429·503·연결거부의 분류가 이 파일이 지키는 것이고, 그것은 안 바뀌었다.

## DAGT-09 · `state.py`

`RunStatus` enum(5) · `PipelineRun` dataclass. `PipelineFile` 에서 `*_job_ref` 제거.
**`parse_or_none` 의 관대함은 유지** — 롤링 중 모르는 값에 죽지 않는다 (ADR 0011 §2).

## DAGT-10 · `adapters/transitions.py`

| 새 메서드 | 하는 일 |
|---|---|
| `open_run(file, step, component_id, input_uri, output_uri)` | run 행 INSERT + 파일 전이(`*_SUBMITTED`) + 이벤트 STARTED — **한 트랜잭션, 그리고 커밋.** 보내기 «전»이다 |
| `mark_running(run_id)` | 202 를 받은 뒤 |
| `settle_run(run_id, token, result)` | 조건부 UPDATE 2방 + 이벤트. 0행이면 **아무것도 안 하고 「이미 끝났다」를 돌려준다** |
| `abort_run(run_id, reason)` | 보상(제출 실패)과 스윕이 **같이 쓴다** |
| `expired_runs(timeout_minutes, limit)` | 만료 후보 |

기존 `claim`/`complete`/`touch`/`release`/`fail`/`record` 는 **그대로 쓴다.**

## DAGT-11 · `api.py` — 콜백 수신 (:3071)

- `POST /callback/{run_id}/{token}` · `GET /health` **둘뿐.**
- **`dagster` 를 import 하지 않는다** (`test_03` 의 `WIRING` 밖이다).
- 응답 코드가 컨테이너에게 지시다 — 200 / 404(모름·토큰불일치) / 422(프리픽스 밖) / 5xx.
  **이미 끝난 run 도 200** 이다. 4xx 로 만들면 컨테이너가 재시도한다.
- `[project.scripts]` 에 `ardp-app-orchestrator-callback`. `__main__.py` 에 `serve`.

## DAGT-12 · `stages/table.py`

`Stage` 에 `moved_by: str = "run"` 을 더하고, `extract_poll` → **`extract_settle`**
(`EXTRACT_SUBMITTED → EXTRACTED`, `moved_by="callback"`). 사슬은 그대로 유지된다 —
**그 스테이지의 «런»은 스윕만 한다.** 평소 전이는 콜백이 한다.

> 표에서 그 줄을 지우면 `conveyor()` 의 사슬이 끊기고(`test_03`), 「이 상태를 누가
> 옮기는가」의 답이 코드 어딘가로 숨는다. **자리는 남기고 «누가»만 바꾼다.**

## DAGT-13 · `stages/external.py` (+ `uri.py`)

| work | 하는 일 |
|---|---|
| `submit_work` | `uri.extract_prefix()` 로 자리를 정하고 → `open_run()`(커밋) → `client.execute()` → 202 면 `mark_running()`, `Transient` 면 `abort_run()` 후 되돌림 |
| `sweep_work` | `expired_runs()` → `abort_run()` + 파일 되돌림 + `attempt_count += 1` |

`uri.py` 에 `extract_prefix()` · `analyze_prefix()` 를 더한다 — 지금 빌더는 파일명을 요구하는데
`output_uri` 는 프리픽스다.

## DAGT-14 · `definitions.py` — 배선

r1 `DAGT-04` 의 결정(op 를 루프로 만들지 않는다 · `pool=` · `config_schema` 안 쓴다 ·
센서 기본 `STOPPED`)은 **그대로 승계**한다. 바뀌는 것은 둘.

- **폴링 센서가 없다.** 대신 **스윕 스케줄**(기본 10분)이 생긴다.
- 잡 개수가 준다 — `*_poll` 이 `*_settle`(스윕 전용)로 바뀐다.

## 회의 안건 — r1 에서 이어지는 것

| | 상태 |
|---|---|
| ① `ingest` 동기/비동기 | **답이 같아졌다** — 전부 `execute` + 콜백이다. 다만 connector 는 **우리 컴포넌트**라 굳이 콜백을 왕복할 이유가 있는지는 따로 본다 (`interface.md` §8) |
| ② 폴링 페이로드가 계약과 다르다 | **닫힌다** — 폴링이 없어졌다 (result.md O-11) |
| ③ `ARDP_ORCHESTRATOR_URL` 이 Dagster UI 를 가리킨다 | **닫힌다** — `ARDP_ORCHESTRATOR_URL`(UI) 과 `ARDP_ORCHESTRATOR_CALLBACK_URL`(:3071) 로 가른다 (result.md O-10) |
| ④ 작업 ID 뿌리 · `dagster/` 폴더 분할 | 그대로 열려 있다 |
| ⑤ **새로 — presigned 로 언제 좁히나** | 지금은 filer 의 맨 URL 이라 아는 사람은 누구나 읽고 쓴다. `interface.md` 회의 안건과 같은 항목 |

---

---

# 개정 r3 — 관리 ID 3개를 계약대로 (2026-08-26)

> **근거** — `contracts/interface.md` 가 565줄 → 189줄로, `docs/adr/` 가 14개 → 1개
> (`0003-orchestrator.md`)로 줄었다. 그 축소가 **주석이 아니라 키·경로·컬럼을** 바꿨다.
> **`DAGT-01`~`DAGT-20` 은 지우지 않는다** — 무엇이 왜 바뀌었는지가 diff 로 보여야 한다.

**작업 ID 접두사를 `DAGT-*` → `OR-*` 로 바꾼다.** `interface.md` §3 이 제목 형식을
`### <작업 ID> · <IF-ID> — <작업내용>` 으로 고정했고, IF-ID 접두사(`OR-IF-*`)와 맞춘다.

## 무엇이 뒤집혔나

| | r2 | **r3** |
|---|---|---|
| `component_id` 값 | `CONN` · `EXTR` · `DAGT` (축약 코드) | **컴포넌트 이름** — `ardp-connector` · `ardp-extractor` · `ardp-domainAgent` |
| 실행 요청 경로 | `POST /execute` | **`POST /{run}/execute`** — `run` = 컴포넌트가 여는 독립 모듈 |
| 묶음 표현 | `run_level` (StrEnum 3값) | **`run_type`** — 문자열. 값이 계속 늚. key 아님 |
| 콜백 주소 | `/callback/{run_id}/{token}` | **`/callback/{run_id}`** — 토큰 폐기 |
| 콜백 본문 | `…, model_version, error` | `…, **note**` → 계보의 `extra` |
| 요청 «전» | 바로 보냄 | **`/health` 를 보고 보냄** (ADR 0003) |
| Job 시작 | `plan_job()` 은 있는데 **부르는 자리 없음** | **`plan_jobs` 센서** |
| Job 종료 | 없음 — 영원히 `RUNNING` | **`settle_job()`** — run 이 전부 terminal 이면 `DONE` |
| 관측 | 없음 | **`status` 명령** — 살아 있는 run 수 · 단계별 대기열 |

**r2 의 「`run_id` 재료는 넷」이 다섯이 된다** — `run`(모듈)이 는다.
같은 컴포넌트의 다른 모듈은 다른 run 이어야 하기 때문이다.

## 순서

```
OR-21  state.py                  RunLevel→RunType · run 필드 · callback_token 삭제
OR-22  identity.py               재료 5개. callback_token() 삭제
OR-23  stages/table.py           component_id 를 이름으로 · Stage.run · Stage.run_type
OR-24  schema/002_*.sql          run · run_type 추가 · 옛 컬럼 NOT NULL 해제
OR-25  adapters/protocol.py      ExecuteAccepted.accepted · CallbackResult.note
OR-26  adapters/component.py     POST /{run}/execute · HealthReport
OR-27  adapters/transitions.py   note→extra · jobs_to_plan() · settle_job() · queue_depth()
OR-28  api.py                    POST /callback/{run_id} · settle_job 을 같은 트랜잭션에
OR-29  stages/external.py        제출 전 health · start_jobs()
OR-30  definitions.py            plan_jobs op·job·센서
OR-31  __main__.py               doctor 의 컴포넌트 항목 · status 명령
OR-32  README.md · pyproject      구조 설명
OR-33~37  검사                    단위·구조·fake_processor
```

## `OR-21` · `state.py` — `run_type` 은 축이 아니다

`RunLevel`(StrEnum) → `RunType`(문자열 상수 모음). **검증하지 않는다.**

| 정한 것 | 왜 |
|---|---|
| enum 을 그만둔다 | `to_run()` 이 `RunLevel(row[...])` 로 풀었고, 표에 없는 값 1개가 오케스트레이터 **전체**를 세웠다. 계약이 「등 다양한 값」이라고 적은 컬럼이다 |
| 상수는 남긴다 | 「지금 쓰는 값」을 코드에서 읽을 수 있어야 `demo` 가 보여줄 수 있다. **허용 목록이 아니다** |
| `PipelineRun.run` 신설 | 어느 모듈로 보냈는지 «행에» 남아야 재시도가 같은 모듈로 간다 |
| `callback_token` 삭제 | 콜백 주소에서 토큰 세그먼트가 사라졌다 |

## `OR-22` · `identity.py` — 재료가 다섯이 된다

```
run_id = uuid5(NS, f"{job_id}:{component_id}:{step}:{run}:{ordinal}")
```

`step`(우리 어휘)과 `run`(컴포넌트 모듈)을 **둘 다** 넣는다 —
`STAGES` 가 같은 `(component, run)` 을 두 단계에서 부르는 날 신원이 겹치면 안 된다.

## `OR-24` · `schema/002_run_is_the_call.sql`

**앞으로만 더한다.** 실제 `DROP` 은 003 에서.

| 하는 일 | 왜 |
|---|---|
| `run` · `run_type` 컬럼 추가 (기본값 있음) | 기존 행은 전부 전체 실행이었으므로 `main` · `1-file` 이 맞다 |
| `run_level` → `run_type` backfill 후 `DROP NOT NULL` | 롤링 중 구 버전이 INSERT 할 수 있다 |
| `callback_token` `DROP NOT NULL` + `SET DEFAULT ''` | 같은 이유. 새 코드는 이 컬럼을 안 쓴다 |
| `pipeline_run_job_status_idx` 신설 | `settle_job()` 이 `(job_id, status)` 로 「아직 열린 run 이 있나」를 본다 |

⚠️ **`component_id` 값이 바뀌므로 기존 run 의 `run_id` 와 산출물 경로가 무의미해진다.**
개발 DB 기준이라 이관하지 않는다. 운영 데이터가 생긴 뒤에는 이 마이그레이션을
그대로 쓰지 말 것 — 이관 스크립트가 따로 필요하다.

## `OR-26` · `adapters/component.py` — `HealthReport` 와 모듈 경로

- `execute(request, *, run)` → `POST /{run}/execute`
- **404 는 `Transient` 가 아니다** — 다시 보내도 같다. 우리 표가 틀린 것이므로 `ContractViolation`
- `health()` 가 `bool` 이 아니라 **`HealthReport` 를 돌려주거나 던진다.**
  `bool` 이면 호출부가 `if not ok: pass` 로 조용히 넘길 자리가 생긴다
- `HealthReport.runs` 는 **계약에 없는 선택 필드.** 없으면 `opens()` 가 `None`(=모른다)

## `OR-29` · `stages/external.py` — 제출 «전» health

ADR 0003: 「작업 요청 전 component 의 healty 체크를 하고 요청함」.

| 정한 것 | 왜 |
|---|---|
| **배치당 1회** | run 마다 부르면 500건에 500번이다 |
| 200 아니면 **아무것도 집지 않고** 돌아간다 | 집어서 되돌리는 것보다 싸다. `claimed=0` 으로 성적표에 남는다 |
| `runs` 가 표의 모듈을 안 열면 **시끄럽게 멈춘다** | 보내 봐야 전부 404 다. 조용히 넘기면 그 배치가 통째로 실패로 쌓인다 |
| `start_jobs()` 신설 | `plan_job()` 은 있었는데 **부르는 자리가 없어서** Job 을 만들어도 아무 일도 안 일어났다 |

## `OR-31` · `__main__.py` — `status` 와 컴포넌트 health

- `doctor` 가 단계마다 담당 컴포넌트에 **개별로** 닿아 본다
- **형제가 안 떠도 「설 수 있다」다** — 대전제(독립 가동). 회색으로 표시만 한다
- **빨강은 하나뿐** — 「떴는데 우리가 부를 모듈을 안 연다」. 그것만 우리 잘못이다
- `status` 신설 — 폴링이 없으므로 **「살아 있는 run 의 수」가 유일한 신호**다

## 회의 안건 — r2 에서 이어지는 것

| | 상태 |
|---|---|
| ① `ingest` 동기/비동기 | 그대로 열려 있다. connector 는 우리 컴포넌트인데 굳이 콜백을 왕복할 이유가 있는지 |
| ④ 작업 ID 뿌리 · `dagster/` 폴더 분할 | 그대로 열려 있다 |
| ⑤ presigned 로 언제 좁히나 | 그대로 열려 있다 |
| ⑥ **새로 — 콜백 토큰을 없앤 전제** | :3071 이 내부망 전용이어야 한다. 배포에서 그것을 «집행하는» 것이 없다 (result.md O-17) |
| ⑦ **새로 — `ardp-domainAgent` 표기** | ADR 0003 은 `ardp-domain-agent`, `interface.md` §1 은 `ardp-domainAgent`. 정본을 따랐으나 둘 중 하나를 지워야 한다 (result.md O-18) |
| ⑧ **새로 — `package` · `deliver` 배리어** | 지금은 컨베이어 끝 = Job 끝(`settle_job`). 배리어가 서면 그 자리가 `DONE` 이 아니라 `FINALIZING` 이 된다 |

---

---

# 개정 r4 — SDD 작업지시서 반영 (2026-08-26)

> **근거** — [`docs/guide/ardp-app-orchestrator-sdd.md`](../../guide/ardp-app-orchestrator-sdd.md)
> **결과** — [`result.md`](result.md) 의 같은 작업 ID
> **`DAGT-*` · `OR-2x` 는 지우지 않음.** 무엇이 왜 바뀌었는지가 diff 로 보여야 함
>
> ⚠️ r3 의 작업 ID 는 `OR-21`~`OR-37`, r4 는 **`OR-101`~`OR-210`**. 자릿수가 다름 —
> 겹치지 않게 SDD 가 세 자리로 올림

## 이번 회차 범위 — 착수 전 확정 (사용자 결정, 2026-08-26)

| 물음 | 정한 것 | 근거 |
|---|---|---|
| 어디까지 | **P0(`OR-101`~`106`) + P1(`OR-201`~`210`) 전부** | SDD §8 순서 그대로 |
| P2(`OR-301`~`306`) | **착수 안 함** | SDD §5 게이트 셋이 전부 거짓 — `ardp-governance` 가 아직 라이브러리(FastAPI 도 `serve` 도 소스에 없음) |
| `contracts/interface.md` | **§3 목록에 `OR-IF-001`~`006` 행 추가 + §2.2 예시에 `?t=`** | 규칙 11 이 요구하는 IF-ID 가 정본에 없으면 테스트 이름이 근거 없는 문자열이 됨 |
| `make check` | **`test-orchestrator` 를 `check:` 에 추가** | SDD §7 완료판정이 「`make check` 초록」. 새 결함 방지 테스트가 `backend/…/tests/` 에 들어가는데 그 폴더를 `check` 가 안 돌면 판정이 거짓 |
| `deliver` 목적지 없음 | **`abort_job()` 으로 Job 을 `FAILED`** | `OR-103`(빈 Job)과 같은 장치. 콜백 5xx 로 만들면 같은 콜백이 무한 반복 |

## 지금 서 있는 자리 — SDD 가 재현한 결함 여섯

| # | 증상 | 조용한가 |
|---|---|---|
| 1 | `stages/runner._apply()` 실패 확정 경로에 `settle_job()` 없음 → run=FAILED 인데 job=RUNNING 영구 | **조용함** |
| 2 | 제출 중 4xx·5xx 가 `attempt` 를 안 올림 → `attempt=0` 인 채 30초마다 영원히 재시도 | **조용함** |
| 3 | `job_file` 0건 Job 이 `jobs_to_plan` 의 영구 후보 → 30초마다 빈 런 | 로그에만 |
| 4 | `_ordinal_of()` 가 콜백마다 Job 원장 전체를 읽음 — 10만 파일이면 콜백 1건에 10만 행 | 성능 |
| 5 | 콜백에 인증 없음 — `run_id` 는 `uuid5` 로 계산 가능, 네임스페이스가 소스에 있음 | **보안** |
| 6 | `infra/compose/postgres/init/` 에 컴포넌트 DDL 적용 스크립트 없음 → `make infra-up` 이 DB 둘만 만듦 | 즉시 드러남 |

## 순서 — SDD §8 그대로

```
OR-106  콜드스타트 스키마          ← 없으면 재현 자체가 불가
   ↓
OR-102  실패 분류 · attempt 정의   ← 나머지 수정의 토대
   ↓
OR-101  Job 종료 경로 통합   ·   OR-103  빈 Job 차단
   ↓
OR-105  콜백 토큰
   ↓
OR-205  003 마이그레이션           ← ordinal · sequence_no · error · domain_code
   ↓
OR-104  ordinal O(n²) 제거
   ↓
OR-201  Step 폐기   ·   OR-202  kebab-case 통일
   ↓
OR-204  n-file 배리어   ·   OR-203  deliver 단계
   ↓
OR-207  배선 일반화   ·   OR-208  컴포넌트별 한도   ·   OR-206  Job API
   ↓
OR-210  통합 테스트   ·   OR-209  주석 톤 통일
```

**`OR-201` 이 `Step` 을 지우므로 `OR-101`·`OR-102` 를 먼저 쓰면 같은 줄을 두 번 고침.**
그럼에도 SDD 순서를 지킴 — 앞의 셋은 「무엇이 실패인가」의 정의이고, 그 정의가 흔들린 채로
파이프라인 모양을 바꾸면 어느 쪽 때문에 깨졌는지 판별 불가.

---

## P0 — 정합성

### `OR-106` · 콜드스타트에서 테이블이 생김

**파일** `infra/compose/postgres/init/10-apply-component-schemas.sh`(신설) · `infra/compose/docker-compose.yml`

| 정할 것 | 정한 값 | 왜 |
|---|---|---|
| 마운트 위치 | `/docker-entrypoint-initdb.d/component-schema/<컴포넌트>/` | 정본은 컴포넌트 «안». init 폴더는 부르기만 함 (CLAUDE.md §8) |
| 적용 순서 | 컴포넌트 폴더 → 그 안 `.sql` 파일명 오름차순 | `001` → `002` → `003` 이 순서를 보장 |
| 운영 경로 | **이 스크립트가 아님** — `python -m ardp.<컴포넌트> migrate` | init 은 데이터 디렉터리가 빌 때만 돎 |
| 실패 처리 | `set -euo pipefail` + `psql -v ON_ERROR_STOP=1` | 부분 적용된 DB 가 「있는 것처럼」 보이면 안 됨 |

### `OR-102` · 실패를 셋으로 가름 — 영구 실패의 무한 재시도 차단

**파일** `adapters/component.py` · `adapters/transitions.py` · `stages/runner.py` · `state.py`

**`attempt` 의 뜻을 못 박음** — 「이 run 에 대해 «진짜 시도»한 횟수」. 202 를 받았거나
(`mark_running`) 보내려다 진짜로 실패한(`fail`) 횟수. `Transient` 는 세지 않음.

| HTTP · 사건 | 분류 | 처리 |
|---|---|---|
| 연결 거부 · 타임아웃 · `/health` 비정상 | `ComponentUnreachable(Transient)` | `release()` — `attempt` 그대로 |
| 429 · 503 | `Overloaded` · `ComponentUnreachable` (`Transient`) | `release()` — `attempt` 그대로 |
| **400 · 404 · 409 · 422** | **`Permanent`** | **1회에 `FAILED`** |
| 500 · 502 · 504 | 일반 실패 | `attempt` +1, 한계 초과 시 `FAILED` |
| 202 인데 `accepted:false` | `ContractViolation(Permanent)` | 1회에 `FAILED` |

`fail()` 이 SQL 한 문장 안에서 세게 함 — `REQUESTED` 에서 왔으면 아직 안 센 시도이므로 +1,
`RUNNING` 은 `mark_running` 이 이미 셌으므로 +0. **두 번 세지 않음.**

### `OR-101` · run 이 terminal 이 되는 «네» 경로 전부에서 Job 이 닫힘

**파일** `stages/runner.py` · `stages/external.py` · `api.py`

| 경로 | 지금 | 바뀔 것 |
|---|---|---|
| 콜백 성공 | `api.py` 가 `settle_job` | 그대로 |
| 콜백 실패 확정 | `api.py` 가 `settle_job` | 그대로 |
| **제출 중 확정 실패** | **없음** | `stages/runner._apply()` 에 신설 |
| 타임아웃 스윕 | `run_sweep()` 이 `settle_job` | 그대로 |

`settle_job` 호출 지점을 «확정된 순간» 한 곳으로 모음 — 정의 1 + 호출 3.

### `OR-103` · 대상 0건 Job 을 시끄럽게 닫음

**파일** `adapters/transitions.py`(`abort_job`) · `stages/external.py`(`start_jobs`)

- `plan_job()` 이 0 을 돌려주면 `abort_job(job_id, "대상 파일이 없음")`
- `job.error` 컬럼이 없음 → `OR-205` 에 포함
- 「성공도 실패도 아니지만 열어 둘 이유가 없음」 — 사용자가 대상 없이 시작을 누른 것

### `OR-105` · 콜백 신원 검사 복원

**파일** `identity.py` · `settings.py` · `stages/external.py` · `api.py` · `.env.example` · `contracts/interface.md`

```
callback_url = {ARDP_ORCHESTRATOR_CALLBACK_URL}/callback/{run_id}?t={token}
token        = uuid5(NAMESPACE, f"{ARDP_CALLBACK_SECRET}:{run_id}").hex
```

| 정한 것 | 왜 |
|---|---|
| 경로가 아니라 **쿼리 파라미터** | `contracts/interface.md` §2.2 의 경로 형태(`/callback/{run_id}`)를 지킴. 컨테이너는 받은 URL 을 그대로 POST — **컴포넌트 코드 변경 0** |
| 토큰을 **run 행에 저장** | `callback_token` 컬럼이 이미 있음(002 가 nullable 로). `OR-205` 가 `NOT NULL` 로 되돌림 |
| **`secrets.compare_digest`** | 앞자리부터 맞혀 보는 타이밍 공격 차단 |
| **「없다」와 「틀렸다」의 응답이 같음** | 구분해 주면 `run_id` 존재 여부가 새어 나감 |
| `ARDP_CALLBACK_SECRET` 은 **기본값 없음** | `pg_dsn` 과 같은 취급. 빈 비밀값으로 조용히 뜨면 토큰이 계산 가능 |

### `OR-205` · `schema/003_pipeline_is_a_sequence.sql`

| 하는 일 | 왜 |
|---|---|
| `pipeline_run.ordinal` 추가 | `OR-104` — 콜백이 순번을 조회 없이 이어받음 |
| `pipeline_run.sequence_no` 추가 | 표시·정렬용. **식별자 아님** — PK·FK 미사용 |
| `job.error` 추가 | `OR-103` · `OR-203` 이 사유를 남김 |
| `job.domain_code` 추가 | `OR-206` Job 생성이 받는 값 |
| `callback_token` backfill 후 `NOT NULL` | `OR-105` |
| `run_level` · `step` DROP | 002 가 대체한 죽은 컬럼 |
| `pipeline_run_dispatch_idx (status, component_id, run, created_at)` | 대기열 선점이 `(component_id, run)` 으로 좁혀짐 |

⚠️ `step` DROP 은 **파괴적**. 개발 DB 기준. 운영 데이터가 생긴 뒤에는 이 파일을 그대로 쓰지 않음.

### `OR-104` · `_ordinal_of()` 의 O(n²) 제거

- 순번을 run 행(`pipeline_run.ordinal`)에 적어 둠 → 콜백이 `run.ordinal` 을 그대로 이어받음
- `_ordinal_of()` 삭제. `open_next()` 안에서 `job_files()` 를 부르지 않음
- `PipelineRun.ordinal` · `RUN_FIELDS` 에 추가

---

## P1 — 실행 모델

### `OR-201` · `Step` 폐기 — 파이프라인은 `(component_id, run)` 순서열

**파일** `state.py` · `stages/table.py` · `identity.py` · `stages/external.py` · `adapters/*` · `definitions.py` · `tests/architecture/test_09_*.py`

```
1  ardp-connector     / main      1-file   수집
2  ardp-extractor     / main      1-file   파싱·구조·청크
3  ardp-domain-agent  / main      n-file   의미·관계 분석
4  ardp-packager      / main      n-file   팩 봉인
5  ardp-connector     / deliver   n-file   목적지 전송 (outbound)
```

- `state.Step` 삭제 · `STAGES` → `PIPELINE` · `Stage.step` → `Stage.sequence_no`
- `identity.run_id(job_id, component_id, run, ordinal)` — 재료가 **넷**
- **`test_09` 를 같이 고침** — 지금 `STAGES` 와 `Stage.step` 을 이름으로 요구함.
  안 고치면 구조 검사가 옛 모양을 강제해 `OR-201` 자체가 불가능
- `ardp-connector` 가 1번·5번에 두 번 등장 → `run` 이 신원을 가름

### `OR-202` · Component ID 를 kebab-case 로

- `ardp-domainAgent` → **`ardp-domain-agent`**
- 대상: `stages/table.py` · `contracts/interface.md` §1 · `docs/` · `CLAUDE.md`
- `.env` 키(`ARDP_DOMAIN_AGENT_URL`)와 `Stage.component`(`domain_agent`)는 **안 바뀜** — 이미 snake

⚠️ `run_id` 재료이자 산출물 경로 한 칸. 기존 run 의 신원·산출물 자리가 전부 달라짐. 개발 DB 기준.

### `OR-204` · `n-file` 배리어

```
next_stage 가 n-file 이면
  ├ 그 Job 의 앞단계 열린 run 이 0 이 아님 → 아무것도 안 함 (다른 콜백이 마지막을 담당)
  └ 0 임 → ordinal=0 · input_uri = Job 프리픽스 · targets = 앞단계 COMPLETED 의 모든 대상
```

- `ordinal=0` 이라 `run_id` 가 Job 당 하나로 결정됨 → 마지막 두 콜백이 동시에 와도 `ON CONFLICT` 가 1건으로 막음
- `input_uri` 는 개별 파일이 아니라 `s3://{bucket}/job/{job_id}/`

### `OR-203` · `deliver` 단계

- 5번 = `ardp-connector` / `deliver` / `n-file`
- `input_uri` = `uri.bundle_uri(bucket, job_id)` — packager 가 낸 번들
- `parameters.destination_connection_id` 에 목적지를 실음
- 완료 시 `job.delivered_uri` 를 채우고 `settle_job()` 이 Job 을 닫음
- **목적지가 없으면 `abort_job(job_id, "목적지 connection 없음")`** (사용자 결정)

### `OR-206` · Job API 와 모니터링

| 경로 | IF-ID | 하는 일 |
|---|---|---|
| `POST /jobs` | `OR-IF-003` | Job 생성 (`DRAFT`) + 대상 원장 등록 |
| `POST /jobs/{job_id}/start` | `OR-IF-004` | `DRAFT` → `RUNNING` |
| `GET /jobs/{job_id}` | `OR-IF-005` | Job + **5단계 진행** |
| `GET /jobs/{job_id}/runs` | `OR-IF-005` | run 목록 (필터: `component_id` · `status`) |
| `GET /runs/{run_id}` | `OR-IF-006` | run 1건 + 계보(`pipeline_run_event`) |

- **5단계 진행은 «조회»** — `PIPELINE` 표 × 그 단계 run 집계. 행이 없으면 `PENDING`. 저장 안 함
- `/execute` 는 **열지 않음** — 오케스트레이터가 «보내는» 자리이지 받는 자리가 아님
- `ardp-app-api` 중계 표 등록은 이번 범위 밖 (프론트 화면이 아직 없음) → `result.md` 「어긋남」에 기록

### `OR-207` · 배선 일반화

| op | pool | 하는 일 |
|---|---|---|
| `activate_jobs` | `orchestrator` | `RUNNING` 인데 run 0건인 Job → 첫 단계 run |
| `dispatch_*` × 5 | 컴포넌트별 | `REQUESTED` 인 그 단계 run 을 health → execute |
| `sweep_runs` | `orchestrator` | 만료 회수 |

- **`dispatch` 를 루프로 만들지 않음** — `dg.op(...)(fn)` 로 만들면 `test_09` 의 검사 넷이 영원히 skip
  (이 리포에서 4번 반복된 사고)
- 단계가 5개이고 `ardp-connector` 가 두 번 나오므로 **op 도 5개** — 컴포넌트 4개가 아님
- 센서도 단계마다 하나. 빈 대기열에 런을 띄우지 않기 위함

### `OR-208` · 컴포넌트별 동시 실행 한도

```
ARDP_IN_FLIGHT_LIMIT=500                 # 전역 기본
ARDP_IN_FLIGHT_LIMIT_CONNECTOR=50
ARDP_IN_FLIGHT_LIMIT_EXTRACTOR=200
ARDP_IN_FLIGHT_LIMIT_DOMAIN_AGENT=20
ARDP_IN_FLIGHT_LIMIT_PACKAGER=30
```

- 조회 키 어간은 `Stage.component`. 값이 없으면 전역 기본으로 떨어짐
- 한도 초과 시 `budget()` 이 0 → 아무것도 안 집음 → `REQUESTED` 유지 · `attempt` 불변

### `OR-210` · 통합 테스트 — 가짜 컴포넌트로 5단계 한 바퀴

**파일** `tests/contract/test_orchestrator_pipeline.py`(신설)

`tools/fake_processor.py` 를 포트 5개로 띄우고 **실제 HTTP + 실제 Postgres**.
인프라가 없으면 **skip**(실패 아님) — `tests/contract/` 의 기존 규약과 같음.

### `OR-209` · 주석·docstring 톤 통일

개조식(명사형 종결) · Module docstring 10줄 이내 · Function docstring 1~3줄 ·
은유 표현(`자루` `그물` `물고 있다`) 제거. **마지막에 함** — 코드가 안정된 뒤.

---

## 이번 회차에 «안» 하는 것

| 안 함 | 왜 |
|---|---|
| `OR-301`~`306` (거버넌스) | SDD §5 게이트 셋이 전부 거짓. 없는 것을 부르는 코드가 됨 |
| `ardp-app-api` 중계 표에 Job 경로 등록 | 부를 화면이 없음. 라우트만 열면 죽은 라우트가 됨 (CLAUDE.md §3) |
| `component_id` 값 이관 스크립트 | 개발 DB 기준. 운영 데이터 없음 |
| `stages/` → `pipeline/` 폴더 개명 | SDD §6 |
