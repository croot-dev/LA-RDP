-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 소유 테이블 10개  (2026-08-31)
-- ══════════════════════════════════════════════════════════════════════
-- 컴포넌트 이미지에 같이 실린다. 배포 전에
-- `python -m ardp.governance migrate` 가 이 파일을 적용한다.
-- 근거는 화면설계서의 Governance 3화면이고, ERD 는
-- `docs/components/ardp-governance/plan.md` 다.
--
-- ── 이 모델의 한 문장 ───────────────────────────────────────────────
-- **거버넌스가 갖는 것은 「무엇이 표준인가」와 「무엇이 기준인가」,
--   그리고 「아직 그 둘이 아닌 제안」이다.**
--
--     표준용어 · 그 변형표현   term · term_expression   ← 「용어 관리」
--     판정 기준               rule                     ← 「Rule 관리」
--
-- **「아직 기준이 아닌 것」은 네 번째 표가 아니다** — 위 셋의 `status` 다 (`003`).
-- 제안이 승인되면 행이 옮겨 가는 것이 아니라 상태가 바뀐다.
--
-- ── 이 스키마가 지키는 규칙 셋 (오케스트레이터 스키마와 같은 규칙) ──
--
--  ② **계산되는 것은 저장하지 않는다.**
--     「표현 수 3」(용어 목록) · 「PENDING 12 / APPROVED 34」(탭) 는 **세면 나온다.**
--     복사해 두면 표현 한 줄을 지우는 순간 갈리고, **안 읽는 컬럼은 틀려도 아무도 모른다.**
--     화면의 `TERM-014` 도 저장하지 않는다 — 그것은 `term_id = 14` 의 «표기»다.
--
--  ③ **값이 느는 것은 코드표에 INSERT 한 줄.**
--     domain · expression_type · rule_policy · rule_type 이 그것이다 (`003` 의 origin 도).
--     enum 으로 박으면 값 하나 늘리는 일이 마이그레이션이 되고,
--     화면의 필터는 「무엇을 고를 수 있나」를 코드에서 읽어야 한다.
--
--  ④ **상태는 코드표가 아니라 text + 주석이다** (ardp.job.status 와 같은 취급).
--     상태는 «느는 값»이 아니라 «코드가 분기하는 값»이라, 표에 넣으면
--     행을 지워서 코드를 깨뜨릴 수 있는 자리가 생긴다.
--
-- ── 여기 «없는» 것 ─────────────────────────────────────────────────
--   정책 번들 스냅샷 — `policy_version` 으로 봉인되는 판정 기준의 사본.
--     ADR 0013 이 요구하지만 이 3화면의 범위 밖이다. 003_ 로 온다
--     (002_ 는 `updated_at` 이 가져갔다 — plan.md 개정 r3)
--   승인이 «무엇이 됐나» 의 역참조 — (kind, id) 다형 FK 라 DB 가 집행하지 못한다.
--     미정: `plan.md` 「정하지 않은 것」 참고
--
-- ── 왜 `ardp` 가 아니라 «자기 이름의» 스키마인가 (GV-01-r2) ────────
-- 같은 DB(`ardp`) 안이지만 스키마는 `governance` 다. 오케스트레이터·커넥터가
-- 쓰는 `ardp` 스키마와 섞이면 **소유가 DB 안에서 안 보인다** — `term` · `rule` ·
-- `domain` 은 누구 것인지 이름만으로 알 수 없고, ERD 도구도 남의 표를 같이 그린다.
--
-- 나누는 근거는 DB 를 둘로 나눈 것과 «같다** (`00-databases.sh`) —
-- **교체하기로 하면 통째로 버릴 수 있어야 한다** (ADR 0011).
-- `DROP SCHEMA governance CASCADE` 하나가 이 컴포넌트의 흔적 전부다.
--
-- 그래서 여기서는 **테이블 이름에 접두사를 안 붙인다.** `governance.term` 이면
-- 충분하고, `governance.gov_term` 은 소유를 두 번 적는 것이다.
-- ══════════════════════════════════════════════════════════════════════

