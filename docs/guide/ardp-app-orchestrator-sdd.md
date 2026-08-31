# `ardp-app-orchestrator` — SDD 작업지시서 (최종)

> **읽는 사람** — 이 컴포넌트를 고칠 개발자
> **대상 코드** — `backend/ardp-app-orchestrator/`
> **계약 정본** — [`contracts/interface.md`](../../contracts/interface.md)
> **결과 기록** — [`docs/components/ardp-app-orchestrator/result.md`](../components/ardp-app-orchestrator/result.md)
> **작성 기준** — 2026-08-26. 실제 Postgres·가짜 컴포넌트로 재현한 결함을 반영

---

## 0. 이 문서를 쓰는 법

- 작업은 **`OR-1xx`(P0) → `OR-2xx`(P1) → `OR-3xx`(P2)** 순서로 한다. 앞을 건너뛰지 않는다
- 각 작업은 **파일 · 지금 상태 · 바꿀 것 · 테스트 · 완료조건** 다섯을 갖는다
- 「바꿀 것」의 코드는 **그대로 붙여 쓰라는 뜻이 아니라 모양을 못 박은 것**이다
- 완료조건은 전부 **자동 검사로 확인 가능**해야 한다. 눈으로만 보는 항목은 두지 않았다
- 커밋 전 `make check`. 계약을 바꿨으면 `contracts/interface.md` 도 같이 본다

---

## 1. 확정 사항 — 착수 전에 읽는다

아래 여섯은 **결정이 끝났다.** 코드가 이것과 어긋나면 코드를 고친다.

### D-1. 파이프라인은 `(component_id, run)` 순서열이다 — `Step` 을 지운다

```
1  ardp-connector     / main      수집
2  ardp-extractor     / main      파싱·구조·청크
3  ardp-domain-agent  / main      의미·관계 분석
4  ardp-packager      / main      팩 봉인
5  ardp-connector     / deliver   목적지 전송 (outbound)
```

| 왜 | |
|---|---|
| `Step.INGEST → ardp-connector` 이중 매핑 제거 | 담당이 두 곳에 적히면 갈린다 |
| **`component_id` 만으로는 부족** | `ardp-connector` 가 1번과 5번에 두 번 나온다. `run`(모듈)이 있어야 구분된다 |
| `run`(모듈)은 이미 계약에 있다 | `POST /{run}/execute` 의 경로 세그먼트. 새 개념이 아니다 |
| `sequence_no` 는 표시·정렬용 | **식별자가 아니다.** PK·FK 어디에도 안 쓴다 |

### D-2. `deliver` 를 파이프라인에 남긴다

- `job.destination_connection_id` · `job.delivered_uri` 컬럼이 이미 있다
- packager 는 번들을 **스토리지에 놓는 데서 끝난다.** 목적지로 보내는 것은 connector outbound
- 빼면 팩이 고객에게 안 간다 — 제품이 파는 것이 그것이다

### D-3. `run_id` 는 계속 «계산»한다. `uuid4()` 를 쓰지 않는다

```python
run_id = uuid5(NAMESPACE, f"{job_id}:{component_id}:{run}:{ordinal}")
```

| 난수로 바꾸면 잃는 것 | |
|---|---|
| 산출물 위치 멱등 | 자리가 `s3://.../{run_id}/` 라 난수면 **재시도마다 새 자리** → 고아 산출물 누적 |
| 중복 제출 방지 | 지금은 **PK 자체**가 막는다. 난수면 별도 유니크 인덱스 + 잠금이 필요해진다 |
| 무상태 복구 | DB 를 안 읽고 신원을 다시 계산할 수 있다 |

**「Retry 시 run_id 유지」는 코드 규율이고, 결정론은 구조 보장이다.** 값이 같으면 싼 쪽을 고른다.
`Step` 이 사라지므로 재료는 **넷**이 된다 (`job_id · component_id · run · ordinal`).

### D-4. run 1건은 「컴포넌트 호출 1건」이고, 묶음 단위는 `run_type` 이 말한다

| 단계 | `run_type` | run 개수 |
|---|---|---|
| `ardp-connector` / `main` | `1-file` | 대상 파일 수만큼 |
| `ardp-extractor` / `main` | `1-file` | 대상 파일 수만큼 |
| `ardp-domain-agent` / `main` | `n-file` | Job 당 1건 |
| `ardp-packager` / `main` | `n-file` | Job 당 1건 |
| `ardp-connector` / `deliver` | `n-file` | Job 당 1건 |

- **run 을 Job 시작 시 전부 만들지 않는다.** 다음 단계 run 의 `input_uri` 는 앞 단계의 `result_uri` 이므로 미리 알 수 없다
- 앞 run 이 `COMPLETED` 되는 **같은 트랜잭션**에서 다음 run 을 `REQUESTED` 로 넣는다
- 따라서 **`REGISTERED` 상태를 만들지 않는다.** 없는 행은 상태가 없다
- 「4단계가 어디까지 왔나」는 **조회로 만든다** (`OR-206`). 저장 모델이 아니다

