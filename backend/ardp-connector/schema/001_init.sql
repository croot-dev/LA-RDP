-- ardp-connector 의 스키마 «전체».
--
-- 원래 migrations/001~007 로 나뉘어 있던 것을 최종 형상 하나로 취합했습니다.
-- 004·005·006 은 앞선 파일을 고치는 ALTER 였고, 여기서는 그 결과가 이미 반영된
-- 모양으로 선언합니다. 취합의 근거는 그 커밋 메시지에 있습니다.
--
-- **몇 번을 돌려도 결과가 같아야 합니다.** 전부 IF NOT EXISTS 입니다.
--
-- 앞으로의 변경은 이 파일을 고치지 않고 002_….sql 을 더합니다
-- (CLAUDE.md 규칙 9). 취합은 일회성 청소였습니다.
--
-- 두 가지를 뺐습니다. 둘 다 동작을 바꾸지 않는 정리입니다.
--   · schema_migrations 는 migrate.py 의 _BOOTSTRAP 이 먼저 만듭니다. 여기 것은
--     언제나 no-op 이었고, 지금은 이름도 con_migrations 로 바뀌었습니다.
--   · collections · collection_items 는 002 가 DROP 합니다. 여기서 만들고 다음
--     파일이 지우는 모양이었습니다.
--
-- 테이블 이름의 con_ 접두사는 003 이 붙입니다. 이 파일은 옛 이름 그대로 만들고
-- 003 이 바꿉니다 — 이미 적용된 파일을 고치지 않기 위해서입니다.

-- 전용 스키마. 같은 인스턴스를 쓰되 다른 스키마의 테이블을 보지 않습니다.
CREATE SCHEMA IF NOT EXISTS ardp;

-- ── 커넥션 ────────────────────────────────────────────────────────────
-- secret 은 «평문»입니다. 사용자 결정으로 MVP 범위에서 자격증명 암호화를
-- 걷어냈고, 운영 배포 전에 되돌려야 합니다 (설계서 §18 「자격증명 암호화」).
-- 컬럼 이름이 encrypted_secret 이 아닌 이유가 이것입니다 — 평문을 그 이름에
-- 담으면 이름이 거짓말을 합니다.
CREATE TABLE IF NOT EXISTS ardp.connections (
    connection_id     bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name              text        NOT NULL,
    connection_type   text        NOT NULL,
    config            jsonb       NOT NULL DEFAULT '{}'::jsonb,
    secret            text,
    description       text        NOT NULL DEFAULT '',
    status            text        NOT NULL DEFAULT 'unverified',
    last_tested_at    timestamptz,
    last_latency_ms   integer,
    last_error        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX IF NOT EXISTS connections_name_key
    ON ardp.connections (name);
CREATE INDEX IF NOT EXISTS connections_by_type
    ON ardp.connections (connection_type);
CREATE INDEX IF NOT EXISTS connections_by_status
    ON ardp.connections (status);
CREATE INDEX IF NOT EXISTS connections_by_created
    ON ardp.connections (created_at DESC);


-- ── 스캔 ──────────────────────────────────────────────────────────────
-- unknown_size_count — 크기를 모르는 항목의 개수입니다. total_bytes 는
-- size_bytes IS NULL 인 행을 0 으로 세어 왔습니다. 이 컬럼이 있어야
-- 「1.2 GB (3개는 크기 모름)」을 그릴 수 있습니다.
CREATE TABLE IF NOT EXISTS ardp.scans (
    scan_id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    connection_id       bigint      NOT NULL,
    source_path         text        NOT NULL DEFAULT '',
    status              text        NOT NULL DEFAULT 'queued',
    item_count          integer     NOT NULL DEFAULT 0,
    total_bytes         bigint      NOT NULL DEFAULT 0,
    unknown_size_count  integer     NOT NULL DEFAULT 0,
    error               text,
    started_at          timestamptz,
    finished_at         timestamptz,
    created_at          timestamptz NOT NULL DEFAULT now(),
    updated_at          timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS scans_by_connection ON ardp.scans (connection_id);
CREATE INDEX IF NOT EXISTS scans_by_status     ON ardp.scans (status);
-- 「같은 경로의 최근 스캔 이어 쓰기」가 이것을 탑니다.
CREATE INDEX IF NOT EXISTS scans_resumable
    ON ardp.scans (connection_id, source_path, created_at DESC)
    WHERE status = 'done';


-- is_selected 의 기본값이 true 입니다. 사용자 결정으로 스캔이 찾은 항목은
-- 전부 선택된 상태로 시작합니다. 재실행할 때 이전 스캔의 선택을 옮겨 담던
-- 로직(copy_selection)은 이 기본값 아래에서 오히려 틀린 결과를 냅니다 —
-- 일부러 해제해 둔 항목까지 다시 선택되기 때문입니다. 그래서 이어받기
-- 자체를 걷어냈습니다 (설계서 §7·§18).
CREATE TABLE IF NOT EXISTS ardp.scan_items (
    item_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id      bigint      NOT NULL,
    source_path  text        NOT NULL,
    name         text        NOT NULL,
    item_type    text        NOT NULL DEFAULT '',
    size_bytes   bigint,
    modified_at  timestamptz,
    is_archive   boolean     NOT NULL DEFAULT false,
    is_selected  boolean     NOT NULL DEFAULT true
);

CREATE UNIQUE INDEX IF NOT EXISTS scan_items_source_path_key
    ON ardp.scan_items (scan_id, source_path);
CREATE INDEX IF NOT EXISTS scan_items_by_type
    ON ardp.scan_items (scan_id, item_type);
CREATE INDEX IF NOT EXISTS scan_items_selected
    ON ardp.scan_items (scan_id) WHERE is_selected;

