# 오케스트레이터 발송 구성 변경안

- 작성일: 2026-10-23
- 대상: `backend/ardp-app-orchestrator`, `deploy/dagster/dagster-local.yaml`
- 기준: main `70d6cb6` 의 코드, `deploy/dagster/dagster-local.yaml`, `.env.example`, 개발서버 `.env`(2026-10-23 조회), Dagster 1.13.17 소스
- 범위: 최소 수정. yaml 4항목, 센서 틱 1줄, 센서의 빈 런 거르기(`has_work` 몇 줄)만 바꾼다. 발송 런 안의 로직(선점 · 순차 발송 · 타임아웃 · 콜백)은 바꾸지 않는다
- 전제: 운영에서 Dagster UI 로 발송 잡을 직접 실행하지 않는다. 런은 센서와 스케줄만 띄운다

## 요약

2026-10-15 에 extractor 발송 런 2개가 Dagster 실행 자리 2개를 모두 차지해서, 수집 · Job 시작 · 만료 회수가 최대 27분 멈췄다. 단계마다 실행 자리를 1개씩 보장해서, 느린 단계가 다른 단계를 막지 않게 한다.

| # | 파일 | 변경 | 해결하는 것 |
|---|---|---|---|
| 1 | `deploy/dagster/dagster-local.yaml` | 실행 자리 2 → 10, 센서별 동시 실행 1개 | 단계 사이의 자리 다툼과 한 단계의 자리 독점. 같은 단계 발송 런의 동시 실행(중복 발송 경로) |
| 2 | 같은 파일 | `run_monitoring` 켬 (Dagster 런 최대 25분, 감시 30초) | 1 의 부작용. 죽은 Dagster 런 1개가 그 단계를 멈추는 것 |
| 3 | 같은 파일 | `retention` (틱 기록 skipped 1일 · success 14일 · failure 30일) | 4 로 늘어나는 틱 기록 |
| 4 | `src/definitions.py:226` | 센서 틱 30초 → 10초 | 대기열 반응 시간 |
| 5 | `src/stages/external.py:709` `has_work` | 선점 가능 건수가 0이면 Skip | 컴포넌트가 상한까지 처리 중일 때 뜨는 빈 런 |

1 · 2 는 반드시 함께 적용한다. extractor 의 처리 속도는 바뀌지 않는다. 근본 원인인 extractor 의 늦은 202 응답은 extractor 담당이 고칠 영역이다.

## 용어

| 용어 | 뜻 |
|---|---|
| ARDP run | 컴포넌트 1개가 처리하는 작업 1건. ardp DB `ardp.orc_run` 의 행 1개이고 `run_id` 로 구분한다 |
| Dagster 런 | Dagster 가 잡을 1회 실행한 것. dagster DB 에 기록된다. ARDP run 과 다른 개념이다 |
| 발송 런 | 단계마다 있는 Dagster 런. `REQUESTED` 인 ARDP run 을 최대 200건 선점해서 컴포넌트에 `POST /execute` 를 1건씩 보낸다 |
| 선점 | 발송 런이 보낼 ARDP run 을 DB 에서 가져가는 것. `requested_at` 에 시각을 기록하고 바로 커밋한다 |
| 선점 만료 | 선점 후 30분(`ARDP_STALE_CLAIM_MINUTES`)이 지나도 `REQUESTED` 인 건은 다른 발송 런이 다시 선점할 수 있다 |
| in-flight 상한 | 컴포넌트에 보내 놓고 콜백을 기다리는(`RUNNING`) ARDP run 의 최대 건수. 모듈마다 따로 센다 |
| 실행 자리 | Dagster 가 동시에 실행할 수 있는 Dagster 런 수 (`max_concurrent_runs`) |
| 빈 런 | 센서가 띄웠지만 0건을 선점하고 끝나는 발송 런 |

## 1. 현재 구성

### 1.1 단계별 구성