### D-5. 콜백 신원 검사를 되살린다 — 경로는 계약대로 둔다

```
callback_url = http://orchestrator:3071/callback/{run_id}?t={token}
```

- `contracts/interface.md` §2.2 의 **경로 형태(`/callback/{run_id}`)를 지킨다**
- 컨테이너는 받은 URL 을 그대로 POST 한다 — **컴포넌트 코드 변경 0**
- `run_id` 가 `uuid5` 로 계산 가능하므로, 비밀값을 재료로 한 토큰이 그 빈자리를 메운다
- `:3071` 이 내부망 전용이라는 전제에만 기대지 않는다

### D-6. 거버넌스(`OR-3xx`)는 **선행조건이 충족되기 전에는 착수하지 않는다**

`ardp-governance` 는 지금 **라이브러리다.** FastAPI 도 `serve` 도 없다.
`OR-3xx` 는 그것이 서비스로 뜬 뒤에 시작한다. 게이트는 §5 에 적었다.

---

## 2. P0 — 정합성. 선행조건 없음. 지금 착수한다

> **이 여섯을 고치기 전에는 운영에 올리지 않는다.** 전부 실제 DB 로 재현된 결함이다.

### `OR-101` · Job 이 안 닫히는 구멍을 막는다

**파일** `stages/runner.py` · `stages/external.py` · `api.py`

**지금**
`settle_job()` 을 부르는 곳이 `api.py`(콜백)와 `run_sweep()` 둘뿐이다.
`stages/runner._apply()` 의 실패 확정 경로에는 없다. 재현 결과:

```
run=FAILED (확정=True) · job=RUNNING     ← 영원히 RUNNING
```

**바꿀 것** — 호출 지점을 골격 한 곳으로 모은다.

```python
# stages/runner.py — _apply() 의 실패 분기
    if isinstance(outcome, Exception):
        message = f"{type(outcome).__name__}: {outcome}"
        confirmed = repo.fail(run.run_id, error=message, max_attempt=max_attempt,
                              permanent=isinstance(outcome, Permanent))
        if confirmed:
            repo.record(RunEvent(run_id=run.run_id, status=EventStatus.FAILED,
                                 attempt=run.attempt, error=message,
                                 dagster_run_ref=run_ref))
            repo.settle_job(run.job_id)        # ← 신설
        repo.commit()
```

`Transitions` 규약을 흉내내는 테스트 더블(`SpyRepo` 등)에 `settle_job` 을 같이 추가한다.

**테스트** `backend/ardp-app-orchestrator/tests/test_job_closes_on_every_path.py` (신설)

| 경로 | 기대 |
|---|---|
| 마지막 run 이 콜백 성공으로 끝남 | `job=DONE` |
| 마지막 run 이 콜백 실패로 확정됨 | `job=DONE` |
| 마지막 run 이 **제출 중** 확정 실패 | `job=DONE` |
| 마지막 run 이 타임아웃 스윕으로 확정 실패 | `job=DONE` |
| 아직 열린 run 이 남아 있음 | `job=RUNNING` 유지 |

**완료조건**

- [ ] run 이 terminal 이 되는 **네 경로 전부**에서 `settle_job()` 이 불린다
- [ ] `grep -c "settle_job" src/` 결과가 정의 1 + 호출 3 이하다 (경로마다 흩뿌리지 않는다)
- [ ] 위 5건 테스트 통과

---

### `OR-102` · 영구 실패가 무한 재시도되는 것을 막는다

**파일** `adapters/component.py` · `adapters/transitions.py` · `stages/runner.py`

**지금**
`attempt` 는 `mark_running()` 에서만 오른다 = **202 를 받아야 오른다.**
제출 중 나는 400·404·500 은 `fail()` 로 가지만 `attempt` 가 0 이라
`attempt >= max_attempt` 가 **영원히 거짓**이다. 재현 결과:

```
1주기: attempt=0 status=REQUESTED
10주기: attempt=0 status=REQUESTED      ← 30초마다 영원히
```

**바꿀 것 ①** — 실패를 셋으로 가른다.

```python
# adapters/component.py
class Transient(RuntimeError):
    """지금은 안 된다. attempt 를 올리지 않는다."""

class Permanent(RuntimeError):
    """다시 보내도 같다. attempt 와 무관하게 즉시 FAILED."""
```

| HTTP | 분류 | 처리 |
|---|---|---|
| 연결 거부 · 타임아웃 · `/health` 비정상 | `Transient` | `release()` — `attempt` 그대로 |
| 429 · 503 | `Transient`(`Overloaded`) | `release()` — `attempt` 그대로 |
| **400 · 404 · 409 · 422** | **`Permanent`** | **즉시 `FAILED`** |
| 500 · 502 · 504 | 일반 실패 | `attempt` +1, 한계 초과 시 `FAILED` |
| 202 인데 `accepted:false` | `Permanent` | 즉시 `FAILED` |

`ContractViolation` 은 `Permanent` 를 상속한다.