CREATE SCHEMA IF NOT EXISTS governance;

-- ══════════════════════════════════════════════════════════════════════
-- 코드표 — 화면의 필터와 드롭다운이 «읽는» 자리
-- ══════════════════════════════════════════════════════════════════════
-- 값은 는다. **늘리는 방법이 여기 INSERT 한 줄**이고, 그래서 화면은
-- 무엇을 고를 수 있는지 코드가 아니라 이 표에서 안다.

-- ── domain — 도메인 (3화면 공통 필터) ───────────────────────────────
-- 표준용어도 기준도 제안도 **도메인 안에서만 뜻이 있다.** 「장비ID」는
-- DEFENSE 의 표준이지 COMMON 의 표준이 아니다.
CREATE TABLE IF NOT EXISTS governance.domain (
    -- 화면이 그대로 보여주는 값이자 key. **이름이 곧 신원인 유일한 표** —
    -- 도메인은 조직이 정하는 구획이라 우리가 번호를 매길 것이 아니다.
    domain_cd    text        PRIMARY KEY,

    domain_nm    text        NOT NULL,

    description  text        NOT NULL,

    -- 쓰지 않기로 한 도메인. **지우지 않는다** — 지우면 그 도메인의
    -- 용어·기준이 가리킬 곳을 잃는다.
    is_enabled   boolean     NOT NULL DEFAULT true,

    created_at   timestamptz NOT NULL DEFAULT now()
);

INSERT INTO governance.domain (domain_cd, domain_nm, description) VALUES
    ('COMMON',  '공통', '도메인을 가리지 않고 쓰이는 표준 — 계약 · 문서 · 일자'),
    ('DEFENSE', '국방', '국방 사업 고유의 표준 — 장비 · 보안 · 작전')
ON CONFLICT (domain_cd) DO NOTHING;

-- ── expression_type — 변형표현의 유형 ───────────────────────────────
-- 「장비번호」와 「EQUIP_ID」는 둘 다 「장비ID」를 가리키지만 **같은 종류가 아니다.**
-- 앞엣것은 사람이 쓰는 말이고 뒤엣것은 시스템의 필드명이다 —
-- 매칭할 때 어느 쪽을 볼지가 이 값으로 갈린다.
CREATE TABLE IF NOT EXISTS governance.expression_type (
    expression_type  text        PRIMARY KEY,

    description      text        NOT NULL,

    created_at       timestamptz NOT NULL DEFAULT now()
);

INSERT INTO governance.expression_type (expression_type, description) VALUES
    ('SYNONYM',      '같은 뜻으로 쓰이는 다른 말 — 「장비번호」'),
    ('FIELD_NAME',   '시스템의 필드·컬럼 이름 — 「EQUIP_ID」'),
    ('ABBREVIATION', '줄임말 — 「CNTR_NO」'),
    ('ENGLISH_NM',   '영문 표기 — 「Equipment ID」'),
    ('CODE_VALUE',   '코드값으로 나타난 표기 — 「EQ」')
ON CONFLICT (expression_type) DO NOTHING;

-- ── rule_policy — 그 기준이 «무엇을 위해» 있나 ──────────────────────
-- 같은 FORMAT 검사라도 표준화를 위한 것과 보안을 위한 것은 어긋났을 때의
-- 처리가 다르다. 화면의 「Policy」 필터가 이것이다.
CREATE TABLE IF NOT EXISTS governance.rule_policy (
    rule_policy  text        PRIMARY KEY,

    description  text        NOT NULL,

    created_at   timestamptz NOT NULL DEFAULT now()
);

INSERT INTO governance.rule_policy (rule_policy, description) VALUES
    ('STANDARD', '표준 준수 — 표기가 표준용어의 규격과 맞는가'),
    ('SECURITY', '보안 — 보안등급 · 비식별 대상이 규격대로 있는가'),
    ('QUALITY',  '품질 — 값이 비었거나 범위를 벗어나지 않는가')
