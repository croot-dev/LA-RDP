-- ══════════════════════════════════════════════════════════════════════
-- 표와 컬럼 설명 — psql 과 ERD 가 읽는 자리
-- ══════════════════════════════════════════════════════════════════════
--
-- `tools/render_erd.py` 가 `obj_description` 과 `col_description` 을 읽어 ERD 를
-- 만든다. 여기 없는 컬럼은 ERD 에 이름만 나온다.
--
-- 001 과 002 에 넣지 않고 새 번호로 더한다. 그 둘은 이미 적용된 파일이다
-- (CLAUDE.md 규칙 9).
--
-- ── 어떻게 쓰나 ────────────────────────────────────────────────────
-- **첫 문장은 무엇인지, 둘째 문장은 함정이다.** 두 문장을 넘지 않는다.
-- psql 과 카탈로그가 한 줄로 자르므로 첫 문장만 남아도 뜻이 서야 한다.
--
-- 컬럼 이름을 한국어로 옮기기만 한 설명은 적지 않는다. 읽는 사람이 얻는 것이
-- 없기 때문이다. 자명한 컬럼은 한 문장으로 끝낸다. 열거값은 값을 그대로
-- 나열한다. 판단의 근거가 더 필요하면 설계문서의 절 번호로 가리킨다.
--
-- 몇 번을 돌려도 결과가 같다. COMMENT ON 은 덮어쓴다.


-- ── 커넥션 ────────────────────────────────────────────────────────────
COMMENT ON TABLE ardp.con_connections IS
    '원천 접속 정보를 저장한다. 행 1개가 등록된 커넥션 1개다.';

COMMENT ON COLUMN ardp.con_connections.connection_id IS
    '커넥션 식별자다. con_scans 가 이 값을 참조한다.';
COMMENT ON COLUMN ardp.con_connections.name IS
    '사용자가 붙인 이름이다. 유일해야 하고 화면의 목록에 이 값이 나온다.';
COMMENT ON COLUMN ardp.con_connections.connection_type IS
    'ftp, postgres 중 하나다. 어느 드라이버를 쓸지와 config 에 어떤 키가 필요한지를 이 값이 정한다.';
COMMENT ON COLUMN ardp.con_connections.config IS
    '접속에 필요한 값 중 비밀이 아닌 것이다. 키는 connection_type 마다 다르고 GET /connection-types 가 알려준다.';
COMMENT ON COLUMN ardp.con_connections.secret IS
    '원천 접속에 사용하는 자격증명이다. 현재 평문으로 저장하며 운영 배포 전에 암호화를 복원해야 한다 (설계문서 0001 18장).';
COMMENT ON COLUMN ardp.con_connections.description IS
    '사용자가 적는 메모다. 비어 있어도 된다.';
COMMENT ON COLUMN ardp.con_connections.status IS
    'unverified, ok, warning, error 중 하나다. 연결 테스트가 값을 바꾸고, warning 은 접속은 되지만 응답이 느린 경우다.';
COMMENT ON COLUMN ardp.con_connections.last_tested_at IS
    '마지막으로 연결 테스트를 실행한 시각이다. 비어 있으면 한 번도 테스트하지 않은 것이다.';
COMMENT ON COLUMN ardp.con_connections.last_latency_ms IS
    '마지막 연결 테스트의 응답 시간이다. status 가 warning 인 이유를 이 값으로 확인한다.';
COMMENT ON COLUMN ardp.con_connections.last_error IS
    '마지막 연결 테스트가 실패한 이유다. 문구는 바뀔 수 있으므로 화면은 이 값이 아니라 API 응답의 code 로 분기한다.';
COMMENT ON COLUMN ardp.con_connections.created_at IS '등록한 시각이다.';
COMMENT ON COLUMN ardp.con_connections.updated_at IS '수정하거나 연결 테스트한 시각이다.';


-- ── 스캔 ──────────────────────────────────────────────────────────────
COMMENT ON TABLE ardp.con_scans IS
    '원천을 1회 탐색해 목록만 모은 결과다. 같은 커넥션과 경로로 다시 요청해도 새 행을 만든다.';

COMMENT ON COLUMN ardp.con_scans.scan_id IS
    '탐색 식별자다. con_scan_items 가 이 값을 참조한다.';
COMMENT ON COLUMN ardp.con_scans.connection_id IS
    '어느 커넥션을 탐색했는지 가리킨다.';
