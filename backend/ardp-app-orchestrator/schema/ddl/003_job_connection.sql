-- ══════════════════════════════════════════════════════════════════════
-- job_connection — Job 등록 «시점»의 접속 정보 사본
-- ══════════════════════════════════════════════════════════════════════
--
-- 원천은 커넥터의 `ardp.con_connections` 에서 복사하고, 목적지는 등록 요청 본문에서
-- 그대로 받는다. **한 번 쓰고 절대 UPDATE 하지 않는다.**
--
-- ── 왜 참조가 아니라 사본인가 ─────────────────────────────────────
-- `connection_id` 만 들고 있으면 사용자가 커넥션을 고치거나 지웠을 때 진행 중인
-- Job 이 다른 자격증명을 쓰거나 그냥 실패한다. 「등록할 때 고른 그 접속 정보로
-- 끝까지 돈다」가 이 표가 사는 이유다.
--
-- ── 왜 오케스트레이터가 갖나 ──────────────────────────────────────
-- 목적지는 애초에 우리에게만 온다(등록 요청 본문). 원천만 커넥터에 두면 사본이
-- 두 DB 로 갈리고, 「그때 어디서 가져와 어디로 보냈나」를 두 곳에서 조인해야 한다.
--
-- ⚠️ 이 표에 **비밀번호가 평문으로 있다.** `ardp.con_connections` 가 그런 것과 같은
--    수준이고, 암호화는 그쪽과 «같이» 정한다 (설계문서 0002 15장).
--    `GET /jobs` 는 이 표를 안 내보낸다 — 내보낼 일이 생기면 secret 을 뺀
--    응답 모델을 따로 만든다.
CREATE TABLE IF NOT EXISTS ardp.job_connection (
    job_connection_id     bigserial   PRIMARY KEY,

    job_id                bigint      NOT NULL REFERENCES ardp.job(job_id) ON DELETE CASCADE,

    -- 'source' | 'destination'
    -- run 은 이 값을 안 본다 — `job_connection_id` 로 바로 가리킨다.
    -- 이 컬럼이 하는 일은 등록할 때 「목적지가 있나」를 묻는 것과, 아래 두 인덱스다.
    role                  text        NOT NULL,

    -- source 일 때만 채운다. 커넥터 `ardp.con_connections` 의 PK 다.
    -- **중복 사본을 막는 열쇠**다. 스캔 여럿이 같은 커넥션을 쓰면 사본은 한 행이어야
    -- 하는데, 그 판정을 이름으로 하면 이름이 바뀌는 순간 둘이 된다.
    origin_connection_id  bigint,

    -- 표시용이다. 등록 «시점»의 이름이고 그 뒤 원본이 바뀌어도 따라가지 않는다.
    -- destination 은 이름이 없으므로 host:port 를 넣는다.
    -- **조회에 쓰지 않는다** — 커넥션 이름에 형식 제약이 없어서 무엇이든 들어온다.
    connection_nm         text        NOT NULL,

    -- 어느 드라이버로 붙나. 유형별 분기는 커넥터의 `drivers/` 안에서 끝난다.
    connection_type       text        NOT NULL,

    -- 접속 정보. 모양은 유형이 정하고 우리는 해석하지 않는다.
    config                jsonb       NOT NULL,
    secret                text,

    created_at            timestamptz NOT NULL DEFAULT now()
);

-- 같은 커넥션의 사본은 Job 당 하나다. 스캔 셋이 같은 서버를 봐도 한 행이다.
CREATE UNIQUE INDEX IF NOT EXISTS job_connection_source_idx
    ON ardp.job_connection (job_id, origin_connection_id) WHERE role = 'source';

-- 목적지는 Job 당 하나다. 둘이면 팩이 어디로 갔는지 답이 둘이 된다.
CREATE UNIQUE INDEX IF NOT EXISTS job_connection_destination_idx
    ON ardp.job_connection (job_id) WHERE role = 'destination';


-- ── run 이 자기 접속 정보를 가리킨다 ──────────────────────────────
--
-- **`input_uri` 에서 유도하지 않는다.** 원천 경로를 URI 로 감싸 authority 에
-- 커넥션 이름을 넣는 안을 먼저 봤는데, `connections.name` 에 형식 제약이 없어서
-- 이름에 슬래시가 하나 들어가면 경로가 조용히 틀어진다.
--
-- **커넥터의 두 단계에서만 채워진다.** extractor 부터는 원천이 우리 스토리지라
-- 커넥션이 없다. 그래서 NULL 을 허용한다.
--
-- CASCADE 인 이유 — 사본이 사라지는 경우는 Job 이 지워질 때뿐이고, 그때 run 도
-- 같이 지워진다. 두 경로가 같은 결과를 내야 삭제가 순서에 안 걸린다.
ALTER TABLE ardp.run
    ADD COLUMN IF NOT EXISTS job_connection_id bigint
        REFERENCES ardp.job_connection(job_connection_id) ON DELETE CASCADE;

COMMENT ON COLUMN ardp.run.job_connection_id IS
    '커넥터 단계의 run 만 채운다. 그 밖의 단계는 NULL 이고 그것이 정상이다';


-- ── 커넥터가 읽는 표면 — 지금은 이 테이블 자체다 ──────────────────
--
-- 커넥터가 `job_connection_id` 를 받아 `connection_type` · `config` · `secret`
-- 셋을 읽는다. **읽기 전용이다** — 저쪽이 쓰면 이 표의 소유가 두 곳이 된다.
--
-- 처음에는 그 셋만 내보내는 뷰를 두었다가 걷어냈다. 읽는 코드가 아직 없어서
-- 아무 일도 하지 않았고, **두 컴포넌트가 같은 계정을 쓰는 동안에는 뷰가 아무것도
-- 강제하지 못한다.** 「경계가 있다」고 믿게 만드는데 실제로는 없는 상태가 되고,
-- 그것은 없는 것보다 나쁘다.
--
-- 되살릴 조건은 분명하다 — **커넥터에 별도 DB 계정을 줄 때**다. 그때는 뷰에만
-- SELECT 를 주고 이 표에는 안 주면 약속이 아니라 실제 경계가 된다.


-- ── 카탈로그를 사실에 맞춘다 ──────────────────────────────────────
--
-- 001 의 `deliver` 는 목적지를 `parameters.destination_connection_id` 로 받는다고
-- 선언하고 있었다. 이제 목적지는 `job_connection` 사본이고 `parameters` 에는
-- 안 담긴다. **선언이 사실과 다르면 그것을 읽는 사람이 틀린 요청을 만든다.**
--
-- 001 을 고치지 않는 이유 — 이미 적용된 파일이다. 고치면 그 사이 배포된 DB 와
-- 새로 만든 DB 의 카탈로그가 갈리고, 어느 쪽이 맞는지 알 수 없게 된다.
UPDATE ardp.component_module m
   SET parameters = '{
        "remote_path": {"type": "string", "required": false,
                      "description": "목적지 안의 경로. 없으면 connection 의 base_path"}
     }'::jsonb
  FROM ardp.component c
 WHERE c.component_id = m.component_id
   AND c.component_nm = 'ardp-connector'
   AND m.module_nm = 'deliver';