ON CONFLICT (rule_policy) DO NOTHING;

-- ── rule_type — 무엇을 «보는» 기준인가 ──────────────────────────────
-- **`rule.pattern` 을 읽는 법을 이것이 정한다** (`run_type` 이 `input_uri` 를
-- 읽는 법을 정하는 것과 같다). FORMAT 이면 정규식이고, REQUIRED 면 패턴이 없다.
CREATE TABLE IF NOT EXISTS governance.rule_type (
    rule_type    text        PRIMARY KEY,

    description  text        NOT NULL,

    created_at   timestamptz NOT NULL DEFAULT now()
);

INSERT INTO governance.rule_type (rule_type, description) VALUES
    ('FORMAT',   '표기 형식 — pattern 이 정규식이다. **pattern 필수**'),
    ('REQUIRED', '있어야 한다 — pattern 없음'),
    ('RANGE',    '값의 범위 — pattern 에 경계를 적는다'),
    ('ENUM',     '정해진 값 중 하나 — pattern 에 후보를 적는다'),
    ('RELATION', '다른 용어와의 관계 — pattern 에 상대를 적는다')
ON CONFLICT (rule_type) DO NOTHING;

-- ══════════════════════════════════════════════════════════════════════
-- 표준 — 「용어 관리」 화면이 사는 자리
-- ══════════════════════════════════════════════════════════════════════

-- ── term — 표준용어 ─────────────────────────────────────────────────
-- 「이 도메인에서 이것을 뭐라고 부르기로 했나」. **거버넌스의 뿌리** —
-- 표현도 기준도 제안도 결국 용어 하나를 가리킨다.
--
-- ── 여기 «없는» 것과 그 이유 ────────────────────────────────────────
--   term_cd (`TERM-014`)   `term_id` 의 표기다. 저장하면 두 신원이 생기고,
--                          둘이 갈리는 날 어느 쪽이 진짜인지 알 수 없다 (규칙 ②)
--   expression_count       term_expression 을 세면 나온다 (규칙 ②)
CREATE TABLE IF NOT EXISTS governance.term (
    -- **화면의 `TERM-001` 이 이것이다.** 표기(`TERM-%03d`)는 화면이 만든다.
    --
    -- 이름이 아니라 번호가 key 인 이유 — 용어명은 바뀐다(「장비ID」→「장비 식별자」).
    -- 이름이 key 면 그 한 번의 정정이 이 용어를 가리키던 기준·표현·제안을
    -- 전부 끊는다.
    term_id      bigserial   PRIMARY KEY,

    -- **어느 도메인의 표준인가.** 도메인이 다르면 같은 이름이라도 다른 용어다.
    domain_cd    text        NOT NULL REFERENCES governance.domain(domain_cd),

    -- 용어명. **key 가 아니다** — 이 줄의 속성이다.
    term_nm      text        NOT NULL,

    -- 설명. **NOT NULL** — 「무엇을 가리키는 말인가」가 없으면 다음 사람이
    -- 같은 뜻의 용어를 하나 더 만든다.
    description  text        NOT NULL,

    -- ACTIVE | INACTIVE. 화면의 [ACTIVE] 뱃지와 「비활성화」 버튼이 이것이다.
    -- **지우지 않고 INACTIVE 로 둔다** — 지우면 이 용어로 판정된 과거 기록이
    -- 가리킬 곳을 잃는다.
    status       text        NOT NULL DEFAULT 'ACTIVE',

    created_at   timestamptz NOT NULL DEFAULT now(),

    -- 화면 「수정 정보」의 두 줄. **누가 고쳤나가 없으면 기준의 변경이
    -- 기록이 아니라 소문이 된다.**
    updated_at   timestamptz NOT NULL DEFAULT now(),
    updated_by   text        NOT NULL DEFAULT 'system'
);

