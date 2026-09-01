-- ══════════════════════════════════════════════════════════════════════
-- ardp-app-orchestrator — 소유 테이블 5개  (2026-08-26 재설계)
-- ══════════════════════════════════════════════════════════════════════
-- 컴포넌트 이미지에 같이 실린다. 배포 전에
-- `python -m ardp.app.orchestrator migrate` 가 이 파일을 적용한다.
-- 정본 ERD 는 `contracts/interface.md` §5.1 이다.
--
-- ── 이 모델의 한 문장 ───────────────────────────────────────────────
-- **오케스트레이터는 «이미 떠 있는» 컴포넌트의 «이미 정해진» 모듈에 실행을 시킨다.
--   그 실행 1건이 `run` 이다.**
--
-- 그래서 run 을 만들기 «전»에 아래 셋이 이미 정해져 있어야 한다.
--
--     누구에게                 → ardp.component
--     그 안의 어느 API 에      → ardp.component_module  (run 이 가리키는 것)
--     무엇을 묶어서            → ardp.run_type
--
-- 셋 다 **테이블**이다. 값이 코드 상수로만 있으면 컴포넌트를 만드는 쪽이
-- 「무엇이 정의돼 있는가」를 볼 수 없다 (대전제: API 로만 결합).
--
-- ── 핵심 축 넷 ──────────────────────────────────────────────────────
--     job_id  ·  component_id  ·  run_id  ·  run_type
--
-- **`file_id` 는 축이 아니다.** 파일은 run 의 대상이고 상태를 갖지 않는다.
-- 어느 대상인지는 `run.input_uri` 가 말한다 — 그리고 그것이 `run_id` 재료다.
--
-- ── 이 스키마가 지키는 규칙 셋 ──────────────────────────────────────
--
--  ① **남의 개념도, 한 종류 전용 컬럼도 타이핑하지 않는다.**
--     connection · scan 은 `ardp-connector` 의 것이다.
--     그리고 `run` 은 `run_type` 중립이어야 한다 — 파일 전용 컬럼(`scan_file_id` ·
--     `job_file_id`)을 박으면 `block`·`section`·`api` 마다 표가 하나씩 는다.
--     **대상이 무엇인지는 `input_uri` 하나가 말하고, 읽는 법은 `run_type` 이 정한다.**
--
--  ② **계산되는 것도, 아무도 안 읽는 것도 저장하지 않는다.**
--     Job 의 파일 수 · 배달된 자리 · 콜백 토큰 · 우리가 준 산출물 프리픽스 ·
--     파이프라인 단계 번호 — 전부 다시 만들 수 있다.
--     복사해 두면 원본이 바뀌는 순간 갈리고, **안 읽는 컬럼은 틀려도 아무도 모른다.**
--
--     이 규칙으로 지운 것들: `job.file_count` · `job.delivered_uri` ·
--     `run.sequence_no`(PIPELINE 표가 안다) · `run.callback_token`(secret 으로 계산) ·
--     `run_type.grouping`(description 을 한 번 더 적은 것) ·
--     `run.input_version` · `run.model_version` · `run.claimed_by`(쓰는 코드가 없었다) ·
--     `run.running_at`(requested_at 과 같은 값) ·
--     `run.claimed_at`+`run.requested_at`(한 시계였다 → `requested_at`).
--
--     **「나중에 쓸 것 같다」는 근거가 아니다.** 쓰는 코드가 붙는 날 같이 더한다 —
--     그때까지 그 컬럼은 채워도 아무도 안 보고, 안 채워도 아무도 모른다.
--
--  ③ **상태를 갖는 것은 `run` 하나다.**
--     그리고 **이력도 `run` 하나다** — 재시도가 «새 행»이라
--     「몇 번째 시도가 무엇을 했나」가 별도 테이블 없이 남는다.
--
-- ── 대상 원장 테이블이 «없는» 이유 ─────────────────────────────────
-- 옛 모양에는 대상 원장 테이블이 있었다. 「DRAFT 인 Job 이 무엇을 처리할지」가
-- 살 자리가 필요하다고 봤기 때문이다.
--
-- **틀린 전제였다.** run 은 보낼 때 생기는 것이 아니라 «등록»되는 것이다.
-- Job 을 만들 때 1단계 run 들이 `REGISTERED` 로 먼저 생기고, 그 run 들의
-- `input_uri` 가 곧 대상 목록이다. 원장을 따로 두면 같은 사실이 두 곳에 있게 된다.
--
--     Job 생성   → 1단계 run 이 REGISTERED 로 생긴다  (아직 안 보낸다)
--     Job 시작   → 그 run 들이 REQUESTED 로 바뀐다    (이때부터 대기열)
--     콜백       → 다음 단계 run 이 REQUESTED 로 생긴다
-- ══════════════════════════════════════════════════════════════════════