**바꿀 것 ②** — `attempt` 의 뜻을 못 박고 `fail()` 이 세게 한다.

> **`attempt` = 「이 run 에 대해 «진짜 시도»한 횟수」.**
> 202 를 받았거나(=`mark_running`), 보내려다 진짜로 실패한(=`fail`) 횟수.
> **`Transient` 는 세지 않는다.**

```sql
-- adapters/transitions.py :: fail(..., permanent: bool = False)
UPDATE ardp.pipeline_run
   SET error = %(error)s,
       claimed_at = NULL, claimed_by = NULL,
       -- REQUESTED 에서 왔으면 아직 안 센 시도다. RUNNING 은 mark_running 이 이미 셌다.
       attempt = attempt + CASE WHEN status = %(requested)s THEN 1 ELSE 0 END,
       status = CASE
                  WHEN %(permanent)s THEN %(failed)s
                  WHEN attempt + CASE WHEN status = %(requested)s THEN 1 ELSE 0 END
                       >= %(limit)s THEN %(failed)s
                  ELSE %(requested)s
                END,
       settled_at = CASE WHEN %(permanent)s
                          OR attempt + CASE WHEN status = %(requested)s THEN 1 ELSE 0 END
                             >= %(limit)s THEN now() ELSE NULL END
 WHERE run_id = %(run_id)s AND status = ANY(%(open)s)
RETURNING status
```

**테스트** `tests/test_failure_is_bounded.py` (신설)

| 경우 | 기대 |
|---|---|
| `Permanent` 1회 | `FAILED`. `attempt` 무관 |
| 500 을 `max_attempt` 회 | 마지막에 `FAILED` |
| 500 을 `max_attempt - 1` 회 | `REQUESTED` 유지 |
| `Transient` 를 100회 | `attempt=0` · `REQUESTED` 유지 |
| 콜백 실패(`RUNNING` 에서) | `attempt` 가 **두 번 안 오른다** |

**완료조건**

- [ ] 400·404·409·422 가 **1회에** `FAILED` 가 된다
- [ ] 5xx 가 `max_attempt` 회에서 멈춘다 — **어떤 실패도 무한 재시도되지 않는다**
- [ ] `Transient` 100회에 `attempt` 가 0 이다
- [ ] `state.py` 의 `attempt` 주석이 위 정의와 같다

---

### `OR-103` · 대상 0건인 Job 이 센서를 영원히 돌리는 것을 막는다

**파일** `adapters/transitions.py` · `stages/external.py`

**지금** `jobs_to_plan` 조건이 「`RUNNING` + run 0건」이라 `job_file` 이 비면 영구 후보다. 재현 결과:

```
1회차: run 0건 생성 · 센서가 또 뜨나 = True
3회차: run 0건 생성 · 센서가 또 뜨나 = True     ← 30초마다 빈 런
```

**바꿀 것** — 대상이 없는 Job 은 **시끄럽게 닫는다.**

```python
# stages/external.py :: start_jobs()
for job_id in repo.jobs_to_plan(limit=settings.chunk_size):
    made = plan_job(repo, settings, job_id)
    if made == 0:
        # 사용자가 대상 없이 시작을 눌렀다. 성공도 실패도 아니지만 열어 둘 이유가 없다.
        repo.abort_job(job_id, "대상 파일이 없다")
    total += made
```

```python
# adapters/transitions.py
def abort_job(self, job_id: int, reason: str) -> bool:
    """Job 을 FAILED 로 닫는다. 조건부 UPDATE 라 두 번 불러도 1행이다."""
```

`job` 테이블에 `error text` 컬럼이 없다 — `OR-205` 마이그레이션에 포함한다.

**테스트** `tests/test_job_closes_on_every_path.py` 에 추가

**완료조건**

- [ ] `job_file` 이 0건인 Job 은 `start_jobs()` **1회 뒤 `FAILED`** 가 된다
- [ ] 그 뒤 `has_jobs_to_start()` 가 `False` 다
- [ ] `job.error` 에 사유가 남는다

---

### `OR-104` · `_ordinal_of` 의 O(n²) 를 없앤다

**파일** `stages/external.py` · `schema/003_*.sql` · `adapters/transitions.py` · `state.py`

**지금** 콜백마다 `repo.job_files(run.job_id)` 로 **Job 의 원장 전체**를 읽어 dict 를 만들고 1건만 쓴다.
10만 파일 Job → 콜백 1건당 10만 행 × 콜백 30만 건.

**바꿀 것** — 순번을 run 행에 **적어 둔다.** 조회 0회.

```sql
ALTER TABLE ardp.pipeline_run ADD COLUMN IF NOT EXISTS ordinal integer NOT NULL DEFAULT 0;
```

```python
# stages/external.py :: open_next()
    return _open(repo, settings, stage=stage, job_id=run.job_id,
                 ordinal=run.ordinal,          # ← 조회 없이 그대로 이어받는다
                 input_uri=run.result_uri, targets=targets)
```

