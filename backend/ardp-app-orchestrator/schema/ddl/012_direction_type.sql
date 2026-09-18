-- orc_job_connection.role 을 커넥터 con_connections.direction_type 과 같은 이름으로 맞춘다.
-- role 은 프론트 lib/auth.ts 의 로그인 사용자 권한 role 과 같은 리포 안에서 겹쳐서,
-- 읽는 사람이 둘을 헷갈린다.
--
-- 부분 유니크 인덱스(orc_job_connection_source_idx · _destination_idx)의 WHERE 조건은
-- 다시 만들지 않아도 된다. PostgreSQL 이 컬럼을 이름이 아니라 attnum 으로 추적해서
-- RENAME COLUMN 한 번에 조건식까지 같이 따라온다.

ALTER TABLE ardp.orc_job_connection RENAME COLUMN role TO direction_type;
