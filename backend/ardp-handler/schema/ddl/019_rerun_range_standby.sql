-- ══════════════════════════════════════════════════════════════════════
-- 019 — 범위 재수행 · 칸 standby · 검수 대기(STANDBY) (설계 0008 §3, 2026-10-26)
-- ══════════════════════════════════════════════════════════════════════
--
-- 범위 재수행은 «새 run» 을 만들지 않는다. 같은 run_id 에 attempt_seq 만 올린 새 시도를
-- 연다 — 산출물 자리(run_prefix)가 run_id 로 정해지므로 같은 자리에 덮어써진다. 그래서
-- 표를 새로 두지 않고 Job 에 «지금 진행 중인 재수행»과 «standby 가 걸린 칸» 만 적는다.
--
--   rerun_to_stage    범위의 끝 칸(화면 칸 이름). 성공한 run 의 칸이 이것이면 다음 칸을
--                     열지 않는다. NULL = 범위 없음(끝까지) — 파이프라인 실행 · 옛 Job
--   rerun_started_at  이 재수행을 시작한 시각. 다음 칸의 run 이 이미 있을 때 그 최신 시도가
--                     이 시각보다 먼저 만들어졌으면 «지난 결과» 라 새 시도로 다시 연다
--   standby_stages    standby 가 걸린 칸. 칸의 종류(stages/table.py 의 Stage.standby)가
--                     동작을 정한다 — pass: 기존 결과 채택, hold: 검수 대기(STANDBY)
--
-- 두 rerun 컬럼은 다음 범위 재수행이 덮어쓴다. 이력은 시도 행(created_at · reopened_by)이 말한다.
--
-- 긴급 정지(orc_job_hold)와 standby 를 섞지 않는다. 긴급 정지는 상태를 바꾸지 않고 선점만
-- 막고, standby 의 hold 칸은 run 을 STANDBY(검수 대기)로 연다 — 사람이 승인해야 움직인다.

ALTER TABLE ardp.orc_job
    ADD COLUMN IF NOT EXISTS rerun_to_stage   text        NULL,
    ADD COLUMN IF NOT EXISTS rerun_started_at timestamptz NULL,
    ADD COLUMN IF NOT EXISTS standby_stages   text[]      NOT NULL DEFAULT '{}';

COMMENT ON COLUMN ardp.orc_job.rerun_to_stage IS
    '진행 중인 범위 재수행의 끝 칸(ingest·extract·semantic·relation·package). NULL = 끝까지';
COMMENT ON COLUMN ardp.orc_job.rerun_started_at IS
    '진행 중인 범위 재수행을 시작한 시각. 이보다 먼저 만든 시도는 «지난 결과» 라 다시 연다';
COMMENT ON COLUMN ardp.orc_job.standby_stages IS
    'standby 가 걸린 화면 칸. pass 칸은 기존 결과를 채택, hold 칸은 run 을 STANDBY(검수 대기)로 연다';

-- 「열린 시도는 run 당 하나」에 STANDBY 를 넣는다. 검수 대기 중인 run 에 재시도 · 재수행이
-- 시도를 또 열면 승인할 때 열린 시도가 둘이 된다.
DROP INDEX IF EXISTS ardp.orc_run_one_open_attempt_idx;
CREATE UNIQUE INDEX IF NOT EXISTS orc_run_one_open_attempt_idx
    ON ardp.orc_run (run_id)
 WHERE status IN ('REGISTERED', 'REQUESTED', 'RUNNING', 'STANDBY');