CREATE SCHEMA IF NOT EXISTS ardp;

-- ══════════════════════════════════════════════════════════════════════
-- 정의 — run 을 만들기 «전»에 이미 있어야 하는 것
-- ══════════════════════════════════════════════════════════════════════

-- ── component — 논리 컴포넌트 (핵심 축 ②) ──────────────────────────
-- 「누가 있나」. 오케스트레이터가 부르는 상대.
--
-- 주소는 여기 없다 — 설정의 소스는 루트 `.env` 하나다 (규칙 2).
-- 키 이름은 `component_nm` 에서 파생된다: `ardp-domain-agent` → `ARDP_DOMAIN_AGENT_URL`.
CREATE TABLE IF NOT EXISTS ardp.component (
    -- 핵심 축 ②. **산출물 경로 한 칸이다**
    -- (interface.md §1 — `/{job_id}/{component_id}/{run_id}/`).
    component_id  bigserial   PRIMARY KEY,

    -- 컴포넌트 이름. kebab-case. **key 가 아니다** — 이 줄의 속성이다.
    -- 그래서 이름을 고쳐도(`ardp-domainAgent` → `ardp-domain-agent`)
    -- 이 줄을 가리키던 run 의 참조가 안 깨진다.
    component_nm  text        NOT NULL,

    -- 지금 떠 있는 버전. `/health` 응답과 콜백이 알려 주는 값으로 갱신한다.
    -- **버전의 자리는 여기 하나다** — run 마다 복사하지 않는다.
    version       text,

    -- 우리가 만드나, 외주가 이미지로 주나. 계약 협상의 대상이 갈린다.
    owner         text        NOT NULL,

    description   text        NOT NULL,

    is_enabled    boolean     NOT NULL DEFAULT true,

    created_at    timestamptz NOT NULL DEFAULT now(),
    updated_at    timestamptz NOT NULL DEFAULT now()
);

INSERT INTO ardp.component (component_nm, owner, description) VALUES
    ('ardp-app-api',          'ours',       '유일한 문. 프론트의 요청을 중계한다'),
    ('ardp-app-orchestrator', 'ours',       '순서와 트리거. 일은 컴포넌트에 시킨다'),
    ('ardp-connector',        'ours',       '수집과 목적지 전송'),
    ('ardp-core',             'ours',       '공용 뼈대 — doctor/demo 와 로깅 형식'),
    ('ardp-extractor',        'outsourced', '파싱 · 구조화 · 청크'),
    ('ardp-domain-agent',     'outsourced', '의미 · 관계 분석'),
    ('ardp-governance',       'ours',       '판정 기준과 그 버전'),
    ('ardp-packager',         'ours',       '팩 봉인');

-- ── component_module — 그 컴포넌트가 여는 API ───────────────────────
-- 컴포넌트는 모듈별로 API 를 열어 둔 채 떠 있다: `POST /{module_nm}/execute`.
-- 전체 실행이 `main`, 개별 실행은 그 모듈 이름 (interface.md §2.2).
--
-- **run 이 가리키는 것이 이 표의 한 줄이다** — `module_id` 하나로
-- 「어느 컴포넌트의, 어느 API 에, 무엇을 줄 수 있나」가 다 정해진다.
--
-- ⚠️ 이 표는 「우리가 부를 수 있는 모듈」이지 「그 컴포넌트가 여는 모듈 전부」가
--    아니다. 실제로 여는지는 `/health` 의 `runs` 가 말하고, 어긋나면 `doctor` 가
--    빨갛게 표시한다 — 표가 없는 모듈을 가리키면 보내 봐야 전부 404 다.
CREATE TABLE IF NOT EXISTS ardp.component_module (
    module_id     bigserial   PRIMARY KEY,

    -- **어느 컴포넌트의 것인가.** 모듈은 컴포넌트에 «속한다».
    component_id  bigint      NOT NULL REFERENCES ardp.component(component_id),

    -- `POST /{module_nm}/execute` 의 경로 세그먼트. **key 가 아니다.**
    module_nm     text        NOT NULL,

    description   text        NOT NULL,

    -- **이 모듈이 «무엇을 조절할 수 있나».** `POST /{module_nm}/execute` 본문의
    -- `parameters` 에 실을 수 있는 것들의 명세다 (interface.md §2.2).
    -- 이름 → {type, required, default, description} 의 맵.
    --
    -- **우리는 이 명세를 «집행하지» 않는다** — 값을 검증해 거절하면 모듈이
    -- 파라미터를 늘리는 일이 곧 다운타임이 된다. 사람과 화면이 읽는 자리이고,
    -- 실제 해석은 그 모듈이 한다.
    parameters    jsonb       NOT NULL DEFAULT '{}'::jsonb,

    is_enabled    boolean     NOT NULL DEFAULT true,

    created_at    timestamptz NOT NULL DEFAULT now()
);