-- **한 도메인에 같은 용어명은 하나다.** 둘이면 「어느 것이 표준인가」에
-- 답할 수 없고, 그 순간 표준용어라는 말이 뜻을 잃는다.
CREATE UNIQUE INDEX IF NOT EXISTS term_name_in_domain_idx
    ON governance.term (domain_cd, term_nm);

-- 목록 화면: WHERE domain_cd = ? ORDER BY updated_at DESC
CREATE INDEX IF NOT EXISTS term_domain_idx
    ON governance.term (domain_cd, updated_at DESC);

-- ── term_expression — 그 용어가 «실제로 문서에 나타나는» 모양 ────────
-- 표준용어만으로는 문서를 못 읽는다. 문서에 적힌 것은 「장비번호」이고
-- 「EQUIP_ID」이지 「장비ID」가 아니다. **이 표가 그 둘을 잇는다.**
CREATE TABLE IF NOT EXISTS governance.term_expression (
    expression_id    bigserial   PRIMARY KEY,

    -- **어느 용어의 표현인가.** 용어가 지워지면 그 표현도 같이 사라진다 —
    -- 가리킬 대상이 없는 표현은 매칭에 쓸 수 없다.
    term_id          bigint      NOT NULL REFERENCES governance.term(term_id) ON DELETE CASCADE,

    -- 문서에 나타나는 문자열 그대로.
    expression       text        NOT NULL,

    -- **이 표현을 어떻게 볼 것인가.** 사람의 말인지 필드명인지.
    expression_type  text        NOT NULL REFERENCES governance.expression_type(expression_type),

    -- ACTIVE | INACTIVE. 화면의 「활성 / 비활성」.
    -- 오탐이 나는 표현을 **지우지 않고** 끄는 자리다 — 지우면 왜 껐는지가 사라지고
    -- 다음 달에 같은 표현이 다시 제안된다.
    status           text        NOT NULL DEFAULT 'ACTIVE',

    created_at       timestamptz NOT NULL DEFAULT now()
);

-- **같은 용어에 같은 표현이 두 줄일 이유가 없다.** 이 인덱스가 없으면
-- Candidate 승인이 이미 있는 표현을 조용히 한 줄 더 만든다.
CREATE UNIQUE INDEX IF NOT EXISTS term_expression_unique_idx
    ON governance.term_expression (term_id, expression);

-- 상세 화면(용어 하나의 표현 목록)과 「표현 수」 집계가 같은 인덱스를 쓴다.
CREATE INDEX IF NOT EXISTS term_expression_owner_idx
    ON governance.term_expression (term_id, expression_id);

-- 매칭이 반대로 묻는다 — 「이 문자열이 어느 표준용어인가」.
CREATE INDEX IF NOT EXISTS term_expression_lookup_idx
    ON governance.term_expression (expression);

-- ══════════════════════════════════════════════════════════════════════
-- 기준 — 「Rule 관리」 화면이 사는 자리
-- ══════════════════════════════════════════════════════════════════════