| 순번 | 단계 (component / module) | 컨테이너 | run_type | Dagster 잡 | 트리거 | in-flight 키 | 상한 (.env.example / 개발서버 .env) |
|---|---|---|---|---|---|---|---|
| — | Job 시작 | 오케스트레이터 | — | `activate_jobs` | 센서 30초 | — | Job 200개씩 |
| 0 | governance / policy_snapshot | governance | n-file. Job 당 1건이고 Job 시작 때 바로 열린다 (배리어 아님) | `dispatch_governance_policy_snapshot` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_GOVERNANCE` | 10 / 10 |
| 1 | connector / main | connector | 1-file | `dispatch_connector_main` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_CONNECTOR` | 200 / 200 |
| 2 | extractor / main | extractor | 1-file | `dispatch_extractor_main` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_EXTRACTOR` | 200 / 200 |
| 3 | domain-context-semantic / semantic_analysis | domain-context | 1-file. 보내기 전에 판(gov.json)을 복사한다 | `dispatch_domain_context_semantic_analysis` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_DCE` | 20 / 20 |
| 4 | domain-context-relation / relation_analysis | domain-context | n-file. 배리어 — 그 Job 의 의미 분석이 모두 끝나야 1건이 생긴다 | `dispatch_domain_context_relation_analysis` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_DCE` | 20 / 20 |
| 5 | packager / bundling | packager | n-file (배리어) | `dispatch_packager_bundling` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_PACKAGER` | 10 / 10 |
| 6 | packager / publishing | packager | n-file (배리어) | `dispatch_packager_publishing` | 센서 30초 | `ARDP_IN_FLIGHT_LIMIT_PACKAGER` | 10 / 10 |
| — | 만료 회수 | 오케스트레이터 | — | `sweep_runs` | 스케줄 `*/10 * * * *` (매일 10분마다, 매시 0 · 10 · 20 · 30 · 40 · 50분) | — | 200건씩 |
| — | 에셋 기록 | 오케스트레이터 | — | 런을 띄우지 않는다. 센서가 직접 기록한다 | 센서 30초 | — | — |

- 단계 정의는 `src/stages/table.py` 의 `PIPELINE` · `POLICY`, 잡 · 센서 · 스케줄은 `src/definitions.py` 에 있다.
- in-flight 상한은 `limit_for(stage.component)` 로 읽고(`src/settings.py:128`), 처리 중 건수는 `open_count(module_id)` 로 모듈마다 센다(`src/stages/external.py:134-137`, `src/adapters/transitions.py:769`). 그래서 의미 분석이 20건을 채워도 관계 분석은 따로 20건을 보낼 수 있고, domain-context 컨테이너에는 합쳐서 최대 40건이 들어간다. packager 도 같아서 합쳐서 최대 20건이다.
- 센서 8개와 스케줄 1개는 같은 순서로 판단한다.
  1. 같은 잡의 Dagster 런이 `QUEUED` · `NOT_STARTED` 로 있으면 Skip 한다 (`_already_waiting`, `src/definitions.py:235`).
  2. 선점할 수 있는 `REQUESTED` 가 없으면 Skip 한다 (`has_work`, `src/stages/external.py:709`).
  3. 둘 다 아니면 Dagster 런 1개를 요청한다.

### 1.2 공통 수치

| 항목 | 값 | 위치 | 의미 |
|---|---|---|---|
| 실행 자리 | 2 | `deploy/dagster/dagster-local.yaml:33` | 1.1 의 잡 전부가 이 2자리를 나눠 쓴다 |
| 단계별 동시 실행 제한 | 없음 | 같은 파일 | 한 단계가 2자리를 모두 차지할 수 있다 |
| `run_monitoring` | 없음 (Dagster 기본값은 꺼짐) | 같은 파일 | 프로세스가 죽어 `STARTED` 로 남은 Dagster 런을 정리하지 않는다 |
| 센서 주기 | 30초 | `src/definitions.py:226` `_INTERVAL` | 최소 간격이며 정확한 주기는 보장하지 않는다 |
| 잡당 대기 Dagster 런 | 최대 1 | `src/definitions.py:231` `_NOT_YET_STARTED` | `QUEUED` · `NOT_STARTED` 만 센다. 실행 중인 런은 세지 않는다 |
| 발송 런 1회 선점 건수 | `min(200, in-flight 상한 − 처리 중 건수)` | `ARDP_CHUNK_SIZE=200`, `src/adapters/component.py:235` | 0건이어도 발송 런은 실행된다 |
| 선점 순서 | `priority DESC, created_at` | `src/adapters/transitions.py:465` | 먼저 등록한 Job 의 run 부터 선점한다 |
| 선점 만료 | 30분 | `ARDP_STALE_CLAIM_MINUTES=30` | 지나면 아직 보내지 않은 건을 다른 발송 런이 다시 선점할 수 있다 |
| `/execute` 타임아웃 | 30초 | `src/adapters/component.py:123` | 코드 고정값이다 |
| 콜백 대기 만료 | 120분 | `ARDP_EXECUTE_TIMEOUT_MINUTES=120` | 넘으면 `sweep_runs` 가 되돌린다 |
| 시도 횟수 | 1 | `ARDP_MAX_ATTEMPT_COUNT=1` | 첫 실패를 바로 확정한다 |
| Dagster 런 1개당 프로세스 | 2 | `src/definitions.py:29` `multi_or_in_process_executor` | 런 프로세스와 step 프로세스 |
| 발송 방식 | 1건씩 순차 | `src/stages/external.py:187` `_sender` | 건마다 202 를 받고 그 건을 `RUNNING` 으로 커밋한 뒤 다음 건을 보낸다 |