COMMENT ON COLUMN ardp.con_scans.source_path IS
    '원천 안에서의 시작 위치다. FTP 는 /upload 같은 경로이고 PostgreSQL 은 스키마 이름이다.';
COMMENT ON COLUMN ardp.con_scans.status IS
    'queued, running, done, failed, cancelled, interrupted 중 하나다. interrupted 는 서비스가 재시작해 남은 상태라 다시 실행하면 된다.';
COMMENT ON COLUMN ardp.con_scans.item_count IS
    '찾은 항목의 개수다. 탐색 중에도 늘어난다.';
COMMENT ON COLUMN ardp.con_scans.total_bytes IS
    '찾은 항목의 크기 합계다. size_bytes 가 NULL 인 행은 0으로 계산한다.';
COMMENT ON COLUMN ardp.con_scans.unknown_size_count IS
    '크기를 확인하지 못한 항목의 개수다. total_bytes 가 NULL 을 0으로 세므로 이 값이 없으면 합계를 신뢰할 수 없다.';
COMMENT ON COLUMN ardp.con_scans.error IS
    '탐색이 실패한 이유다. 실패는 HTTP 응답으로 오지 않으므로 화면은 이 값을 조회해서 확인한다.';
COMMENT ON COLUMN ardp.con_scans.started_at IS
    '탐색을 시작한 시각이다. queued 인 동안은 비어 있다.';
COMMENT ON COLUMN ardp.con_scans.finished_at IS
    '탐색이 끝난 시각이다. status 가 running 인데 오래 비어 있으면 회수 대상이다.';
COMMENT ON COLUMN ardp.con_scans.created_at IS '요청을 접수한 시각이다.';
COMMENT ON COLUMN ardp.con_scans.updated_at IS '진행 상황을 마지막으로 기록한 시각이다.';


-- ── 스캔 항목 ─────────────────────────────────────────────────────────
COMMENT ON TABLE ardp.con_scan_items IS
    '탐색이 찾은 항목 1개다. 파일일 수도 있고 테이블일 수도 있어 이름을 scan_files 로 두지 않았다 (설계문서 0001 7장).';

COMMENT ON COLUMN ardp.con_scan_items.item_id IS '항목 식별자다.';
COMMENT ON COLUMN ardp.con_scan_items.scan_id IS
    '어느 탐색이 찾았는지 가리킨다.';
COMMENT ON COLUMN ardp.con_scan_items.source_path IS
    '원천 안에서의 주소이고 수집할 때 이 값을 그대로 요청한다. FTP 는 /upload/a.pdf 이고 PostgreSQL 은 스키마와 표 이름이다.';
COMMENT ON COLUMN ardp.con_scan_items.name IS
    '화면에 표시하는 이름이다. 경로에서 마지막 조각만 뗀 값이다.';
COMMENT ON COLUMN ardp.con_scan_items.item_type IS
    '항목의 종류다. FTP 는 확장자를 그대로 쓰고 PostgreSQL 은 table, view, materialized_view, foreign_table 중 하나다.';
COMMENT ON COLUMN ardp.con_scan_items.size_bytes IS
    '항목의 크기다. 원천이 알려주지 않으면 NULL 이고, 모르는 것과 0인 것은 다르므로 채우지 않는다.';
COMMENT ON COLUMN ardp.con_scan_items.modified_at IS
    '원천이 알려준 마지막 수정 시각이다. 알려주지 않으면 NULL 이다.';
COMMENT ON COLUMN ardp.con_scan_items.is_archive IS
    '압축 파일인지 나타낸다. 화면이 풀어서 담을지 묻는 근거로 쓴다.';
COMMENT ON COLUMN ardp.con_scan_items.is_selected IS
    '수집 대상으로 고른 항목인지 나타낸다. 기본값이 true 라 탐색이 찾은 것은 전부 선택된 상태로 시작한다.';


-- ── 수집 run ──────────────────────────────────────────────────────────
COMMENT ON TABLE ardp.con_collect_runs IS
    '수집 요청을 저장한다. 행 1개가 run 1개이고 이 표가 큐 역할을 해서 별도 메시지 브로커를 쓰지 않는다.';

COMMENT ON COLUMN ardp.con_collect_runs.run_id IS
    '오케스트레이터가 uuid5 로 계산한 값이다. 기본키이므로 같은 요청이 다시 도착해도 행이 1개만 남는다.';
