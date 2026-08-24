# `ardp-app-orchestrator` (:3070) — 개발 가이드

> 만들기 «전»에 정한 것. 사실은
> [`../components/ardp-app-orchestrator/`](../components/ardp-app-orchestrator/),
> 차이는 [`drift.md`](../components/ardp-app-orchestrator/drift.md).

## 1. 맡는 것

**순서와 트리거만 정하고, 일은 각 컴포넌트 API 를 불러 시킨다.**

그리고 **파이프라인의 진행 상태를 소유한다** — 그것이 이 컴포넌트가 얇으면서도
지워지면 안 되는 이유다.

### 경계

| 여기가 한다 | 여기가 안 한다 |
|---|---|
| 상태 전이 · 선점 · 재시도 판정 | 파일을 받거나 보내는 일 (connector) |
| 컴포넌트에 제출하고 폴링 | 파싱·분석 (외주) |
| Job 지시서 관리 (`job` · `job_file`) | 번들 봉인 (packager) |
| 배리어 판정 — 「Job 의 파일이 전부 끝났나」 | 판정 규칙 (governance) |
| Dagster 배선 (`@op` · `@job` · `@sensor`) | 단계의 «본문» |

## 2. 규칙이 여기서 뜻하는 것

| 규칙 | 여기서는 |
|---|---|
| **3** — 지워도 파이프라인이 선다 | 전이 로직은 `stages/` 의 **평범한 함수**에 있고 `dagster/` 는 얇은 배선이다. **`dagster` 를 import 하는 곳이 폴더 하나로 보이는 것**이 이 규칙의 실체다 |
| **4** — 형제 import 금지 | 컴포넌트를 `import` 하지 않는다. `httpx` 로 부른다. 그래서 컴파일되지 않은 이 이미지로 엔진 소스가 새지 않는다 |
| **7** — 얇다 | op ≤ 12줄, 자산 ≤ 20줄. **본문이 길어지는 것은 기능이 여기로 새고 있다는 신호다** — op 는 「컴포넌트 호출 한 번」이다 |
| **9** — 관측 SDK 는 조립하는 곳에만 | 여기는 조립하는 곳이므로 SDK 를 가져도 된다 |
| **12** — 교체해도 제품은 선다 | **여기가 그것을 «집행»하는 자리다.** 아래 §3 |

## 3. ADR 이 요구하는 것

### ADR 0012 — 실행 단위와 전이

- **실행 단위는 `job_id × file_id`.** `partition` 축을 만들지 않는다.
- **제출과 폴링을 나눈다.** 처리가 1분~1시간이라 붙잡고 있으면 런이 실행 슬롯을 점유한다.
- **전이는 DB `status` 로만.** 단계가 다음 단계에 값을 넘기지 않는다 — **봉투를 만들지 않는다** (ADR 0007 대체).
- 선점은 `FOR UPDATE SKIP LOCKED` + **즉시 커밋**. 잠금을 처리 내내 쥐면 490번째에서 죽었을 때 앞의 489건이 롤백된다.
- 죽은 런의 선점은 `stale_claim` 만료로 **자동 회수**. 별도 청소 작업을 두지 않는다.
- 콜백과 폴링이 **둘 다** 전이할 수 있다. 갈라지지 않는 이유는 양쪽이 같은 조건부
  UPDATE(`WHERE status = 제출상태`)를 거치기 때문이다. **별도 잠금을 만들지 않는다.**
- §4 — `job` · `job_file` · `pipeline_file` · `pipeline_file_event` 를 **소유한다.**
- §6 — **리니지 정본은 `pipeline_file_event`.** Dagster asset 은 **컴포넌트 단위 7개**의
  «창»이고 파티션을 갖지 않는다. 파일 단위를 asset 으로 표현하면 100만 파티션이 되고
  Dagster 가 못 버틴다. 무엇보다 **엔진을 지우면 계보가 사라진다.**

### ADR 0011 — 무중단의 «집행자»

**「나쁜 순간」을 실패가 아니라 «아직»으로 다룬다.**

| 신호 | 처리 |
|---|---|
| 429 · **연결 거부 · 타임아웃** (`Transient`) | 선점만 놓고 **재시도 횟수를 올리지 않는다** |
| 5xx | 실패 — 있는데 깨졌다 |
| 4xx | 실패 — 요청이 틀렸다 |

> 연결이 안 되는 것과 연결됐는데 500 을 받는 것은 **다른 사건**이다.
> 이것을 안 가르면 컴포넌트가 90초만 안 떠도 (센서 30초 × 한계 3회) 그 배치가 영구 `FAILED` 다.

