-- ══════════════════════════════════════════════════════════════════════
-- ARDP 파이프라인 — DDL
-- ══════════════════════════════════════════════════════════════════════
-- 스키마는 하나(`ardp`)지만 **테이블 소유권은 컴포넌트별로 나눈다.**
-- 소유하지 않은 테이블에 쓰지 않고, 컴포넌트 경계를 넘는 FK 를 걸지 않는다 —
-- 나중에 DB 를 물리적으로 분리할 여지를 남기기 위해서다 — 아직 정해지지 않았다.
--
-- 전부 IF NOT EXISTS 다. `doctor --create-schema` 를 몇 번 돌려도 안전해야 한다.
-- ══════════════════════════════════════════════════════════════════════

CREATE SCHEMA IF NOT EXISTS ardp;


-- ══════════════════════════════════════════════════════════════════════
-- Data Connector 소유 — 우리는 **읽기만** 한다
-- ══════════════════════════════════════════════════════════════════════
-- ⚠️ 아래 세 테이블의 컬럼을 바꾸면 이 모듈의 discover 도 함께 고쳐야 한다.
--    사실상 API 계약이다.

-- 원본 소스 접속정보. 비밀값은 Fernet 대칭키로 암호화해 둔다.
CREATE TABLE IF NOT EXISTS ardp.source_connection (
    connection_id  bigserial    PRIMARY KEY,
    name           varchar(64)  NOT NULL UNIQUE,       -- source_uri 의 authority 가 된다
    source_type    varchar(16)  NOT NULL,              -- ftp | sftp | s3 | nas | db
                                                       -- source_uri 의 scheme 이 된다
    config         jsonb        NOT NULL DEFAULT '{}', -- host · port · root · username
                                                       -- · max_concurrency
    secret         text,                               -- 비밀번호/키의 Fernet 암호문
    is_enabled     boolean      NOT NULL DEFAULT true,
    created_at     timestamptz  NOT NULL DEFAULT now(),
    updated_at     timestamptz  NOT NULL DEFAULT now()
);

-- 스캔 1회. 파일을 열지 않고 목록 · 크기 · 수정시각만 훑는다.
CREATE TABLE IF NOT EXISTS ardp.source_scan (
    scan_id        bigserial   PRIMARY KEY,
    connection_id  bigint      NOT NULL REFERENCES ardp.source_connection(connection_id)
                               ON DELETE CASCADE,
    status         varchar(16) NOT NULL,               -- RUNNING | SUCCEEDED | FAILED
    file_count     integer     NOT NULL DEFAULT 0,
    error          text,
    started_at     timestamptz NOT NULL DEFAULT now(),
    finished_at    timestamptz
);

-- 스캔이 찾은 파일 한 건.
-- ⚠️ sha256 컬럼이 없다. 스캔은 파일을 열지 않으므로 해시를 알 수 없다.
CREATE TABLE IF NOT EXISTS ardp.source_scan_file (
    scan_file_id    bigserial    PRIMARY KEY,
    scan_id         bigint       NOT NULL REFERENCES ardp.source_scan(scan_id)
                                 ON DELETE CASCADE,
    connection_id   bigint       NOT NULL,
    source_uri      text         NOT NULL,             -- {source_type}://{커넥션명}/{경로}
    size_bytes      bigint,
    modified_at     timestamptz,
    source_version  varchar(128) NOT NULL,             -- "size|mtime" — 신규 판정 기준
    CONSTRAINT uq_source_scan_file_identity
        UNIQUE (connection_id, source_uri, source_version)
);

CREATE INDEX IF NOT EXISTS ix_source_scan_file_scan
    ON ardp.source_scan_file (scan_id, scan_file_id);


-- ══════════════════════════════════════════════════════════════════════
-- Pipeline Orchestrator 소유 — 이 모듈이 쓴다
-- ══════════════════════════════════════════════════════════════════════