### 1.3 흐름

```
[ardp DB orc_run]             [Dagster]                                  [컴포넌트]
 REQUESTED 대기열              센서 (30초)
  (모듈별)        ──has_work──▶ 대기 런 없음 + 일 있음 → Dagster 런 요청
                                   │
                                   ▼
                               Dagster 런 대기열 (QUEUED, 잡당 최대 1)
                                   │  실행 자리 2개 (전 잡 공유)
                                   ▼
                               발송 런 실행
                                ① GET /health
                                ② 선점: min(200, 상한 − 처리 중) 건, 커밋
                                ③ 1건씩 POST /execute ─────────────────────▶ 202
                                   202 받으면 그 건을 RUNNING 으로 커밋
                               발송 런 종료, 자리 반환
                                                                             처리
 콜백 수신 (:3071, Dagster 자리를 쓰지 않는다) ◀──────────────── POST callback
  COMPLETED → 다음 단계 run 을 REQUESTED 로 생성
```

ARDP run 의 상태는 다음 순서로 바뀐다. 발송 런이 맡는 것은 `RUNNING` 까지다.

```
REQUESTED ──(발송 런이 202 받음)──▶ RUNNING ──(컴포넌트 콜백)──▶ COMPLETED / FAILED
```

### 1.4 현재 구성에서 생기는 문제

| # | 문제 | 원인 | 증상 |
|---|---|---|---|
| 1 | 실행 자리 공유 | 실행 자리 2개를 모든 잡이 공유한다 | extractor 발송 런 2개가 자리를 모두 차지하면 수집 · Job 시작 · 만료 회수가 멈춘다. 2026-10-15 에 connector 발송 런이 27분 대기했다 |
| 2 | 한 단계의 자리 독점 | 단계별 제한이 없고, 센서는 실행 중인 런을 세지 않는다 | 같은 잡이 실행 중 1개와 대기 1개를 갖는다. 다른 자리가 비면 대기 런이 실행되어 한 단계가 2자리를 모두 차지한다 |
| 3 | 같은 ARDP run 중복 발송 | 선점 만료 30분, 순차 발송, 같은 단계 발송 런 2개 동시 실행 | 발송 런 1회가 30분을 넘기면 아직 보내지 않은 건이 다시 선점 가능해진다. 같은 단계의 다른 발송 런이 그 건을 보내고, 원래 런도 메모리의 목록대로 같은 건을 보내므로 `/execute` 가 2번 나갈 수 있다. DB 상태는 한 번만 바뀌지만 컴포넌트는 2번 처리한다 (실제 발생 여부는 미확인) |
| 4 | extractor 응답 지연 | extractor `/execute` 가 건당 평균 8.7초 | 계약은 접수 즉시 202 반환인데 처리를 마친 뒤 응답하는 것으로 보인다. 190건이면 발송 런 1개가 약 28분 동안 끝나지 않는다. extractor 담당 영역이다 |
| 5 | 빈 런 | `has_work` 는 `REQUESTED` 가 있는지만 보고 선점 가능 건수는 보지 않는다 | 대기열에 일이 있어도 컴포넌트가 in-flight 상한까지 처리 중이면 선점 가능 건수가 0이다. 그래도 센서가 발송 런을 띄우고, 그 런은 0건을 선점하고 끝난다. 대기열이 비어 있으면 센서가 Skip 하므로 빈 런이 생기지 않는다 |

## 2. 변경할 구성

### 2.1 변경 원칙

- `deploy/dagster/dagster-local.yaml` 의 4항목, `src/definitions.py` 의 `_INTERVAL` 1줄, `src/stages/external.py` 의 `has_work` 만 바꾼다.
- 실행 자리를 늘리고 단계별로 1개씩 제한해서 문제 1 · 2 를 해결한다. 같은 단계 발송 런이 동시에 돌지 않으므로 문제 3 의 경로도 막힌다.
- 단계별 1개 제한에는 부작용이 있다. 지금 센서가 실행 중인 런을 세지 않는 것은, 프로세스가 죽어 `STARTED` 로 남은 런이 그 단계를 막지 않게 하려는 것이다 (`src/definitions.py:228-230` 주석). 단계별 1개 제한을 걸면 그런 런 1개가 그 단계의 유일한 자리를 계속 차지하고, 새 런은 `QUEUED` 에 머물러 그 단계가 멈춘다. 현재 run launcher(`DefaultRunLauncher`)는 프로세스가 죽은 것을 감지하지 못하므로 `run_monitoring` 의 최대 실행 시간으로 정리한다. **실행 자리 · 단계별 1개 · `run_monitoring` 은 반드시 함께 적용한다.**
- 센서 틱을 30초에서 10초로 줄여 대기열 반응 시간을 줄인다.
- 틱을 줄이면 빈 런(1.4 문제 5)도 3배로 늘어나므로, 센서가 선점 가능 건수가 0인 단계를 Skip 하게 함께 고친다.
- 틱 기록도 3배로 늘어나므로 yaml 에 `retention` 을 넣어 오래된 틱 기록을 지운다.

