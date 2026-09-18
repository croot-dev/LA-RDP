-- 이 커넥션이 원천(source)용인지 목적지(destination)용인지 나타낸다.
-- 기존 행은 전부 수집 원천으로만 쓰였으므로 DEFAULT 'source' 로 백필한다.

ALTER TABLE ardp.con_connections
    ADD COLUMN direction_type text NOT NULL DEFAULT 'source'
        CHECK (direction_type IN ('source', 'destination'));

CREATE INDEX IF NOT EXISTS con_connections_by_direction
    ON ardp.con_connections (direction_type);

COMMENT ON COLUMN ardp.con_connections.direction_type IS
    'source, destination 중 하나다. 수집해 오는 원천인지 결과를 내보내는 목적지인지를 이 값이 정한다.';