`_ordinal_of()` 를 **삭제**한다. `PipelineRun` 에 `ordinal: int` 를 더하고 `RUN_FIELDS` 에 넣는다.

**테스트** `tests/test_run_type_is_not_a_key.py` 에 추가

**완료조건**

- [ ] `open_next()` 안에서 `job_files()` 를 부르지 않는다 (`grep -c "job_files" stages/external.py` = 1, `plan_job` 만)
- [ ] `_ordinal_of` 가 소스에 없다
- [ ] 대상 1,000건 Job 에서 콜백 1건 처리 시 발생하는 쿼리 수가 **파일 수와 무관**하다

---

### `OR-105` · 콜백 신원 검사를 되살린다

**파일** `identity.py` · `settings.py` · `stages/external.py` · `api.py` · `schema/003_*.sql`

**지금** 콜백에 인증이 **전혀 없다.** `:3071` 에 닿는 누구나 남의 run 을 `COMPLETED`/`FAILED` 로 옮긴다.
`run_id` 는 `uuid5(고정 네임스페이스, …)` 이고 네임스페이스가 소스에 있다 —
**`job_id` 하나만 알면 그 Job 의 모든 `run_id` 를 계산할 수 있다.**

**바꿀 것** — 경로는 계약대로 두고 **쿼리 파라미터**로 토큰을 싣는다.

```python
# identity.py
def callback_token(run_id_value: str, secret: str) -> str:
    """콜백 주소에 실을 토큰. run_id 가 계산 가능하므로 비밀값이 그 자리를 지킨다."""
    return uuid.uuid5(NAMESPACE, f"{secret}:{run_id_value}").hex
```

```python
# stages/external.py :: _sender()
callback_url = (
    f"{settings.orchestrator_callback_url.rstrip('/')}"
    f"/callback/{run.run_id}?t={run.callback_token}"
)
```

```python
# api.py
@app.post("/callback/{run_id}", tags=["callback"])
def callback(run_id: str, body: CallbackBody, t: str = "") -> Any:
    run = repo.run(run_id)
    # 「없다」와 「틀렸다」를 구분해 주지 않는다 — 구분하면 맞혀 볼 수 있다.
    if run is None or not secrets.compare_digest(run.callback_token, t):
        return _refuse(404, "모르는 run")
```

- `callback_token` 컬럼은 **이미 있다** (002 가 nullable 로 바꿔 둠). `NOT NULL` 로 되돌린다
- `ARDP_CALLBACK_SECRET` 을 `settings.py` · `.env.example` 에 되살린다
- **컴포넌트는 받은 URL 을 그대로 POST 한다 — 컨테이너 코드 변경 없음**

**테스트** `tests/unit/test_ardp_app_orchestrator.py`

**완료조건**

- [ ] 토큰 없는 콜백이 **404** 다
- [ ] 틀린 토큰과 모르는 run 의 응답이 **바이트까지 같다**
- [ ] `secrets.compare_digest` 를 쓴다 (타이밍 비교 금지)
- [ ] `contracts/interface.md` §2.2 의 `callback_url` 예시가 `?t=` 를 포함한다

---

### `OR-106` · 콜드스타트에서 테이블이 생기게 한다

**파일** `infra/compose/postgres/init/10-apply-component-schemas.sh` (신설)

**지금** `00-databases.sh` 만 있다. `make infra-up` 하면 **DB 두 개만 생기고 테이블은 0개**다.
CLAUDE.md §8 이 있다고 적어 둔 파일이 없다.

**바꿀 것**

```bash
#!/bin/bash
# 컴포넌트가 소유한 DDL 을 콜드스타트에서 «부른다». 정본은 컴포넌트 안이다.
# 데이터 디렉터리가 비어 있을 때만 돈다 — 운영에는 안 간다.
# 운영은 배포 전에 `python -m ardp.<컴포넌트> migrate` 를 돌린다.
set -euo pipefail
for dir in /docker-entrypoint-initdb.d/component-schema/*/; do
    for sql in "$dir"*.sql; do
        [ -e "$sql" ] || continue
        echo "  적용: ${sql#/docker-entrypoint-initdb.d/component-schema/}"
        psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -f "$sql"
    done
done
```

`infra/docker-compose.yml` 의 postgres 서비스에 마운트를 더한다.

```yaml
      - ../backend/ardp-app-orchestrator/src/ardp/app/orchestrator/schema:/docker-entrypoint-initdb.d/component-schema/orchestrator:ro
```

**완료조건**

- [ ] `make infra-reset && make infra-up` 뒤 `python -m ardp.app.orchestrator doctor` 가 「스키마」·「마이그레이션」에서 초록
- [ ] 스크립트가 `.sql` 을 **파일명 순서대로** 적용한다
- [ ] CLAUDE.md §8 의 서술과 실제 파일이 일치한다

---

## 3. P1 — 실행 모델. `OR-1xx` 이 끝난 뒤 착수한다

### `OR-201` · `Step` 을 지우고 파이프라인을 `(component_id, run)` 으로 만든다