-- 「이 컴포넌트가 여는 것들」을 훑는 길. key 가 아니라 찾는 경로다.
CREATE INDEX IF NOT EXISTS component_module_owner_idx
    ON ardp.component_module (component_id, module_nm);

INSERT INTO ardp.component_module (component_id, module_nm, description, parameters)
SELECT c.component_id, m.module_nm, m.description, m.parameters::jsonb
  FROM ardp.component c
  JOIN (VALUES
    ('ardp-connector', 'main', '원천에서 수집해 스토리지에 놓는다', '{
        "overwrite": {"type": "boolean", "required": false, "default": false,
                      "description": "같은 자리에 이미 있으면 다시 받을지"}
     }'),
    ('ardp-connector', 'deliver', '팩을 목적지 connection 으로 보낸다', '{
        "destination_connection_id": {"type": "integer", "required": true,
                      "description": "어느 outbound connection 으로 보낼지"},
        "remote_path": {"type": "string", "required": false,
                      "description": "목적지 안의 경로. 없으면 connection 기본값"}
     }'),
    ('ardp-extractor', 'main', '파싱 · 구조화 · 청크 전체', '{
        "ocr": {"type": "boolean", "required": false, "default": true,
                "description": "스캔 PDF 에 OCR 적용"},
        "chunk_size": {"type": "integer", "required": false, "default": 1000,
                "description": "청크 하나의 최대 토큰"},
        "chunk_overlap": {"type": "integer", "required": false, "default": 100,
                "description": "이웃 청크와 겹치는 토큰"},
        "languages": {"type": "array", "required": false, "default": ["ko", "en"],
                "description": "OCR·파싱이 기대할 언어"}
     }'),
    ('ardp-domain-agent', 'main', '의미 · 관계 분석 전체', '{
        "domain_code": {"type": "string", "required": true,
                "description": "어느 도메인의 어휘로 분석할지"},
        "governance_uri": {"type": "string", "required": false,
                "description": "판정 기준 스냅샷의 주소. 본문이 아니라 «주소»만 준다"}
     }'),
    ('ardp-packager', 'main', '팩을 봉인한다', '{
        "pack_format": {"type": "string", "required": false, "default": "tar.gz",
                "description": "번들 형식"}
     }'),
    ('ardp-governance', 'main', '판정한다', '{
        "reference_id": {"type": "string", "required": false,
                "description": "어느 기준으로 판정할지. 없으면 최신"}
     }')
  ) AS m(component_nm, module_nm, description, parameters)
    ON m.component_nm = c.component_nm;

-- ── run_type — 무엇을 묶어서 시키나 (핵심 축 ④) ─────────────────────
-- 값은 는다 — **늘리는 방법이 여기 INSERT 한 줄**이다.
--
-- 컬럼이 둘뿐인 이유 — 「하나를 보나 묶음을 보나」(옛 `grouping`)는 아무도 안 읽었다.
-- 배리어 판정은 코드의 PIPELINE 표가 하고, 그 컬럼은 `description` 을 한 번 더
-- 적은 것이었다. 안 읽는 컬럼은 틀려도 아무도 모른다 (규칙 ②).
--
-- ⚠️ 신원(PK · UK · run_id 재료)에는 안 쓴다. 여기 FK 는 「아는 값인가」를 묻는
--    유효성이지 run 을 «가리키는» 신원이 아니다 (interface.md §1).
CREATE TABLE IF NOT EXISTS ardp.run_type (
    run_type     text        PRIMARY KEY,

    description  text        NOT NULL,

    created_at   timestamptz NOT NULL DEFAULT now()
);

INSERT INTO ardp.run_type (run_type, description) VALUES
    ('1-file',  '파일 1개. 대상 수만큼 run 이 생긴다'),
    ('n-file',  'Job 의 파일 전부를 묶는다. Job 당 run 1건 — 배리어'),
    ('api',     '호출 1건. 파일이 아니라 요청이 대상이다'),
    ('block',   '파일 «안»의 블록들'),
    ('section', '파일 «안»의 절들')
ON CONFLICT (run_type) DO NOTHING;

-- ══════════════════════════════════════════════════════════════════════
-- 지시서 — 핵심 축 ①
-- ══════════════════════════════════════════════════════════════════════

