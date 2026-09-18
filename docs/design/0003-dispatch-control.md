# 배치 제어 — 큐 조회 · 보류 · 재실행 · 우선순위

> **상태: 구현됨** (2026-09-18, 같은 날). 대상은 `ardp-app-orchestrator` 다. 검사는
> `integration-tests/test_dispatch_control.py` (16건). 화면(§6)은 아직이다.
>
> 계약의 정본은 [`contracts/interface.md`](../../contracts/interface.md) 이고, 이 문서와
> 어긋나면 그쪽이 옳다. **컴포넌트 계약(§2.1 · §2.2)은 이 설계로 바뀌지 않는다** —
> 전부 오케스트레이터 안에서 끝난다. 화면은 `frontend/apps/portal/app/(ui)/(sidebar)/jobs` 다.
>
> 앞선 논의에서 «자원 모니터링 · capacity» 는 보류했다 (§8). 이 문서는 나머지 넷이다.

---

## 1. 무엇을 만드나

오케스트레이터가 Job 하나의 단계별 작업을 **사용자 의도대로** 관리하게 한다.
「무엇을 다음에 보낼까」를 정하는 자리에 정책 셋(보류 · 우선순위 · 재실행)을 넣고,
컴포넌트 축으로 큐를 보는 조회를 연다.

| 경로 | 하는 일 |
|---|---|
| `GET /queues` | 컴포넌트 축 — 모듈마다 대기 · 선점 · 처리 중 · 보류 · 한도 |
| `PUT /jobs/{job_id}/priority` | Job 우선순위. 다음 선점부터 반영 |
| `POST /jobs/{job_id}/holds` · `DELETE /jobs/{job_id}/holds/{stage_id}` | Job 의 특정 단계(또는 전체)를 보류 · 해제 |
| `POST /jobs/{job_id}/steps/{stage_id}/retry` | 그 단계의 `FAILED` run 에 새 시도 · 빠진 run 을 연다 |
| `GET /jobs/{job_id}` · `GET /jobs` | 기존 응답에 `priority` · `holds`(목록은 `held`) 가 실린다 |

**DDL 하나(012), `claim()` 수정 하나, 새 엔드포인트 넷.** Dagster(`definitions.py`)는 손대지 않는다.

---

## 2. 결정과 근거

### 2.1 큐는 이미 있다 — `REQUESTED` 행이 곧 대기열이다

`state.py` 가 말하듯 큐는 별도 시스템이 아니라 `ardp.orc_run` 의 `REQUESTED` 행이고,
집는 자리는 `Transitions.claim()` 하나다 (`adapters/transitions.py:362`).
컴포넌트별 배치 크기는 `budget(limit − RUNNING)` (`adapters/component.py:221`) 이 정한다.

그래서 **정책은 `claim()` 의 `WHERE` 와 `ORDER BY` 에 들어간다.** 새 큐 시스템도,
Dagster 의 run queue 도, 컴포넌트 계약 변경도 필요 없다. 이 문서의 변경은 전부
「어느 행을 먼저 집나 · 어느 행은 안 집나」다.

### 2.2 두 큐의 역할은 다르다 — 정책은 오케스트레이터에만

| | 오케스트레이터 큐 (`REQUESTED` 행) | 컴포넌트 큐 |
|---|---|---|
| 아는 것 | Job · 사용자 · 우선순위 · 보류 | 자기 워커 · 처리 중인 건 |
| 답하는 질문 | 무엇을 다음에 보낼까 | 지금 몇 개 더 받을 수 있나 |
| 정책 | 우선순위 · 보류 · 재실행 | **없음.** FIFO |
| 길이 | 길어도 됨 | **짧아야 함** — 버퍼 |

컴포넌트 큐에 들어간 건은 오케스트레이터 손을 떠난 것이라 우선순위 · 보류가 닿지 않는다.
컴포넌트 큐가 길수록 이 문서의 제어가 늦게 먹는다. 계약에 한 줄을 더한다 (§8):
**「컴포넌트의 큐는 짧은 버퍼다. `queue_max` 는 워커 수의 소수 배이고, 정책을 두지 않는다.」**
요청 본문에 `job_id` 가 없는 지금 계약이 이 원칙과 맞다 — 컴포넌트는 누구 것인지 몰라도 된다.

### 2.3 보류는 Job 상태가 아니라 «표»다

`JobStatus` 에 `PAUSED` 를 더하지 않는다. 이유 셋.

