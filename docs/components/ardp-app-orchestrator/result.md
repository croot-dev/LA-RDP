# `ardp-app-orchestrator` — 작업결과서

> **작업지시서** — 아직 없다 · **계획** — [`plan.md`](plan.md) (2026-08-24)
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) §7 (`OR-IF-001` · `OR-IF-002`) · §2.2

**「실제로 어떻게 구현됐나」와 이슈를 적는 자리다.** 작업 ID 는 `plan.md` 와 같은 것을 쓴다.
지우지 않는다 — 다시 손대면 새 항목으로 **insert** 한다.

---

## 작업 ID 별 결과

**아직 없다.** 작업지시서(`docs/guide/ardp-app-orchestrator.md`)가 아직 없고, `plan.md` 는 2026-08-24 에
섰지만 그 작업 ID(`DAGT-01`…)는 **화면 ID 를 뿌리로 갖지 않는 임시 번호**다.
화면설계서에 이 컴포넌트를 **직접** 부르는 화면이 아직 없기 때문이다 — 화면의 Job 생성·조회는
`ardp-app-api` 가 중계하기로 되어 있고(ADR 0012 §4), 그 중계 대상 API 자체가 아직 서지 않았다.
그래서 화면 ID 를 뿌리로 삼는 작업 ID 가 아직 만들어지지 않았다.

아래 「어긋남」은 작업 ID 에 묶이지 않고 서 있는 항목이다.

---

## `DAGT-06`~`DAGT-13` — 컨테이너는 프로세서다 (2026-08-25)

> **계획** — [`plan.md`](plan.md) 의 「개정 r2」 · **근거** — ADR 0015(폐기됨)
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) 0.5 §2.2 · §7

| ID | 무엇을 냈나 |
|---|---|
| **DAGT-06** | `src/ardp/app/orchestrator/schema/001_init.sql` — 소유한 **다섯** 테이블. `pipeline_run` 의 부분 유니크 인덱스 `(file_id, step) WHERE status IN ('REQUESTED','RUNNING')` 가 중복 제출을 DB 에서 막는다 |
| **DAGT-07** | `adapters/protocol.py` — `ExecuteRequest` · `ExecuteAccepted` · `CallbackResult`. `JobSubmission`/`JobTicket`/`JobReport`/`JobState`/`POLL_CHUNK_MAX` 삭제 |
| **DAGT-08** | `adapters/component.py` — `execute()`(202 아니면 `ContractViolation`) · `poll()` 삭제. 503 을 `ComponentUnreachable` 로 분류하는 줄이 늘었다 |
| **DAGT-09** | `state.py` — `RunStatus`(5) · `RUN_OPEN` · `PipelineRun`. `PipelineFile.*_job_ref` 제거, `FileEvent.external_job_ref` → **`run_ref`** |
| **DAGT-10** | `adapters/transitions.py` — `open_run` · `mark_running` · `settle_run` · `abort_run` · `expired_runs` · `open_run_count` · `_complete_if` · `_rewind` |
| **DAGT-11** | `api.py`(:3071) + `settings.py` + `__main__.py` 의 `serve` · `migrate`. `[project.scripts]` 에 `ardp-app-orchestrator-callback` |
| **DAGT-12** | `stages/table.py` — `moved_by` · `component_id` · `output_field` 필드. `extract_poll` → **`extract_settle`**, `analyze_poll` → `analyze_settle`. `settling_stage()` |
| **DAGT-13** | `stages/external.py` — `submit_work` · `sweep_work` · `in_flight`. `uri.py` 에 `extract_prefix` · `analyze_prefix` · `to_http` · `from_http` · `under` |
| **T-1 · T-2** | `test_09` 의 계약 검사를 새 이름으로 옮기고 **「우리 실행 어휘가 새지 않았는가」 검사를 하나 더했다.** `tests/unit/test_ardp_app_orchestrator.py` 11건(규칙 11) |

**무엇이 실제로 도는가 (2026-08-25 확인)**

| 확인 | 결과 |
|---|---|
| `migrate` → 다섯 테이블 | 초록 |
| `doctor` | 잡 0 · 센서 0 · Postgres · 스키마 · 콜백 주소 · 담당 5 — **`[자기 환경]`** 으로 초록 |
| 콜백 계약 (실제 Postgres) | 모르는 run 404 · 틀린 토큰 404(같은 본문) · 자리 밖 422 · 정상 200 · **중복 200 `already`** |
| **끝까지 한 바퀴** | filer 의 `2146252.pdf` → extractor `/execute` 202 → 9쪽 파싱 → 산출물 23개 업로드 → 콜백 → `pipeline_file` **EXTRACTED**, `extract_uri = s3://ardp/job/12/extract/3/document.json`, 계보 1행에 `component_version`·`model_version` |

### `DAGT-15`~`DAGT-20` — 관리 ID 를 셋으로 (2026-08-25)

> **근거** — ADR 0016(폐기됨) · `interface.md` 0.6

**질문 하나에서 시작됐다** — 「관리 ID 가 `job_id`·`component_id`·`run_id` 인데
`file_id` 는 왜 들어갔나」. 확인해 보니 `pipeline_file`·`pipeline_file_event` 는
ADR 0012 §3②·§6 이 정한 대로였지만, **`pipeline_run.file_id NOT NULL` 은 아니었다** —
`run_level` 컬럼도 없이 `1-file` 을 말없이 못 박아, ADR 0012 §1 이 개정된 바로 그 이유를
되돌린 상태였다.

| ID | 무엇을 냈나 |
|---|---|
| **DAGT-15** | `identity.py` 신설 — **`run_id` 를 «계산»한다.** `uuid5(job:component:step:ordinal)` · `callback_token(run_id, secret)` |
| **DAGT-16** | `state.py` — `Status`(7) · `PipelineFile` · `FileEvent` 삭제. `RunStatus`(5) · `RunLevel` · `PipelineRun` · `RunTarget` · `RunEvent` |
| **DAGT-17** | `schema/001_init.sql` — `pipeline_file` 소멸, `pipeline_run_target` · `pipeline_run_event` 신설. `job_file.ordinal`(run_id 의 재료) · `(job_id, ordinal)` 유니크 |
| **DAGT-18** | `adapters/transitions.py` 재작성 — `open_run` · `claim` · `mark_running` · `release` · `fail` · `settle` · `expired` · `targets` · `job_files` |
| **DAGT-19** | `stages/table.py` — 여섯 줄이 **세 줄**로(`ingest`·`extract`·`analyze`). `consumes/produces` 소멸, `next_stage()` 로 순서만. `stages/external.py` — `plan_job` · `run_submit` · **`open_next`** · `run_sweep` |
| **DAGT-20** | `api.py` — 콜백이 **같은 트랜잭션에서 다음 step 의 run 을 만든다**. `uri.py` — `run_prefix()` 하나로(`raw/extract/analyze_uri` 삭제) |

**경로가 곧 관리 ID 셋이 됐다** — `s3://ardp/job/{job_id}/{component_id}/{run_id}/`.
`{step}` 을 안 쓰는 이유는 `file_id` 를 뺀 이유와 같다(축이 아니다). 그리고 `step` 은
이미 `run_id` 안에 재료로 들어가 있다.

**무엇이 실제로 도는가 (2026-08-25 확인)**

| 확인 | 결과 |
|---|---|
| `migrate` → 다섯 테이블 | 초록 (`pipeline_run_target` · `pipeline_run_event` 포함) |
| `doctor` · `demo` | 잡 2 · 센서 1 · 담당 `ingest, extract, analyze` |
| **신원이 계산과 일치** | `plan_job()` 이 만든 run_id 가 `identity.run_id()` 값과 같다 |
| **두 번 계획해도 안 는다** | `ON CONFLICT DO NOTHING` — run 3개 그대로 |
| **한 바퀴** | extract run 3개 → 가짜 프로세서 202 → 콜백 → `COMPLETED` + **analyze run 3개가 자동 생성** |
| 파일 단위 계보 | `pipeline_run ⋈ pipeline_run_target` 조인으로 「어느 파일이 어느 step 까지」가 나온다 |
| 나쁜 순간 셋 | 429 → `REQUESTED` attempt=0 · 실패 콜백 → `REQUESTED` attempt=1 · 콜백 유실 → 스윕이 되돌림 attempt=1 |

**단순해진 것 둘을 적어 둔다.**

| | |
|---|---|
| **보상 트랜잭션이 사라졌다** | `REQUESTED` 가 곧 대기열이라 제출이 실패해도 **되돌릴 것이 없다.** 옛 모델은 파일 상태를 앞으로 옮겨 놓고 실패 시 되돌려야 했고, 그 되돌림의 «자리»를 잘못 잡아 하루 전에 결함이 하나 났다 |
| **`attempt` 리셋이 사라졌다** | run 이 단계 하나짜리라 빚이 다음 단계로 안 넘어간다. 「전진하면 0 으로」로 풀던 문제가 **구조로** 없어졌다 |

**남은 것** — `ingest`·`analyze` 는 담당이 `/execute` 를 아직 안 열어 배선하지 않았다.
`package`·`deliver`(배리어)도 그대로 미정이다.

---

### `DAGT-14` — 배선 (2026-08-25)