**`attempt_count` 는 「이 단계에서 연속 몇 번」이지 「평생 몇 번」이 아니다.**
전진(`complete`)할 때 0 으로 되돌린다. 안 되돌리면 재시도 한계가 **수명 제한**으로
작동해서, 오래 살아남은 파일일수록 죽기 쉬워진다.

되돌리지 **않는** 자리도 명확하다 — `touch()`(아직 running)와 `release()`(일시적)는
전진이 아니다.

### ADR 0013 §3 — 거버넌스는 단계가 아니다

컨베이어에 `GOVERNED` 상태를 **끼우지 않는다.** 판정은 각 컴포넌트가 자기 일 전에
묻는 «조건»이다. 단계로 만들면 「판정만 통과하고 아무 일도 안 한」 파일이 생긴다.

### ADR 0014 §2 — 배포는 두 번 부른다

번들은 packager 에, 목적지 전송은 connector 에. **두 컴포넌트를 순서대로 부르는 것**이
배리어 이후의 일이다.

## 4. 만들 때 순서

1. **계약을 먼저** — `state.py` 의 `Status` · `Step` · `PipelineFile` · `FileEvent`.
   **이것은 core 가 아니라 여기의 것이다** — 쓰는 것이 오케스트레이터 하나이므로
   core 에 올리면 여섯이 같이 재배포되는 비용만 생긴다 (drift C-8).
2. **전이표** (`stages/table.py`) — 상태 이름과 「누가 잇는가」가 한 자리에 있다.
3. **선점 골격** (`stages/runner.py`) — 커밋 시점이 설계의 전부다.
4. **컴포넌트 클라이언트** (`adapters/component.py`) — `Transient` 분류를 여기서 정한다.
5. **상태 기계** (`adapters/transitions.py`) + `schema/` DDL + `migrate` 명령.
6. **제출/폴링 단계** (`stages/external.py`) · `discover.py`.
7. **Dagster 배선** (`dagster/`) — job 하나 = 파일 하나, 센서 하나 = 파일 하나.
8. **Job API** (`/jobs/definitions/*`) → `ardp-app-api` 중계.
9. `make check` · `make test-orchestrator`.

## 5. 하면 안 되는 것

- **컴포넌트를 import 한다** — 규칙 4. `httpx` 로만 만난다.
- **단계를 직접 실행하는 코드를 둔다** — 실행은 담당 컴포넌트의 일이고,
  여기는 HTTP 로 «요청»만 한다. (`ardp.core.pipeline` 은 ADR 0012 로 사라졌다)
- **`stages/` 나 `adapters/` 에서 `dagster` 를 import 한다** — 그 순간 규칙 3 이
  문장으로만 남는다. 엔진을 아는 것은 `definitions.py` 뿐이다.
- **op 본문이 12줄, 자산이 20줄을 넘는다** — 기능이 여기로 새고 있다.
- **단계가 다음 단계에 값을 넘긴다** — 전이는 DB `status` 가 바뀌는 것이다.
  봉투를 되살리면 저장소가 둘이 된다.
- **연결 거부를 실패로 센다** — 무중단 교체가 즉시 불가능해진다.
- **`attempt_count` 를 전진 시 안 되돌린다** — 수명 제한이 된다.
- **진행 상태를 메모리에 둔다** — 재시작 = 유실이다.
- **Dagster asset 에 파티션을 붙인다** — 창이 금고가 되려는 중이다.
- **단계가 다음 단계를 «호출»한다** — 연결은 DB `status` 안에 있다.
- **콜백/폴링 레이스를 막으려 별도 잠금을 만든다** — 조건부 UPDATE 하나면 된다.

## 6. 완료 판정

| 무엇이 초록이면 | |
|---|---|
| `tests/architecture/test_03_orchestrator_free.py` | 지워도 파이프라인이 선다 |
| `tests/architecture/test_09_orchestrator_thinness.py` | 얇다 · `dagster/` 경계가 보인다 |
| `test_transient_is_not_failure.py` (8건) | 일시적 신호를 실패로 세지 않는다 · **5xx 는 여전히 실패다** |
| `test_attempt_count_resets.py` (5건) | 전진하면 리셋, `touch`/`release` 는 안 함 |
| **계약 테스트** — 실제 Postgres 에서 `attempt_count` 가 0 이 된다 | 구조 검사만으로는 컬럼 이름이 틀려도 통과한다 |
| `python -m ardp.app.orchestrator doctor` | 자기 환경에서 선다 |

> **계약 테스트는 아직 없다** — `schema/` 가 생겨야 붙을 자리가 생긴다.
