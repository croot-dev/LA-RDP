-- ══════════════════════════════════════════════════════════════════════
-- `run_id` 를 DB 에서도 계산한다 — 대량 등록을 한 문장으로
-- ══════════════════════════════════════════════════════════════════════
--
-- Job 하나의 대상이 수만 건이다. 행마다 파이썬을 왕복하면 등록 요청 하나가
-- 그만큼 걸리고, 중간에 끊기면 run 이 일부만 생긴 Job 이 남는다.
-- `INSERT ... SELECT` 한 문장으로 끝내려면 DB 가 `run_id` 를 만들 수 있어야 한다.
--
-- ── 왜 001 이 아니라 «따로» 두나 ──────────────────────────────────
-- `CREATE EXTENSION` 은 권한을 요구한다. 001 에 넣으면 앞으로 이 스키마를 만드는
-- 모든 환경이 그 권한을 갖고 있어야 한다. 확장이 막힌 환경은 이 파일만 건너뛴다.
-- `uuid-ossp` 는 PostgreSQL 13 부터 trusted 라 DB 소유자면 슈퍼유저가 아니어도 된다.
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- ── 신원의 재료를 «한 곳»에 적는다 ────────────────────────────────
-- 계산하는 곳이 둘이 됐다 — `identity.py` 와 여기. 네임스페이스는 파이썬이
-- 인자로 넘기므로 상수는 한 곳에 남지만, **재료를 잇는 규칙은 두 곳에 있다.**
-- 그것을 등록 SQL 안에 문자열 연결로 흩뿌리면 세 곳 네 곳이 된다.
-- 함수 하나로 모아 두면 파이썬과 대조할 대상도 이것 하나다.
--
--     tests/integration/test_run_identity_agrees_with_python.py 가 지킨다.
--
-- `job_connection_id` 가 재료인 이유 — `input_uri` 에 원천 «경로»가 그대로
-- 들어가므로, 서로 다른 커넥션의 같은 경로가 같은 `run_id` 가 된다.
-- 그러면 `ON CONFLICT DO NOTHING` 이 파일 하나를 조용히 버린다.
-- 커넥션이 없는 단계(extractor 이후)는 0 이다.
--
-- STRICT 를 안 붙인다 — `job_connection_id` 가 NULL 이면 결과가 통째로 NULL 이 된다.
-- search_path 를 못 박는 이유 — `uuid_generate_v5` 가 어느 스키마에 설치됐든
-- 이 함수 안에서는 같은 이름으로 찾아야 한다.
CREATE OR REPLACE FUNCTION ardp.run_identity(
    ns                 uuid,
    job_id             bigint,
    module_id          bigint,
    job_connection_id  bigint,
    input_uri          text
) RETURNS uuid
LANGUAGE sql
IMMUTABLE
PARALLEL SAFE
SET search_path = ardp, public
AS $$
    SELECT uuid_generate_v5(
        ns,
        job_id || ':' || module_id || ':' || coalesce(job_connection_id, 0) || ':' || input_uri
    )
$$;

COMMENT ON FUNCTION ardp.run_identity IS
    '`identity.run_id()` 와 같은 값을 낸다. 어긋나면 같은 파일이 다른 run 이 된다';