`definitions.py` 에 **잡 2 · 센서 1 · 스케줄 1.** `extract_submit`(대기열 센서 30초) 와
`extract_sweep`(10분 스케줄)뿐이고 **둘 다 기본값 `STOPPED`** 다.

**여섯이 아니라 둘인 이유** — `ingest` · `discover` · `analyze_*` 는 **work 가 아직 없다.**
없는 것을 잡으로 만들어 두면 「돌지 않는데 있는 것」이 되고, 그것은 「아직 없다」와
「깨졌다」를 구분할 수 없게 만든다. 배선이 생기면서 **`test_09` 의 얇음 검사 넷이
skip 에서 초록으로 살아났다** (자산 검사 하나만 여전히 skip — asset 은 아직 없다).

### 만들면서 «돌려 보고» 드러난 것 둘

**둘 다 검사에 남겼다.** 구조 검사로는 안 잡히는 것들이라, 안 남기면 다시 돌아온다.

| | 무엇이 틀렸나 | 어떻게 드러났나 |
|---|---|---|
| **되돌릴 자리** | 실패 콜백과 스윕이 파일을 `stage.consumes`(= `EXTRACT_SUBMITTED`, **지금 있는 자리**)로 되돌리고 있었다. 조건부 UPDATE 라 «조용히» 0행이었고, 파일은 제출 대기열로 안 돌아왔다. 다음 스윕에서 또 만료되어 `attempt_count` 만 세 번 오른 뒤 `FAILED` 로 격리된다 — **컨테이너에는 아무 잘못이 없는데도** | 가짜 프로세서를 `--fail` · `--silent` 로 띄워 손으로 돌려 봤을 때. 단위 테스트는 전부 초록이었다 |
| **성적표가 거짓말** | 제출 성공 3건이 `ok=0 skipped=3` 으로 찍혔다. `open_run()` 이 이미 전이시킨 것을 `hold`(= 아직 못 갔다)로 표시했기 때문이다. 운영자는 「아무것도 안 됐다」로 읽는다 | 같은 실행에서 |

고친 방법 — 전자는 `stages/table.submitting_stage()` 를 만들어 「보내기 전」의 자리를
표에서 찾게 했고(`rewind_to`), 후자는 `Outcome.already_moved` 를 `hold` 와 **다른 사건**으로
갈랐다. 검사는 `test_or_if_001_a_failure_rewinds_to_before_the_send_not_to_where_it_is`.

**닫힌 것** — O-10 · O-11 · O-12 · O-13 (아래 「닫힌 항목」).

---

## 어긋남 — 정한 것과 실제가 다른 것

> **어긋남 자체는 잘못이 아니다.** 만들면서 알게 되는 것이 있다.
> 잘못은 어긋난 채로 두는 것이다. 여기 적고 **회의에서 정한다** (CLAUDE.md 8장).
>
> **비교 대상** — 작업지시서(`docs/guide/ardp-app-orchestrator.md`)는 **아직 없다.**
> 그래서 각 항목의 「가이드는」 칸은 ADR 과 컴포넌트 지도를 가리킨다. 지시서가 서면
> 그 문서의 어느 절과 어긋났는지를 그 칸에 적는다. 적는 법은 [`../README.md`](../README.md).
>
> **승격이 지금 진행 중인 컴포넌트다.** 그래서 열린 항목이 가장 많고, 대부분은
> 「아직 안 옮겼다」이지 「잘못 만들었다」가 아니다. 그 둘을 갈라 적는다.

### 열린 항목

#### O-1. 새 상태 기계가 **Dagster 에 연결되지 않았다**

| | |
|---|---|
| **가이드는** | ADR 0012 — 컨베이어 6단계, 제출/폴링 분리, DB `status` 로 전이 |
| **실제는** | 부품은 섰다 — `stages/runner.py` · `stages/table.py` · `adapters/component.py` · `adapters/transitions.py`. **그런데 이것을 부르는 배선이 없다.** `definitions.py` 는 executor 만 선언한 빈 `Definitions` 이고, `make ui` 를 띄우면 잡 목록이 비어 있다 |
| **왜 갈렸나** | 승격 2단계가 진행 중이다. 부품 → 배선 순서로 옮기고 있다. **2026-08-20 에 옛 배선(`ops.py`·`sensors.py`·`jobs.py`·`assets/`)을 먼저 지웠다** — 남겨 두면 「돌지 않는데 있는 것」이 되어 「아직 없다」와 「깨졌다」가 섞인다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | 승격 2단계 잔여 — `stages/external.py` · `stages/discover.py` · `dagster/` 배선. **지금은 「배선이 없다」가 정상 상태다** — `doctor` 가 「잡 0개 · 센서 0개」를 초록으로 보고하고, `test_09` 의 얇음 검사 넷은 초록이 아니라 **skip** 으로 남는다. 배선이 생기는 순간 그 검사들이 살아난다 |

> **2026-08-25 — 절반 닫혔다.** `stages/external.py` 와 배선이 섰고(`DAGT-13`·`DAGT-14`)
> `test_09` 의 검사 넷이 살아났다. **남은 것은 `discover` · `ingest` · `analyze_*` 의 work 다** —
> 앞의 둘은 회의 안건(`ingest` 의 계약 형태)이고 뒤는 담당 컨테이너가 아직 없다.
> `doctor` 는 이제 「잡 2개 · 센서 1개」를 보고한다.

#### O-4. `job` · `job_file` 을 소유한다고 정했는데 **테이블도 API 도 없다**

| | |
|---|---|
| **가이드는** | ADR 0012 §4 — `job`·`job_file`·`pipeline_file`·`pipeline_file_event` 소유. 화면의 Job 생성·조회는 여기가 답한다 |
| **실제는** | 계약(`Job`·`JobFile`)은 `orchestrator/state.py` 에 섰다 ✅ (C-8 로 core 에서 내려왔다). **DDL 도 API 도 없다** ❌ |
| **왜 갈렸나** | 승격 2단계 잔여 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | `schema/` 신설(CLAUDE.md §8) + `/jobs/definitions/*` API. 그다음 `ardp-app-api` 중계(A-3) |

#### O-6. `attempt_count` 리셋의 **계약 테스트**가 없다

| | |
|---|---|
| **가이드는** | ADR 0011 §3 — 전진하면 `attempt_count` 를 0 으로. 구조 검사와 계약 검사 **둘 다** 있어야 한다 |
| **실제는** | 구조 검사만 있다 (`test_attempt_count_resets.py`). 실제 Postgres 에서 값이 0 이 되는지는 검사되지 않는다 |
| **왜 갈렸나** | 아직 `schema/` 와 DDL 이 없어 계약 테스트가 붙을 자리가 없다 (O-4) |
| **어느 쪽이 옳은가** | **가이드.** 구조 검사는 컬럼 «이름»이 틀려도 통과한다 |
| **결론** | O-4 직후 `tests/contract/` 에 추가 |

#### O-7. 센서 기본값이 `RUNNING` 이다

