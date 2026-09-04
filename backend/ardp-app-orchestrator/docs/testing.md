# 검사 — 무엇이 무엇을 지키나

> `ardp-app-orchestrator` 컴포넌트 문서 — 정본은 이 폴더(`docs/`)다.
> 여기는 어떤 규칙을 어떤 파일이 집행하는지를 적는다.

---

## 통합 테스트 — 실제 Postgres 가 필요하다

Job 등록은 거의 전부가 SQL 이다. 접속 정보 사본을 고정하고, 커넥터의 스캔을 조인해
대상을 생성하고, `run_id` 를 DB 가 계산한다. 가짜 저장소로는 아무것도 증명되지 않는다.

```bash
docker compose up -d postgres        # 55434 포트. .env.test 가 그 주소를 가리킨다
uv run pytest integration-tests -q   # 실제 DB 가 필요한 것은 여기 있다
uv run pytest tests -q               # 단위 시험. 도커 없이 돈다
```

`tests/` 와 `integration-tests/` 를 갈라 둔 이유가 이 두 줄이다 —
「이 폴더를 돌리는 데 무엇이 필요한가」가 폴더 이름만으로 정해진다.

**DB 가 없으면 실패가 아니라 skip 이다.** 실패로 두면 도커 없이 작업하는 사람의
`make check` 가 항상 빨갛고, 그러면 그 사람이 이 파일들을 삭제한다.

⚠️ **전용 DB 여야 한다.** 픽스처가 `DROP SCHEMA ardp CASCADE` 를 실행한다.
로컬이 아닌 호스트는 `integration-tests/conftest.py` 가 아예 거절한다.

커넥터 테이블(`scans`, `scan_items`, `connections`)은 **커넥터의 실제 DDL 파일**을
그대로 적용해 만든다. 비슷한 표를 직접 작성해 두면 저쪽이 컬럼을 바꿔도 검사가 계속
통과하고, 그것이 DB 를 공유하기로 하면서 우리가 지게 된 위험이다.

## 검사

| 규칙 | 테스트 |
|---|---|
| 3 — 엔진을 아는 곳은 배선뿐 | 리포 루트 `tests/architecture/test_03_orchestrator_free.py` |
| 6 — 얇다 · 값을 나르지 않는다 | 리포 루트 `tests/architecture/test_09_orchestrator_thinness.py` |
| 10 — Transient 는 실패가 아니다 | `tests/unit/test_transient_is_not_failure.py` |
| 10 — `attempt` 는 run 의 것 | `tests/unit/test_attempt_is_scoped_to_the_run.py` |
| 10 — 어떤 실패도 무한 재시도되지 않는다 | `tests/unit/test_failure_is_bounded.py` |
| — Job 은 네 경로 전부에서 닫힌다 | `tests/unit/test_job_closes_on_every_path.py` |
| — 마지막으로 끝난 run 이 실패여도 배리어가 열린다. terminal 경로는 전부 `close_run` 을 지난다 | `tests/unit/test_barrier_opens_after_a_failed_last_run.py` · `integration-tests/test_barrier_after_failure.py` |
| — 커넥터 단계의 요청은 `parameters.job_connection_id` 로 사본을 가리킨다 | `tests/unit/test_execute_carries_the_job_connection.py` |
| — `run_type` 은 key 가 아니다 | `tests/unit/test_run_type_is_not_a_key.py` |
| — 파이썬과 DB 가 같은 `run_id` 를 만든다 | `integration-tests/test_run_identity_agrees_with_python.py` |
| — 등록이 접속 정보를 고정하고 대상을 생성한다 | `integration-tests/test_job_registration.py` |
| — 5단계가 실제로 한 바퀴 돈다 | 리포 루트 `tests/contract/test_orchestrator_pipeline.py` |
| — `migrate` 를 몇 번 돌려도 카탈로그가 한 벌 | `integration-tests/test_migrate_is_idempotent.py` |
