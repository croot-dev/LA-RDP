-- 스키마 이름을 connector 에서 ardp 로 바꿨습니다. 규칙 9(적용한 마이그레이션을
-- 고치지 않는다)의 예외입니다 — 이 서비스는 아직 어디에도 배포된 적이 없습니다.
--
-- 크기를 모르는 항목의 개수. total_bytes 는 size_bytes IS NULL 인 행을 0 으로
-- 세어 왔다 — size_bytes 컬럼 자체는 null 로 남지만, 화면이 보는 합계는
-- 모르는 것을 0 으로 친 값이었다. 이 컬럼이 있어야 「1.2 GB (3개는 크기 모름)」을
-- 그릴 수 있다.
ALTER TABLE ardp.scans
    ADD COLUMN unknown_size_count integer NOT NULL DEFAULT 0;
