-- 수집 큐를 run_id 단위로 바꾼다 (루트 docs/design/0001 4장).
--
-- 오케스트레이터가 파일 1건마다 POST /main/execute 를 보내고, 그 요청의 신원은
-- callback_url 에 실린 run_id 다. 티켓 번호와 file_ref 는 run_id 가 대신하므로
-- collections · collection_items 두 계층을 걷어내고 행 하나가 run 하나인 표로 바꾼다.
--
-- 두 옛 테이블은 개발서버에 적용된 적이 없다 (docs/STATUS.md). 그래서 데이터를
-- 옮기지 않고 지운다. 001 은 이미 적용된 파일이라 고치지 않는다 (CLAUDE.md 규칙 9).
--
-- 몇 번을 돌려도 결과가 같아야 한다. 전부 IF EXISTS · IF NOT EXISTS 다.

DROP TABLE IF EXISTS ardp.collection_items;
DROP TABLE IF EXISTS ardp.collections;


-- ── 수집 run ──────────────────────────────────────────────────────────
-- 행 하나가 run 하나이고, 이 표가 곧 큐다. 별도 메시지 브로커를 두지 않는다.
--
-- run_id 가 기본키다. 오케스트레이터가 uuid5 로 계산한 값이라 같은 요청이 다시
-- 와도 행이 하나다. 접수는 이 키로 상태를 보고 4가지로 나뉜다 (services/collections.py).
--
-- job_connection_id 는 오케스트레이터 ardp.orc_job_connection 의 PK 다. 접속 정보는
-- 복사하지 않는다. 사본은 그쪽 표 하나뿐이고 커넥터는 읽기만 한다.
--
-- output_prefix 는 오케스트레이터가 준 자리(s3://버킷/job/{job_id}/{component_id}/{run_id}/)
-- 이고, output_uri 는 그 안에 실제로 쓴 파일 하나다. 파일 이름은 드라이버가 정한다.
CREATE TABLE IF NOT EXISTS ardp.collect_runs (
    run_id             uuid        PRIMARY KEY,
    job_connection_id  bigint      NOT NULL,
    source_path        text        NOT NULL,
    output_prefix      text        NOT NULL,
    output_uri         text,
    callback_url       text        NOT NULL,
    status             text        NOT NULL DEFAULT 'queued',
    retry_count        integer     NOT NULL DEFAULT 0,
    next_attempt_at    timestamptz NOT NULL DEFAULT now(),
    claimed_at         timestamptz,
    claimed_by         text,
    size_bytes         bigint,
    source_hash        text,
    error_code         text,
    error              text,
    reported_at        timestamptz,
    started_at         timestamptz,
    finished_at        timestamptz,
    created_at         timestamptz NOT NULL DEFAULT now()
);

-- 워커는 자기 커넥션의 대기 항목만 선점한다. 커넥션별 집계도 이 인덱스를 탄다.
CREATE INDEX IF NOT EXISTS collect_runs_claimable
    ON ardp.collect_runs (job_connection_id, next_attempt_at)
    WHERE status = 'queued';
-- 갱신이 멈춘 running 행을 회수하는 조회다.
CREATE INDEX IF NOT EXISTS collect_runs_running
    ON ardp.collect_runs (claimed_at)
    WHERE status = 'running';
-- 아직 콜백을 보내지 않은 종료 행이다. 보고 루프가 주기마다 이것만 본다.
CREATE INDEX IF NOT EXISTS collect_runs_unreported
    ON ardp.collect_runs (finished_at)
    WHERE reported_at IS NULL AND status IN ('succeeded', 'failed');
