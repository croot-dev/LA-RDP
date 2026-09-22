-- 009 — con_collect_runs.extra, 드라이버가 돌려준 컴포넌트 고유 부가 정보
--
-- Session.copy_all() 이 파일 목록과 별개로 돌려주는 dict 다. Jira 는 건너뛴 첨부와
-- 댓글 잘림 여부를 여기 담는다. 이슈.md 안의 사람이 읽는 문장으로만 있으면
-- governance 와 QA 가 「이 이슈는 일부만 받았다」를 기계로 판정할 수 없다.
--
-- FTP·PostgreSQL 은 항상 빈 dict 를 돌려주므로 이 컬럼이 NULL 로 남는다.
--
-- 008 과 같은 이유로 저장한다. 보고 루프가 전송과 따로 돌아서 메모리에 못 든다.
ALTER TABLE ardp.con_collect_runs
    ADD COLUMN IF NOT EXISTS extra jsonb;

COMMENT ON COLUMN ardp.con_collect_runs.extra IS
    '드라이버가 copy_all() 에서 돌려준 컴포넌트 고유 부가 정보다. Jira 는 건너뛴 첨부와 댓글 잘림 여부가 들어간다. FTP·PostgreSQL 은 NULL 이다.';