| | |
|---|---|
| **가이드는** | 정해진 적 없다. 인큐베이터가 **원래 `STOPPED`** 였다가 개발 편의로 바꿨고, 「승격 시 이 기본값이 그대로 따라간다」를 체크리스트에 넣어야 한다고 스스로 적어 두었다 |
| **실제는** | 승격이 아직 여기까지 안 왔다 |
| **왜 갈렸나** | — |
| **어느 쪽이 옳은가** | **미정.** `dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되는 것을 막던 안전장치였다 |
| **결론** | 미정. 운영은 `RUNNING`, 로컬은 `STOPPED` 로 가를지 정해야 한다 |

#### O-8. `-m` 경로가 바뀌면 **켜 둔 센서 상태가 안 이어진다**

| | |
|---|---|
| **가이드는** | ADR 0012 §6 — `dagster/` 폴더로 재배치 |
| **실제는** | `Makefile` 이 `-m ardp.app.orchestrator.definitions` 를 부른다 |
| **왜 갈렸나** | 재배치가 아직이다 |
| **어느 쪽이 옳은가** | **가이드.** 단 **대가를 알고 옮겨야 한다** — 센서 on/off 상태는 `(코드 위치, 센서 이름)` 단위로 저장되므로 경로가 바뀌면 기존에 켜 둔 상태가 끊긴다. 인큐베이터가 실제로 겪은 문제다 |
| **결론** | O-1 의 `dagster/` 배선과 함께. **배포 노트에 「센서를 다시 켜야 한다」를 적는다** |

#### O-14. **콜백 유실을 알기까지 최대 120분이 걸린다** (2026-08-25 신설)

| | |
|---|---|
| **가이드는** | ADR 0015 §4 — 콜백이 유실돼도 타임아웃 스윕이 되돌린다. 영구 정지는 없다 |
| **실제는** | 되돌리기는 «만들었지만»(`sweep_work`) **부르는 배선이 아직 없다**(O-1). 그리고 배선이 서더라도 발견까지 최대 `ARDP_EXECUTE_TIMEOUT_MINUTES`(기본 120분)가 걸린다 — 폴링이면 다음 주기(2분)에 알았을 것이다 |
| **왜 갈렸나** | 「끝을 묻지 않는다」의 대가다. 값(폴링 트래픽 0 · 컨테이너 계약 축소)을 사면서 이것을 냈다 |
| **어느 쪽이 옳은가** | **가이드.** 다만 **그 값이 비싸지는 지점을 아직 모른다** |
| **결론** | 배선(O-1)이 서기 전까지는 **스윕이 아예 안 돈다** — 그동안 유실된 run 은 손으로 되돌린다. 값이 비싸지면 타임아웃을 줄이는 것이 아니라 **컨테이너가 heartbeat 콜백을 보내게** 한다 (ADR 0015 「잃는 것」 2). **관측 대상은 「살아 있는 run 의 수」다** — 그 수가 안 줄면 그것이 유일한 신호다 |

#### O-15. `stages/external.py` 의 `work` 가 **DB 를 건드린다** (2026-08-25 신설)

| | |
|---|---|
| **가이드는** | `stages/runner.py` — 「`fn` 은 DB 를 건드리면 안 된다. 연결과 커서는 스레드 안전하지 않다」 |
| **실제는** | `submit_work` 가 `open_run()`(커밋 포함) · `mark_running()` · `abort_run()` 을 부른다 |
| **왜 갈렸나** | **ADR 0015 §3 이 그것을 요구한다** — run 행이 «보내기 전»에 커밋돼 있어야 3초 만에 끝나는 파일의 콜백이 자기 행을 찾는다. 커밋을 뒤로 미루면 그 콜백은 404 를 받고, 컨테이너는 재시도하지 않으므로 결과가 유실된다 |
| **어느 쪽이 옳은가** | **둘 다.** 규칙의 근거는 «스레드 안전»이고, 새 요구의 근거는 «순서»다 — 충돌하는 것은 `in_threads` 를 쓸 때뿐이다 |
| **결론** | **이 work 들은 스레드풀에 넣지 않는다**(파일 주석에 적어 두었다). 배선(O-1)에서 `in_threads` 를 안 쓰는 것이 그 결정의 집행이고, **지금은 그것을 «집행하는 검사»가 없다** — `test_09` 에 「`submit_work` 가 `in_threads` 로 들어가지 않는다」를 더할지는 배선과 같이 정한다 |

#### O-16. **벤더링된 컴포넌트가 검사 밖으로 나갔다** (2026-08-25 신설)

| | |
|---|---|
| **가이드는** | CLAUDE.md 6장 — 락파일은 **하나**(`uv.lock`). 규칙 9 — 컴포넌트마다 `doctor` 진입점 |
| **실제는** | `backend/ardp-extractor` 는 워크스페이스 밖이고 **자기 `uv.lock` 을 갖는다.** `tests/architecture/test_01_boundary.VENDORED` · `pyproject.toml` 의 `extend-exclude` 가 그 폴더를 검사에서 뺀다. `doctor` 는 `python -m pipeline.service doctor` 로 **이름만** 맞췄다 (`ardp.core.cli` 를 쓸 수 없다) |
| **왜 갈렸나** | 파이프라인 본체가 받은 코드이고 의존성이 무겁다(onnxruntime · opencv · rapid-*). 루트 `.venv` 로 끌어오면 검사용 환경이 커지고, 우리 규칙으로 남의 코드를 지적하면 `make lint` 가 166건을 뱉어 아무도 안 보는 검사가 된다 |
| **어느 쪽이 옳은가** | **미정.** 「우리 것이 아니다」는 사실이지만, 규칙이 그 예외를 «적어 두지» 않았다 |
| **결론** | 회의 안건. 셋 중 하나로 정한다 — ⑴ 규칙에 「벤더링」 개념을 명시 ⑵ 우리 컴포넌트로 승격(워크스페이스 편입) ⑶ 별도 리포로 분리. **`pipeline/service/`(우리가 쓴 어댑터)는 검사 «안»에 남겨 두었다** — 그것까지 빠지면 우리 코드가 조용히 섞여 든다 |

### 닫힌 항목

#### O-10 · O-11 · O-12 · O-13. **ADR 0015 로 넷이 같이 닫혔다** (2026-08-25 닫힘)

| | 어떻게 닫혔나 |
|---|---|
| **O-10** `ARDP_ORCHESTRATOR_URL` 이 Dagster UI 를 가리킨다 | **키를 갈랐다.** `ARDP_ORCHESTRATOR_URL` 은 **Dagster UI 전용**으로 뜻을 고정하고, 콜백 표면은 `ARDP_ORCHESTRATOR_CALLBACK_URL`(:3071) 이 갖는다. 「한 컴포넌트가 두 프로세스」라는 사실이 `.env` 에 드러난다. **`/jobs/definitions` 중계는 여전히 404 다** — 그것은 O-4 의 몫으로 남는다 |
| **O-11** 폴링 페이로드가 계약과 다르다 | **폴링이 없어졌다.** `POST /jobs/status` 도 `job_ref` 도 `JobState` 도 사라졌으므로 맞출 대상 자체가 없다. 남은 것은 `/execute` 의 네 필드이고, 그것은 계약과 «같은 이름»이다 |
| **O-12** DDL 이 리포에 없다 | `schema/001_init.sql` 이 섰다. **넷이 아니라 다섯**이다(`pipeline_run` 이 늘었다). 실제 Postgres 에 `migrate` 로 적용하고 `doctor` 가 다섯을 확인한다 |
| **O-13** `ingest` 가 동기인지 비동기인지 | **물음이 사라졌다.** 모든 컴포넌트가 `/execute` + 콜백이므로 「제출/폴링이냐 동기냐」의 선택지가 없다. **다만 새 물음이 남는다** — connector 는 «우리» 컴포넌트인데 굳이 콜백을 왕복할 이유가 있는가 (`interface.md` §8 · `CN-IF-006` 미정) |

<details>
<summary>닫히기 «전»의 기록 — 무엇이 문제였는지가 여기 남는다</summary>

#### O-10. `ARDP_ORCHESTRATOR_URL` 이 **Dagster UI 를** 가리킨다 — 중계가 404 다

| | |
|---|---|
| **가이드는** | ADR 0012 §4 — 화면의 Job 생성·조회는 `ardp-app-api` 가 오케스트레이터로 중계한다. ADR 0009 §5 — 게이트웨이는 접두사만 알고 경로를 해석하지 않는다 |
| **실제는** | `.env` 의 `ARDP_ORCHESTRATOR_URL=http://localhost:3070` 은 **Dagster 웹서버**다. `gateway.ROUTES` 의 `("/jobs/definitions", "orchestrator_url", "jobs")` 가 그 주소로 그대로 넘기는데, **Dagster 는 `/jobs/definitions/*` 를 열지 않는다** — GraphQL(`/graphql`) 하나뿐이다. 지금 그 경로는 전부 404 다 |
| **왜 갈렸나** | 게이트웨이 표를 쓸 때 「오케스트레이터의 주소」가 하나뿐이었다. 그때는 REST 표면(O-4)이 곧 설 것으로 보았고, 실제로는 UI 주소가 먼저 `.env` 에 들어와 그 자리를 차지했다 |
| **어느 쪽이 옳은가** | **가이드.** 다만 「주소가 하나」라는 전제가 틀렸다 — 한 컴포넌트가 «두 프로세스»(REST 표면 · 엔진 UI)를 갖는다 |
| **결론** | 회의 안건. 키를 둘로 가른다(`ARDP_ORCHESTRATOR_URL` = REST 표면 · `ARDP_ORCHESTRATOR_UI_URL` = 3070). **O-4 가 서기 전까지 `/jobs/definitions` 중계는 「없는 것」이 아니라 「404 를 내는 것」이다** — 둘은 다르고, 화면 개발자는 그 차이를 못 본다. 계획서: [`plan.md`](plan.md) 회의 안건 ③ |

#### O-11. 폴링 페이로드가 **계약 §2.2 와 다르다**

| | |
|---|---|
| **가이드는** | `contracts/interface.md` §2.2 — 요청 `{"job_refs": [...]}` · 응답 `{"runs": [...]}` · 상태값 `SUBMITTED` · `RUNNING` · `DONE` · `FAILED` |
| **실제는** | `adapters/component.py` 가 `{"job_ids": [...]}` 를 보내고 `payload["jobs"]` 를 읽는다. `protocol.JobState` 는 `running` · `succeeded` · `failed` 셋이다 — 대소문자도 값도 다르고 `SUBMITTED` 가 없다 |
| **왜 갈렸나** | 코드가 §2.2 보다 먼저 섰다. 응답의 «키»는 관대하게 읽도록 되어 있으나(`job_id or job_ref`) **요청 키와 상태값은 한쪽만 맞는다** |
| **어느 쪽이 옳은가** | **가이드.** 계약의 정본은 `interface.md` 다 |
| **결론** | **외주가 붙기 전에** 코드를 §2.2 로 맞춘다. 붙은 뒤에 고치면 그때는 우리 문제가 아니라 협상이 된다. `JobState.parse` 가 모르는 값에 `None` 을 주는 관대함은 유지한다(ADR 0011 §2) — 맞추는 것은 «우리가 보내는 것»과 «기본으로 읽는 이름»이다 |

#### O-12. `pipeline_file` 의 **DDL 이 리포에 없다**

