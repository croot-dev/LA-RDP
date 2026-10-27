-- ══════════════════════════════════════════════════════════════════════
-- 배치 제어 — 우선순위 · 보류 · 재실행 기록 (2026-09-18, docs/design/0003)
-- ══════════════════════════════════════════════════════════════════════
--
-- 큐는 별도 시스템이 아니라 `orc_run` 의 `REQUESTED` 행이고, 집는 자리는 `claim()` 하나다.
-- 그래서 「무엇을 먼저 · 무엇은 안 집나」의 정책은 컬럼 하나와 표 하나로 끝난다 —
-- `claim()` 의 ORDER BY 와 NOT EXISTS 가 이 둘을 읽는다.
--
-- ── 왜 Job 상태에 PAUSED 를 두지 않나 ───────────────────────────────
-- 보류는 Job × 단계 단위다 (「추출만 세우고 수집은 계속」). Job 상태 하나로는 그것을
-- 말할 수 없고, 상태 어휘를 늘리면 화면 · 목록 집계 · settle_job · resume_job 이 같이
-- 바뀐다. 보류 중에도 Job 은 «실행 중»이 맞다 — 처리 중이던 run 은 끝나고 콜백도 온다.
--
-- ── 보류가 하는 것은 「더 보내지 않는다」뿐이다 ────────────────────────
-- 이미 RUNNING 인 run 은 세우지 않는다 — 컴포넌트 계약에 취소가 없다. 끝나면 콜백이
-- 다음 단계 run 을 REQUESTED 로 열고, 그 단계가 보류 대상이면 거기서 멈춘다.
-- 타임아웃 스윕은 RUNNING 만 보므로 보류된 REQUESTED 는 사람이 풀 때까지 기다린다.

-- 우선순위 — 클수록 먼저. 다음 선점부터 반영되고 RUNNING 에는 영향이 없다.
ALTER TABLE ardp.orc_job
    ADD COLUMN IF NOT EXISTS priority integer NOT NULL DEFAULT 0;

COMMENT ON COLUMN ardp.orc_job.priority IS
    '선점 순서. 클수록 먼저 (claim: ORDER BY priority DESC, created_at). 다음 선점부터 반영 — RUNNING 에는 영향 없음';

-- 보류 — Job × 모듈. module_id NULL 이면 Job 전체. claim() · pending() 이 NOT EXISTS 로 건너뛴다.
CREATE TABLE IF NOT EXISTS ardp.orc_job_hold (
    job_id     integer     NOT NULL REFERENCES ardp.orc_job (job_id) ON DELETE CASCADE,
    module_id  integer         NULL REFERENCES ardp.orc_component_module (module_id),
    held_at    timestamptz NOT NULL DEFAULT now(),
    held_by    text            NULL,
    reason     text            NULL
);

-- NULL 은 유니크에 안 걸리므로 0 으로 접어 「전체」도 한 행만 있게 한다.
CREATE UNIQUE INDEX IF NOT EXISTS orc_job_hold_uq
    ON ardp.orc_job_hold (job_id, COALESCE(module_id, 0));

COMMENT ON TABLE ardp.orc_job_hold IS
    '보류 — 이 Job 의 이 모듈(NULL=전체) run 을 집지 않는다. 더 보내지 않을 뿐 RUNNING 은 세우지 않는다';
COMMENT ON COLUMN ardp.orc_job_hold.module_id IS '보류할 모듈. NULL 이면 Job 의 모든 모듈';
COMMENT ON COLUMN ardp.orc_job_hold.held_by IS '요청자 (X-Ardp-User). 인증은 ardp-app-api 의 일이라 여기는 적기만 한다';

-- 재실행 기록 — 사람이 REST(POST /jobs/{id}/steps/{stage_id}/retry)로 연 시도.
-- 엔진 백필이 연 시도는 backfill_engine_run_id 가 말한다 (011). 둘은 겹치지 않는다.
ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS reopened_by text NULL;

COMMENT ON COLUMN ardp.orc_run.reopened_by IS
    '재실행 API 가 연 시도의 요청자. 콜백·스윕·백필이 연 시도는 NULL';