### 2.2 yaml 변경

```yaml
# deploy/dagster/dagster-local.yaml
concurrency:
  runs:
    max_concurrent_runs: 10
    tag_concurrency_limits:
      - key: dagster/sensor_name
        value: { applyLimitPerUniqueValue: true }   # 센서 이름별로 따로 센다
        limit: 1

run_monitoring:
  enabled: true                 # 기본값이 꺼짐이라 반드시 적는다
  max_runtime_seconds: 1500     # 25분. 선점 만료(30분)보다 짧게 둔다
  poll_interval_seconds: 30     # 감시 주기. 기본값은 120초

retention:
  sensor:
    purge_after_days: { skipped: 1, success: 14, failure: 30 }
  schedule:
    purge_after_days: { skipped: 7, success: 14, failure: 30 }
```

- 실행 자리 10 은 Dagster 런을 띄우는 잡 9개(Job 시작 1 · 발송 7 · 만료 회수 1)가 각자 자리 1개를 갖고 1자리가 남는 값이다.
- 센서가 띄운 Dagster 런에는 `dagster/sensor_name` 태그가 자동으로 붙는다. 센서를 추가해도 yaml 을 고칠 필요가 없다.
- `sweep_runs` 는 스케줄이 띄우므로 태그가 `dagster/schedule_name` 이라 이 제한을 받지 않는다. 10분 주기이고 `_already_waiting` 이 대기 런을 막으므로 실질적으로 1개다.
- `run_monitoring` 의 나머지 설정은 기본값을 쓴다. `start_timeout_seconds` 는 180초이고 `STARTING` 에서 멈춘 런을 실패 처리한다. `cancel_timeout_seconds` 는 180초이고 종료 요청을 받아 `CANCELING` 이 된 런에 적용된다. 최대 실행 시간 경로에는 쓰이지 않는다.

#### `retention` 추천값

`retention` 은 센서 · 스케줄의 **틱 기록**(평가 1회마다 남는 행)만 지운다. Dagster 런 기록과 ardp DB 는 지우지 않는다. 지우는 일은 `orchestrator-ui` 안의 센서 · 스케줄 데몬이 한다.

| 대상 | 틱 결과 | Dagster 기본값 | 추천 | 이유 |
|---|---|---|---|---|
| 센서 | skipped (일이 없어 Skip) | 7일 | **1일** | 틱의 대부분이다. 10초 틱이면 하루 최대 약 7만 8천 건이고, 7일이면 약 54만 건이 쌓인다. 「왜 안 떴나」는 당일 확인이면 충분하다 |
| 센서 | success (런 요청) | 무기한 | **14일** | 언제 어떤 발송 런을 띄웠는지의 기록이다. 런 기록은 따로 남으므로 2주면 장애 추적에 충분하다 |
| 센서 | failure (센서 오류) | 무기한 | **30일** | 드물고 원인 조사에 필요하다 |
| 스케줄 | skipped | 무기한 | **7일** | `sweep_runs` 는 하루 144회라 양이 적다 |
| 스케줄 | success | 무기한 | **14일** | 센서와 같다 |
| 스케줄 | failure | 무기한 | **30일** | 센서와 같다 |

- 기본값은 Dagster 1.13.17 소스 기준이다 (`dagster/_core/instance/config.py:287-306`). yaml 에 없으면 센서 skipped 만 7일 뒤 지워지고 나머지는 지워지지 않는다.
- 값을 `-1` 로 두면 지우지 않는다.

### 2.3 센서 틱 변경

```python
# backend/ardp-app-orchestrator/src/definitions.py:226
_INTERVAL = 10   # 30 → 10
```

