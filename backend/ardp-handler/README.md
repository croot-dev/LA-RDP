# ardp-handler

워크플로우 엔진 **어댑터**. 현재 구현은 Dagster.

> **컴포넌트 문서는 [`docs/`](docs/)** 에 있다.
> 여기는 「이 폴더를 열었을 때 무엇이 보이는가」만 적는다 — 소유표·상태표·API 표면을
> 여기 다시 적으면 정본이 둘이 되고, 어느 쪽이 이겼는지 실행해 봐야 알게 된다 (CLAUDE.md §8).

---

## 무엇이 여기 있는가 (백엔드 컴포넌트 공통 폴더 규약, 2026-09-04)

```
docs/                      컴포넌트 문서 (architecture · operations · schema · testing)
schema/
└── ddl/                   DDL 정본 — migrate 가 번호 순서로 적용. 휠에 같이 실린다
src/                       개발 소스. import 패키지명은 `src` (ardp-app-api 와 같은 규약)
├── definitions.py         배선 — dagster 를 import 하는 «유일한» 파일
├── stages/                전이 — 엔진 없이 도는 평범한 함수
│   ├── table.py             PIPELINE: 순서 · 담당 컴포넌트 · 부를 모듈 · 묶음 단위
│   └── runner.py            그 표 1줄을 실제로 돌린다 (선점 · 커밋 시점)
├── adapters/              바깥과 말하는 것
│   ├── protocol.py          ExecuteRequest · ExecuteAccepted · CallbackResult
│   ├── component.py         HTTP — Transient(429·연결거부·health) 와 실패를 가른다
│   └── transitions.py       Postgres — 선점 · 전이 · 계보(orc_run_edge) · Job 생애
├── state.py               우리가 소유하는 테이블의 파이썬 모양
├── identity.py            run_id 를 «계산»한다 (재료 4개) · 콜백 토큰
├── uri.py                 산출물 주소를 «우리가» 정한다 (output_uri)
├── api.py                 콜백 수신 (:3071) — dagster 를 모른다
└── workspace.yaml         Dagster 가 이 모듈을 찾는 지점
tests/                     단위 테스트만 — DB 없이 돈다
integration-tests/         실제 Postgres 가 필요한 검사 — 없으면 skip
```

> ⚠️ import 패키지명이 `src` 라서 **루트 검사용 `.venv` 에는 설치되지 않는다**
> (ardp-app-api 의 `src` 와 top-level 충돌). `make ui`·`doctor`·테스트는 전부
> 모듈 `.venv` 에서 돈다. 실행: `uv run --package ardp-handler python -m src <cmd>`.

**셋의 경계가 이 컴포넌트 설계의 전부다.**

| | 아는 것 | 모르는 것 |
|---|---|---|
| `definitions.py` | dagster · 언제 부를지 | 무엇을 하는지 |
| `stages/` | 전이 규칙 · 순서 | dagster · HTTP · SQL |
| `adapters/` | HTTP · SQL | 순서 |

`stages/` 가 엔진을 모르는 것이 **규칙 3(오케스트레이터를 지워도 파이프라인이 선다)의
실체**다. `tests/architecture/test_03_orchestrator_free.py` 가 그것을 집행한다 —
`dagster` 를 import 하는 파일이 `definitions.py` 밖으로 새면 실패한다.

## 파이프라인 — `(component_id, run)` 의 순서열

```
1  ardp-connector     / main                 1-file   수집
2  ardp-extractor     / main                 1-file   파싱·구조·청크
3  ardp-domain-context-semantic  / semantic_analysis   1-file   파일별 의미 분석
4  ardp-domain-context-relation  / relation_analysis   n-file   관계 분석          ← 배리어
5  ardp-packager      / bundling             n-file   팩 봉인            ← 배리어
6  ardp-packager      / publishing           n-file   목적지로 발행      ← 배리어 · 목적지
```

**단계 신원은 «짝»이다.** `ardp-connector` 가 1번과 5번에 두 번 나오므로
`component_id` 하나로는 안 갈린다. `run`(모듈)이 그 둘을 가른다.

`n-file` 은 배리어다 — Job 의 앞단계가 «전부» 끝나야 1건이 생긴다.
`ordinal=0` 이라 `run_id` 가 Job 당 하나로 결정되고, 중복은 `ON CONFLICT` 가 접는다.

## 지금 배선된 것