| | |
|---|---|
| **가이드는** | ADR 0012 §4 — 오케스트레이터가 네 테이블을 소유한다. CLAUDE.md §8 — `schema/` |
| **실제는** | `adapters/transitions.py` 의 모든 쿼리가 `ardp.pipeline_file` · `ardp.pipeline_file_event` 를 친다. **리포 전체에 `.sql` 이 한 장도 없다.** O-4 는 `job`·`job_file` 을 말했는데, 없는 것은 **넷 다**다 |
| **왜 갈렸나** | 승격 2단계 잔여. 부품 → 배선 순서로 옮기는 동안 「부품이 무엇을 딛고 서는가」가 빠졌다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | 배선(O-1)의 **선행 조건**이다 — DDL 없이 배선을 켜면 첫 SQL 에서 `UndefinedTable` 로 죽고, 그것은 「배선이 틀렸다」로 보인다. 컬럼의 근거는 `state.py` 와 `transitions.py` 의 `FILE_FIELDS`·`WRITABLE`, 인덱스는 `(status, created_at)`·`(connection_id, status)`. 계획서: [`plan.md`](plan.md) DAGT-01 |

#### O-13. `ingest` 가 **계약과 다른 모양**이다 — 동기인지 비동기인지 안 정했다

| | |
|---|---|
| **가이드는** | `contracts/interface.md` §2.2 — 모든 컴포넌트가 `POST /jobs` → `job_ref` → `POST /jobs/status`. **비동기다** |
| **실제는** | `stages/table.py` 의 `ingest` 는 `DISCOVERED → INGESTED` **한 걸음**이고 `INGEST_SUBMITTED` 상태가 없다. `consumes_budget=False` · `per_connection=True` 는 **동기**를 가리킨다 |
| **왜 갈렸나** | 수집은 「파일 하나 내려받기」라 초 단위로 끝난다고 보았고, 그 판단이 표에는 들어갔는데 계약에는 안 들어갔다 |
| **어느 쪽이 옳은가** | **미정.** 동기는 런 슬롯을 점유한다(대용량 파일 하나가 그 런의 나머지를 막는다). 비동기는 상태·단계·DDL·테스트가 같이 는다 |
| **결론** | 회의에서 정한다. **정해질 때까지 `ingest` 의 work 를 쓰지 않는다** — 지어서 넣으면 그것이 계약이 된다. 계획서: [`plan.md`](plan.md) 회의 안건 ① |

</details>


#### O-2 · O-3 · O-5. `run_id × partition` 모델의 잔재 (2026-08-20 닫힘)

셋은 **한 덩어리**였다 — 옛 배선. 따로 못 지웠으므로 같이 적는다.

| | |
|---|---|
| **가이드는** | ADR 0012 §1·§3 — 실행 단위는 `job_id × file_id`, 봉투는 없앤다(ADR 0007 대체). §6 — Dagster asset 은 **컴포넌트 단위**의 창이고 파티션을 갖지 않는다. ADR 0005 §3 — 담당표는 **한 곳**이다 |
| **실제는** | `handoff.py`(127) · `io_manager.py`(155) · `partitions.py`(32) · `assets/document.py`(63) · `dispatcher.py`(137) · `ports.py`(51) · `ops.py` · `jobs.py` · `schedules.py` · `sensors.py` · `resources.py` 가 그대로였고, 담당표가 `dispatcher.COMPONENT_OF` 와 `stages/table.py` **두 곳**이었다 |
| **왜 갈렸나** | 지우면 `definitions.py` 가 깨지고 오케스트레이터 테스트가 전부 죽는다고 보아 O-1 뒤로 미뤘다. **그 순서가 틀렸다** — 미루는 동안 담당표가 둘로 갈렸고, 「어느 표가 실제로 쓰이나」를 코드를 읽어야 알 수 있게 됐다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | **닫힘.** 옛 배선 전부 제거, `definitions.py` 는 executor 만 선언한 빈 `Definitions` 로. 담당표는 `stages/table.py` 하나다. **배선을 먼저 비우고 새로 채우는 순서로 바꿨다** — 새 것이 설 때까지 옛 것을 두면 「돌지 않는데 있는 것」이 남고, 그것은 「아직 없다」와 「깨졌다」를 구분할 수 없게 만든다. 지금 상태는 O-1 에 적혀 있다 |

#### O-9. `test_09`(규칙 7)가 **빈 집합 위에서 초록**이었다 (2026-08-20 닫힘)

| | |
|---|---|
| **가이드는** | CLAUDE.md §9 — **빈 집합 위에서 통과하는 검사는 통과가 아니다.** 규칙을 바꾸려면 테스트를 먼저 고친다 |
| **실제는** | 「얇다」를 `@op`·`@asset`·`io_manager.py` 의 «줄 수»로 쟀다. O-2 로 그 파일들이 사라지자 검사 넷이 **아무것도 안 세면서 초록**이 됐다 |
| **왜 갈렸나** | 검사가 «경로»(`assets/`·`ops.py`)를 대상으로 했다. 경로가 사라지면 대상도 사라진다 — 이 리포에서 네 번째로 같은 모양이다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | **닫힘.** 재작성. ① 대상을 경로가 아니라 **import 로** 찾는다(`dagster` 를 import 하는 파일 = 배선) — 파일이 늘거나 `dagster/` 폴더가 되어도 따라간다. ② 옛 「봉투 크기 상한」은 **「봉투가 돌아오지 않았는가」**로 이어받는다(`JobReport` 에 데이터 필드가 없는가 · `JobSubmission` 이 `output_uri` 를 넘기는가 · `Stage` 가 값을 들고 다니지 않는가). ③ **대상이 없으면 초록이 아니라 skip** — 「검사했다」와 「검사할 것이 없었다」를 구분한다 |

#### O-0. 연결 거부를 실패로 세던 것 (2026-08-19 닫힘)

| | |
|---|---|
| **가이드는** | ADR 0011 — 「지금 없다」와 「있는데 깨졌다」는 다른 사건. 앞엣것은 재시도 횟수를 올리지 않는다 |
| **실제는** | `Overloaded`(429)만 예외였고 연결 거부는 실패로 셌다. **컴포넌트가 90초만 안 떠도** (센서 30초 × 한계 3회) 그 배치가 영구 `FAILED` 였다 |
| **왜 갈렸나** | 429 만 생각한 설계였다. 무중단 교체라는 요구가 나오기 전에는 연결 거부를 볼 이유가 없었다 |
| **어느 쪽이 옳은가** | **가이드** |
| **결론** | **닫힘.** `Transient` 공통 부모 도입, `runner._apply` 분기 확장. `test_transient_is_not_failure.py` 8건이 잡는다 — 5xx·4xx 가 «여전히» 실패인지 확인하는 짝 테스트 포함 |

#### O-1'. `attempt_count` 가 리셋되지 않던 것 (2026-08-19 닫힘)

| | |
|---|---|
| **가이드는** | ADR 0011 §3 — 「이 단계에서 연속 몇 번」이지 「평생 몇 번」이 아니다 |
| **실제는** | `complete()` 가 그 컬럼을 안 건드려, 여섯 단계를 지나는 동안 다른 시점의 장애 3번이 누적되면 파일이 죽었다 |
| **왜 갈렸나** | 올리는 쪽만 쓰고 되돌리는 쪽을 안 썼다 |
| **어느 쪽이 옳은가** | **가이드.** 그대로 두면 재시도 한계가 **수명 제한**으로 작동한다 |
| **결론** | **닫힘** (구조 검사까지). `transitions.complete()` 에 `attempt_count = 0`. 계약 검사는 O-6 |

---

## `OR-21`~`OR-37` — 관리 ID 3개를 계약대로 (2026-08-26)

> **계획** — [`plan.md` 개정 r3](plan.md#개정-r3--관리-id-3개를-계약대로-2026-08-26)
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) §1 · §2.1 · §2.2
> **근거** — [ADR 0003](../../adr/0003-orchestrator.md)

### 무엇이 됐나

| ID | 무엇 | 결과 |
|---|---|---|
| `OR-21` | `state.py` — `RunType`(문자열) · `PipelineRun.run` · `callback_token` 삭제 | ✅ |
| `OR-22` | `identity.py` — 재료 5개(`job_id:component_id:step:run:ordinal`) · `callback_token()` 삭제 | ✅ |
| `OR-23` | `stages/table.py` — `component_id` 를 컴포넌트 이름으로 · `Stage.run` · `Stage.run_type` · `COMPONENT_IDS` | ✅ |
| `OR-24` | `schema/002_run_is_the_call.sql` | ✅ 개발 DB 에 적용 확인 |
| `OR-25` | `adapters/protocol.py` — `ExecuteAccepted.accepted` · `CallbackResult.note` | ✅ |
| `OR-26` | `adapters/component.py` — `POST /{run}/execute` · `HealthReport` | ✅ |
| `OR-27` | `adapters/transitions.py` — `note`→`extra` · `jobs_to_plan()` · `settle_job()` · `queue_depth()` | ✅ |
| `OR-28` | `api.py` — `POST /callback/{run_id}` · `settle_job` 을 같은 트랜잭션에 | ✅ |
| `OR-29` | `stages/external.py` — 제출 «전» health · `start_jobs()` | ✅ |
| `OR-30` | `definitions.py` — `plan_jobs` op·job·센서 (잡 3 · 센서 2 · 스케줄 1) | ✅ |
| `OR-31` | `__main__.py` — `doctor` 의 컴포넌트 항목 · `status` 명령 | ✅ |
| `OR-33`~`OR-35` | 단위·구조 검사 갱신 + `test_run_type_is_not_a_key.py` 신설 | ✅ |
| `OR-36` | `test_18` 파서를 새 표 모양에 맞춤 — **빨간 것이 초록이 됨** | ✅ |
| `OR-37` | `tools/fake_processor.py` — `/{run}/execute` · `--runs` · `/health` 의 `runs` | ✅ |

