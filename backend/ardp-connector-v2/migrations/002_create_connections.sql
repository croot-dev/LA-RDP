-- 스키마 이름을 connector 에서 ardp 로 바꿨습니다. 규칙 9(적용한 마이그레이션을
-- 고치지 않는다)의 예외입니다 — 이 서비스는 아직 어디에도 배포된 적이 없습니다.
CREATE TABLE ardp.connections (
    connection_id     bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name              text        NOT NULL,
    connection_type   text        NOT NULL,
    config            jsonb       NOT NULL DEFAULT '{}'::jsonb,
    encrypted_secret  bytea,
    description       text        NOT NULL DEFAULT '',
    status            text        NOT NULL DEFAULT 'unverified',
    last_tested_at    timestamptz,
    last_latency_ms   integer,
    last_error        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX connections_name_key  ON ardp.connections (name);
CREATE INDEX connections_by_type    ON ardp.connections (connection_type);
CREATE INDEX connections_by_status  ON ardp.connections (status);
CREATE INDEX connections_by_created ON ardp.connections (created_at DESC);
