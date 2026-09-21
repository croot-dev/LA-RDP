-- con_scan_items 에만 시각 컬럼이 없었습니다. con_connections 와 con_scans 는
-- 둘 다 created_at 과 updated_at 을 갖습니다. 표마다 모양이 다르면 이 표를 볼 때만
-- 「여기는 왜 없지」를 확인하게 되므로 맞춥니다.
--
-- updated_at 이 답하는 질문이 따로 있습니다. is_selected 는 PATCH /scans/{id}/items
-- 로 바뀌는데, 그 변경 시각을 담을 자리가 지금까지 없었습니다. 어느 항목이 언제
-- 선택에서 빠졌는지는 다른 어디에서도 유도할 수 없습니다.
--
-- created_at 은 con_scans 의 started_at 과 finished_at 사이로 좁혀지므로 유도가
-- 가능하지만, 두 컬럼을 짝으로 두는 것이 나머지 두 표와 같은 모양입니다.
--
-- 기존 행의 기본값을 now() 로 둡니다. 이 표의 행은 스캔이 만들고 스캔이 지우므로
-- 실제 삽입 시각을 되살릴 방법이 없고, 되살린 척하는 값보다 적용 시각이 낫습니다.

ALTER TABLE ardp.con_scan_items
    ADD COLUMN IF NOT EXISTS created_at timestamptz NOT NULL DEFAULT now(),
    ADD COLUMN IF NOT EXISTS updated_at timestamptz NOT NULL DEFAULT now();

COMMENT ON COLUMN ardp.con_scan_items.created_at IS
    '항목이 저장된 시각이다. 스캔이 도는 동안 삽입되므로 con_scans 의 started_at 과 finished_at 사이다.';
COMMENT ON COLUMN ardp.con_scan_items.updated_at IS
    '항목이 마지막으로 바뀐 시각이다. is_selected 를 바꾼 시각을 답하는 유일한 자리다.';