### 실제로 돌려 본 것 — 컴포넌트 없이

| 경로 | 확인한 것 | 결과 |
|---|---|---|
| **한 바퀴** | `start_jobs` → ingest → 콜백 → extract → 콜백 → analyze → 콜백 | `job.status = DONE`, 계보 12행, `note` 가 `extra` 에 들어감 |
| **컴포넌트 down** | fake 를 끄고 4회 제출 | `attempt=0` 유지 · `REQUESTED` 유지 · 선점 해제 |
| **콜백 유실** | `--silent` + `ARDP_EXECUTE_TIMEOUT_MINUTES=1`, 스윕 3회 | `REQUESTED` → `REQUESTED` → `FAILED`, Job 은 `DONE` 으로 닫힘 |
| **모듈 불일치** | fake 를 `--runs parse` 로 띄우고 `doctor` | 「«main» 모듈을 열지 않는다 (여는 것: ['parse'])」 · 빨강 |

### 만들면서 «돌려 보고» 드러난 것

#### 1. 콜백 표면이 **포트는 열리고 요청은 전부 멈추는** 상태였다

- 공유 `.venv` 의 `httptools 0.8.0` 이 `__init__.py` 없이 설치돼 있었다
- uvicorn 은 `httptools` 가 «보이면» 그걸 집는다 — 우리 `pyproject.toml` 은
  `uvicorn[standard]` 가 아니라 평범한 `uvicorn` 만 선언했는데도
- 결과: `LISTENING` 인데 `/health` 조차 응답이 없다. **TCP readiness 는 통과하고
  콜백만 전부 유실되는 조용한 실패**
- 고친 방법: `serve()` 가 `http="h11"` 을 **명시**한다. 선언한 것만으로 도는 것이
  독립 빌드다 (대전제)

#### 2. `doctor` 가 «남의 건강»을 말하고 있었다

- 처음 구현은 형제 컴포넌트가 안 닿으면 「설 수 없다」를 냈다
- 그것은 대전제(독립 가동)와 어긋난다 — 형제가 하나도 안 떠도 우리는 서야 한다
- 고친 뒤: 안 닿으면 **회색**(보이되 실패 아님), 「떴는데 우리가 부를 모듈을 안 연다」만 **빨강**

---

## 어긋남 — r3 에서 새로 열린 것

#### O-17. **콜백 토큰을 없앤 전제를 «집행하는» 것이 없다** (2026-08-26 신설)

| | |
|---|---|
| **가이드는** | `contracts/interface.md` §2.2 — `callback_url` 이 `/callback/{run_id}/` |
| **실제는** | 그대로 따랐다. `callback_token` 컬럼 · `ARDP_CALLBACK_SECRET` · `identity.callback_token()` 을 지웠다 |
| **무엇이 위험한가** | `run_id` 는 `uuid5(고정 네임스페이스, "{job_id}:{component_id}:{step}:{run}:{ordinal}")` 이고 네임스페이스는 소스에 리터럴로 박혀 있다. `job_id` 는 `bigserial`, `ordinal` 은 0..N — **리포를 본 사람은 `job_id` 하나로 그 Job 의 모든 `run_id` 를 계산할 수 있다** |
| **무엇이 이것을 막고 있나** | :3071 이 내부망 전용이라는 «전제» 하나. 브라우저도 `ardp-app-api` 도 이 주소를 모른다 |
| **어느 쪽이 옳은가** | **미정.** 지금 구성에서는 실질 위험이 낮지만, 그 전제를 집행하는 것이 코드에도 배포에도 없다 |
| **결론** | 회의 안건. 셋 중 하나 — ⑴ NetworkPolicy 로 :3071 을 묶고 그것을 배포 검사에 넣는다 ⑵ 토큰을 되살린다 ⑶ 콜백에 서명 헤더를 요구한다. **`deploy/chart/` 가 없어서 ⑴을 지금 집행할 자리가 없다** |

#### O-18. `ardp-domainAgent` 인가 `ardp-domain-agent` 인가 (2026-08-26 신설)

| | |
|---|---|
| **가이드는** | ADR 0003 본문은 `ardp-domain-agent`, `contracts/interface.md` §1 표는 `ardp-domainAgent` |
| **실제는** | `interface.md` 를 정본으로 보고 **`ardp-domainAgent`** 를 썼다 (`stages/table.py`) |
| **왜 갈렸나** | 같은 값을 두 문서가 다르게 적었다 |
| **어느 쪽이 옳은가** | **미정.** 다만 이 값은 `run_id` 재료이자 산출물 경로 한 칸이라, **바꾸면 기존 run 의 신원과 산출물 자리가 전부 달라진다** |
| **결론** | 회의에서 하나로 정하고 **둘 중 하나를 지운다.** 정하기 전에는 값을 바꾸지 않는다 |

#### O-19. **`plan.md` 의 `DAGT-01`~`04` 본문을 유실했다** (2026-08-26 신설)

| | |
|---|---|
| **가이드는** | CLAUDE.md 8장 — 「`plan.md` · `result.md` 는 지우지 않고 쌓는다」 |
| **실제는** | r3 를 덧붙이려던 `cat >> plan.md <<'EOF'` 가 **append 가 아니라 파일 앞쪽 118줄을 덮어썼다.** `DAGT-01`~`04` 의 본문과 문서 머리가 사라졌다 |
| **되돌릴 수 있었나** | **없다.** 이 파일은 git 에 없던(untracked) 상태였고 VSCode local history 에도 없었다 |
| **무엇을 복구했나** | 문서 머리·「지금 서 있는 자리」·「작업 ID 를 못 붙인 이유」·「순서」는 되살렸다. `DAGT-01`~`04` 는 **제목만 남기고 유실을 명시**했다 — 지어내서 채우지 않았다 |
| **얼마나 아픈가** | 잃은 것은 「그때 어떻게 하려 했는가」의 서술이다. **「실제로 어떻게 됐나」는 이 문서(`result.md`)가 갖고 있어서** 사실의 정본은 안 잃었다 |
| **결론** | ⑴ `docs/` 를 커밋해 untracked 상태를 없앤다 — 이 사고의 근본 원인은 「되돌릴 사본이 없었다」다. ⑵ 복원 여부는 회의에서 정한다 |

#### O-20. **`httptools` 파손이 조용한 실패를 만들었다** (2026-08-26 신설)

| | |
|---|---|
| **가이드는** | CLAUDE.md 0장 — 독립 빌드: 「자기 `pyproject.toml` 에 적은 것만으로 설치된다」 |
| **실제는** | 공유 `.venv` 의 `httptools 0.8.0` 이 깨진 채 설치돼 있었고, uvicorn 이 그것을 자동으로 집었다. 우리는 `uvicorn[standard]` 를 선언한 적이 없다 |
| **증상** | 포트는 `LISTENING`, 모든 요청은 무응답. **TCP readiness 는 통과한다** |
| **어느 쪽이 옳은가** | **가이드.** 형제가 깔아 둔 패키지로 우리 동작이 갈린 것이 정확히 규칙 위반이다 |
| **결론** | `serve()` 가 `http="h11"` 을 명시하게 고쳤다. **남은 것 둘** — ⑴ 공유 `.venv` 의 httptools 는 여전히 깨져 있다(`uv sync` 필요) ⑵ 「선언 안 한 가속기를 uvicorn 이 집는다」를 잡는 검사가 없다 |

---

## 닫힌 항목 — r3 에서

| | 어떻게 닫혔나 |
|---|---|
| **O-1** 새 상태 기계가 Dagster 에 연결되지 않았다 | **닫힌다.** `plan_jobs` 센서가 서면서 Job 시작 → 제출 → 콜백 → 다음 단계 → Job 종료가 배선으로 이어졌다. 남은 것은 `ingest`·`analyze` 의 «담당 컨테이너»이지 배선이 아니다 |
| **O-14** 콜백 유실을 아는 데 최대 120분 | **부분 닫힘.** 스윕이 실제로 도는 것을 확인했고(`--silent` 경로), 관측 손잡이(`status`)가 생겼다. **시간은 그대로 120분이다** — 값이 비싸지면 heartbeat 콜백을 더한다 |
| **O-6** `attempt_count` 리셋의 계약 테스트가 없다 | **질문이 사라졌다.** `attempt` 가 run 의 컬럼이고 run 은 단계 1개짜리라 리셋할 일이 없다. 대신 「연결 거부·health 비정상에 안 오른다」를 실제 DB 로 확인했다 |