- 보류는 **Job × 단계** 단위다 (「진행 중인 Job 의 특정 큐 중지」). Job 상태 하나로는
  「추출만 세우고 수집은 계속」을 표현할 수 없다.
- Job 상태 어휘는 화면 · 목록 집계(`COUNTED_STATUSES`) · `settle_job` · `resume_job` 이
  같이 읽는다. 값을 늘리면 그 넷을 다 고친다.
- 보류 중에도 Job 은 «실행 중»이 맞다 — 처리 중이던 run 은 끝나고 콜백도 온다.

대신 `ardp.orc_job_hold(job_id, module_id)` 표를 두고 `claim()` 이 `NOT EXISTS` 로 건너뛴다.
`module_id` 가 `NULL` 이면 Job 전체다. 화면 어휘 `stage_id`(`package` = 모듈 둘)는
API 가 모듈로 푼다 — `stages/table.py` 의 `PIPELINE` 이 이미 그 짝을 갖고 있다 (0002 §2).

**보류가 하는 것은 「더 보내지 않는다」뿐이다.**

- 이미 `RUNNING` 인 run 은 세우지 않는다. 컴포넌트 계약에 취소가 없고, 외주 컨테이너가
  그것을 구현할지는 미정이다 (§8). 끝나면 콜백이 오고 다음 단계 run 이 `REQUESTED` 로
  열리는데, 그 단계가 보류 대상이면 거기서 멈춘다.
- 이미 선점된(`requested_at` 찍힘 · 미전송) 행은 `stale_claim_minutes`(30분) 뒤 회수된다.
  더 빨리 세우고 싶으면 `_sender` 가 보내기 직전에 보류를 한 번 더 본다 (§4.2).
- 타임아웃 스윕(`expired`)은 `RUNNING` 만 보므로 보류된 `REQUESTED` 는 영원히 기다린다.
  그것이 의도다 — 사람이 풀 때까지.

### 2.4 우선순위는 Job 의 컬럼이고, `claim()` 의 정렬이다

`ardp.orc_job.priority integer NOT NULL DEFAULT 0`, 클수록 먼저. `claim()` 이
`orc_job` 을 조인해 `ORDER BY j.priority DESC, r.created_at` 으로 집는다.

- Job 하나의 우선순위가 그 Job 의 **모든 단계 run** 에 그대로 적용된다. 단계별 우선순위는
  두지 않는다 — 「이 Job 을 먼저」가 사용자의 말이지 「이 Job 의 추출만 먼저」가 아니다.
- 변경은 **다음 선점부터** 효과가 있다. `RUNNING` 에는 영향이 없다 — 그게 맞다.
- 낮은 우선순위가 굶는 문제(starvation)는 **이번에 안 막는다.** 대기 시간 가중(aging)은
  `ORDER BY` 한 줄로 나중에 얹을 수 있고, 지금 Job 수로는 사람이 우선순위를 되돌리는 것으로 족하다.
- `n-file` 배리어 단계(semantic · relation · bundling · publishing)는 Job 당 run 1건이라
  정렬이 의미 있는 곳은 `connector` · `extractor` 다. 그래도 같은 규칙을 탄다 — 예외를 두지 않는다.

### 2.5 재실행은 이미 있는 것을 REST 로 연다

`assets.resume_stage()` (`stages/assets.py:285`) 가 Dagster 백필에서 하는 일이 정확히 재실행이다 —
빠진 run 을 열고(`_open_missing`), `FAILED` run 에 새 시도를 주고(`retry_failed`), Job 을 다시 연다(`resume_job`).
**그 본체를 `external.reopen_stage()` 로 뽑아 REST 와 백필이 같이 쓴다.** 규칙은 그대로다.

- 성공한 run 은 다시 계산하지 않는다 — 재계산은 새 Job(`supersedes_job_id`, ddl/009)이다.
- `ABORTED`(접은 Job)는 되살리지 않는다 — 「취소는 되돌리지 않는다」(`resume_job` 주석).
  REST 는 `ABORTED` 가 있으면 409 로 거절하고 사유를 말한다.
- 새 시도의 `retry_limit` 은 `지금 시도 + max_attempt_count` 다 (`retry_failed`).
- REST 로 연 시도는 `backfill_engine_run_id` 가 `NULL` 이다 — 그 컬럼은 「엔진 백필이 열었다」의
  기록이고(ddl/011), 사람이 화면에서 연 것은 그것이 아니다. 누가 열었는지는 §3 의 `reopened_by` 가 말한다.