**파일** `state.py` · `stages/table.py` · `identity.py` · `stages/external.py` · `definitions.py`

**바꿀 것**

```python
# stages/table.py
@dataclass(frozen=True, slots=True)
class Stage:
    sequence_no: int      # 표시·정렬용. 식별자가 아니다
    component_id: str     # ardp-connector · ardp-extractor · …
    run: str              # POST /{run}/execute 의 모듈 이름
    component: str        # .env 조회 키 어간 (connector → ARDP_CONNECTOR_URL)
    run_type: str         # 1-file · n-file …

PIPELINE: tuple[Stage, ...] = (
    Stage(1, "ardp-connector",    "main",    "connector",    RunType.ONE_FILE),
    Stage(2, "ardp-extractor",    "main",    "extractor",    RunType.ONE_FILE),
    Stage(3, "ardp-domain-agent", "main",    "domain_agent", RunType.N_FILE),
    Stage(4, "ardp-packager",     "main",    "packager",     RunType.N_FILE),
    Stage(5, "ardp-connector",    "deliver", "connector",    RunType.N_FILE),
)

def next_stage(component_id: str, run: str) -> Stage | None: ...
def stage_of(component_id: str, run: str) -> Stage | None: ...
```

- `state.Step` 을 **삭제**한다
- `pipeline_run.step` 컬럼은 `OR-205` 에서 `sequence_no` 로 대체한다
- `identity.run_id(job_id, component_id, run, ordinal)` — 재료가 **넷**이 된다

**완료조건**

- [ ] `grep -rn "Step\." src/` 결과가 0 이다
- [ ] `ardp-connector` 가 파이프라인에 **두 번** 있고 `run_id` 가 충돌하지 않는다
- [ ] 순서가 표 한 곳에서만 정해진다 (`if component == …` 분기 0개)

---

### `OR-202` · Component ID 를 kebab-case 로 통일한다

**파일** `stages/table.py` · 문서 전체

- `ardp-domainAgent` → **`ardp-domain-agent`** (Canonical)
- `COMPONENT_IDS` 상수 한 곳에서만 관리. 다른 파일에 문자열을 하드코딩하지 않는다
- `contracts/interface.md` §1 표와 ADR 0003 을 **같은 값으로** 맞춘다 (지금 갈려 있다)

⚠️ 이 값은 `run_id` 재료이자 산출물 경로 한 칸이다. **바꾸면 기존 run 의 신원과 산출물 자리가 전부 달라진다.**
개발 DB 기준으로 진행하고, 운영 데이터가 생긴 뒤에는 이관 스크립트를 따로 만든다.

**완료조건**

- [ ] `grep -rn "domainAgent" backend/ tests/ docs/ contracts/` 결과가 0 이다
- [ ] `tests/architecture/test_09` 의 `test_the_component_id_is_a_component_name` 통과
- [ ] Component ID 문자열이 `COMPONENT_IDS` 밖에서 리터럴로 안 쓰인다

---

### `OR-203` · `deliver` 단계를 구현한다

**파일** `stages/table.py` · `stages/external.py` · `uri.py`

- 5번 단계는 `ardp-connector` / `deliver`, `run_type = n-file`
- `input_uri` = packager 가 낸 번들 (`uri.bundle_uri`)
- 대상은 `job.destination_connection_id`. `parameters` 에 실어 보낸다
- 완료 시 `job.delivered_uri` 를 채우고 `settle_job()` 이 Job 을 닫는다

**완료조건**

- [ ] packager `COMPLETED` → `deliver` run 이 `REQUESTED` 로 생긴다
- [ ] `deliver` `COMPLETED` → `job.delivered_uri` 가 채워지고 `job=DONE`
- [ ] `destination_connection_id` 가 없으면 **시끄럽게 멈춘다** (조용히 건너뛰지 않는다)

---

### `OR-204` · `n-file` 묶음을 구현한다

**파일** `stages/external.py`

**지금** `open_next()` 가 앞 run 의 대상을 그대로 이어받아 **1:1** 로만 만든다.
`ardp-domain-agent` 이후는 Job 당 1건이어야 하는데 그 경로가 없다.

**바꿀 것** — 다음 단계가 `n-file` 이면 **배리어**로 동작한다.

```python
def open_next(repo, settings, run) -> str | None:
    stage = next_stage(run.component_id, run.run)
    if stage is None:
        return None
    if stage.run_type == RunType.N_FILE:
        # Job 의 «모든» 앞단계 run 이 끝나야 1건을 만든다. 아니면 아무것도 안 한다.
        if repo.open_count_in_job(run.job_id, run.component_id, run.run) > 0:
            return None
        return _open(repo, settings, stage=stage, job_id=run.job_id, ordinal=0,
                     input_uri=uri.job_prefix(settings.s3_bucket, run.job_id),
                     targets=repo.completed_targets(run.job_id, run.component_id, run.run))
    return _open(... ordinal=run.ordinal, input_uri=run.result_uri, targets=...)
```