-- ── rule — Domain Agent 와 Gate 평가가 «쓰는» 판정 기준 ─────────────
-- **판정의 근거가 여기 있다.** `Decision.rule_id` 가 가리키는 것이 이 표의
-- 한 줄이고, 그래서 「왜 이렇게 판정됐나」가 답할 수 있는 질문이 된다.
CREATE TABLE IF NOT EXISTS governance.rule (
    rule_id      bigserial   PRIMARY KEY,

    domain_cd    text        NOT NULL REFERENCES governance.domain(domain_cd),

    rule_nm      text        NOT NULL,

    -- **무엇을 위한 기준인가** (화면의 Policy 필터).
    rule_policy  text        NOT NULL REFERENCES governance.rule_policy(rule_policy),

    -- **무엇을 보는 기준인가.** `pattern` 을 읽는 법을 이것이 정한다.
    rule_type    text        NOT NULL REFERENCES governance.rule_type(rule_type),

    -- **무엇에 대한 기준인가** (화면의 「대상 표준용어」).
    --
    -- NOT NULL 인 이유 — 대상이 없는 기준은 「무엇을 검사하라는 것인가」에
    -- 답할 수 없고, 판정에 쓰지 못한 채 목록만 채운다.
    term_id      bigint      NOT NULL REFERENCES governance.term(term_id),

    -- 검사식. **읽는 법은 `rule_type` 이 정한다** — FORMAT 이면 정규식이다.
    -- 우리가 여기서 정규식을 «컴파일해 보지» 않는다: 판정 엔진의 일이고,
    -- DDL 이 집행하면 엔진을 바꿀 때 스키마가 걸린다.
    pattern      text,

    -- 설명. **NOT NULL** — 사람이 「이 기준이 왜 있나」를 읽는 유일한 자리다.
    description  text        NOT NULL,

    -- ACTIVE | INACTIVE. **ACTIVE 만 판정에 쓴다** (화면: 「Rule은 승인된 기준
    -- ACTIVE로 사용」). 기준을 끄는 것과 지우는 것은 다르다 — 지우면 그 기준으로
    -- 내려진 과거 판정의 근거가 사라진다.
    status       text        NOT NULL DEFAULT 'ACTIVE',

    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now(),
    updated_by   text        NOT NULL DEFAULT 'system',

    -- **FORMAT 인데 패턴이 없으면 검사할 것이 없다.** 그런 줄은 화면에서
    -- ACTIVE 로 보이면서 아무것도 안 걸러낸다 — 조용한 실패다.
    CONSTRAINT rule_format_needs_pattern
        CHECK (rule_type <> 'FORMAT' OR pattern IS NOT NULL)
);

-- 한 도메인에 같은 이름의 기준이 둘이면 어느 것이 걸렸는지 말할 수 없다.
CREATE UNIQUE INDEX IF NOT EXISTS rule_name_in_domain_idx
    ON governance.rule (domain_cd, rule_nm);

-- 판정이 묻는 것: 「이 용어에 걸린 «살아 있는» 기준」.
CREATE INDEX IF NOT EXISTS rule_target_idx
    ON governance.rule (term_id, status);

-- 목록 화면의 필터 셋(Domain · Policy · Type)이 같은 인덱스를 쓴다.
CREATE INDEX IF NOT EXISTS rule_filter_idx
    ON governance.rule (domain_cd, rule_policy, rule_type);

-- ── candidate 는 여기 «없다» ───────────────────────────────────────
-- 처음에는 제안을 별도 표(candidate · candidate_type · candidate_evidence)에
-- 두었다. **그 전제가 틀렸다** — 거버넌스가 없는 고객에게는 모든 것이 문서에서
-- 발견되어 후보로 태어나므로, 후보는 곁길이 아니라 주 경로다.
--
-- **후보는 위 세 표의 `status = 'CANDIDATE'` 다.** 「Candidate 검토」 화면이
-- 보는 `governance.candidate` 는 그 셋을 모은 «뷰»다 — `003` 참고.

-- ══════════════════════════════════════════════════════════════════════
-- 주석 — 「이 컬럼이 왜 있나」를 DB 안에서도 읽는다
-- ══════════════════════════════════════════════════════════════════════
-- psql `\d+` 와 ERD 도구가 이것을 읽는다. 소스를 안 열고 표를 보는 사람이
-- 「이 컬럼이 뭐냐」를 물어볼 자리가 여기다.

COMMENT ON TABLE  governance.domain IS
    '도메인 — 표준용어 · 기준 · 제안이 뜻을 갖는 구획. 3화면 공통 필터. 값은 는다: 늘리는 방법이 INSERT 한 줄';
COMMENT ON TABLE  governance.expression_type IS
    '변형표현의 유형 — 사람의 말(SYNONYM)인지 시스템의 필드명(FIELD_NAME)인지. 매칭이 어느 쪽을 볼지가 이것으로 갈린다';