COMMENT ON COLUMN ardp.con_collect_runs.job_connection_id IS
    '어느 접속 정보를 사용할지 가리킨다. ardp.orc_job_connection 의 기본키이고 접속 정보를 이 표로 복사하지 않는다.';
COMMENT ON COLUMN ardp.con_collect_runs.source_path IS
    '원천에서 가져올 대상의 주소다. con_scan_items.source_path 와 같은 어휘를 쓴다.';
COMMENT ON COLUMN ardp.con_collect_runs.output_prefix IS
    '오케스트레이터가 지정한 저장 위치다. s3://버킷/job/{job_id}/{component_id}/{run_id}/ 형태다.';
COMMENT ON COLUMN ardp.con_collect_runs.output_uri IS
    'output_prefix 안에 실제로 쓴 파일 1개다. 성공하기 전에는 NULL 이다.';
COMMENT ON COLUMN ardp.con_collect_runs.callback_url IS
    '결과를 보낼 주소다. 접수할 때 오케스트레이터가 준 값을 그대로 저장하고 우리가 만들지 않는다.';
COMMENT ON COLUMN ardp.con_collect_runs.status IS
    'queued, running, succeeded, failed 중 하나다. 재시도를 기다리는 동안에도 queued 이고 succeeded 와 failed 만 콜백 대상이다.';
COMMENT ON COLUMN ardp.con_collect_runs.retry_count IS
    '지금까지 재시도한 횟수다. collect_max_retries 를 넘으면 failed 로 끝낸다.';
COMMENT ON COLUMN ardp.con_collect_runs.next_attempt_at IS
    '다시 시도할 수 있는 시각이다. 워커가 이 값이 지난 queued 행만 선점한다.';
COMMENT ON COLUMN ardp.con_collect_runs.claimed_at IS
    '워커가 선점한 시각이다. running 인데 오래 갱신되지 않으면 끊긴 전송으로 보고 회수한다.';
COMMENT ON COLUMN ardp.con_collect_runs.claimed_by IS
    '어느 워커가 선점했는지 나타낸다. 여러 프로세스가 같은 큐를 볼 때 누가 잡고 있는지 확인한다.';
COMMENT ON COLUMN ardp.con_collect_runs.size_bytes IS
    '실제로 옮긴 바이트 수다. 탐색이 알려준 크기가 아니라 전송하면서 센 값이다.';
COMMENT ON COLUMN ardp.con_collect_runs.source_hash IS
    '옮긴 내용의 sha256 이다. 뒤 단계가 같은 파일인지 확인하는 근거로 쓴다.';
COMMENT ON COLUMN ardp.con_collect_runs.error_code IS
    '실패를 분류한 값이다. 문구가 바뀌는 error 대신 이 값으로 재시도 여부를 판단한다.';
COMMENT ON COLUMN ardp.con_collect_runs.error IS
    '실패한 이유를 사람이 읽는 문구다. 예고 없이 바뀔 수 있다.';
COMMENT ON COLUMN ardp.con_collect_runs.reported_at IS
    '콜백을 전송한 시각이다. 종료된 행 중 이 값이 NULL 인 것만 보고 루프가 조회한다.';
COMMENT ON COLUMN ardp.con_collect_runs.started_at IS '전송을 시작한 시각이다.';
COMMENT ON COLUMN ardp.con_collect_runs.finished_at IS
    '전송이 끝난 시각이다. 성공과 실패 모두 채운다.';
COMMENT ON COLUMN ardp.con_collect_runs.created_at IS '요청을 접수한 시각이다.';


-- ── 마이그레이션 기록 ─────────────────────────────────────────────────
-- 이 표는 .sql 이 아니라 migrate.py 의 _BOOTSTRAP 이 만든다. 004 보다 먼저
-- 있으므로 여기서 설명을 붙일 수 있다.
COMMENT ON TABLE ardp.con_migrations IS
    '적용한 마이그레이션 파일 이름을 기록한다. 이 표가 없으면 migrate 가 001 부터 다시 실행한다.';

COMMENT ON COLUMN ardp.con_migrations.filename IS
    '적용한 .sql 파일 이름이다. 기본키이므로 같은 파일이 두 번 실행되지 않는다.';
COMMENT ON COLUMN ardp.con_migrations.applied_at IS '적용한 시각이다.';