-- ── job — 배포 지시서 ────────────────────────────────────────────────
-- 「무엇을 만들 것인가」와 「지금 어디까지 왔나」만 갖는다.
--
-- ── 여기 «없는» 것과 그 이유 ────────────────────────────────────────
--   file_count      1단계 run 을 세면 나온다 (규칙 ②)
--   delivered_uri   deliver run 의 output_uri 다 (규칙 ②).
--                   같은 사실을 두 곳에 두면 재시도 한 번에 갈린다
--   destination_connection_id · domain_code
--                   남의 개념이다 (규칙 ①). 사용자가 «고른 값»이므로
--                   `parameters` 에 담아 컴포넌트로 그대로 넘긴다
CREATE TABLE IF NOT EXISTS ardp.job (
    job_id             bigserial   PRIMARY KEY,

    title              text        NOT NULL,

    -- DRAFT · RUNNING · DONE · FAILED · CANCELED  (state.JobStatus)
    --
    -- DRAFT 가 기본값인 이유 — 화면의 「저장」이 여기서 멈춰야 한다.
    -- FAILED 는 «우리가» 닫은 것이다 — 대상 0건 · deliver 목적지 없음.
    status             text        NOT NULL DEFAULT 'DRAFT',

    -- 우리가 이 Job 을 왜 닫았는지. 사유가 없으면 사용자는 다시 누른다.
    -- 이름이 run 쪽과 같은 `status_msg` 인 이유 — 같은 것(지금 status 의 사유)을
    -- 두 테이블이 다른 이름으로 부르면 읽는 쪽이 두 규약을 외워야 한다.
    status_msg         text,

    -- **사용자가 고른 실행 옵션.** 컴포넌트의 `parameters` 로 그대로 넘어간다
    -- (interface.md §2.2). 지금 담기는 것: `destination_connection_id` · `domain_code`.
    -- 타입을 안 박는 이유 — 그 값들은 «남의» 어휘다. 해석하지 않고 전달만 한다.
    parameters         jsonb       NOT NULL DEFAULT '{}'::jsonb,

    created_at         timestamptz NOT NULL DEFAULT now(),
    status_changed_at  timestamptz NOT NULL DEFAULT now()
);

-- activate_jobs 센서: 「RUNNING 인데 run 이 0건인 Job」이 status 로 시작한다.
CREATE INDEX IF NOT EXISTS job_status_idx ON ardp.job (status, created_at);

-- ══════════════════════════════════════════════════════════════════════
-- 실행 — 핵심 축 ③. **상태를 갖는 유일한 것**
-- ══════════════════════════════════════════════════════════════════════