- 센서 9개(Job 시작 1 · 발송 7 · 에셋 기록 1)가 모두 `_INTERVAL` 을 참조하므로 한 줄로 전부 바뀐다.
- `sweep_runs` 는 스케줄(`*/10 * * * *`, 매일 10분마다 — 매시 0 · 10 · 20 · 30 · 40 · 50분, 하루 144회)이라 바뀌지 않는다.
- `.env` 값이 아니다. 개발서버는 `orchestrator-ui` 재시작으로 반영된다.
- 이 값을 참조하는 테스트는 없다.

### 2.4 빈 런 거르기

센서가 쓰는 `has_work` 에서, 발송 런이 선점할 건수를 미리 계산해 0이면 Skip 한다.

```python
# backend/ardp-app-orchestrator/src/stages/external.py  has_work (709줄) 끝부분
        if module is None:
            return False  # 카탈로그가 아직 없음 — migrate 전. 런을 띄워 봐야 죽는다
        #: 컴포넌트가 상한까지 처리 중이면 띄워 봐야 0건을 집고 끝난다 — 빈 런.
        #: `run_submit` 이 집을 건수를 정하는 계산과 같다.
        if not budget(
            limit=settings.limit_for(stage.component),
            in_flight=repo.open_count(module.module_id),
            chunk_size=settings.chunk_size,
        ):
            return False
        return repo.pending(module.module_id, stale_minutes=settings.stale_claim_minutes)
```

- 발송 런이 선점 건수를 정하는 계산(`src/stages/external.py:134-137`)과 같은 식이다. 센서가 0으로 판단한 상황은 발송 런을 띄웠어도 0건을 선점하고 끝났을 상황이다.
- `budget` 은 이 파일에서 이미 import 한다. 센서 틱마다 `count(*)` 쿼리가 1개 늘어난다.
- 선점 가능 건수가 0인 동안에는 발송 런이 하던 `/health` 확인과 오래 못 보낸 건의 실패 처리(`abandon_unsent`)가 미뤄진다. 처리 중 건수가 콜백이나 `sweep_runs` 로 줄면 발송 런이 다시 뜨면서 처리된다. 늦어질 뿐 빠지지 않는다.
- 센서가 0을 본 직후 콜백이 와서 자리가 생기면 다음 틱까지 10~15초 기다린다.
- 센서가 「자리가 있다」고 판단한 직후 실행 중인 발송 런이 그 자리를 채우면, 대기열에 들어간 런 1개는 0건을 선점하고 끝난다. 상한이 찰 때 최대 1개이고, 상한이 찬 동안 틱마다 생기지는 않는다 (로컬 확인, 6절).
- 센서의 Skip 사유는 두 경우를 함께 적는다: 「보낼 수 있는 run 이 없다 — 대기열이 비었거나 in-flight 상한」 (`src/definitions.py` `_NOTHING_TO_SEND`).
- `has_work` 를 쓰는 기존 테스트(`tests/unit/test_sensors_do_not_pile_up.py:43`)는 `has_work` 를 바꿔 끼우므로 영향이 없다.

### 2.5 `run_monitoring` 이 Dagster 런을 끊는 방식

Dagster 데몬이 30초마다 실행 중인 Dagster 런을 확인한다. 시작한 지 25분이 넘은 런이 있으면 종료를 요청하고 같은 자리에서 곧바로 `FAILED` 로 확정한다 (`dagster/_daemon/monitoring/run_monitoring.py:248-275`). 런이 끝난 상태가 되므로 자리가 풀리고, 다음 센서 틱에 그 단계의 새 발송 런이 뜬다.

- 자리가 풀리기까지 최대 약 25.5분이다 (25분 + 감시 주기 최대 30초).
- 런이 정상적으로 일하는 중인지는 보지 않는다. `DefaultRunLauncher` 는 프로세스 생존 확인을 지원하지 않아서, 죽은 런과 느린 런을 시간으로만 구분한다.
- Dagster 는 ardp DB 를 건드리지 않는다. ARDP run 은 그 순간의 상태대로 기존 로직을 따른다.

200건을 선점하고 150건을 보낸 발송 런이 25분에 끊긴 경우:

| ARDP run | 상태 | 이후 |
|---|---|---|
| 1~150번 | `RUNNING` | 202 를 받을 때마다 커밋했으므로 그대로 남는다 (`src/stages/runner.py:121-126`). 콜백이 오면 `COMPLETED` 가 된다 |
| 151번 (보내는 중) | `REQUESTED` | 커밋 전이라 되돌아간다. 선점 만료 뒤 다시 보낸다. 컴포넌트가 이미 받았다면 2번 처리한다 |
| 152~200번 | `REQUESTED` | 선점 만료 뒤 다음 발송 런이 보낸다. 손실은 없고 최대 약 5분 늦어진다 |