```
activate_jobs   센서 30초   RUNNING 인데 run 이 0건인 Job → 1단계 run 생성
dispatch_* × 6  센서 30초   REQUESTED 인 그 단계 run → POST /{모듈}/execute
asset_events    센서 30초   끝난 단계 → 에셋 실체화(런 없이) · 시작된 Job → 파티션 등록
ardp/* × 6      에셋       Job 파티션 × 단계. 백필 = 실패한 run 만 다시 연다 (docs/architecture.md)
sweep_runs      스케줄 10분  만료된 run 회수 — 콜백 유실을 되돌리는 유일한 장치
```

`make ui` → **잡 9개 · 센서 8개 · 스케줄 1개 · 에셋 6개.** 전부 기본 `STOPPED` 다 —
`dagster dev` 를 띄우는 것만으로 실제 DB 에 자동 처리가 시작되면 안 된다.
켜는 것은 `python tools/dagsterctl.py sensor on <이름>`.

**`dispatch_*` 를 루프로 만들지 않는다.** `dg.op(...)(fn)` 로 만들면 데코레이터가
사라져 `test_09` 의 검사 넷이 영원히 skip 된다 — 이 리포에서 4번 반복된 사고다.
단계가 다섯이므로 op 도 손으로 다섯 번 적는다.

담당이 `/execute` 를 아직 안 여는 단계도 배선은 있다. 「없다」는 `doctor` 가
회색으로 말하고, 대기열은 담당이 뜨는 순간 흘러간다.

## `run_launcher` 와 `executor` 는 다른 것이다

```
run_launcher  런 1개에 파드 1개
executor      op 1개에 파드 1개   ← definitions.py 가 선언하는 쪽
```

op 를 나누는 이유(파드 크기·풀 분리)는 **executor 가 있어야 실현된다.**
executor 없이 op 만 나누면 한 파드 안에서 순서만 갈릴 뿐이다.
어느 쪽인지는 config 가 정한다 — 배선에서 분기하지 않는다.

## 일부러 쓰지 «않는» 것

「다 들어갔나」를 판단하려면 **안 넣은 것과 그 이유**가 같이 적혀 있어야 한다.

| 개념 | 왜 |
|---|---|
| `DagsterType` | 계약은 `adapters/protocol.py` 와 `contracts/interface.md` 가 소유한다. 두 벌로 만들지 않는다 |
| op `config_schema` / `RunConfig` | 설정의 소스는 루트 `.env` 하나다 (규칙 2). Dagster 설정과 섞으면 진실이 둘이 된다 |
| `@success_hook` / `@failure_hook` | 훅으로 알림을 보내면 오케스트레이터가 통신 채널을 알게 된다 |
| `dagster-pipes` | 출력 계약이 Dagster 스펙에 묶인다 |
| `AutomationCondition` | 센서로 충분하다. 자동 구체화는 비용이 조용히 새는 지점이라 명시적으로 켠다 |
| `IOManager` (봉투) | **이 모델에는 봉투가 없다.** 전이는 DB `status` 가 바뀌는 것이고, 산출물은 `output_uri` 에 있다. 값을 나르기 시작하면 저장소가 둘이 되고 엔진 교체가 막힌다 |
| 파일 단위 파티션 | 파일 1개를 파티션으로 표현하면 100만 파티션이 된다. 실행 단위는 `job_id × component_id × run_id` 이고 그것은 DB 의 행이다 |
| `uvicorn[standard]` | 선언 안 한 가속기(`httptools`)를 uvicorn 이 집으면 우리 동작이 형제 설치 상태에 갈린다. `serve()` 가 `http="h11"` 을 명시하는 이유 (result.md O-20) |

## 엔진을 바꾼다면

`stages/` 와 `adapters/` 는 손대지 않고 `definitions.py` 만 다시 쓴다.
바꿀 수 있는지 확인하는 방법은 하나다 — **배선을 걷어내고 `stages/external.run_submit()`
을 그냥 부른다.** 그것이 도는 한 엔진은 갈아 끼울 수 있다.

## 손으로 불러 보기

저장소 **루트**에서 부른다 — 설정은 실행한 폴더의 `.env` 를 읽는다 (루트 `.env` 하나).

