-- ══════════════════════════════════════════════════════════════════════
-- 이 시도를 «보낸» 엔진 실행 — 우리 run 과 Dagster run 을 잇는 한 줄 (2026-09-14)
-- ══════════════════════════════════════════════════════════════════════
--
-- 지금까지 우리 `run_id` 와 Dagster `runId` 사이에 기록된 연결이 없었다. Dagster run 은
-- 센서 이름 · tick 태그만 갖고, 이벤트 로그도 「claimed=2 ok=2」처럼 개수만 찍는다.
-- 그래서 「이 파일을 어느 엔진 실행이 보냈나 → 그 실행의 로그는」이 시각으로 맞추는
-- 근사밖에 안 됐다. 이 컬럼이 그 연결이다 — `claim` 이 run 을 집는 그 UPDATE 에서 찍는다.
--
-- ── 왜 `engine_run_id` 를 재사용하지 않나 ────────────────────────────
-- 007 의 `engine_run_id` 는 「이 시도를 «연» 실행」(백필)이다. «보낸» 실행은 다른 run 이고
-- (백필 run 이 시도를 열고, 그 뒤 센서 run 이 집어서 보낸다), 하나에 겹쳐 쓰면 둘 중
-- 하나를 잃는다. 열린 것과 보낸 것은 다른 질문이다.
--
-- ── 왜 우리 run_id 를 Dagster run_id 로 쓰지 않나 ────────────────────
-- 기수가 1:N 이다 — 엔진 실행 하나가 run 을 CHUNK_SIZE 만큼 묶어 집는다. 재시도도
-- 같은 run_id 에 attempt_seq 만 늘어 엔진 쪽 유일성과 부딪친다. 그래서 방향을 반대로
-- 둔다 — 엔진 실행 ID 를 우리 표에 적는다. 여러 행이 같은 값을 갖는 것이 곧 1:N 이다.
--
-- 이름에 엔진을 넣지 않는다 — 엔진을 아는 곳은 `definitions.py` 하나다 (규칙 3).
-- 만료돼 다시 집히면 덮인다 — 「마지막으로 보낸 실행」이 이 컬럼의 뜻이다.

ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS dispatch_engine_run_id text;

COMMENT ON COLUMN ardp.orc_run.dispatch_engine_run_id IS
    '이 시도를 컨테이너로 «보낸» 워크플로우 엔진 실행 ID (claim 시 기록). 만료 후 다시 집히면 마지막 것';

-- 엔진 실행 → 우리 run 을 찾는 방향. 엔진 로그를 보다가 「이 실행이 무엇을 보냈나」.
CREATE INDEX IF NOT EXISTS orc_run_dispatch_engine_run_idx
    ON ardp.orc_run (dispatch_engine_run_id)
    WHERE dispatch_engine_run_id IS NOT NULL;