-- ── run — 「이미 떠 있는 컴포넌트의 그 모듈에 한 번 시킨 것」 ────────
CREATE TABLE IF NOT EXISTS ardp.run (
    -- 핵심 축 ③. **계산된다, 뽑지 않는다:**
    --   uuid5(NAMESPACE, "{job_id}:{module_id}:{input_uri}")
    --
    -- 재료가 전부 run 을 만들기 «전»에 정해져 있다 — 어느 지시서로(job_id),
    -- 어느 모듈에(module_id), 무엇을 주고(input_uri).
    --
    -- **이것은 「이 «일»」의 신원이다.** 시도가 여러 번이어도 값이 같다.
    -- 결정론이라 산출물 자리가 재시도마다 같고, 「두 번 써도 안전」이 성립한다.
    run_id             uuid        NOT NULL,

    -- **몇 번째 시도인가.** 1부터. **재시도는 «새 행»이다.**
    --
    -- ── 왜 같은 행을 고치지 않고 행을 늘리나 ────────────────────────
    -- 옛 모양은 `attempt` 카운터를 올리고 `error` 를 덮어썼다. 그러면
    -- 「1차는 연결이 끊겨서, 3차는 타임아웃으로 죽었다」가 마지막 하나로 뭉개진다.
    --
    -- 시도마다 행이면 사유도 산출물도 걸린 시간도 각자 남는다 —
    -- **계보를 위한 별도 테이블이 필요 없어지는 이유가 이것이다.**
    --
    -- `attempt` 카운터는 없다. 시도 횟수는 이 값이 말하고,
    -- 재시도 한계는 `attempt_seq >= ARDP_MAX_ATTEMPT_COUNT` 로 잰다.
    attempt_seq        integer     NOT NULL,

    -- 핵심 축 ①. Job 이 지워지면 그 run 도 같이 사라진다.
    job_id             bigint      NOT NULL REFERENCES ardp.job(job_id) ON DELETE CASCADE,

    -- **어느 모듈에 시키나.** 이 id 하나로 「어느 컴포넌트의, 어느 API 에,
    -- 무엇을 줄 수 있나」가 다 정해진다. 컴포넌트는 여기서 조인해 얻는다 —
    -- 복사해 두면 모듈이 다른 컴포넌트로 옮겨갈 때 갈린다 (규칙 ②).
    --
    -- 정의되지 않은 모듈에는 run 이 아예 안 만들어진다 — 보내 봐야 404 인 것이
    -- 대기열에 쌓이는 것을 DB 가 막는다.
    module_id          bigint      NOT NULL REFERENCES ardp.component_module(module_id),

    -- 핵심 축 ④. **기본값이 없다** — 「무엇을 묶었나」를 안 적고 넘어갈 수 없다.
    run_type           text        NOT NULL REFERENCES ardp.run_type(run_type),

    -- 이 run 이 읽을 자리. 1단계는 원천 파일, 그 뒤는 앞 단계가 «실제로 쓴» 위치.
    -- **`run_id` 재료이기도 하다** — 그래서 「어느 대상인가」가 여기 다 들어 있다.
    -- 옛 `job_file.source_uri` 가 하던 일을 이 컬럼이 그대로 한다.
    input_uri          text        NOT NULL,

    -- 컨테이너가 **실제로 쓴** 산출물 주소. 콜백이 채운다.
    -- 다음 단계 run 의 `input_uri` 가 되고, `deliver` 의 이 값이
    -- 「팩이 어디로 갔나」의 답이다.
    --
    -- ⚠️ 우리가 «정해 준» 프리픽스는 여기 없다 — `run_id` 로부터 계산되므로
    --    저장할 이유가 없다 (규칙 ②). 콜백이 그 프리픽스 밑에 썼는지는
    --    검사하고 나서 이 컬럼에 담는다.
    output_uri         text,

    -- REGISTERED · REQUESTED · RUNNING · COMPLETED · FAILED · ABORTED
    --
    -- **REGISTERED = 「등록됐지만 아직 보낼 때가 아니다」.** Job 이 DRAFT 인 동안
    -- 1단계 run 이 여기 머문다 — 저장만 하고 닫은 Job 이 밤사이 도는 것을 막는다.
    -- 대상 목록이 사는 자리이기도 하다 (위 「대상 원장 테이블이 없는 이유」).
    --
    -- **REQUESTED 가 곧 대기열이다.** 제출이 일시적으로 실패해도(429 · 연결 거부)
    -- 되돌릴 것이 없다 — 행이 이미 여기 있기 때문이다.
    --
    -- 자리가 input_uri · output_uri «다음»인 이유 — 한 행을 왼쪽에서 오른쪽으로
    -- 읽으면 「무엇을 받아(input) 무엇을 냈고(output) 그래서 어떻게 됐나(status),
    -- 왜 그런가(status_msg)」가 된다. 결과 넷이 붙어 있어야 눈이 한 번에 잡는다.
    status             text        NOT NULL DEFAULT 'REGISTERED',

    -- **이 시도가 «지금 status» 가 된 사유.** 시도마다 행이므로 덮이지 않는다.
    --
    -- 옛 이름은 `error` 였다. 그때는 실패한 행에만 값이 있었는데, 실제로 적을 것이
    -- 생기는 자리는 실패만이 아니다 — ABORTED 는 「누가 왜 중단시켰나」이고,
    -- COMPLETED 도 「0건이지만 정상」 같은 단서를 남길 데가 필요하다.
    -- 이름이 `error` 인 동안에는 그것을 적으면 읽는 쪽이 실패로 오해한다.
    --
    -- **읽는 법은 `status` 가 정한다** — 위 짝과 같은 규약이다.
    -- 실패 사유만 뽑으려면 `WHERE status = 'FAILED'` 로 «상태를» 거른다.
    -- NULL 은 「할 말이 없다」이지 「성공」이 아니다.
    status_msg         text,

    -- 행이 «생긴» 시각. 대기열 순서가 이것으로 정해진다 (ORDER BY created_at).
    created_at         timestamptz NOT NULL DEFAULT now(),

    -- **이 시도를 컨테이너에 «요청한» 시각.** `attempt_seq` 와 짝이다 —
    -- 저쪽이 「몇 번째」, 이쪽이 「그게 언제」.
    --
    -- ── 한 컬럼이 두 가지를 답한다. 읽는 법은 `status` 가 정한다 ──────
    --
    --   REQUESTED + 이 시각  =  「집었다」  만료 → 워커가 죽었다, 다시 집는다
    --   RUNNING   + 이 시각  =  「보냈다」  만료 → 콜백이 안 온다, 되돌린다
    --
    -- 옛 모양은 `claimed_at`(집었다)과 `requested_at`(보냈다)으로 나뉘어 있었다.
    -- 그런데 «동시에 값을 갖지 않는다** — 보내는 순간 앞엣것이 NULL 로 지워지고
    -- 뒤엣것이 찍혔다. 두 컬럼이 아니라 한 시계를 두 상태에서 달리 읽는 것이었다.
    --
    -- 선점이 이것으로 성립한다 — 처리 «내내» 행을 잠그는 대신,
    -- 집을 때 찍고 즉시 커밋한다. **만료가 곧 회수다.**
    requested_at       timestamptz,

    -- **이 시도가** 끝난 시각. COMPLETED · FAILED · ABORTED 중 하나가 된 순간이고,
    -- 결과가 무엇인지는 `status` 가 말한다.
    -- `requested_at` 과의 차이가 곧 이 시도에 걸린 시간이다.
    completed_at       timestamptz,

    PRIMARY KEY (run_id, attempt_seq)
);

