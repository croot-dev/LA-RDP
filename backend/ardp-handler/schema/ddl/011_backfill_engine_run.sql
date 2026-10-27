-- ══════════════════════════════════════════════════════════════════════
-- engine_run_id → backfill_engine_run_id — 이름이 «언제 찍히는가»를 말하게 (2026-09-14)
-- ══════════════════════════════════════════════════════════════════════
--
-- 007 의 `engine_run_id` 는 「사람이 UI 백필로 이 시도를 «열었을 때» 그 엔진 실행」이라
-- 거의 모든 행에서 NULL 이 정상이다. 그런데 이름만 보면 「이 시도를 돌린 엔진 실행」으로
-- 읽혀서, NULL 을 보고 「연결이 빠졌다」고 오해한다. 010 이 «보낸» 실행을 적는
-- `dispatch_engine_run_id` 를 붙이면서 그 오해가 더 커졌다 — 둘이 나란히 있으면 앞말이
-- 조건을 말해야 한다: backfill_(열었다, 백필일 때만) · dispatch_(보냈다, 집힌 행은 모두).
--
-- 데이터는 그대로다. 이름만 바꾼다. 응답 필드(`GET /runs/{id}` attempts[].backfill_engine_run_id)도
-- 같이 바뀐다 — interface.md OR-IF-006.

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'ardp' AND table_name = 'orc_run' AND column_name = 'engine_run_id')
       AND NOT EXISTS (SELECT 1 FROM information_schema.columns
                WHERE table_schema = 'ardp' AND table_name = 'orc_run' AND column_name = 'backfill_engine_run_id')
    THEN
        ALTER TABLE ardp.orc_run RENAME COLUMN engine_run_id TO backfill_engine_run_id;
    END IF;
END $$;

COMMENT ON COLUMN ardp.orc_run.backfill_engine_run_id IS
    '사람이 UI 백필로 이 시도를 «열었을 때» 그 워크플로우 엔진 실행 ID. 콜백·스윕이 연 시도는 NULL';