「중단된 Job 의 재실행」의 첫 뜻은 **보류 해제**다 — `DELETE /holds`. 재시도(`retry`)는
실패한 것을 다시 돌리는 별개 동작이고, 둘을 한 버튼에 합치지 않는다.

### 2.6 큐 조회는 컴포넌트 축이다

Job 상세의 「단계별 처리 현황」(`/details`)이 Job 축이면 `GET /queues` 는 컴포넌트 축이다.
같은 `orc_run` 을 `module_id` 로 GROUP BY 하는 것뿐이라 새 저장 없이 질의 하나다.
Prometheus 가 긁어가는 자리도 이것이다 (Grafana 는 사람용이고 오케스트레이터가 읽지 않는다).

---

## 3. DDL — `schema/ddl/012_dispatch_control.sql`

```sql
-- 우선순위 — 클수록 먼저. claim() 이 ORDER BY j.priority DESC, r.created_at 으로 집는다.
ALTER TABLE ardp.orc_job
    ADD COLUMN IF NOT EXISTS priority integer NOT NULL DEFAULT 0;
COMMENT ON COLUMN ardp.orc_job.priority IS
    '선점 순서. 클수록 먼저. 다음 선점부터 반영 — RUNNING 에는 영향 없음';

-- 보류 — Job × 모듈. module_id NULL 이면 Job 전체. claim() 이 NOT EXISTS 로 건너뛴다.
CREATE TABLE IF NOT EXISTS ardp.orc_job_hold (
    job_id     integer     NOT NULL REFERENCES ardp.orc_job (job_id) ON DELETE CASCADE,
    module_id  integer         NULL REFERENCES ardp.orc_module (module_id),
    held_at    timestamptz NOT NULL DEFAULT now(),
    held_by    text            NULL,
    reason     text            NULL
);
-- NULL 은 유니크에 안 걸리므로 0 으로 접어 「전체」도 한 행만 있게 한다.
CREATE UNIQUE INDEX IF NOT EXISTS orc_job_hold_uq
    ON ardp.orc_job_hold (job_id, COALESCE(module_id, 0));
COMMENT ON TABLE ardp.orc_job_hold IS
    '보류 — 이 Job 의 이 모듈(NULL=전체) run 을 집지 않는다. RUNNING 은 세우지 않는다';

-- 재실행 기록 — 사람이 REST 로 연 시도. 엔진 백필은 backfill_engine_run_id 가 말한다.
ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS reopened_by text NULL;
COMMENT ON COLUMN ardp.orc_run.reopened_by IS
    'POST /jobs/{id}/steps/{stage_id}/retry 가 연 시도의 요청자. 콜백·스윕·백필이 연 시도는 NULL';
```

`held_by` 는 지금 인증이 없어 `X-Ardp-User` 헤더가 있으면 그 값, 없으면 `NULL` 이다. `reopened_by` 는 헤더가
없으면 `api` 다 — 「누가 열었나」가 비면 백필과 구분이 안 된다.
인증은 `ardp-app-api` 의 일이라(규칙 6) 오케스트레이터는 헤더를 믿고 적기만 한다.

---

## 4. `claim()` — 바뀌는 질의

### 4.1 선점

```sql
WITH picked AS (
    SELECT r.run_id, r.attempt_seq
      FROM ardp.orc_run r
      JOIN ardp.orc_job j USING (job_id)
     WHERE r.status = %(status)s AND r.module_id = %(module_id)s
       AND (r.requested_at IS NULL
            OR r.requested_at < now() - make_interval(mins => %(stale)s))
       AND NOT EXISTS (SELECT 1 FROM ardp.orc_job_hold h
                        WHERE h.job_id = r.job_id
                          AND (h.module_id IS NULL OR h.module_id = r.module_id))
     ORDER BY j.priority DESC, r.created_at
     LIMIT %(limit)s
       FOR UPDATE OF r SKIP LOCKED
)
UPDATE ardp.orc_run r SET requested_at = now(), dispatch_engine_run_id = …
  FROM picked p WHERE r.run_id = p.run_id AND r.attempt_seq = p.attempt_seq
RETURNING …
```

바뀐 것은 `JOIN` 한 줄 · `NOT EXISTS` 한 절 · `ORDER BY` 한 줄 · `FOR UPDATE OF r` 다.
`SKIP LOCKED` 의 뜻은 그대로다. 정렬이 인덱스를 못 타면 `(module_id, status, created_at)` 기존
인덱스로 후보를 거른 뒤 정렬하므로, 모듈 하나의 `REQUESTED` 가 수만 건이 되기 전에는 문제없다.

