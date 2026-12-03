-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — GD 그룹 상태에 CANCELLING 추가  (2026-11-27)
-- ══════════════════════════════════════════════════════════════════════
-- 취소를 요청해도 GDB 는 진행 중인 단계를 마칠 때까지 Lance 에 계속 쓴다(`cancelling`).
-- 그 동안을 CREATING 과 구별해 화면에 보이되, 생성 슬롯은 계속 점유한다 —
-- 다른 그룹의 생성 · 삭제 · 재생성이 GDB 의 쓰기와 겹치지 않게 하기 위함.
--
-- `migrate` 는 이 파일을 매번 다시 돌린다. 제약은 정의가 다를 때만 바꾸고,
-- 인덱스는 IF NOT EXISTS 라 다시 돌려도 바뀌는 것이 없다.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
         WHERE conrelid = 'ardp.gov_gd_group'::regclass
           AND conname = 'gov_gd_group_status_check'
           AND pg_get_constraintdef(oid) LIKE '%CANCELLING%'
    ) THEN
        ALTER TABLE ardp.gov_gd_group DROP CONSTRAINT IF EXISTS gov_gd_group_status_check;
        ALTER TABLE ardp.gov_gd_group ADD CONSTRAINT gov_gd_group_status_check
            CHECK (status IN ('CREATING', 'CANCELLING', 'READY', 'FAILED', 'DELETING', 'DELETED'));
    END IF;
END $$;

-- 생성 슬롯 하나 — CREATING 과 CANCELLING 을 합쳐 한 건. `013` 의 CREATING 전용 인덱스는
-- 이 인덱스의 부분집합이라 남겨 둬도 동작이 같다.
CREATE UNIQUE INDEX IF NOT EXISTS gov_gd_group_one_building
    ON ardp.gov_gd_group ((true)) WHERE status IN ('CREATING', 'CANCELLING');