COMMENT ON TABLE  governance.rule_policy IS
    '기준이 «무엇을 위해» 있나 — 표준 · 보안 · 품질. 어긋났을 때의 처리가 이것으로 갈린다';
COMMENT ON TABLE  governance.rule_type IS
    '기준이 «무엇을 보나» — rule.pattern 을 읽는 법을 이것이 정한다 (run_type 이 input_uri 를 읽는 법을 정하는 것과 같다)';

COMMENT ON TABLE  governance.term IS
    '표준용어 — 「이 도메인에서 이것을 뭐라고 부르기로 했나」. 거버넌스의 뿌리. 화면의 「표현 수」는 세면 나오므로 컬럼이 아니다';
COMMENT ON COLUMN governance.term.term_id IS
    '화면의 TERM-001 이 이것이다 — 표기(TERM-%03d)는 화면이 만들고 저장하지 않는다. 이름이 아니라 번호가 key 인 이유: 용어명은 바뀌고, 이름이 key 면 그 정정이 이 용어를 가리키던 기준·표현·제안을 전부 끊는다';
COMMENT ON COLUMN governance.term.domain_cd IS
    '어느 도메인의 표준인가. 도메인이 다르면 같은 이름이라도 다른 용어다';
COMMENT ON COLUMN governance.term.term_nm IS
    '용어명. key 가 아니라 이 줄의 속성이다 — (domain_cd, term_nm) 이 유일하다';
COMMENT ON COLUMN governance.term.description IS
    '무엇을 가리키는 말인가. NOT NULL — 없으면 다음 사람이 같은 뜻의 용어를 하나 더 만든다';
COMMENT ON COLUMN governance.term.status IS
    'ACTIVE | INACTIVE. 지우지 않고 INACTIVE 로 둔다 — 지우면 이 용어로 판정된 과거 기록이 가리킬 곳을 잃는다';
COMMENT ON COLUMN governance.term.updated_by IS
    '누가 마지막으로 고쳤나. 없으면 기준의 변경이 기록이 아니라 소문이 된다';

COMMENT ON TABLE  governance.term_expression IS
    '표준용어가 문서에 «실제로 나타나는» 모양. 문서에 적힌 것은 「장비번호」이지 「장비ID」가 아니다 — 이 표가 그 둘을 잇는다';
COMMENT ON COLUMN governance.term_expression.expression IS
    '문서에 나타나는 문자열 그대로. (term_id, expression) 이 유일하다 — 없으면 Candidate 승인이 이미 있는 표현을 조용히 한 줄 더 만든다';
COMMENT ON COLUMN governance.term_expression.status IS
    'ACTIVE | INACTIVE. 오탐이 나는 표현을 지우지 않고 끄는 자리 — 지우면 왜 껐는지가 사라지고 같은 표현이 다시 제안된다';

COMMENT ON TABLE  governance.rule IS
    'Domain Agent 와 Gate 평가가 쓰는 판정 기준. Decision.rule_id 가 가리키는 것이 이 표의 한 줄이고, 그래서 「왜 이렇게 판정됐나」가 답할 수 있는 질문이 된다';
COMMENT ON COLUMN governance.rule.term_id IS
    '무엇에 대한 기준인가(화면의 「대상 표준용어」). NOT NULL — 대상이 없는 기준은 판정에 쓰지 못한 채 목록만 채운다';
COMMENT ON COLUMN governance.rule.pattern IS
    '검사식. 읽는 법은 rule_type 이 정한다 — FORMAT 이면 정규식. FORMAT 인데 비어 있으면 CHECK 가 막는다: ACTIVE 로 보이면서 아무것도 안 걸러내는 것은 조용한 실패다';
COMMENT ON COLUMN governance.rule.status IS
    'ACTIVE | INACTIVE. ACTIVE 만 판정에 쓴다. 끄는 것과 지우는 것은 다르다 — 지우면 그 기준으로 내려진 과거 판정의 근거가 사라진다';