### 4.2 보내기 직전의 한 번 더

`_sender` (`stages/external.py`) 가 `POST /execute` 직전에 보류를 한 번 더 본다 — 선점과 전송
사이에 사람이 보류를 걸었으면 그 건은 보내지 않고 선점을 푼다(`release`). 배치당 질의 한 번이라
(보류 행을 미리 읽어 집합으로 든다) 비용이 없다. 이것이 없으면 「보류」를 누른 뒤 최대 30분간
그 Job 의 건이 계속 나간다.

### 4.3 `pending()` — 센서의 「집을 것이 있나」

센서가 빈 런을 띄우지 않게 보는 `pending()` (`transitions.py:665`) 도 같은 `NOT EXISTS` 를 단다.
안 달면 보류된 Job 만 남은 모듈에서 센서가 30초마다 빈 런을 띄운다.

---

## 5. 엔드포인트

`stage_id` 검증은 `SCREEN_STAGES` 로, 없으면 404 — 0002 와 같다. 오류 본문은 `ErrorOut`.

### 5.1 `GET /queues`

```jsonc
{
  "at": "2026-09-18T11:20:03+09:00",
  "queues": [
    { "sequence_no": 2, "stage_id": "extract",
      "component_nm": "ardp-extractor", "module_nm": "main", "run_type": "1-file",
      "component_version": "stub+extract-sample-0.1.0",
      "limit": 200,                    // settings.limit_for(component)
      "counts": { "waiting": 412,      // REQUESTED · 미선점 · 보류 아님 — 지금 집을 수 있는 것
                  "claimed": 38,       // REQUESTED · 선점됨(requested_at 최근) · 미전송
                  "held": 120,         // REQUESTED · 보류로 집히지 않는 것
                  "running": 162,      // RUNNING — in-flight
                  "failed_1h": 3 },    // 최근 1시간 FAILED 확정
      "next": [                        // 지금 순서대로 집힐 Job — 우선순위가 보이는 자리
        { "job_id": 91, "title": "고객 지원 지식베이스", "priority": 10, "waiting": 300 },
        { "job_id": 88, "title": "제품 매뉴얼",           "priority": 0,  "waiting": 112 } ]
    }
  ]
}
```

- 여섯 단계 전부 한 줄씩. `package` 칸은 여기서 합치지 않는다 — 컴포넌트 축이라 `bundling` 과
  `publishing` 은 다른 큐다.
- `waiting` 의 정의는 `claim()` 의 `WHERE` 와 **같은 조건**이어야 한다. 질의를 둘로 쓰지 않고
  `WHERE` 조각을 파이썬 상수 하나로 두어 두 질의가 같은 문자열을 쓴다.
- `next` 는 상위 5개. `ORDER BY priority DESC, min(created_at)`.
- 마지막 `/health` 결과는 저장하지 않으므로 여기 없다. 필요해지면 `note_component_version` 옆에
  `last_health_at` · `last_health_ok` 두 컬럼을 `orc_component` 에 더한다 — 이번 범위 밖.

### 5.2 `PUT /jobs/{job_id}/priority`

```jsonc
// 요청
{ "priority": 10 }
// 응답 200
{ "job_id": 91, "priority": 10, "previous": 0 }
```

- 범위는 `-100 ~ 100`. 밖이면 422. 정수만.
- `DRAFT` 도 받는다 — 시작하기 전에 정해 두는 것이 자연스럽다. `DONE` · `FAILED` · `CANCELED` 는
  409 — 바꿔도 아무 일도 안 일어나는데 200 을 주면 화면이 「됐다」고 그린다.
- 등록(`POST /jobs`)의 `JobIn` 에도 `priority` 를 선택 필드로 받는다 (기본 0).

### 5.3 `POST /jobs/{job_id}/holds` · `DELETE /jobs/{job_id}/holds/{stage_id}`

```jsonc
// POST — 특정 단계
{ "stage_id": "extract", "reason": "extractor 모델 교체 중" }
// POST — Job 전체
{ "stage_id": null, "reason": "고객 요청으로 잠시 멈춤" }
// 응답 201
{ "job_id": 91, "holds": [ { "stage_id": "extract", "held_at": "…", "held_by": "sslee", "reason": "…" } ] }

// DELETE /jobs/91/holds/extract   → 200, 남은 holds 목록
// DELETE /jobs/91/holds/all       → 200, Job 전체 보류만 푼다 (단계 보류는 남는다)
```