- `ordinal=0` 이므로 `run_id` 가 Job 당 하나로 결정된다 — **두 콜백이 동시에 도착해도 `ON CONFLICT` 가 막는다**
- `input_uri` 는 개별 파일이 아니라 **Job 프리픽스**다

**완료조건**

- [ ] 파일 3건 Job 에서 extract run 3건이 전부 끝난 뒤에야 analyze run **1건**이 생긴다
- [ ] 마지막 2건의 콜백이 동시에 와도 analyze run 이 **1건**이다
- [ ] `run_type` 이 실제 묶음과 일치한다

---

### `OR-205` · `schema/003_pipeline_is_a_sequence.sql`

**앞으로만 더한다.** 002 가 남긴 죽은 컬럼은 여기서 지운다.

```sql
-- 더한다
ALTER TABLE ardp.pipeline_run ADD COLUMN IF NOT EXISTS ordinal     integer NOT NULL DEFAULT 0;
ALTER TABLE ardp.pipeline_run ADD COLUMN IF NOT EXISTS sequence_no integer NOT NULL DEFAULT 0;
ALTER TABLE ardp.job          ADD COLUMN IF NOT EXISTS error       text;
ALTER TABLE ardp.job          ADD COLUMN IF NOT EXISTS domain_code text;

-- backfill 뒤 되돌린다 (OR-105)
UPDATE ardp.pipeline_run SET callback_token = '' WHERE callback_token IS NULL;
ALTER TABLE ardp.pipeline_run ALTER COLUMN callback_token SET NOT NULL;

-- 002 가 대체한 것을 지운다
ALTER TABLE ardp.pipeline_run DROP COLUMN IF EXISTS run_level;
ALTER TABLE ardp.pipeline_run DROP COLUMN IF EXISTS step;

-- 인덱스
CREATE INDEX IF NOT EXISTS pipeline_run_dispatch_idx
    ON ardp.pipeline_run (status, component_id, run, created_at);
```

**완료조건**

- [ ] `migrate` 가 001→003 순서로 돈다
- [ ] `doctor` 의 「마이그레이션」이 003 까지 확인한다
- [ ] `run_level` · `step` 이 DB 에 없다

---

### `OR-206` · Job API 와 모니터링

**파일** `api.py`

```
POST /jobs                      Job 생성 (DRAFT)
POST /jobs/{job_id}/start       DRAFT → RUNNING
GET  /jobs/{job_id}             Job + 5단계 진행
GET  /jobs/{job_id}/runs        run 목록 (필터: component_id · status)
GET  /runs/{run_id}             run 1건 + 계보
POST /callback/{run_id}         (기존)
GET  /health                    (기존)
```

**5단계 진행은 «조회»로 만든다** (D-4). 저장하지 않는다.

```python
def component_progress(job_id: int) -> list[dict]:
    """PIPELINE 표 × 그 단계 run 들의 집계. 행이 없으면 PENDING."""
```

```json
{
  "job_id": 1001, "status": "RUNNING",
  "pipeline": [
    {"sequence_no": 1, "component_id": "ardp-connector",    "run": "main",
     "status": "COMPLETED", "total": 3, "completed": 3, "failed": 0},
    {"sequence_no": 3, "component_id": "ardp-domain-agent", "run": "main",
     "status": "PENDING",   "total": 0, "completed": 0, "failed": 0}
  ]
}
```

**완료조건**

- [ ] Job 생성 직후 `pipeline` 이 **5개 항목**을 준다 (run 은 0건이어도)
- [ ] `ardp-app-api` 가 중계할 수 있는 경로만 연다 — `/execute` 는 **열지 않는다**
- [ ] `tests/unit/test_ardp_app_orchestrator.py` 에 `or_if_003`~ 이름으로 테스트가 있다 (규칙 11)

---

### `OR-207` · 배선을 일반화한다

**파일** `definitions.py`

**지금** `extract_submit` 이 `Step.EXTRACT` 를 하드코딩한다. 단계가 늘 때마다 op 가 는다.

**바꿀 것** — op 셋으로 고정한다.

| op | 하는 일 | pool |
|---|---|---|
| `activate_jobs` | `RUNNING` 인데 run 이 0건인 Job → 첫 단계 run | `orchestrator` |
| `dispatch_runs` | `REQUESTED` 인 run 을 **컴포넌트별로 묶어** health → execute | 컴포넌트별 |
| `sweep_runs` | 만료 회수 | `orchestrator` |

- **`pool` 은 op 에 고정할 수 없으므로** `dispatch_runs` 를 컴포넌트마다 `@dg.op` 로 **명시적으로 5개** 선언한다.
  루프로 만들지 않는다 — `dg.op(...)(fn)` 로 만들면 `test_09` 의 검사 넷이 **영원히 skip** 된다 (이 리포에서 4번 반복된 사고)
- op 본문은 **12줄 이하**, 제어 흐름 금지 (`test_09`)

**완료조건**