-- ── job — 작업 지시서 ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS ardp.job (
    job_id       bigserial    PRIMARY KEY,
    title        varchar(200) NOT NULL,
    status       varchar(16)  NOT NULL DEFAULT 'DRAFT',    -- DRAFT | RUNNING | FINALIZING | DONE | CANCELED
    dest_type    varchar(16)  NOT NULL,                    -- s3 | ftp | nas | file
    dest_config  jsonb        NOT NULL DEFAULT '{}',       -- host · port · path 등
    file_count   integer      NOT NULL DEFAULT 0,          -- 생성 시 확정. 진행률 분모
    delivered_uri text,                                     -- job_finalize 가 채운다
    created_by   varchar(64),
    created_at   timestamptz  NOT NULL DEFAULT now(),
    updated_at   timestamptz  NOT NULL DEFAULT now()
);
-- ⚠️ dest_config 에 비밀값을 넣을지는 아직 정해지지 않았다. 넣는다면 source_connection.secret
--    과 같은 Fernet 암호문이어야 한다 — 평문으로 들어가면 되돌리기 어렵다.

-- CREATE TABLE IF NOT EXISTS 는 이미 있는 테이블엔 컬럼을 안 더한다.
-- job_finalize 를 나중에 들여온 기존 설치에도 이 컬럼이 생기도록 명시적으로 더한다.
ALTER TABLE ardp.job ADD COLUMN IF NOT EXISTS delivered_uri text;


-- ── job_file — 등록 대기열 ───────────────────────────────────────────
-- 사용자가 고른 파일 목록. 스캔 결과의 스냅샷이다.
-- 여기 행을 만드는 것이 POST /jobs 의 전부이고, pipeline_file 생성은 discover 가 한다.
-- 파일 10만 건을 골라도 이 INSERT 뿐이라 API 가 가볍다.
CREATE TABLE IF NOT EXISTS ardp.job_file (
    job_file_id     bigserial    PRIMARY KEY,
    job_id          bigint       NOT NULL REFERENCES ardp.job(job_id) ON DELETE CASCADE,

    -- ↓ source_scan_file 에서 복사해 온 스냅샷.
    --   discover 가 Data Connector 테이블을 조회하지 않게 하려는 것이다.
    connection_id   bigint       NOT NULL,
    source          varchar(64)  NOT NULL,             -- source_connection.name
    source_uri      text         NOT NULL,
    size_bytes      bigint,
    modified_at     timestamptz,
    source_version  varchar(128) NOT NULL,
    scan_file_id    bigint,                            -- 출처 (FK 없음 — 소유가 다르다)

    -- ↓ 등록 진행
    registered_at   timestamptz,                       -- discover 가 처리한 시각
    file_id         bigint,                            -- 만들어진 pipeline_file (FK 없음)
    error           text,

    created_at      timestamptz  NOT NULL DEFAULT now()
);

-- discover 의 선점 쿼리 전용. 미등록분만 담으므로 Job 이 끝나면 인덱스에서 빠진다.
CREATE INDEX IF NOT EXISTS ix_job_file_pending
    ON ardp.job_file (job_id, job_file_id) WHERE registered_at IS NULL;
-- job_file 에는 claimed_at 이 없다. discover 는 DB 안에서만 움직여 chunk 하나가
-- 초 단위로 끝나므로 트랜잭션 잠금만으로 충분하다.