- `stage_id` 가 `package` 면 `bundling` · `publishing` 두 행을 만든다. 응답에서는 `package` 하나로 접는다.
- `RUNNING` 이 아닌 Job 은 409. `DRAFT` 는 아직 큐에 없고, 닫힌 Job 은 보류할 것이 없다.
- 같은 보류를 두 번 걸면 200 에 그대로다 (`ON CONFLICT DO NOTHING`).
- 보류를 걸어도 **Job `status` 는 `RUNNING` 그대로**다 (§2.3). 화면은 `holds` 로 「보류」배지를 그린다.
- 해제하면 다음 센서 주기(30초)에 집힌다. 즉시 보내는 길은 두지 않는다 — 센서가 하는 일을 API 가 흉내 내면 보내는 자리가 둘이 된다.

### 5.4 `POST /jobs/{job_id}/steps/{stage_id}/retry`

```jsonc
// 요청 — 본문 없음
// 응답 200
{ "job_id": 88, "stage_id": "extract",
  "reopened": 12,        // FAILED → 새 시도 REQUESTED
  "opened": 0,           // 빠져 있던 run 을 새로 만듦 (_open_missing)
  "skipped": 1236,       // COMPLETED · 열린 시도가 있는 run — 손대지 않음
  "job_status": "RUNNING" }
```

- 본체는 `external.reopen_stage(repo, settings, job_id, stage, *, reopened_by=None, backfill_engine_run_id=None)`.
  둘 중 하나는 있어야 한다 — `retry_failed` 가 둘 다 비면 거절한다.
  `assets.resume_stage` 가 같은 함수를 `backfill_engine_run_id=context.run_id` 로 부른다.
- `ABORTED` run 이 하나라도 있으면 409 «접은 Job 은 새 Job 으로 돈다». 지금 `resume_stage` 가 `ValueError` 로 하는 것과 같은 규칙이다.
- `DRAFT` · `CANCELED` Job 은 409. `DONE` · `FAILED` Job 은 재개한 run 이 있으면 `resume_job` 으로 `RUNNING` 이 된다.
- 재개된 run 이 그 단계에 보류가 걸려 있으면 `REQUESTED` 로 열리되 집히지 않는다. 응답에 `"held": true` 를 실어 화면이 「보류 중이라 안 나간다」를 말하게 한다.
- `package` 는 `bundling` 을 먼저, 그것이 성공해 있을 때만 `publishing` 을 본다 — 봉인 없이 발행을 열면 입력이 없다.

### 5.5 기존 응답에 실리는 것

| 엔드포인트 | 추가 필드 |
|---|---|
| `GET /jobs/{job_id}` (`JobOut`) | `priority: int`, `holds: [{stage_id, held_at, held_by, reason}]` |
| `GET /jobs` (`JobListRowOut`) | `priority: int`, `held: bool` (보류 행이 하나라도 있으면) |
| `GET /jobs/{job_id}/details` (`stages[]`) | `held: bool` — 그 칸이 보류인가 |

`GET /jobs/{id}/steps/{stage_id}/pipeline` 은 `/details` 한 칸을 그대로 내므로 따라온다.

---

## 6. 화면

Job 상세 헤더에 **우선순위 편집 · 보류/해제 버튼**, 단계 카드에 **단계 보류 · 재시도** 버튼.
새 화면은 「큐」 하나 — `GET /queues` 를 30초마다 다시 읽는 표. 자세한 시안은 뒤에 한다.
라벨은 프론트가 붙인다 (0002 §2.4 와 같다) — 서버는 `stage_id` 와 수만 낸다.

---

## 7. 검사

- `integration-tests/test_dispatch_control.py`
  - 우선순위 10 인 Job 과 0 인 Job 이 같은 모듈에 있으면 `claim(limit=1)` 은 10 을 집는다. 같은 우선순위면 `created_at` 순.
  - 보류(단계)를 걸면 `claim` 이 그 Job 의 그 모듈을 건너뛰고 다른 모듈은 집는다. 보류(전체)면 모든 모듈을 건너뛴다.
  - 보류 중 `RUNNING` 이던 run 의 콜백이 오면 다음 단계 run 은 `REQUESTED` 로 열리고, 그 단계가 보류 대상이면 집히지 않는다.
  - 해제 뒤 `claim` 이 집는다. `pending()` 도 보류를 같이 본다.
  - `retry` — `FAILED` 셋 · `COMPLETED` 열 → `reopened=3, skipped=10`. `ABORTED` 하나 → 409. 두 번 부르면 두 번째는 `reopened=0` (열린 시도가 있어 `ON CONFLICT`).
  - `retry` 로 연 시도는 `reopened_by` 가 있고 `backfill_engine_run_id` 가 `NULL`. 백필로 연 시도는 반대.
  - `GET /queues` 의 `waiting + claimed + held` = 그 모듈의 `REQUESTED` 수. `waiting` 은 바로 이어 부른 `claim(limit=∞)` 의 건수와 같다.