---

# `OR-101`~`OR-210` — SDD 작업지시서 반영 (2026-08-26)

> **작업지시서** — [`docs/guide/ardp-app-orchestrator-sdd.md`](../../guide/ardp-app-orchestrator-sdd.md)
> **계획** — [`plan.md`](plan.md) 의 「개정 r4」
> **범위** — P0(`OR-101`~`106`) + P1(`OR-201`~`210`). **P2(`OR-3xx`)는 착수 안 함** (§5 게이트)
> **검사** — lint · architecture · unit · orchestrator · contract · e2e 전부 초록.
> 계약 테스트는 **실제 Postgres · 실제 HTTP** 로 돌았다 (skip 아님)

---

## 작업 ID 별 결과

### `OR-106` — 콜드스타트에서 테이블이 생긴다

| | |
|---|---|
| **바꾼 것** | `infra/compose/postgres/init/10-apply-component-schemas.sh` 신설 · `docker-compose.yml` 에 마운트 한 줄 |
| **어떻게** | `/docker-entrypoint-initdb.d/component-schema/<컴포넌트>/*.sql` 를 파일명 순으로 `psql -f` |
| **덧붙인 것** | **적용 0건이면 실패로 끝낸다.** 마운트를 빠뜨린 채 초록을 내면 첫 SQL 에서 죽는다 — 「빈 집합 위의 통과」를 여기서도 막는다 |
| **확인** | `migrate` 가 001→002→003 순서로 도는 것을 실제 DB 로 확인. compose 콜드스타트는 **이 환경에서 docker 가 없어 미확인** (아래 어긋남 `OR-D6`) |

### `OR-102` — 실패를 셋으로 가른다. 영구 실패의 무한 재시도를 막는다

| | |
|---|---|
| **바꾼 것** | `adapters/component.py`(`Permanent` · `PERMANENT_CODES`) · `adapters/transitions.py`(`fail(permanent=…)`) · `stages/runner.py` · `state.py` |
| **분류** | 연결거부·타임아웃·429·503 → `Transient`(`release`, `attempt` 불변) · 400·401·403·404·409·422 → `Permanent`(**1회에 `FAILED`**) · 5xx → 일반 실패(`attempt`+1, 한계에서 확정) |
| **`attempt` 의 뜻** | 「이 run 에 대해 «진짜 시도»한 횟수」. `fail()` 이 SQL 한 문장 안에서 `CASE WHEN status = REQUESTED THEN 1 ELSE 0 END` 로 센다 — `RUNNING` 은 `mark_running` 이 이미 셌으므로 +0 |
| **덧붙인 것** | `401` · `403` 을 `PERMANENT_CODES` 에 넣었다. SDD 표에는 없으나 「요청이 틀렸다」의 같은 부류이고, 재시도해도 같다 |
| **테스트** | `tests/test_failure_is_bounded.py` 신설 — 분류 8건 + 처리 5건 |

### `OR-101` — Job 이 terminal 네 경로 전부에서 닫힌다

| | |
|---|---|
| **바꾼 것** | `stages/runner.py` 의 실패 확정 분기에 `repo.settle_job(run.job_id)` 신설 |
| **없던 자리** | 제출 중 확정 실패. 재현 결과가 `run=FAILED · job=RUNNING` 이었다 |
| **호출 지점** | 정의 1(`transitions.settle_job`) + 호출 **4**(콜백 성공 · 콜백 실패 확정 · 제출 중 확정 실패 · 타임아웃 스윕) |
| **테스트** | `tests/test_job_closes_on_every_path.py` 신설. `settle_job` 호출 수를 **AST 로** 센다 — 문자열로 세면 주석 한 줄이 검사를 흔든다(실제로 6이 나와 한 번 빨개졌다) |

### `OR-103` — 대상 0건 Job 을 시끄럽게 닫는다

| | |
|---|---|
| **바꾼 것** | `Transitions.abort_job(job_id, reason)` 신설 · `start_jobs()` 가 `plan_job()` 이 0 을 주면 부른다 |
| **덧붙인 것** | **`JobStatus.FAILED` 를 신설했다.** SDD 는 「`FAILED` 로 닫는다」고만 적었는데 그 값이 `JobStatus` 에 없었다 |
| **확인** | 실제 DB — 닫힌 뒤 `jobs_to_plan()` 에서 빠지고 `job.error` 에 사유가 남는다 |

### `OR-105` · `OR-IF-001` — 콜백 신원 검사를 되살렸다

| | |
|---|---|
| **바꾼 것** | `identity.callback_token()` · `settings.callback_secret` · `_open()` 이 토큰을 행에 저장 · `_sender()` 가 `?t=` 를 실음 · `api.callback()` 이 `secrets.compare_digest` 로 대조 |
| **경로** | `contracts/interface.md` §2.2 의 `/callback/{run_id}` **그대로**. 토큰은 쿼리 파라미터 → **컴포넌트 코드 변경 0** |
| **응답** | 토큰이 없거나 틀리면 404. 「없는 run」과 **바이트까지 같다** (계약 테스트가 `wrong.content == unknown.content` 로 확인) |
| **비밀값** | `ARDP_CALLBACK_SECRET` 은 **기본값 없음.** 빈 값이면 `callback_token()` 이 `ValueError` 로 멈춘다 — 계산 가능한 토큰을 조용히 발급하지 않는다 |
| **`doctor`** | 「콜백 비밀값」 항목 신설. **값은 안 찍고 길이만 찍는다** |
| **계약 갱신** | `interface.md` §2.2 의 주석을 「토큰이 없다」 → 「토큰이 있다」로 뒤집고, 컨테이너 쪽 변경이 0 이라는 사실을 명시 |

### `OR-205` — `schema/003_pipeline_is_a_sequence.sql`

| | |
|---|---|
| **더한 것** | `pipeline_run.ordinal` · `pipeline_run.sequence_no` · `job.error` · `job.domain_code` |
| **되돌린 것** | `callback_token` backfill 후 `NOT NULL` |
| **지운 것** | `pipeline_run.run_level` · `pipeline_run.step` — 002 가 대체한 죽은 컬럼 |
| **인덱스** | `pipeline_run_dispatch_idx(status, component_id, run, created_at)` · `pipeline_run_barrier_idx(job_id, component_id, run, status)` · `pipeline_run_job_idx(job_id, status)` |
| **`doctor`** | 「있어야 할 컬럼」뿐 아니라 **「지워졌어야 할 컬럼이 남았나」**도 본다. 있는지만 보면 덜 돈 마이그레이션이 초록으로 보인다 |
| **실제 적용** | 개발 DB(`localhost:5432/ardp`)에 001→003 적용. **적용 전 5개 테이블의 행이 전부 0건임을 확인**하고 DROP 을 돌렸다 |

### `OR-104` — 콜백의 O(n²) 를 없앴다

| | |
|---|---|
| **바꾼 것** | 순번을 `pipeline_run.ordinal` 에 적어 두고 `open_next()` 가 `run.ordinal` 을 그대로 이어받는다. `_ordinal_of()` **삭제** |
| **확인** | `job_files()` 를 부르는 곳이 `plan_job` 하나. 테스트가 **소스에서 호출 수를 센다** — 반환값으로는 「조회 수가 파일 수와 무관한가」가 안 드러난다 |

### `OR-201` — `Step` 을 지우고 파이프라인을 `(component_id, run)` 으로

| | |
|---|---|
| **바꾼 것** | `state.Step` 삭제 · `STAGES` → `PIPELINE` · `Stage.step` → `Stage.sequence_no` · `identity.run_id()` 재료 5→**4** · `claim()`·`pending()`·`queue_depth()` 가 짝으로 좁힌다 |
| **왜 짝인가** | `ardp-connector` 가 1번(`main`)과 5번(`deliver`)에 두 번 나온다. `component_id` 하나로는 안 갈린다 |
| **`grep -rn "Step\." src/`** | **0** |
| **구조 테스트도 고쳤다** | `test_09` · `test_03` 이 `STAGES` 와 `Stage.step` 을 **이름으로** 요구하고 있었다 — 아래 어긋남 `OR-D2` |

### `OR-202` — Component ID 를 kebab-case 로

| | |
|---|---|
| **바꾼 것** | `ardp-domainAgent` → `ardp-domain-agent`. 코드 · `contracts/interface.md` · `CLAUDE.md` · `docs/` 전부 |
| **폴더도 바꿨다** | `docs/guide/ardp-domainAgent.md` → `ardp-domain-agent.md` · `docs/components/ardp-domainAgent/` → `ardp-domain-agent/` (`git mv`) |
| **안 바꾼 것** | `.env` 키(`ARDP_DOMAIN_AGENT_URL`)와 `Stage.component`(`domain_agent`) — 이미 snake |
| **이관** | **안 했다.** 값이 `run_id` 재료이자 산출물 경로 한 칸이라 값만 바꾸면 신원과 자리가 어긋난다. 개발 DB 는 행이 0건이었다 |
| **`grep` 결과** | 완전한 0 은 아니다 — 아래 어긋남 `OR-D3` |

### `OR-204` — `n-file` 배리어