- [ ] `Step` 을 import 하는 배선이 없다
- [ ] op 하나가 늘어도 `stages/` 는 안 바뀐다
- [ ] `make ui` 에서 잡·센서·스케줄이 뜨고 전부 기본 `STOPPED`

---

### `OR-208` · 컴포넌트별 동시 실행 한도를 설정으로 뺀다

**파일** `settings.py` · `stages/external.py` · `.env.example`

```
ARDP_IN_FLIGHT_LIMIT=500                 # 전역 기본
ARDP_IN_FLIGHT_LIMIT_CONNECTOR=50
ARDP_IN_FLIGHT_LIMIT_EXTRACTOR=200
ARDP_IN_FLIGHT_LIMIT_DOMAIN_AGENT=20
ARDP_IN_FLIGHT_LIMIT_PACKAGER=30
```

**완료조건**

- [ ] 컴포넌트별 값이 없으면 전역 기본으로 떨어진다
- [ ] 한도 초과 시 run 이 `REQUESTED` 로 남고 `attempt` 가 안 오른다
- [ ] 코드에 숫자 하드코딩이 없다

---

### `OR-209` · 주석·docstring 톤 통일

**적용 범위** `backend/ardp-app-orchestrator/**` · `backend/ardp-extractor/src/pipeline/service/**`

| 규칙 | |
|---|---|
| **개조식** — 명사형 종결 | `~한다` `~있다` 대신 `~함` `~없음` |
| 모호한 지시어 금지 | 「여기」 「이것」 대신 실제 이름 |
| Module docstring | **10줄 이내.** 설계 배경은 ADR·`docs/` 로 |
| Function docstring | **1~3줄** |
| 코드를 그대로 읽은 주석 금지 | `# 상태를 COMPLETED 로 바꾼다` → 삭제 |
| 남기는 주석 | **「왜 이렇게 했나」**만 |

**완료조건**

- [ ] `ruff format --check` 통과
- [ ] Module docstring 이 10줄을 넘는 파일이 없다
- [ ] 은유 표현(`자루` `그물` `물고 있다` 등)이 소스에 없다

---

## 4. P1 검증 — `OR-2xx` 를 마쳤을 때 이것이 돌아야 한다

### `OR-210` · 통합 테스트 — 가짜 컴포넌트로 5단계 한 바퀴

**파일** `tests/contract/test_orchestrator_pipeline.py` (신설)

`tools/fake_processor.py` 를 포트 5개로 띄우고 **실제 HTTP + 실제 Postgres** 로 돈다.

```
Job 생성(파일 3건) → start
  → connector/main    3건  health · execute · callback
  → extractor/main    3건  health · execute · callback
  → domain-agent/main 1건  (배리어 — 앞 3건이 끝난 뒤)
  → packager/main     1건
  → connector/deliver 1건
  → job = DONE, delivered_uri 채워짐
```

**같이 확인할 것**

| 경로 | 기대 |
|---|---|
| 컴포넌트 down 상태로 4주기 | `attempt=0` · `REQUESTED` 유지 |
| `--busy`(429) | `attempt=0` 유지 |
| `--silent` + 타임아웃 1분 | 스윕이 `REQUESTED` 로 복귀 → 한계에서 `FAILED` → `job=DONE` |
| 모르는 모듈(404) | **1회에 `FAILED`** |
| 같은 콜백 2회 | 전이 1회 · 둘 다 200 |
| 토큰 없는 콜백 | 404 · 상태 불변 |

**완료조건**

- [ ] `make check` 에 포함된다 (인프라 없으면 **skip**, 실패 아님)
- [ ] 모든 `run_id` 가 `job_id` 로 역추적된다
- [ ] `pipeline_run_event` 로 시도 이력이 재구성된다

---

## 5. P2 — 거버넌스 연계. **게이트를 통과해야 착수한다**

> **선행조건** — 아래 셋이 전부 참이어야 `OR-3xx` 를 연다. 지금은 전부 거짓이다.
>
> - [ ] `ardp-governance` 가 **서비스로 뜬다** (`GET /health` 200 · `python -m ardp.governance serve`)
> - [ ] GM 이 Governance 기준 저장소와 **버전**을 갖는다
> - [ ] `contracts/interface.md` 에 `GV-IF-*` 가 선언돼 있다
>
> 지금 `ardp-governance` 는 라이브러리다 — `FastAPI` 도 `uvicorn` 도 소스에 없다.
> **게이트를 열기 전의 `OR-3xx` 착수는 「없는 것을 부르는 코드」를 만드는 일이다.**

| ID | 무엇 | 오케스트레이터가 지는 몫 |
|---|---|---|
| `OR-301` | Governance Reference 확보 | extractor 완료 → `POST /governance/references` → `reference_id`·`version`·`uri` 를 **Job 에 고정** |
| `OR-302` | Reference Snapshot 불변 | Job 실행 중 version 이 안 바뀐다. 재시도도 같은 version |
| `OR-303` | Domain Agent 에 Reference 전달 | `parameters.governance` 에 **URI 만** 싣는다. 기준 본문을 payload 에 복제하지 않는다 |
| `OR-304` | Candidate 수신 | 콜백의 `note`/결과에서 Candidate 배열을 읽어 **Outbox 에 저장** |
| `OR-305` | Candidate Outbox 발송 | `candidate_outbox` PENDING → GM 등록 → DELIVERED. **재전송이 멱등** |
| `OR-306` | Pack Provenance | packager `parameters` 와 Pack 메타데이터에 `reference_id`·`version` |