```bash
H="UV_PROJECT_ENVIRONMENT=backend/ardp-handler/.venv uv run --package ardp-handler --frozen python -m src"
env $H doctor    # 정의 로드 · Postgres · 스키마 · 컴포넌트별 health
env $H demo      # 단계 한 장 — 담당 · 모듈 · 묶음 · 다음
env $H status    # 살아 있는 run 의 수 — 콜백 유실의 유일한 신호
env $H migrate   # schema/ddl/*.sql 중 안 돌린 것만 적용
env $H serve     # 콜백 받는 문 (:3071)
```

**컴포넌트 없이 한 바퀴 돌려 보기:**

```bash
python tools/fake_processor.py 9101                 # 다른 터미널
python tools/fake_processor.py 9101 --busy          # 429 — attempt 가 안 올라야 한다
python tools/fake_processor.py 9101 --silent        # 콜백 유실 — 스윕이 잡아야 한다
python tools/fake_processor.py 9101 --runs parse    # 모듈 불일치 — doctor 가 빨개야 한다
python tools/fake_processor.py 9101 --quiet-runs    # /health 에 runs 를 안 싣는다
```

5단계를 통째로 돌려 보는 것은 `tests/contract/test_orchestrator_pipeline.py` 가
한다 — 가짜를 포트 4개로 띄우고 **실제 Postgres · 실제 HTTP** 로 한 바퀴 돈다.
인프라가 없으면 실패가 아니라 skip 이다.

## 통합 테스트 — 실제 Postgres 가 필요하다

Job 등록은 거의 전부가 SQL 이다. 접속 정보 사본을 고정하고, 커넥터의 스캔을 조인해
대상을 생성하고, `run_id` 를 DB 가 계산한다. 가짜 저장소로는 아무것도 증명되지 않는다.

```bash
docker compose up -d postgres        # 55434 포트. .env.test 가 그 주소를 가리킨다
uv run pytest tests -q
```

**DB 가 없으면 실패가 아니라 skip 이다.** 실패로 두면 도커 없이 작업하는 사람의
`make check` 가 항상 빨갛고, 그러면 그 사람이 이 파일들을 삭제한다.

⚠️ **전용 DB 여야 한다.** 픽스처가 `DROP SCHEMA ardp CASCADE` 를 실행한다.
로컬이 아닌 호스트는 `conftest.py` 가 아예 거절한다.

커넥터 테이블(`scans`, `scan_items`, `connections`)은 **커넥터의 실제 DDL 파일**을
그대로 적용해 만든다. 비슷한 표를 직접 작성해 두면 저쪽이 컬럼을 바꿔도 검사가 계속
통과하고, 그것이 DB 를 공유하기로 하면서 우리가 지게 된 위험이다.

## 검사

| 규칙 | 테스트 |
|---|---|
| 3 — 엔진을 아는 곳은 배선뿐 | `tests/architecture/test_03_orchestrator_free.py` |
| 6 — 얇다 · 값을 나르지 않는다 | `tests/architecture/test_09_orchestrator_thinness.py` |
| 10 — Transient 는 실패가 아니다 | `tests/test_transient_is_not_failure.py` |
| 10 — `attempt` 는 run 의 것 | `tests/test_attempt_is_scoped_to_the_run.py` |
| 10 — 어떤 실패도 무한 재시도되지 않는다 | `tests/test_failure_is_bounded.py` |
| — Job 은 네 경로 전부에서 닫힌다 | `tests/test_job_closes_on_every_path.py` |
| — 마지막으로 끝난 run 이 실패여도 배리어가 열린다. terminal 경로는 전부 `close_run` 을 지난다 | `tests/unit/test_barrier_opens_after_a_failed_last_run.py` · `tests/integration/test_barrier_after_failure.py` |
| — 커넥터 단계의 요청은 `parameters.job_connection_id` 로 사본을 가리킨다 | `tests/unit/test_execute_carries_the_job_connection.py` |
| — `run_type` 은 key 가 아니다 | `tests/test_run_type_is_not_a_key.py` |
| — 파이썬과 DB 가 같은 `run_id` 를 만든다 | `tests/integration/test_run_identity_agrees_with_python.py` |
| — 등록이 접속 정보를 고정하고 대상을 생성한다 | `tests/integration/test_job_registration.py` |
| 11 — 계약에 있는 기능은 테스트에도 | `tests/unit/test_ardp_handler.py` (`or_if_001`~`or_if_006`) |
| — 5단계가 실제로 한 바퀴 돈다 | `tests/contract/test_orchestrator_pipeline.py` |