| | |
|---|---|
| **바꾼 것** | `open_next()` 가 다음 단계의 `run_type` 이 `n-file` 이면 `_open_barrier()` 로 간다. `ordinal=0` · `input_uri` = Job 프리픽스 · `targets` = 앞단계 `COMPLETED` 의 모든 대상 |
| **⚠️ SDD 의사코드에 결함이 있었다** | 그대로 만들었더니 **형제 3건이 전부 `COMPLETED` 인데 배리어가 안 열렸다.** 아래 어긋남 `OR-D1` — 이번 회차에서 가장 중요한 발견이다 |
| **고친 것** | `Transitions.lock_stage()` 신설 — 판정 «전»에 `pg_advisory_xact_lock` 으로 그 (Job, 단계)를 직렬화 |
| **확인** | 계약 테스트를 5회 연속 돌려 전부 통과. 고치기 «전»에는 3회 중 2회 실패했다 |

### `OR-203` — `deliver` 단계

| | |
|---|---|
| **바꾼 것** | 5번 단계 신설 · `_parameters()` 가 `destination_connection_id` 를 실음 · `deliver` 콜백이 `job.delivered_uri` 를 채움(`api._advance`) |
| **`input_uri`** | `uri.bundle_uri(bucket, job_id)` — packager 가 낸 번들 파일. 나머지 `n-file` 은 `uri.job_prefix()` |
| **목적지가 없으면** | **`abort_job(job_id, "목적지 connection 이 없음 …")`** (사용자 결정). 조용히 건너뛰면 화면은 `DONE` 인데 고객에게는 아무것도 안 간다 |
| **담당** | `ardp-connector` 가 `/deliver/execute` 를 아직 안 연다. `doctor` 가 회색으로 표시한다 |

### `OR-206` · `OR-IF-003`~`OR-IF-006` — Job API 와 모니터링

| | |
|---|---|
| **연 것** | `POST /jobs` · `POST /jobs/{id}/start` · `GET /jobs/{id}` · `GET /jobs/{id}/runs` · `GET /runs/{id}` |
| **안 연 것** | `/execute` — 오케스트레이터가 «보내는» 자리다 |
| **5단계 진행** | `PIPELINE` 표 × `stage_counts()` 집계로 **조회 때 만든다.** 저장하지 않는다. run 이 0건이어도 **5개 항목**이 나온다(`PENDING`) |
| **`start` 가 run 을 안 만드는 이유** | 화면 요청 1건이 10만 행 INSERT 를 기다리게 된다. 상태만 옮기고 센서가 집어간다 |
| **토큰 유출 차단** | 조회 응답에 `callback_token` 이 없다 — 조회 권한이 곧 전이 권한이 되면 `OR-105` 가 무의미해진다 |
| **계약 등록** | `interface.md` §3 에 `OR-IF-001`~`006` 행 추가 (사용자 결정). 규칙 11 이 그 여섯을 이름으로 요구하게 됐고, 전부 있다 |

### `OR-207` — 배선을 일반화했다

| | |
|---|---|
| **바꾼 것** | op 를 `activate_jobs` · `dispatch_*`(**5개**) · `sweep_runs` 로 재편 |
| **왜 5개인가** | 단계가 5개이고 `ardp-connector` 가 두 번 나온다. 컴포넌트 4개로 묶으면 수집 대기열이 전송 대기열을 집어간다 |
| **루프로 안 만들었다** | `dg.op(...)(fn)` 로 만들면 `test_09` 의 검사 넷이 영원히 skip — 이 리포에서 4번 반복된 사고 |
| **확인** | `doctor` → 「잡 7개 · 센서 6개」. op 본문은 전부 3줄, 제어 흐름 0 |

### `OR-208` — 컴포넌트별 동시 실행 한도

| | |
|---|---|
| **바꾼 것** | `settings.limit_for(component)` — 값이 없으면 전역 `ARDP_IN_FLIGHT_LIMIT` 으로 떨어진다 |
| **`.env.example`** | `ARDP_IN_FLIGHT_LIMIT_CONNECTOR` · `_EXTRACTOR` · `_DOMAIN_AGENT` · `_PACKAGER` 추가 |
| **하드코딩** | 없다. 조회 키 어간은 `Stage.component` 하나 |

### `OR-210` — 통합 테스트

