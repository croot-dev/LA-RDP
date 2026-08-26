-- 스키마 이름을 connector 에서 ardp 로 바꿨습니다. 규칙 9(적용한 마이그레이션을
-- 고치지 않는다)의 예외입니다 — 이 서비스는 아직 어디에도 배포된 적이 없습니다.
--
-- 전용 스키마. 같은 인스턴스를 쓰되 다른 스키마의 테이블을 보지 않는다.
CREATE SCHEMA IF NOT EXISTS ardp;

-- 「이 DB 가 몇 번까지 왔나」를 추측하지 않는다.
CREATE TABLE IF NOT EXISTS ardp.schema_migrations (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