-- ══════════════════════════════════════════════════════════════════════
-- **한 `run_id` 에 «열린» 시도는 최대 하나다.**
-- ══════════════════════════════════════════════════════════════════════
-- 이 모델의 안전이 여기 걸려 있다. 열린 행이 둘이면 같은 일이 두 번 나가고,
-- 콜백 하나가 어느 쪽 것인지도 알 수 없게 된다.
--
-- 옛 모양은 `run_id` 가 단독 PK 라 그것이 저절로 막았다. 시도마다 행이 되면서
-- 그 보장이 사라지므로 **부분 유니크 인덱스가 그 자리를 이어받는다.**
--
-- 재시도는 이렇게 돈다 — 앞 시도를 terminal 로 «닫고» 다음 시도를 INSERT 한다.
-- 닫기 전에 넣으려 하면 이 인덱스가 거절하고, 두 워커가 동시에 재시도를 만들어도
-- 하나만 통과한다.
CREATE UNIQUE INDEX IF NOT EXISTS run_one_open_attempt_idx
    ON ardp.run (run_id)
 WHERE status IN ('REGISTERED', 'REQUESTED', 'RUNNING');

-- 대기열 선점: WHERE status='REQUESTED' AND module_id=? ORDER BY created_at
CREATE INDEX IF NOT EXISTS run_dispatch_idx
    ON ardp.run (status, module_id, created_at);

-- 선점 회수와 타임아웃 스윕이 «같은» 인덱스를 쓴다 — 질의가 둘 다
-- `(status, requested_at)` 이고 status 만 다르기 때문이다.
CREATE INDEX IF NOT EXISTS run_requested_idx
    ON ardp.run (status, requested_at);

-- 「이 일의 시도 이력」 — run_id 로 모아 차례로 읽는다.
CREATE INDEX IF NOT EXISTS run_history_idx
    ON ardp.run (run_id, attempt_seq);

-- in-flight 예산: 그 모듈이 지금 처리 중인 건수. 컴포넌트 단위는 조인해서 센다.
CREATE INDEX IF NOT EXISTS run_module_idx
    ON ardp.run (module_id, status);

-- n-file 배리어: 「이 Job 의 이 단계에 아직 열린 run 이 있나」.
CREATE INDEX IF NOT EXISTS run_barrier_idx
    ON ardp.run (job_id, module_id, status);

-- Job 종료 판정 · 진행 조회 · delivered_uri 파생.
CREATE INDEX IF NOT EXISTS run_job_idx
    ON ardp.run (job_id, status);

-- **축이면 그것으로 조회할 수 있어야 한다.** key 가 아닌 것과 안 쓰는 것은 다르다.
CREATE INDEX IF NOT EXISTS run_type_idx
    ON ardp.run (run_type, status);

-- 「이 대상이 어디까지 갔나」 — 입력 주소로 계보를 잇는다.
CREATE INDEX IF NOT EXISTS run_input_idx
    ON ardp.run (input_uri);

-- ══════════════════════════════════════════════════════════════════════
-- 코멘트 — **DB 안에 남긴다**
-- ══════════════════════════════════════════════════════════════════════
-- 위의 `--` 주석은 이 «파일»을 읽는 사람만 본다. ERD 도구도, DB 클라이언트도,
-- 다른 컴포넌트를 만드는 사람도 못 본다.
--
-- 스키마를 보는 자리가 파일 하나뿐이면 그 파일을 안 여는 사람에게 이 모델은
-- 이름만 있는 표다. 그래서 컬럼마다 한 줄을 DB 에 심는다 —
-- 「무엇을 담나」가 아니라 **「없으면 무엇이 안 되나」**를 적는다.
-- ══════════════════════════════════════════════════════════════════════