| | |
|---|---|
| **파일** | `tests/contract/test_orchestrator_pipeline.py` 신설 — 10건 |
| **무엇으로** | `tools/fake_processor.py` 를 포트 **4개**(컴포넌트 수)로 띄우고 실제 Postgres · 실제 HTTP. 콜백 문도 실제 uvicorn 으로 연다 |
| **덮은 것** | 5단계 한 바퀴 · 배리어(순차/**동시**) · 컴포넌트 down 4주기 `attempt=0` · 모듈 404 1회 확정 · 모듈 불일치 제출 전 차단 · 중복 콜백 200 · 토큰 없는 콜백 404 + 상태 불변 · 대상 0건 Job · 계보 재구성 |
| **`make check` 포함** | 그렇다. 인프라가 없으면 **skip**(실패 아님) |
| **도구를 하나 늘렸다** | `fake_processor --quiet-runs` — 아래 어긋남 `OR-D5` |

### `OR-209` — 주석·docstring 톤

| | |
|---|---|
| **바꾼 것** | Module docstring 이 10줄을 넘던 8개 파일을 줄였다 (최대 21 → 13) |
| **은유 제거** | `자루` · `그물` · `물고 있다` · `컨베이어` 를 실제 동작으로 바꿨다 (`.py` · `.sql` 전부) |
| **확인** | `ruff check` · `ruff format --check` 통과 |

---

## 실제로 돌린 것

| | 결과 |
|---|---|
| `ruff check backend tools tests` | 통과 |
| `ruff format --check backend tools` | 71개 파일 전부 포맷됨 |
| `pytest tests/architecture` | 53 passed · 1 skipped |
| `pytest tests/unit` | 86 passed · 14 xfailed |
| `pytest backend/ardp-app-orchestrator/tests` | 47 passed |
| `pytest tests/contract` | **49 passed** — 오케스트레이터 파이프라인 10건 포함, **skip 아님** |
| `pytest tests/e2e` | 통과 |
| `tools/export_openapi.py --check` | `ok: contracts/openapi.json` (변경 없음) |
| `python -m ardp.app.orchestrator migrate` | 001 · 002 · 003 적용 |
| `python -m ardp.app.orchestrator doctor` | **「설 수 있다」** — 형제 5개가 전부 안 떠 있는 채로 |
| `python -m ardp.app.orchestrator demo` | 5단계 표 출력 |

---

## 어긋남 — 회의 안건

#### `OR-D1`. **SDD `OR-204` 의 배리어 의사코드가 조용한 정지를 만든다** ⚠️ 가장 중요

| | |
|---|---|
| **지시서는** | `if repo.open_count_in_job(...) > 0: return None` — 열린 형제가 없으면 다음 단계 1건을 만든다 |
| **실제는** | 그대로 만들었더니 **추출 3건이 전부 `COMPLETED` 인데 `domain-agent` run 이 0건**이었다 |
| **왜** | 형제 3건의 콜백이 각자 다른 연결로 동시에 들어온다. READ COMMITTED 에서는 서로의 **아직 커밋 안 된** `COMPLETED` 를 못 본다 → 셋 다 「형제가 남았다」로 판정 → **아무도 안 연다** |
| **얼마나 나쁜가** | 화면은 멀쩡하고, **타임아웃 스윕도 못 잡는다** — 스윕은 `RUNNING` 만 본다. Job 이 영원히 `RUNNING` 으로 남는다 |
| **어떻게 발견했나** | 계약 테스트가 3회 중 2회 빨개졌다. 「flaky」로 보였지만 **실제 결함**이었다 |
| **고친 방법** | `lock_stage()` — 판정 «전»에 `pg_advisory_xact_lock(hashtextextended('{job}:{component}:{run}'))`. 잠금을 얻고 나면 그 사이 커밋된 형제가 보인다 |
| **왜 행 잠금이 아닌가** | 형제 행을 `FOR UPDATE` 로 잡으면 각 콜백이 «자기 행»을 이미 쥔 채 남의 행을 기다려 **교착**이 난다. advisory 는 하나뿐이라 순환이 없다 |
| **CLAUDE.md 와의 충돌** | §3 이 「**별도 잠금을 만들지 말 것**」이라고 적었다. 그 문장의 대상은 「중복 콜백」이고 조건부 UPDATE 로 충분하다 — 맞다. **배리어는 다른 질문이다**: 「이 행이 아직 열려 있나」가 아니라 「형제가 전부 닫혔나」라 행 하나로 답할 수 없다 |
| **결론** | ⑴ **SDD `OR-204` 의 의사코드를 고친다.** ⑵ CLAUDE.md §3 의 문장에 「단, 배리어 판정은 예외」를 명시할지 회의에서 정한다. ⑶ 비용은 「같은 Job 의 같은 단계」 안에서 count 한 번 동안이다 |

#### `OR-D2`. 구조 테스트가 옛 모양을 «이름으로» 강제하고 있었다

| | |
|---|---|
| **가이드는** | CLAUDE.md — 「여기 적힌 것과 테스트가 어긋나면 **테스트가 옳다**」 |
| **실제는** | `test_09` 가 `STAGES` · `Stage.step` 을, `test_03` 이 `next_stage(step)` 을 이름으로 요구했다. `OR-201`(`Step` 폐기)은 **테스트를 안 고치면 불가능**했다 |
| **어느 쪽이 옳은가** | **지시서.** `Step` 폐기는 SDD D-1 의 «결정»이고, 테스트는 그 결정 이전의 모양을 집행하고 있었다 |
| **무엇을 했나** | 두 테스트를 새 모양으로 옮기고, **검사를 하나 늘렸다** — `test_the_pipeline_stage_is_a_pair`: 짝이 겹치지 않는가 · 컴포넌트가 두 번 나오는가 · 사슬이 중간에서 안 끊기는가 |
| **결론** | 「테스트가 옳다」는 **관찰**에 대한 규칙이고, 「결정」이 바뀌면 테스트가 따라온다. 구분을 CLAUDE.md 에 적을지 회의에서 정한다 |

#### `OR-D3`. `grep domainAgent` 가 0 이 아니다

| | |
|---|---|
| **완료조건은** | `grep -rn "domainAgent" backend/ tests/ docs/ contracts/` = 0 |
| **실제는** | **4곳 남았다** — `schema/003_*.sql` 주석 1 · `docs/guide/…-sdd.md` 3 · `plan.md` 3 · `result.md` 3 |
| **왜 안 지웠나** | 넷 다 **「이 값이 바뀌었다」는 기록**이다. 지시서(SDD)와 이력 문서(`plan`·`result`)는 CLAUDE.md §8 이 「지우지 않고 쌓는다」고 정한 자리다. 마이그레이션 주석은 「무엇이 무엇으로 바뀌었나」를 다음 사람이 찾을 수 있게 하는 유일한 자리다 |
| **살아 있는 참조** | **0.** 코드 · `interface.md` · `architecture.md` · `CLAUDE.md` · 폴더 이름 전부 kebab-case |
| **결론** | 완료조건의 grep 범위에서 이력 문서를 빼는 것이 맞는지 회의에서 정한다 |

#### `OR-D4`. `ARDP_CALLBACK_SECRET` 은 무중단으로 못 올린다

| | |
|---|---|
| **무엇이** | 이 키는 **기본값이 없다.** 기존 `.env` 에 없으면 오케스트레이터가 **기동 시점에** 죽는다 |
| **왜 그렇게 뒀나** | 기본값을 주면 그 값이 곧 「누구나 아는 비밀」이 되고, 토큰이 계산 가능해진다. 조용히 뜨는 것보다 안 뜨는 것이 낫다 |
| **대가** | 배포 순서가 생겼다 — `.env` 를 먼저 채우고 롤링한다. 규칙 10(교체 중에도 제품이 서 있다)에 걸린다 |
| **남은 구멍** | 003 이 옛 run 의 `callback_token` 을 **빈 문자열**로 backfill 한다. 그 run 들은 콜백을 받을 수 없다 — 개발 DB 는 행이 0건이라 실제 영향이 없었다 |
| **결론** | 운영 데이터가 생긴 뒤에는 ⑴ 키를 먼저 배포 ⑵ 옛 run 의 토큰을 재계산하는 이관 스크립트가 필요하다 |

#### `OR-D5`. 지시서에 없는 도구 변경 둘

| | |
|---|---|
| **`fake_processor --quiet-runs`** | `/health` 에 `runs` 를 «안 싣는» 컴포넌트를 흉내낸다. `OR-210` 의 「모르는 모듈(404) → 1회 `FAILED`」를 **실제 HTTP 로** 태우려면 이 경우가 필요하다 — `runs` 를 실어 보내는 컴포넌트는 제출 «전»에 걸러져서 404 경로에 도달하지 못한다 |
| **`Makefile` 의 `check`** | `test-orchestrator` 를 넣었다 (사용자 결정). 안 넣으면 §7 의 「`make check` 초록」이 새 결함 방지 테스트를 안 본다 |

#### `OR-D6`. compose 콜드스타트를 이 환경에서 확인 못 했다

| | |
|---|---|
| **완료조건은** | `make infra-reset && make infra-up` 뒤 `doctor` 가 「스키마」·「마이그레이션」에서 초록 |
| **실제는** | 이 작업 환경에 `docker` CLI 가 없다. **Postgres 는 이미 떠 있어서** `migrate` 로 001→003 을 적용하고 그 결과로 `doctor` 초록과 계약 테스트 10건을 확인했다 |
| **확인 못 한 것** | 「빈 볼륨에서 시작했을 때 init 스크립트가 실제로 도는가」 하나 |
| **결론** | docker 가 있는 자리에서 `make infra-reset && make infra-up && python -m ardp.app.orchestrator doctor` 를 한 번 돌린다 |

#### `OR-D7`. 「행에 적힌 모듈로 재시도된다」가 사실상 성립하지 않는다

| | |
|---|---|
| **코드 주석은** | `_sender()` — 「모듈 이름은 행에 적힌 것을 쓴다. 표가 바뀌어도 이미 보낸 run 은 자기가 보내진 모듈로 재시도된다」 |
| **실제는** | `claim()` 이 `(component_id, run)` 으로 좁히므로, 표를 바꾸면 **옛 모듈로 적힌 행은 어느 대기열에도 안 잡힌다.** 재시도가 아니라 정지다 |
| **어느 쪽이 옳은가** | **미정.** 지금 모델에서는 「대기열 = `(component_id, run)`」이 맞고, 그러면 표 변경은 곧 옛 행의 고아화다 |
| **결론** | 표에서 모듈 이름을 바꾸는 절차(옛 행을 새 모듈로 UPDATE 할지, 실패로 닫을지)를 정한다. 지금은 그런 변경이 없어서 드러나지 않는다 |

#### `OR-D8`. `plan.md` 를 이번에도 한 번 덮어썼다 — 복구했다

| | |
|---|---|
| **무엇이** | r4 를 덧붙이려던 `cat >> plan.md <<'EOF'` 가 **또** append 가 아니라 파일 앞쪽을 덮어썼다. [O-19](#o-19) 와 같은 사고다 |
| **복구** | `.ardp/review/ardp-review/docs/components/ardp-app-orchestrator/plan.md` 에 465줄 사본이 있었다. 남아 있던 꼬리 229줄과 **diff 로 동일함을 확인**한 뒤 되돌렸다 |
| **잃은 것** | 없다 |
| **왜 또 났나** | O-19 의 결론(⑴ `docs/` 를 커밋해 untracked 상태를 없앤다)이 **아직 실행되지 않았다.** `plan.md` 는 여전히 git 에 없다 |
| **결론** | **`docs/` 를 커밋한다.** 이것이 두 번째다 |

#### `OR-D9`. `ardp-app-api` 중계 표에 Job 경로를 안 넣었다

| | |
|---|---|
| **왜** | 부를 화면이 화면설계서에 아직 없다. 라우트만 열면 죽은 라우트가 되고, CLAUDE.md §3 이 그것을 금지한다 |
| **계약에는 적었다** | `interface.md` §3 의 `OR-IF-*` 행에 「프론트가 부르지 않는다 · 화면이 생기는 날 중계 경로를 연다」를 명시했다 |
| **결론** | 화면 ID 가 정해지면 그때 `ardp-app-api` 중계 표 + `make codegen` |

#### `OR-D10`. P2 게이트는 여전히 닫혀 있다

| 선행조건 | 지금 |
|---|---|
| `ardp-governance` 가 서비스로 뜬다 | **거짓** — 소스에 `FastAPI` 도 `serve` 도 없다 |
| GM 이 Governance 기준 저장소와 버전을 갖는다 | **거짓** |
| `interface.md` 에 `GV-IF-*` 가 선언돼 있다 | **거짓** |

`OR-301`~`OR-306` 은 착수하지 않았다. 게이트를 열기 전의 착수는 「없는 것을 부르는 코드」를 만드는 일이다.

---

## 닫힌 항목 — r4 에서

| | 어떻게 닫혔나 |
|---|---|
| **O-17** 콜백 토큰을 없앤 전제(:3071 내부망 전용)를 집행하는 것이 없다 | **닫힌다** (`OR-105`). 토큰을 되살렸다. 이제 :3071 이 밖으로 열려도 남의 run 을 옮길 수 없다 |
| **O-18** `ardp-domainAgent` 인가 `ardp-domain-agent` 인가 | **닫힌다** (`OR-202`). kebab-case 로 통일했고 `interface.md` §1 표도 같이 고쳤다. 개발 DB 는 행이 0건이라 이관이 필요 없었다 |
| **O-19** `plan.md` 본문 유실 | **안 닫혔다.** 근본 원인(`docs/` 가 untracked)이 그대로라 [`OR-D8`](#or-d8-planmd-를-이번에도-한-번-덮어썼다--복구했다) 로 재발했다 |
| **O-1** 새 상태 기계가 Dagster 에 연결되지 않았다 | **완전히 닫힌다** (`OR-207`). 5단계 전부 배선됐다. 남은 것은 담당 컨테이너의 `/execute` 표면이지 배선이 아니다 |