-- ── pipeline_file — 파일의 현재 상태 ─────────────────────────────────
-- 파이프라인의 단일 진실 원천. 파일 하나당 한 행.
CREATE TABLE IF NOT EXISTS ardp.pipeline_file (
    file_id          bigserial    PRIMARY KEY,

    job_id           bigint,                           -- 소속 Job
    connection_id    bigint,                           -- 소유가 달라 FK 없음
                                                       -- ★ 조인·조회는 언제나 이것으로
    scan_file_id     bigint,
    source           varchar(64)  NOT NULL,            -- source_connection.name 을 복사
    source_uri       text         NOT NULL,            -- {source_type}://{커넥션명}/{경로}
    source_version   varchar(128),

    size_bytes       bigint,

    status           varchar(32)  NOT NULL DEFAULT 'DISCOVERED',

    -- 선점 표시. DB 잠금과 «다르다».
    claimed_at       timestamptz,
    claimed_by       varchar(64),                      -- dagster 런 ID

    -- 산출물 위치. 버킷을 포함한 완전한 URI 로 저장한다.
    raw_uri          text,
    extract_uri      text,
    analyze_uri      text,
    bundle_uri       text,
    delivered_uri    text,

    -- 외주 추출
    extract_job_ref      varchar(128),                 -- 외주가 발급한 작업번호
    extract_submitted_at timestamptz,
    extract_callback_at  timestamptz,                  -- 콜백 수신. 상태는 «안» 바꾼다
    extract_polled_at    timestamptz,                  -- 폴링 백오프용

    -- 외주 분석
    analyze_job_ref      varchar(128),
    analyze_submitted_at timestamptz,
    analyze_callback_at  timestamptz,
    analyze_polled_at    timestamptz,

    attempt_count    integer      NOT NULL DEFAULT 0,
    error            text,                             -- 마지막 실패 사유

    created_at       timestamptz  NOT NULL DEFAULT now(),
    status_changed_at timestamptz NOT NULL DEFAULT now(),

    -- 같은 커넥션의 같은 경로 · 같은 버전은 한 번만 처리한다.
    -- ⚠️ 같은 파일을 두 Job 에 담으려면 job_id 를 넣어야 한다 — 아직 지원하지 않는다
    CONSTRAINT uq_pipeline_file_identity
        UNIQUE (connection_id, source_uri, source_version)
);

-- 각 단계의 선점 쿼리. 대부분의 행이 미선점이므로 claimed_at 은 인덱스에 넣지 않는다.
CREATE INDEX IF NOT EXISTS ix_pipeline_file_status_created
    ON ardp.pipeline_file (status, created_at);

-- Job 진행률 집계 (화면이 가장 자주 부른다)
CREATE INDEX IF NOT EXISTS ix_pipeline_file_job_status
    ON ardp.pipeline_file (job_id, status);

-- 커넥션 단위 선점 (소스 세션 상한)
CREATE INDEX IF NOT EXISTS ix_pipeline_file_conn_status
    ON ardp.pipeline_file (connection_id, status);

-- 콜백 수신 API 가 외주 작업번호로 행을 찾는다.
CREATE INDEX IF NOT EXISTS ix_pipeline_file_extract_job
    ON ardp.pipeline_file (extract_job_ref);
CREATE INDEX IF NOT EXISTS ix_pipeline_file_analyze_job
    ON ardp.pipeline_file (analyze_job_ref);


-- ── pipeline_file_event — 단계별 이력 = 리니지 «정본» ────────────────
-- ⚠️ Dagster 이벤트 로그에 의존하지 않는다. retention(90일)에 지워지고,
--    외부로 내보낼 포맷도 아니기 때문. 번들에 담기는 lineage.json 의 원천이다.
CREATE TABLE IF NOT EXISTS ardp.pipeline_file_event (
    event_id          bigserial   PRIMARY KEY,
    file_id           bigint      NOT NULL REFERENCES ardp.pipeline_file(file_id)
                                  ON DELETE CASCADE,

    step              varchar(32) NOT NULL,   -- discover|ingest|extract|analyze|package|deliver
    status            varchar(16) NOT NULL,   -- STARTED | SUCCEEDED | FAILED

    input_uri         jsonb       NOT NULL DEFAULT '[]',  -- URI 문자열 배열
    output_uri        jsonb       NOT NULL DEFAULT '[]',

    external_job_ref  varchar(128),           -- 외주가 발급한 작업번호
    component_version varchar(64),            -- 외주 컴포넌트 버전
    dagster_run_ref   varchar(64),            -- 런 역추적용 (디버깅)

    error             text,
    extra             jsonb       NOT NULL DEFAULT '{}',
    occurred_at       timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS ix_pipeline_file_event_file_step
    ON ardp.pipeline_file_event (file_id, step);

-- 정체 감지
CREATE INDEX IF NOT EXISTS ix_pipeline_file_event_occurred
    ON ardp.pipeline_file_event (occurred_at);