COMMENT ON TABLE  ardp.component IS
    '논리 컴포넌트 — 오케스트레이터가 부르는 상대. 핵심 축 ②';
COMMENT ON COLUMN ardp.component.component_id IS
    '핵심 축 ②. 산출물 경로 한 칸 — /{job_id}/{component_id}/{run_id}/ (interface.md §1)';
COMMENT ON COLUMN ardp.component.component_nm IS
    '컴포넌트 이름(kebab-case). key 가 아니라 속성 — 이름을 고쳐도 run 의 참조가 안 깨진다. .env 키가 여기서 파생된다: ardp-domain-agent → ARDP_DOMAIN_AGENT_URL';
COMMENT ON COLUMN ardp.component.version IS
    '지금 떠 있는 버전. /health 응답과 콜백이 갱신한다. 버전의 자리는 여기 하나 — run 마다 복사하지 않는다';
COMMENT ON COLUMN ardp.component.owner IS
    'ours | outsourced. 외주면 우리가 가진 것은 계약뿐이라 협상 대상이 갈린다';
COMMENT ON COLUMN ardp.component.description IS
    '사람이 읽는 한 줄. ERD 만 보고도 무엇인지 알아야 한다';
COMMENT ON COLUMN ardp.component.is_enabled IS
    '끌 수 있게 둔다. 지우면 그 컴포넌트가 한 과거 run 의 FK 가 깨진다';
COMMENT ON COLUMN ardp.component.created_at IS '등록 시각';
COMMENT ON COLUMN ardp.component.updated_at IS 'version 이 갱신된 시각';

COMMENT ON TABLE  ardp.component_module IS
    '그 컴포넌트가 여는 API — run 이 «가리키는» 것. 한 줄 = POST /{module_nm}/execute 하나';
COMMENT ON COLUMN ardp.component_module.module_id IS
    'run 이 가리키는 id. 이 하나로 「어느 컴포넌트의, 어느 API 에, 무엇을 줄 수 있나」가 다 정해진다';
COMMENT ON COLUMN ardp.component_module.component_id IS
    '어느 컴포넌트의 것인가. 모듈은 컴포넌트에 «속한다»';
COMMENT ON COLUMN ardp.component_module.module_nm IS
    'POST /{module_nm}/execute 의 경로 세그먼트. 전체 실행이 main, 개별 실행은 그 모듈 이름. 등록 안 된 이름은 컴포넌트가 404 로 답한다 (interface.md §2.2)';
COMMENT ON COLUMN ardp.component_module.description IS
    '이 모듈이 무엇을 하나. 컴포넌트를 만드는 쪽이 읽는 자리';
COMMENT ON COLUMN ardp.component_module.parameters IS
    '이 모듈이 «무엇을 조절할 수 있나». 이름 → {type, required, default, description}. 우리는 집행하지 않는다 — 검증해 거절하면 모듈이 파라미터를 늘리는 일이 곧 다운타임이 된다';
COMMENT ON COLUMN ardp.component_module.is_enabled IS
    '이 모듈을 지금 부를 수 있나';
COMMENT ON COLUMN ardp.component_module.created_at IS '등록 시각';

COMMENT ON TABLE  ardp.run_type IS
    'run 1건이 무엇을 묶었나 — 핵심 축 ④. 값은 는다: 늘리는 방법이 여기 INSERT 한 줄';
COMMENT ON COLUMN ardp.run_type.run_type IS
    '핵심 축 ④. 신원(PK·UK·run_id 재료)에는 안 쓴다 — 묶는 규칙을 바꾸면 기존 run 의 신원과 산출물 자리가 전부 달라진다 (interface.md §1)';
COMMENT ON COLUMN ardp.run_type.description IS
    '어떻게 묶나. run.input_uri 를 «읽는 법»을 이것이 정한다';
COMMENT ON COLUMN ardp.run_type.created_at IS '등록 시각';

COMMENT ON TABLE  ardp.job IS
    '배포 지시서 — 핵심 축 ①. 「무엇을 만들 것인가」와 「지금 어디까지 왔나」만 갖는다';
COMMENT ON COLUMN ardp.job.job_id IS
    '핵심 축 ①. 사용자가 UI 에서 만든 지시서 하나. 산출물 경로 한 칸이자 run_id 재료';
COMMENT ON COLUMN ardp.job.title IS
    '사용자가 붙인 이름. 화면이 보여주는 값';
COMMENT ON COLUMN ardp.job.status IS
    'DRAFT | RUNNING | DONE | FAILED | CANCELED. DRAFT 가 기본 — 저장만 하고 닫은 Job 이 밤사이 혼자 돌면 안 된다. FAILED 는 «우리가» 닫은 것(대상 0건 · deliver 목적지 없음)';
