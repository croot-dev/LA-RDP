-- 스키마 이름을 connector 에서 ardp 로 바꿨습니다. 규칙 9(적용한 마이그레이션을
-- 고치지 않는다)의 예외입니다 — 이 서비스는 아직 어디에도 배포된 적이 없습니다.
CREATE TABLE ardp.scans (
    scan_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    connection_id  bigint      NOT NULL,
    source_path    text        NOT NULL DEFAULT '',
    status         text        NOT NULL DEFAULT 'queued',
    item_count     integer     NOT NULL DEFAULT 0,
    total_bytes    bigint      NOT NULL DEFAULT 0,
    error          text,
    started_at     timestamptz,
    finished_at    timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX scans_by_connection ON ardp.scans (connection_id);
CREATE INDEX scans_by_status     ON ardp.scans (status);
-- 「같은 경로의 최근 스캔 이어 쓰기」가 이것을 탄다
CREATE INDEX scans_resumable     ON ardp.scans (connection_id, source_path, created_at DESC)
                                 WHERE status = 'done';

CREATE TABLE ardp.scan_items (
    item_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id      bigint      NOT NULL,
    source_path  text        NOT NULL,
    name         text        NOT NULL,
    item_type    text        NOT NULL DEFAULT '',
    size_bytes   bigint,
    modified_at  timestamptz,
    is_archive   boolean     NOT NULL DEFAULT false,
    is_selected  boolean     NOT NULL DEFAULT false
);

CREATE UNIQUE INDEX scan_items_source_path_key ON ardp.scan_items (scan_id, source_path);
CREATE INDEX scan_items_by_type ON ardp.scan_items (scan_id, item_type);
CREATE INDEX scan_items_selected ON ardp.scan_items (scan_id) WHERE is_selected;