Dagster 쪽에는 그 발송 런이 `FAILED` 로 기록되고 `claimed` · `ok` 메타데이터가 남지 않는다.

평소에 25분을 넘기는 발송 런은 extractor 뿐이다. connector 는 200건에 약 40초이고, 다른 컴포넌트도 계약대로 202 를 즉시 반환하면 수 초 안에 끝난다. domain-context 의 `/execute` 응답 시간은 측정하지 않았다.

### 2.6 변경 전후 비교

| 항목 | 현재 | 변경 후 |
|---|---|---|
| 실행 자리 | 2 | 10 |
| 단계별 동시 실행 | 제한 없음 | 센서당 1 |
| 단계별 Dagster 발송 런 수 | 실행 중 2 + `QUEUED` 1 | 실행 중 1 + `QUEUED` 1 |
| 같은 단계 발송 런 2개 동시 실행 (중복 발송 경로) | 가능 | 불가 |
| 프로세스가 죽어 `STARTED` 로 남은 Dagster 런 | 계속 남는다. 다른 자리가 있어 단계는 멈추지 않는다 | 최대 약 25.5분 뒤 `FAILED`, 자리가 풀린다 |
| 25분을 넘긴 살아 있는 발송 런 | 끝날 때까지 돈다 | 25분에 끊긴다. 보낸 건은 `RUNNING` 으로 남고 남은 건은 선점 만료 뒤 다시 보낸다 |
| 센서 주기 | 30초 | 10초 |
| 대기열 반응 시간 (ARDP run 이 `REQUESTED` 가 된 뒤 발송 런이 뜨기까지) | 30초 이상 | 10~15초 (센서 데몬이 5초 단위로 돌아 가끔 15초가 된다) |
| 발송 런이 띄우는 최대 동시 프로세스 | 4 (2자리 × 2) | 20 (10자리 × 2). 빈 런이 없으므로 실제로는 일이 있는 단계 수만큼만 뜬다 |
| 틱 기록 | 9개 × 2,880 = 약 2만 6천 건/일. 센서 skipped 만 7일 뒤 삭제, 나머지는 무기한 | 9개 × 8,640 = 약 7만 8천 건/일. skipped 1일 · success 14일 · failure 30일 뒤 삭제 |
| 빈 런 | 상한이 찬 동안 단계마다 틱마다 1개 | 상한이 찰 때 최대 1개. 상한이 찬 동안에는 센서가 Skip 한다 |

### 2.7 변경 후 단계별 구성

1.1 표에서 바뀌는 칸만 적는다. in-flight 상한, 선점 건수, 타임아웃은 그대로다.

| 단계 | 트리거 | 단계별 제한 | 동시 실행 |
|---|---|---|---|
| Job 시작 | 센서 10초 | 적용 | 1 |
| 0 governance / policy_snapshot | 센서 10초 | 적용 | 1 |
| 1 connector / main | 센서 10초 | 적용 | 1 |
| 2 extractor / main | 센서 10초 | 적용 | 1 |
| 3 semantic_analysis | 센서 10초 | 적용 | 1 |
| 4 relation_analysis | 센서 10초 | 적용 | 1 |
| 5 packager / bundling | 센서 10초 | 적용 | 1 |
| 6 packager / publishing | 센서 10초 | 적용 | 1 |
| 만료 회수 | 스케줄 10분 | 미적용 | 실질 1 |

### 2.8 변경 후 흐름 (2026-10-15 상황)

Job1 은 추출, Job2 는 수집(1,500건), Job3 은 의미 분석 단계에 있는 경우다.

```
시간 ─────────────────────────────────────────────────────────────────▶
       0분          1분                      25분              30분

자리①  [extractor 발송 런 A ··················· 25분에 끊김][B ·········
자리②  [conn][conn][conn][conn]…  런 1개 200건 약 40초, 다음 런까지 10~15초, 1,500건 약 6분
자리③  [semantic][semantic][semantic]…
자리④  [sweep]                    [sweep]                    [sweep]
자리⑤~⑩ 비어 있음 (Job 시작 · governance · relation · packager 용)
```

느린 단계는 자기 단계만 느려지고 다른 단계를 막지 않는다. extractor 의 처리 속도는 바뀌지 않는다.

### 2.9 남는 위험