COMMENT ON COLUMN ardp.job.status_msg IS
    '우리가 이 Job 을 왜 닫았는지. 사유가 없으면 화면이 「실패」만 보여주고 사용자는 다시 누른다';
COMMENT ON COLUMN ardp.job.parameters IS
    '사용자가 고른 실행 옵션. 컴포넌트의 parameters 로 그대로 넘어간다(destination_connection_id · domain_code 등). 타입을 안 박는 이유 — 그 값들은 «남의» 어휘라 해석하지 않고 전달만 한다';
COMMENT ON COLUMN ardp.job.created_at IS '지시서가 만들어진 시각';
COMMENT ON COLUMN ardp.job.status_changed_at IS
    'status 가 마지막으로 바뀐 시각. 「언제 시작했나 · 언제 닫혔나」';

COMMENT ON TABLE  ardp.run IS
    '실행 «시도» 1건 — 핵심 축 ③. 상태와 이력을 갖는 유일한 테이블. 한 일(run_id)에 시도가 여러 행이고, 열린 시도는 최대 하나';
COMMENT ON COLUMN ardp.run.run_id IS
    '핵심 축 ③. 이 «일»의 신원 — 시도가 여러 번이어도 값이 같다. 계산된다: uuid5(job_id : module_id : input_uri). 결정론이라 재시도해도 산출물 자리가 같다';
COMMENT ON COLUMN ardp.run.attempt_seq IS
    '몇 번째 시도인가(1부터). 재시도는 «새 행»이다 — 같은 행을 고치면 「1차는 OCR 에서, 3차는 타임아웃으로 죽었다」가 마지막 하나로 뭉개진다. 한 run_id 에 열린 시도는 최대 하나(부분 유니크 인덱스가 집행)';
COMMENT ON COLUMN ardp.run.job_id IS
    '어느 지시서의 실행인가. Job 이 지워지면 이 run 도 같이 사라진다';
COMMENT ON COLUMN ardp.run.module_id IS
    '어느 모듈에 시키나. 컴포넌트 이름·모듈 이름·파라미터 명세는 여기서 «조인»해 얻는다 — 복사해 두면 갈린다. 정의되지 않은 모듈에는 run 이 아예 안 만들어진다';
COMMENT ON COLUMN ardp.run.run_type IS
    '핵심 축 ④. 무엇을 묶었나. 기본값이 없다 — 안 적고 넘어갈 수 없게 한다';
COMMENT ON COLUMN ardp.run.input_uri IS
    '이 run 이 읽을 자리. 1단계는 원천 파일, 그 뒤는 앞 단계가 «실제로 쓴» 위치. run_id 재료이기도 하다 — 「어느 대상인가」가 여기 다 들어 있다';
COMMENT ON COLUMN ardp.run.output_uri IS
    '컨테이너가 «실제로 쓴» 산출물 주소. 콜백이 채운다. 다음 단계의 input_uri 가 되고, deliver 의 이 값이 「팩이 어디로 갔나」의 답이다. 우리가 준 프리픽스는 run_id 로 계산되므로 저장하지 않는다';
COMMENT ON COLUMN ardp.run.status IS
    'REGISTERED | REQUESTED | RUNNING | COMPLETED | FAILED | ABORTED. REGISTERED = 등록만 됨(Job 이 DRAFT). REQUESTED 가 곧 대기열 — 제출이 일시 실패해도 되돌릴 것이 없다';
COMMENT ON COLUMN ardp.run.status_msg IS
    '«이 시도가» 지금 status 가 된 사유. 실패 사유만이 아니다 — ABORTED 의 중단 사유, COMPLETED 의 단서도 여기. 읽는 법은 status 가 정한다. NULL 은 「할 말 없음」이지 「성공」이 아니다. 시도마다 행이므로 덮이지 않는다';
COMMENT ON COLUMN ardp.run.created_at IS
    '행이 «생긴» 시각. 대기열 순서가 이것으로 정해진다 (ORDER BY created_at)';
COMMENT ON COLUMN ardp.run.requested_at IS
    '컨테이너에 마지막으로 «요청한» 시각. 읽는 법은 status 가 정한다 — REQUESTED 면 「집어서 보내는 중」(만료 = 워커가 죽었다, 다시 집는다), RUNNING 이면 「보냈다」(만료 = 콜백이 안 온다, 되돌린다)';
COMMENT ON COLUMN ardp.run.completed_at IS
    '이 시도가 «끝난» 시각 — COMPLETED·FAILED·ABORTED 가 된 순간. 결과가 무엇인지는 status 가 말한다. requested_at 과의 차이가 곧 이 시도에 걸린 시간';