- `tests/unit` — `reopen_stage` 가 `resume_stage` 와 같은 결과를 내는지(백필 경로 회귀).
- `test_migrate_is_idempotent` 에 012 가 자동으로 들어간다.

---

## 8. 남겨 두는 것

- **자원 모니터링 · `/health` 의 `capacity`.** 보류. `capacity = 상수 기반 큐 상태` 가 이상적인 큐 관리인지
  의구심이 있고 명료한 답이 없다. 이 문서의 배치 크기는 지금처럼 `budget(limit − RUNNING)` 이고,
  외주 컴포넌트가 큐 관리를 할 수 있는지 확인한 뒤 정한다. 이 문서의 어느 것도 그 결정에 걸리지 않는다.
- **처리시간 기반 조절** (요청 · 완료 시각으로 느려지면 덜 보내기). `budget()` 의 `limit` 을 움직이는 것이라
  `claim()` 과 독립이다. 위와 같이 보류.
- **`RUNNING` 취소.** 컴포넌트 계약에 취소 엔드포인트가 없다. 외주와 확정할 «미정» 항목. 그때까지 보류는 「더 안 보낸다」다.
- **aging.** 낮은 우선순위의 기아. `ORDER BY priority + 대기시간 가중` 한 줄이면 되고, 필요해질 때 한다.
- **컴포넌트 큐 길이.** `interface.md` §2.1 에 「큐는 짧은 버퍼, `queue_max` 는 워커 수의 소수 배, 정책 없음」 한 줄을 더한다.
  extractor 샘플의 `queue_max=8`(워커 1)은 긴 편이다 — 외주 구현이 오면 워커 수에 맞춘다.
- **마지막 health 저장** (`orc_component.last_health_*`). `GET /queues` 에 실을 수 있지만 지금 없어도 화면이 된다.
- **인증.** `held_by` · `reopened_by` 는 헤더를 믿는다. `ardp-app-api` 에 인증이 들어오면 거기서 채워 넘긴다.

---

## 9. 변경 목록

| 파일 | 할 일 |
|---|---|
| `schema/ddl/012_dispatch_control.sql` | §3 |
| `src/state.py` | `Job.priority`, `Run.reopened_by`, `Hold` 행 |
| `src/adapters/transitions.py` | `claim()` · `pending()` 에 조인 · `NOT EXISTS` · 정렬 — 조건은 `_CLAIMABLE` 상수 하나. `holds()` · `held_job_ids()` · `held_run_ids()` · `hold()` · `release_hold()`(`release()` 는 선점 해제라 이름을 갈랐다) · `set_priority()` · `queue_counts()` · `queue_next()` · `component_version()` · `retry_failed(reopened_by=)` |
| `src/stages/external.py` | `reopen_stage()` 로 재개 본체 이동. `_sender` 가 전송 직전 보류 확인 |
| `src/stages/assets.py` | `resume_stage` 가 `reopen_stage` 를 부른다 (동작 동일) |
| `src/api.py` | 엔드포인트 넷 + 응답 모델. `JobIn.priority`. `JobOut` · `JobListRowOut` · `JobStageDetailOut` 확장 |
| `contracts/interface.md` | 오케스트레이터 절에 OR-IF 넷 추가. §2.1 에 컴포넌트 큐 한 줄 |
| `docs/architecture/generated/*` | `make arch-gen` 으로 다시 생성 |
| 프론트 | 헤더 · 단계 카드 버튼, 큐 화면. `make codegen` 으로 타입 |

**배포 순서** — DDL(migrate 컨테이너) → 오케스트레이터 → 프론트. 012 는 컬럼 추가와 새 표뿐이라
옛 코드가 새 스키마 위에서 그대로 돈다 — `priority` 기본 0, 보류 행 없음, `claim()` 결과가 지금과 같다.