| 위험 | 내용 | 대응 |
|---|---|---|
| 끊기는 순간의 중복 | 발송 런이 25분에 끊길 때 보내던 1건은 컴포넌트가 받았어도 `REQUESTED` 로 남아 다시 보내진다. 끊길 때마다 최대 1건이다. 30초 타임아웃에서도 같은 일이 생긴다 | extractor 담당에 접수 즉시 202 반환을 요청한다 |
| 끊긴 런이 안 멈추는 경우 | Dagster 는 종료를 요청하고 프로세스가 실제로 멈췄는지 확인하지 않은 채 `FAILED` 로 확정한다. 프로세스가 멈추지 않고 선점 만료(30분)를 넘겨 계속 보내면, 새 발송 런과 같은 건을 보낼 수 있다. 25분과 30분 사이의 5분이 이 경우를 위한 여유다 | 적용 후 끊긴 런의 프로세스가 남는지 확인한다 (4절) |
| Dagster 런 기록 증가 | `retention` 은 틱 기록만 지운다. 발송 런 기록(런 · 이벤트 로그)은 dagster DB 에 계속 쌓인다. 빈 런을 거르므로 실제로 보낸 런만 남는다 | 이번 범위에서는 그대로 둔다. 커지면 오래된 런을 지우는 작업을 따로 둔다 |
| domain-context 합산 | 의미 분석 · 관계 분석이 모듈마다 20건씩 합쳐서 40건까지 같은 컨테이너에 들어간다 | 이번 범위에서는 그대로 둔다 |

## 3. 적용 전 확인

| 항목 | 내용 |
|---|---|
| 센서 상태 | 센서는 모두 `default_status=STOPPED` 로 정의되어 있고, 켜는 방법은 `python tools/dagsterctl.py sensor on <센서 이름>` 이다 (`src/definitions.py` 센서 절 주석). 켜진 상태는 dagster DB 에 남으므로 재시작해도 유지되지만, dagster DB 를 초기화하면 다시 켜야 한다 |
| `orchestrator-ui` | UI 를 쓰지 않아도 이 컨테이너는 계속 떠 있어야 한다. 센서 · 스케줄 · 런 대기열 · `run_monitoring` 데몬이 이 안에서 돈다 (`dagster dev`) |
| 재시작 시 Dagster 런 상태 | `orchestrator-ui` 재시작으로 중단된 발송 런이 `STARTED` 로 남는지 확인하지 않았다. 남으면 `run_monitoring` 이 25분 뒤 정리한다 |
| 메모리 · DB 커넥션 | 동시 프로세스가 최대 4개에서 20개로 늘어난다. 개발서버에서 이만큼 돌린 적이 없어 실측이 없다. CPU 는 런이 뜰 때 몇 초 동안만 쓰고 발송 중에는 대부분 응답을 기다린다. 메모리는 프로세스마다 상주하므로 실측이 필요하다 |
| 센서 평가 시간 | 로컬에서는 센서 1개만 켜고 10~15초 간격을 확인했다. 센서 9개를 모두 켰을 때는 확인하지 않았다. 틱 간격이 15초보다 길게 찍히면 yaml 에 `sensors: { use_threads: true, num_workers: 4 }` 를 추가한다 |

## 4. 적용과 검증

UI 를 쓰지 않으므로 Dagster GraphQL(`:3070/graphql`)과 dagster DB 로 확인한다.

| 순서 | 작업 | 검증 |
|---|---|---|
| 1 | 브랜치를 만들고 2.4 의 `has_work` 테스트를 먼저 쓴다 | 처리 중 건수가 상한과 같으면 `False`, 1건 모자라면 `True`, `REQUESTED` 가 없으면 `False` 인지 확인하는 테스트가 수정 전에는 실패한다 |
| 2 | 2.2 의 yaml, 2.3 의 `_INTERVAL`, 2.4 의 `has_work` 를 적용한다 | 1 의 테스트와 오케스트레이터 단위 테스트 전체가 통과한다 |
| 3 | 로컬 `make ui` 를 띄운다 | GraphQL `instance { runQueueConfig { maxConcurrentRuns tagConcurrencyLimitsYaml } }` 에 10 과 태그 제한이 보인다 |
| 4 | 개발서버 `orchestrator-ui` 를 재시작한다 | 3 과 같은 GraphQL 결과가 나온다. 재시작으로 중단된 발송 런의 선점 건은 30분 뒤 다시 발송된다 |
| 5 | 개발서버에서 수집과 추출이 함께 도는 Job 을 관찰한다 | connector 발송 런이 `QUEUED` 에 15초 넘게 남지 않는다. extractor 발송 런이 25분을 넘기면 `FAILED` 가 되고, 그 런이 보낸 ARDP run 은 `RUNNING` 으로 남는다. 남은 건은 30분 뒤 다시 `RUNNING` 이 된다 |
| 6 | 끊긴 발송 런의 프로세스를 확인한다 | `docker stats orchestrator-ui` 와 프로세스 목록에서 끊긴 런의 프로세스가 남지 않는다 |
| 7 | 센서 틱 간격과 빈 런을 확인한다 | dagster DB 의 틱 기록 간격이 10~15초다. in-flight 가 상한인 단계의 틱이 「보낼 수 있는 run 이 없다」 Skip 으로 기록되고, 상한이 찬 동안 0건 발송 런이 생기지 않는다 |
| 8 | 자원 사용량을 확인한다 | 바쁜 시간대에 `docker stats orchestrator-ui` 의 메모리와 CPU 를 기록한다 |

