-- ══════════════════════════════════════════════════════════════════════
-- 데이터의 버전 — Job 의 사슬 (2026-09-08)
-- ══════════════════════════════════════════════════════════════════════
--
-- 데이터의 버전 단위는 Job 이다. 완료된 산출물은 덮어써지지 않는다 — 재시도는
-- FAILED 에만 열리고, 성공 결과의 재계산은 새 Job 이며, 경로에 job_id 가 들어간다.
-- 그래서 「Job 42 를 새 코드로 다시 만든 Job 57」이 곧 두 번째 버전이고 둘은 나란히
-- 있다. 지금까지 없던 것은 그 둘을 «잇는 행»이다 — 이 컬럼 하나가 그것이다.
--
-- ── 별도 dataset 표를 두지 않는 이유 ──────────────────────────────────
-- 사슬의 뿌리(supersedes_job_id 가 NULL 인 조상)가 곧 데이터셋의 신원이다. 이름을
-- 따로 지으면 「Job 은 있는데 데이터셋이 없는」 자리와 그 반대가 생긴다.
--
-- ── «현재» 포인터를 두지 않는 이유 ────────────────────────────────────
-- 어느 Job 이 지금 목적지에 나가 있는지는 publishing run 의 완료 시각이 이미 말한다.
-- 포인터를 따로 두면 실제 발행과 어긋날 수 있고, 어긋난 것을 알 방법이 없다.
-- 「복원」은 옛 Job 의 publishing run 에 새 시도를 여는 것이다 (interface.md OR-IF-009).
--
-- ON DELETE SET NULL — 옛 버전을 지우면 그 뒤 Job 이 새 뿌리가 된다. CASCADE 로 자손을
-- 같이 지우면 「옛것을 정리했더니 현재가 사라진다」가 된다.

ALTER TABLE ardp.orc_job
    ADD COLUMN IF NOT EXISTS supersedes_job_id bigint
        REFERENCES ardp.orc_job(job_id) ON DELETE SET NULL,
    ADD CONSTRAINT orc_job_supersedes_not_self
        CHECK (supersedes_job_id IS NULL OR supersedes_job_id <> job_id);

-- 「이 Job 을 대체한 것은?」 — 사슬을 아래로 따라갈 때.
CREATE INDEX IF NOT EXISTS orc_job_supersedes_idx ON ardp.orc_job (supersedes_job_id);

COMMENT ON COLUMN ardp.orc_job.supersedes_job_id IS
    '이 Job 이 대체하는 이전 Job — 같은 데이터를 새 코드·새 옵션으로 다시 만든 것. 사슬의 뿌리가 데이터셋의 신원이고, 사슬이 데이터의 버전 목록이다. NULL 이면 뿌리';
