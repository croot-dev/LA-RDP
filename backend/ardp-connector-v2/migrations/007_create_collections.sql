-- 수집 요청과 그 안의 파일 항목입니다.
-- collection_items 가 곧 큐입니다. 별도 메시지 브로커를 두지 않습니다.

CREATE TABLE ardp.collections (
    collection_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_connection_ref text        NOT NULL,
    source_path        text        NOT NULL,
    callback_url       text,
    status             text        NOT NULL DEFAULT 'running',
    item_count         integer     NOT NULL DEFAULT 0,
    succeeded_count    integer     NOT NULL DEFAULT 0,
    failed_count       integer     NOT NULL DEFAULT 0,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX collections_by_created ON ardp.collections (created_at DESC);

CREATE TABLE ardp.collection_items (
    ticket_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection_id    bigint      NOT NULL,
    file_ref         text        NOT NULL,
    source_path      text        NOT NULL,
    output_uri       text        NOT NULL,
    status           text        NOT NULL DEFAULT 'queued',
    retry_count      integer     NOT NULL DEFAULT 0,
    next_attempt_at  timestamptz NOT NULL DEFAULT now(),
    claimed_at       timestamptz,
    claimed_by       text,
    size_bytes       bigint,
    source_hash      text,
    error_code       text,
    error            text,
    reported_at      timestamptz,
    started_at       timestamptz,
    finished_at      timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX collection_items_file_ref_key
    ON ardp.collection_items (collection_id, file_ref);
CREATE INDEX collection_items_claimable
    ON ardp.collection_items (next_attempt_at)
    WHERE status = 'queued';
CREATE INDEX collection_items_running
    ON ardp.collection_items (claimed_at)
    WHERE status = 'running';
CREATE INDEX collection_items_unreported
    ON ardp.collection_items (collection_id)
    WHERE reported_at IS NULL AND status IN ('succeeded', 'failed', 'cancelled');
CREATE INDEX collection_items_by_file_ref
    ON ardp.collection_items (file_ref);