## 5. 이번 범위에서 제외한 것

| 항목 | 내용 | 제외 이유 |
|---|---|---|
| Job 격리 | 선점 순서가 `priority DESC, created_at` 이라 먼저 등록한 큰 Job 의 run 을 모두 보낸 뒤에야 다음 Job 의 run 을 보낸다. Job 별로 번갈아 선점하면 작은 Job 이 기다리지 않는다 | 운영 정책을 먼저 정해야 한다 |
| 발송 직전 선점 확인 | 건마다 보내기 직전에 그 건이 아직 자기 발송 런의 선점인지 확인하고, 다른 런이 다시 선점했으면 보내지 않는다. 중복 발송의 근본 해결이다 | 발송 로직 변경이다 |
| 발송 런 안 동시 전송 | 발송 런 안에서 여러 건을 동시에 보낸다 | 발송 로직 변경이다. extractor 의 202 수정 결과를 보고 정한다 |
| 미사용 `pool=` 정리 | op 의 `pool=` 선언은 상한값이 설정되어 있지 않아 효과가 없다 | 동작에 영향이 없다 |
| `dagster-prod.yaml` 반영 | 같은 설정을 prod yaml 에도 넣는다 | 리포 안에서 이 파일을 참조하는 곳이 없다 |

## 6. 로컬 확인 결과 (2026-10-23)

오케스트레이터 테스트 Postgres(55434) 안의 확인 전용 DB(`ardp_live` · `dagster_live`)에 `dagster dev` 를 띄워 확인했다. extractor 는 `/execute` 에 2초 늦게 202 를 주는 대역으로 바꿨다. 몇 분 안에 보려고 이 실행에서만 `max_runtime_seconds: 60`, `ARDP_STALE_CLAIM_MINUTES=2`, `ARDP_IN_FLIGHT_LIMIT_EXTRACTOR=50` 으로 줄였다. ARDP run 은 extractor `REQUESTED` 60건으로 시작했다.

| # | 확인 항목 | 결과 |
|---|---|---|
| 1 | 설정 반영 | ✅ GraphQL `runQueueConfig` 가 `maxConcurrentRuns 10` 과 `dagster/sensor_name` 제한 1을 돌려준다. MONITORING 을 포함한 데몬이 모두 정상이다 |
| 2 | 센서 틱 | ✅ `minIntervalSeconds 10`. 틱 간격은 10.0초, 가끔 15초다 |
| 3 | 센서별 1개 | ✅ 실행 중인 extractor 발송 런은 늘 1개였고, 다음 런은 실행 자리가 비어 있어도 `QUEUED` 로 기다렸다 |
| 4 | 시간 초과 런 끊기 | ✅ 발송 런 A 가 시작 후 약 80초에 `FAILURE` 가 됐다 (60초 + 감시 주기 30초 이내) |
| 5 | 끊긴 뒤 ARDP run | ✅ 202 를 받은 38건은 `RUNNING`, 보내지 못한 건은 `REQUESTED` 로 남았다 |
| 6 | 끊긴 프로세스 | ✅ `FAILURE` 뒤로 A 의 요청이 더 나가지 않았다 (Windows 기준) |
| 7 | 이어받기 | ✅ 대기하던 발송 런 B 가 곧바로 시작해 선점되지 않은 건을 보냈다. A 가 남긴 건은 선점 만료 뒤 발송 런 C 가 보냈다. 빠진 건은 없다 |
| 8 | 끊길 때 중복 | ✅ A 가 끊길 때 보내던 1건을 C 가 다시 보내 같은 run 이 2번 나갔다 (2.9 의 「끊기는 순간의 중복」, 끊길 때마다 최대 1건) |
| 9 | 빈 런 거르기 | ✅ in-flight 상한(50)이 찬 뒤 센서는 틱마다 Skip 했고 새 발송 런이 뜨지 않았다. 상한이 차기 직전 대기열에 들어가 있던 런 1개만 0건으로 끝났다 |

개발서버(Linux 컨테이너)에서 다시 볼 것은 끊긴 발송 런의 프로세스가 멈추는지(6)와 메모리 사용량이다 (4절 6 · 8).