**오케스트레이터가 하지 «않는» 것** — 중복 판정 · 충돌 판정 · 자동 적용 여부 · 사용자 검토.
전부 GM 의 책임이다. 오케스트레이터는 **전달자**다.

**Candidate 검토가 Job 을 막지 않는다** — `REVIEW_REQUIRED` 가 있어도 packager·deliver 는 진행한다.
사용자 승인은 Job 완료 조건이 아니다.

---

## 6. 손대지 않는 것 — 이유와 함께

| 안 한다 | 왜 |
|---|---|
| `run_id = uuid4()` | D-3. 멱등 배치와 PK 중복 방지를 잃는다 |
| execute 본문에 `run_id` | 신원은 `callback_url` 이 진다. `test_09` 가 금지한다 |
| 콜백에서 `component_version` 제거 | 계보가 사후 추정이 된다. `OR-306` 과 모순된다 |
| `claimed_at` · `claimed_by` 제거 | `SKIP LOCKED` 선점과 죽은 런 회수가 사라진다 |
| `REGISTERED` 상태 | D-4. run 을 미리 만들지 않으므로 필요 없다 |
| 사용자 정의 DAG | 파이프라인은 5단계 고정 |
| Kafka · RabbitMQ | `REQUESTED` 행이 곧 대기열이다 |
| Orchestrator 가 Pod 직접 생성 | HTTP 실행 계약만 안다. K8s 는 `K8sRunLauncher` 가 |
| `stages/` → `pipeline/` 폴더 개명 | 3,000줄 이동의 값이 이름 하나보다 작다. `OR-201` 로 내용은 이미 바뀐다 |

---

## 7. 완료 판정 — 이것이 전부 초록이면 끝이다

### P0

- [ ] `make check` 초록
- [ ] `python -m ardp.app.orchestrator doctor` 가 **자기 환경**에서 초록 (형제가 안 떠도)
- [ ] run 이 terminal 이 되는 네 경로 전부에서 Job 이 닫힌다
- [ ] **어떤 실패도 무한 재시도되지 않는다** — 4xx 1회, 5xx `max_attempt` 회
- [ ] 대상 0건 Job 이 1회 만에 닫힌다
- [ ] 콜백이 토큰 없이는 안 먹는다
- [ ] `make infra-reset && make infra-up` 뒤 테이블이 있다

### P1

- [ ] 파이프라인이 `connector → extractor → domain-agent → packager → connector(deliver)` 로 돈다
- [ ] `Step` 이 소스에 없다 · `ardp-domainAgent` 가 리포에 없다
- [ ] `1-file` 단계는 파일 수만큼, `n-file` 단계는 Job 당 1건이다
- [ ] `GET /jobs/{id}` 가 5단계 진행을 준다
- [ ] `OR-210` 통합 테스트 통과 (인프라 있을 때)
- [ ] Module docstring 이 10줄을 넘는 파일이 없다

### P2

- [ ] §5 게이트 셋이 참이 된 뒤에 시작했다
- [ ] Job 실행 중 Governance version 이 안 바뀐다
- [ ] GM 이 죽어도 Candidate 가 유실되지 않는다
- [ ] `REVIEW_REQUIRED` 가 Job 을 막지 않는다

---

## 8. 작업 순서 — 이대로 하면 된다

```
OR-106  콜드스타트 스키마          ← 이게 없으면 아무도 재현을 못 한다
   ↓
OR-102  실패 분류 · attempt 정의   ← 나머지 결함 수정의 토대
   ↓
OR-101  Job 종료 경로 통합
OR-103  빈 Job 차단
   ↓
OR-105  콜백 토큰
   ↓
OR-205  003 마이그레이션           ← ordinal · sequence_no · error 컬럼
   ↓
OR-104  ordinal O(n²) 제거
   ↓
OR-201  Step 폐기 · (component_id, run)
OR-202  kebab-case 통일
   ↓
OR-204  n-file 배리어
OR-203  deliver 단계
   ↓
OR-207  배선 일반화
OR-208  컴포넌트별 한도
OR-206  Job API · 모니터링
   ↓
OR-210  통합 테스트
OR-209  주석 톤 통일               ← 마지막. 코드가 안 정된 뒤에 한다
   ↓
[게이트] ardp-governance 서비스 전환
   ↓
OR-301 ~ OR-306
```

**결과는 `docs/components/ardp-app-orchestrator/result.md` 에 작업 ID 별로 쌓는다.**
지시서와 어긋난 것은 지우지 말고 「어긋남」 절에 적고 회의에 올린다.
