-- 스키마 이름을 connector 에서 ardp 로 바꿨습니다. 규칙 9(적용한 마이그레이션을
-- 고치지 않는다)의 예외입니다 — 이 서비스는 아직 어디에도 배포된 적이 없습니다.
--
-- 사용자 결정으로 MVP 범위에서 자격증명 암호화를 걷어낸다. 운영 배포 전에
-- 되돌려야 한다 (설계서 §18 「자격증명 암호화」). 아직 배포된 적이 없으므로
-- 기존 encrypted_secret 값을 버려도 문제 없다.
--
-- 컬럼 이름도 바꾼다. 평문을 encrypted_secret 컬럼에 넣으면 이름이 거짓말이 된다.
ALTER TABLE ardp.connections DROP COLUMN encrypted_secret;
ALTER TABLE ardp.connections ADD COLUMN secret text;
