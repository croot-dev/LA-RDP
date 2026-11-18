-- ══════════════════════════════════════════════════════════════════════
-- 023 — 칸별 사용자 검토 (2026-11-13)
-- ══════════════════════════════════════════════════════════════════════
--
-- Job 을 등록할 때 «어느 칸 앞에서 멈춰 검토할지» 를 고른다. 그 칸에 도착한 run 은
-- STANDBY(검수 대기)로 열리고, 사람이 승인해야 큐에 들어간다. 검토 대상은 그 칸의 입력,
-- 즉 앞 칸의 결과다.
--
--   review_stages   검토가 걸린 화면 칸. extract · semantic · relation · package 중에서.
--                   ingest 는 첫 칸이라 검토할 앞 결과가 없다 — API 가 거절한다
--
-- standby_stages(019)와 따로 두는 이유 — 그 컬럼은 칸의 종류가 동작을 정한다. 추출 ·
-- 의미 분석은 pass(지난 결과 채택)로 고정이라, 같은 컬럼에 넣으면 `semantic` 이
-- «건너뛰기» 인지 «검토» 인지 가를 수 없다. pass 는 범위 재수행이 계속 쓴다.
--
-- standby_stages 에 들어 있는 relation · package(hold)는 옮기지 않는다. 두 컬럼 어느
-- 쪽에 있든 그 칸은 STANDBY 로 열린다 — 기존 `PUT …/standby` 가 그대로 동작한다.
--
-- 같은 칸에 pass 와 검토가 함께 걸리면 pass 가 이긴다. 건너뛴 칸에는 검토할 새 결과가 없다.
-- 표 · 상태 값은 더하지 않는다. STANDBY 와 승인 · 반려는 019 의 것 그대로다.

ALTER TABLE ardp.orc_job
    ADD COLUMN IF NOT EXISTS review_stages text[] NOT NULL DEFAULT '{}';

COMMENT ON COLUMN ardp.orc_job.review_stages IS
    '검토가 걸린 화면 칸(extract·semantic·relation·package). 그 칸의 run 은 STANDBY(검수 대기)로 열린다';
