-- ══════════════════════════════════════════════════════════════════════
-- 020 — 전송 회복력: run 단위 백오프 · 선점 라운드로빈
--       (설계 0008 R2 · R3, 2026-10-26)
-- ══════════════════════════════════════════════════════════════════════
--
-- ── not_before — 「이 시각 전에는 집지 않는다」 ────────────────────────
-- 429 를 받으면 Retry-After 만큼, 5xx · 실패 콜백 · 타임아웃으로 열린 다음 시도는 지수
-- 백오프(+지터)만큼 미룬다. 지금까지는 다음 센서 틱(≈10초)에 바로 다시 나가 바쁜 컴포넌트를
-- 계속 두드렸다. 선점 조건(_CLAIMABLE) 하나에 들어가므로 센서 판단 · 큐 화면이 같이 따라온다.
-- NULL = 바로 집어도 된다 (지금까지와 같다).

ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS not_before timestamptz NULL;

COMMENT ON COLUMN ardp.orc_run.not_before IS
    '이 시각 전에는 선점하지 않는다 — 429 Retry-After · 재시도 백오프. NULL 이면 바로';

-- ── 선점의 라운드로빈 (설계 0008 R3) ────────────────────────────────────
-- claim() 이 «모듈 안 · Job 마다» 대기열을 created_at 순으로 몇 건씩 뽑는다. 그 접근에 맞춘
-- 부분 색인이다 — 대기열(REQUESTED)만 담으므로 작고, 끝난 run 이 쌓여도 커지지 않는다.
CREATE INDEX IF NOT EXISTS orc_run_claim_rr_idx
    ON ardp.orc_run (module_id, job_id, created_at)
 WHERE status = 'REQUESTED';
