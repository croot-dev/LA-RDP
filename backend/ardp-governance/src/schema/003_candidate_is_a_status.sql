-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — **candidate 는 «표»가 아니라 «상태»다** + 변경 이력
-- ══════════════════════════════════════════════════════════════════════
-- `001_init.sql` 은 제안을 별도 표(`candidate.proposal jsonb`)에 두었다.
-- 그 전제는 「제안은 예외적으로 들어오는 것」이었다.
--
-- **전제가 틀렸다.** 거버넌스가 없는 고객에게는 **모든 표준용어·표현·기준이
-- 문서에서 발견되어 후보로 태어나고**, 사람이 승인해야 쓰인다.
-- 즉 후보는 «곁길»이 아니라 **주 경로**다.
--
-- ── 주 경로가 무타입이면 무슨 일이 생기나 ──────────────────────────
--   ① **승인이 「jsonb → 컬럼」 변환**이 된다. 종류마다 변환 코드가 하나씩 필요하고,
--      키 오타(`term_name` vs `term_nm`)는 승인하는 «순간»에야 터진다
--   ② **중복을 승인 전에 못 막는다.** `(term_id, expression)` 유일 인덱스가
--      제안에는 안 걸린다 — 같은 표현이 열 번 제안되고 열 번 승인된다
--   ③ **승인하면 id 가 바뀐다.** candidate 를 가리키던 근거가 승인된 표현과
--      안 이어진다 — 「이 표현이 어느 문서에서 왔나」가 답할 수 없는 질문이 된다.
--      **거버넌스의 존재 이유가 그 질문이다**
--   ④ 화면의 필터·정렬·검색이 전부 jsonb 표현식이 된다
--
-- ── 그래서 ─────────────────────────────────────────────────────────
-- **표준용어·표현·기준이 «후보 상태»로 태어난다.** 승인은 행을 옮기는 것이 아니라
-- `status` 가 바뀌는 것이다. id 가 안 변하므로 근거도 이력도 그대로 이어진다.
--
--     status:  CANDIDATE → ACTIVE      승인
--              CANDIDATE → REJECTED    무시
--              ACTIVE    ⇄ INACTIVE    쓰기/끄기
--
-- 「Candidate 검토」 화면은 그대로다 — `governance.candidate` 가 **뷰**로 남는다.
-- 화면은 무엇이 바뀌었는지 모른다.
--
-- ── 덤으로 풀리는 것 ───────────────────────────────────────────────
-- RULE 제안이 아직 없는 용어(「정비코드」)를 가리키는 경우, 옛 모양은 FK 를 걸 수
-- 없어서 jsonb 에 이름만 적었다. 새 모양에서는 **그 용어를 후보로 «먼저» 만든다** —
-- 「정비코드(후보)」와 「그 용어에 걸린 기준(후보)」이 되고 FK 가 성립한다.
-- 승인도 순서가 생긴다: 용어를 먼저, 기준을 나중에.
--
-- ── 그리고 「누가 언제 무엇을 어떻게 고쳤나」 ───────────────────────
-- 마스터가 바뀌는 것은 판정 기준이 바뀌는 것이다. 그 사실이 안 남으면
-- 「그때는 왜 통과였나」에 답할 수 없다. `governance.change_log` 가 그 자리다.
--
-- **마스터 표는 «현재값»만 갖는다.** 이력을 행으로 쌓으면(유효기간 방식) 최신을
-- 읽는 질의마다 조건이 붙고, 하나만 빠뜨려도 옛 기준으로 판정한다.
-- 최신은 그냥 SELECT, 이력은 다른 표 — 그래서 「항상 최신」이 기본값이 된다.
-- ══════════════════════════════════════════════════════════════════════

-- ══════════════════════════════════════════════════════════════════════
-- 1. 「누구인가」 — DB 가 사람 이름을 알 수 있게 한다
-- ══════════════════════════════════════════════════════════════════════
-- `002` 는 「DB 는 세션이 누구인지 모른다」는 이유로 `updated_by` 를 애플리케이션에
-- 맡겼다. **그 제약은 없앨 수 있다** — 앱이 트랜잭션을 열 때 한 줄 세팅하면 된다:
--
--     SET LOCAL governance.actor = 'admin';
--
-- 그러면 시각도 사람도 트리거가 찍는다. 안 세팅하면 접속 계정(`ardp`)이 남으므로
-- **「누가」가 비어 있는 이력은 생기지 않는다.**
CREATE OR REPLACE FUNCTION governance.actor() RETURNS text AS $fn$
    SELECT coalesce(nullif(current_setting('governance.actor', true), ''), current_user);
$fn$ LANGUAGE sql STABLE;

COMMENT ON FUNCTION governance.actor() IS
    '이 트랜잭션을 «누가» 돌리고 있나. 앱이 SET LOCAL governance.actor = ''admin'' 으로 알려 준다. 안 알려 주면 접속 계정이 남는다 — 「누가」가 비는 이력은 안 만든다';

-- **INSERT 와 UPDATE 를 다르게 다룬다.**
--
--   INSERT   부르는 쪽이 값을 줬으면 그것을 쓴다. 안 줬으면 `created_at`.
--            «만들어진 줄의 마지막 변화는 만들어진 것»이고, 옛 자료를 실어 올 때
--            (`IMPORT` · 시드) 그 시각은 오늘이 아니라 **그때**여야 한다
--   UPDATE   덮어쓴다. 여기서는 부르는 쪽 말을 안 듣는다 —
--            「내가 안 고쳤다고 해 줘」가 가능하면 이력이 이력이 아니다
CREATE OR REPLACE FUNCTION governance.touch_updated_at() RETURNS trigger AS $fn$
BEGIN
    IF TG_OP = 'INSERT' THEN
        NEW.updated_at := coalesce(NEW.updated_at, NEW.created_at, now());
        NEW.updated_by := coalesce(NEW.updated_by, governance.actor());
    ELSE
        NEW.updated_at := now();
        NEW.updated_by := governance.actor();
    END IF;
    RETURN NEW;
END;
$fn$ LANGUAGE plpgsql;

COMMENT ON FUNCTION governance.touch_updated_at() IS
    'INSERT·UPDATE 마다 updated_at 과 updated_by 를 찍는다. INSERT 는 부르는 쪽이 준 값을 존중하고(옛 자료를 실어 올 때 그 시각은 오늘이 아니다), UPDATE 는 덮어쓴다(「내가 안 고쳤다고 해 줘」가 가능하면 이력이 아니다). 「누가」는 governance.actor() 가 답한다';

-- ══════════════════════════════════════════════════════════════════════
-- 2. origin — 이 줄이 «어디서 왔나»
-- ══════════════════════════════════════════════════════════════════════
-- 후보와 승인된 것이 한 표에 살면 「이건 에이전트가 찾은 건가, 사람이 넣은 건가」가
-- 안 보인다. 그 답이 승인 판단의 첫 재료다.
CREATE TABLE IF NOT EXISTS governance.origin (
    origin       text        PRIMARY KEY,
    description  text        NOT NULL,
    created_at   timestamptz NOT NULL DEFAULT now()
);

INSERT INTO governance.origin (origin, description) VALUES
    ('AGENT',  'Domain Agent 가 문서에서 발견해 제안 — 근거(evidence)가 붙는다'),
    ('HUMAN',  '사람이 화면에서 직접 등록 — 근거가 사람의 판단이다'),
    ('IMPORT', '기존 표준용어집을 실어 왔다 — 승인 절차를 이미 거친 것')
ON CONFLICT (origin) DO NOTHING;

-- ══════════════════════════════════════════════════════════════════════
-- 3. 세 마스터가 «후보 상태»를 갖는다
-- ══════════════════════════════════════════════════════════════════════
-- 옛 `candidate` 의 컬럼이 여기로 온다. **`discovered_text` 와 `proposal` 은
-- 안 온다** — 발견된 문자열은 `term_nm`·`expression`·`rule_nm` 그 자체이고,
-- 제안의 내용은 그 행 자체다. 둘은 jsonb 때문에 생겼던 사본이었다.
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format($sql$
            ALTER TABLE governance.%1$I
                ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'HUMAN'
                    REFERENCES governance.origin(origin),
                ADD COLUMN IF NOT EXISTS discovery_reason text,
                ADD COLUMN IF NOT EXISTS confidence numeric(4,3),
                ADD COLUMN IF NOT EXISTS review_comment text,
                ADD COLUMN IF NOT EXISTS reviewed_by text,
                ADD COLUMN IF NOT EXISTS reviewed_at timestamptz
        $sql$, t);

        -- **상태 어휘를 DB 가 못 박는다.** 오타(`ACITVE`)가 들어가면 그 줄은
        -- 판정에도 안 걸리고 화면에도 안 나오는 «유령»이 된다 — 조용한 실패다.
        EXECUTE format(
            'ALTER TABLE governance.%1$I DROP CONSTRAINT IF EXISTS %1$s_status_known', t);
        EXECUTE format($sql$
            ALTER TABLE governance.%1$I ADD CONSTRAINT %1$s_status_known
                CHECK (status IN ('CANDIDATE', 'ACTIVE', 'INACTIVE', 'REJECTED'))
        $sql$, t);

        -- 검토됐으면 «누가·언제»가 같이 있어야 한다. 한쪽만 있는 이력은 이력이 아니다.
        EXECUTE format(
            'ALTER TABLE governance.%1$I DROP CONSTRAINT IF EXISTS %1$s_review_is_whole', t);
        EXECUTE format($sql$
            ALTER TABLE governance.%1$I ADD CONSTRAINT %1$s_review_is_whole
                CHECK ((reviewed_by IS NULL) = (reviewed_at IS NULL))
        $sql$, t);

        -- 「검토 대기 목록」 — 화면이 가장 자주 여는 질의.
        EXECUTE format(
            'CREATE INDEX IF NOT EXISTS %1$s_candidate_idx'
            '     ON governance.%1$I (status, created_at DESC) WHERE status = ''CANDIDATE''', t);
    END LOOP;
END $do$;

-- ── AGENT 가 만든 것에는 근거가 있어야 한다 ─────────────────────────
-- 사람이 넣은 줄에는 근거가 없어도 된다(사람의 판단이 근거다).
-- 에이전트가 넣었는데 왜 그랬는지가 없으면 승인하는 사람이 판단할 재료가 없다.
ALTER TABLE governance.term DROP CONSTRAINT IF EXISTS term_agent_says_why;
ALTER TABLE governance.term ADD CONSTRAINT term_agent_says_why
    CHECK (origin <> 'AGENT' OR discovery_reason IS NOT NULL);
ALTER TABLE governance.term_expression DROP CONSTRAINT IF EXISTS term_expression_agent_says_why;
ALTER TABLE governance.term_expression ADD CONSTRAINT term_expression_agent_says_why
    CHECK (origin <> 'AGENT' OR discovery_reason IS NOT NULL);
ALTER TABLE governance.rule DROP CONSTRAINT IF EXISTS rule_agent_says_why;
ALTER TABLE governance.rule ADD CONSTRAINT rule_agent_says_why
    CHECK (origin <> 'AGENT' OR discovery_reason IS NOT NULL);

-- ══════════════════════════════════════════════════════════════════════
-- 4. evidence — 「어디서 봤나」가 승인 «뒤»에도 남는다
-- ══════════════════════════════════════════════════════════════════════
-- 옛 `candidate_evidence` 는 제안에 붙어 있었고, 승인하면 제안과 함께 남아
-- **승인된 표현과는 끊어졌다.** 이제 대상 그 자체에 붙는다.
--
-- ── 셋 중 «하나»를 가리킨다 (exclusive arc) ────────────────────────
-- `(subject_kind, subject_id)` 로 두면 짧지만 **DB 가 아무것도 못 막는다** —
-- 없는 id 를 가리켜도, 종류와 id 가 안 맞아도 들어간다.
-- 컬럼 셋에 각각 진짜 FK 를 걸고 「정확히 하나만 채운다」를 CHECK 로 못 박으면,
-- 잘못된 근거는 **저장 자체가 안 된다.**
CREATE TABLE IF NOT EXISTS governance.evidence (
    evidence_id    bigserial   PRIMARY KEY,

    term_id        bigint      REFERENCES governance.term(term_id) ON DELETE CASCADE,
    expression_id  bigint      REFERENCES governance.term_expression(expression_id) ON DELETE CASCADE,
    rule_id        bigint      REFERENCES governance.rule(rule_id) ON DELETE CASCADE,

    -- 어느 파일 · 어느 블록 · 몇 쪽. **FK 가 없다** — 파일과 블록은 extractor 의
    -- 개념이고 우리 DB 에 그 표가 없다.
    source_ref     text        NOT NULL,
    block_ref      text,
    page_no        integer,

    -- 그 자리의 원문 한 조각. 사람이 「맞다」를 말하는 근거 —
    -- 없으면 승인은 confidence 숫자 하나를 믿는 일이 된다.
    context        text        NOT NULL,

    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now(),
    updated_by     text        NOT NULL DEFAULT 'system',

    CONSTRAINT evidence_points_at_exactly_one
        CHECK (num_nonnulls(term_id, expression_id, rule_id) = 1)
);

CREATE INDEX IF NOT EXISTS evidence_term_idx ON governance.evidence (term_id)
    WHERE term_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS evidence_expression_idx ON governance.evidence (expression_id)
    WHERE expression_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS evidence_rule_idx ON governance.evidence (rule_id)
    WHERE rule_id IS NOT NULL;

-- ══════════════════════════════════════════════════════════════════════
-- 5. 옛 제안 표를 내린다 — 뷰가 그 이름을 이어받는다
-- ══════════════════════════════════════════════════════════════════════
-- **배포된 적이 없는 스키마다.** 운영 중이라면 「앞으로만 더한다」(ADR 0011 §2)에
-- 따라 새 구조로 두 벌 쓰기를 한동안 유지했겠지만, 여기 있는 것은 시드뿐이고
-- 시드는 `seed --reset` 이 새 구조로 다시 만든다.
DROP TABLE IF EXISTS governance.candidate_evidence CASCADE;
DROP TABLE IF EXISTS governance.candidate_type CASCADE;

-- `candidate` 는 **재실행이면 이미 뷰다.** `DROP TABLE IF EXISTS` 는 「없으면 넘어간다」이지
-- 「표가 아니면 넘어간다」가 아니라서, 뷰를 만나면 터진다 —
-- 「지나간 마이그레이션은 다시 돌아도 서야 한다」가 여기서 한 번 더 걸린다.
DO $do$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_tables
                WHERE schemaname = 'governance' AND tablename = 'candidate') THEN
        EXECUTE 'DROP TABLE governance.candidate CASCADE';
    END IF;
END $do$;

-- ── candidate — 이제 «뷰»다 ─────────────────────────────────────────
-- 「Candidate 검토」 화면의 계약을 그대로 유지한다. 화면은 구조가 바뀐 것을 모른다.
--
-- 화면 어휘(PENDING/APPROVED/IGNORED)와 저장 어휘(CANDIDATE/ACTIVE/REJECTED)를
-- 여기서 잇는다 — **번역을 한 곳에만 둔다.** 화면마다 CASE 를 쓰면 언젠가 갈린다.
-- 뷰는 **지우고 다시 만든다.** `CREATE OR REPLACE VIEW` 는 컬럼이 «중간에» 늘면
-- 「이름을 바꾸려 한다」며 거절한다 — 표가 컬럼을 늘리면 재실행이 깨진다.
DROP VIEW IF EXISTS governance.candidate CASCADE;
CREATE VIEW governance.candidate AS
    SELECT 'TERM'::text                      AS candidate_type,
           t.term_id                         AS subject_id,
           t.domain_cd,
           t.term_nm                         AS discovered_text,
           t.description                     AS proposal_detail,
           NULL::bigint                      AS target_term_id,
           t.origin, t.discovery_reason, t.confidence,
           t.status,
           CASE t.status WHEN 'CANDIDATE' THEN 'PENDING'
                         WHEN 'REJECTED'  THEN 'IGNORED'
                         ELSE 'APPROVED' END AS review_status,
           t.review_comment, t.reviewed_by, t.reviewed_at, t.created_at, t.updated_at
      FROM governance.term t
     WHERE t.status = 'CANDIDATE' OR t.reviewed_at IS NOT NULL

    UNION ALL

    SELECT 'EXPRESSION', e.expression_id, t.domain_cd, e.expression,
           e.expression_type, e.term_id,
           e.origin, e.discovery_reason, e.confidence,
           e.status,
           CASE e.status WHEN 'CANDIDATE' THEN 'PENDING'
                         WHEN 'REJECTED'  THEN 'IGNORED'
                         ELSE 'APPROVED' END,
           e.review_comment, e.reviewed_by, e.reviewed_at, e.created_at, e.updated_at
      FROM governance.term_expression e
      JOIN governance.term t ON t.term_id = e.term_id
     WHERE e.status = 'CANDIDATE' OR e.reviewed_at IS NOT NULL

    UNION ALL

    SELECT 'RULE', r.rule_id, r.domain_cd, r.rule_nm, r.pattern, r.term_id,
           r.origin, r.discovery_reason, r.confidence,
           r.status,
           CASE r.status WHEN 'CANDIDATE' THEN 'PENDING'
                         WHEN 'REJECTED'  THEN 'IGNORED'
                         ELSE 'APPROVED' END,
           r.review_comment, r.reviewed_by, r.reviewed_at, r.created_at, r.updated_at
      FROM governance.rule r
     WHERE r.status = 'CANDIDATE' OR r.reviewed_at IS NOT NULL;

COMMENT ON VIEW governance.candidate IS
    '「Candidate 검토」 화면이 보는 것. 표가 아니라 «세 마스터의 한 상태»다 — 승인은 행을 옮기는 것이 아니라 status 가 바뀌는 것이라, 승인 뒤에도 id·근거·이력이 그대로 이어진다. 화면 어휘(PENDING/APPROVED/IGNORED) 번역이 여기 한 곳에 있다';

-- ── 판정이 보는 것 ──────────────────────────────────────────────────
-- **후보가 기준처럼 쓰이는 것**이 이 구조의 유일한 위험이다. 판정 질의에
-- `status = 'ACTIVE'` 를 빠뜨리면 승인 안 된 기준이 적용된다.
-- 그래서 판정은 표가 아니라 **이 뷰만** 본다 — 빠뜨릴 조건이 없다.
-- **`SELECT *` 를 안 쓴다.** 뷰는 계약이다 — 표에 컬럼이 하나 늘 때마다 계약이
-- 조용히 넓어지면, 판정이 무엇을 보고 있는지 아무도 확언할 수 없다.
DROP VIEW IF EXISTS governance.active_rule CASCADE;
CREATE VIEW governance.active_rule AS
    SELECT r.rule_id, r.domain_cd, r.rule_nm, r.rule_policy, r.rule_type,
           r.term_id, t.term_nm, r.pattern, r.description,
           r.updated_at, r.updated_by
      FROM governance.rule r
      JOIN governance.term t ON t.term_id = r.term_id
     WHERE r.status = 'ACTIVE' AND t.status = 'ACTIVE';

COMMENT ON VIEW governance.active_rule IS
    '판정이 «실제로 쓰는» 기준. 대상 용어까지 ACTIVE 인 것만 — 용어가 꺼졌는데 그 용어의 기준이 살아 있으면 무엇을 검사하는지 모르는 판정이 된다. 판정 코드는 governance.rule 을 직접 읽지 않는다: status 조건을 빠뜨리면 후보가 기준이 된다';

DROP VIEW IF EXISTS governance.active_expression CASCADE;
CREATE VIEW governance.active_expression AS
    SELECT e.expression_id, e.expression, e.expression_type,
           e.term_id, t.term_nm, t.domain_cd
      FROM governance.term_expression e
      JOIN governance.term t ON t.term_id = e.term_id
     WHERE e.status = 'ACTIVE' AND t.status = 'ACTIVE';

COMMENT ON VIEW governance.active_expression IS
    '매칭이 «실제로 쓰는» 표현. 용어까지 ACTIVE 인 것만';

-- ══════════════════════════════════════════════════════════════════════
-- 6. change_log — 「누가 · 언제 · 무엇을 · 어떻게」
-- ══════════════════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS governance.change_log (
    change_id        bigserial   PRIMARY KEY,

    -- 어느 표의 어느 행인가. **FK 가 없다** — 지워진 행의 이력이 같이 지워지면
    -- 「누가 지웠나」를 물어볼 수 없다. 이력은 대상보다 오래 산다.
    table_nm         text        NOT NULL,
    row_pk           text        NOT NULL,

    -- INSERT · UPDATE · DELETE
    action           text        NOT NULL,

    -- **무엇이 달라졌나.** UPDATE 에서 값이 실제로 바뀐 컬럼만.
    -- `updated_at`·`updated_by` 는 뺀다 — 그것은 「변경의 내용」이 아니라
    -- 「변경했다는 사실」이고, 이 표의 다른 칸이 이미 말한다.
    changed_columns  text[],

    -- 통째로 남긴다. 바뀐 컬럼만 남기면 나중에 「그때 이 줄이 어떤 모양이었나」를
    -- 되짚을 때 이력을 전부 거슬러 합성해야 한다.
    before           jsonb,
    after            jsonb,

    changed_by       text        NOT NULL,
    changed_at       timestamptz NOT NULL DEFAULT now()
);

-- 화면의 「이 용어의 변경 이력」 — 대상 하나를 시간순으로.
CREATE INDEX IF NOT EXISTS change_log_subject_idx
    ON governance.change_log (table_nm, row_pk, changed_at DESC);
-- 「누가 이번 주에 무엇을 고쳤나」 — 감사 질의.
CREATE INDEX IF NOT EXISTS change_log_actor_idx
    ON governance.change_log (changed_by, changed_at DESC);

COMMENT ON TABLE governance.change_log IS
    '마스터가 바뀐 사실 전부. 마스터 표는 «현재값»만 갖고 이력은 여기 쌓인다 — 유효기간 방식으로 한 표에 섞으면 최신을 읽는 질의마다 조건이 붙고, 하나만 빠뜨려도 옛 기준으로 판정한다. append-only: 트리거가 UPDATE·DELETE 를 막는다';

-- ── 이력은 고쳐지지 않는다 ──────────────────────────────────────────
-- 고칠 수 있는 이력은 이력이 아니다. **막지 않으면 언젠가 누가 「정리」한다.**
CREATE OR REPLACE FUNCTION governance.change_log_is_append_only() RETURNS trigger AS $fn$
BEGIN
    RAISE EXCEPTION '이력은 고치거나 지우지 않는다 — governance.change_log 는 append-only 다';
END;
$fn$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS change_log_append_only ON governance.change_log;
CREATE TRIGGER change_log_append_only
    BEFORE UPDATE OR DELETE ON governance.change_log
    FOR EACH STATEMENT EXECUTE FUNCTION governance.change_log_is_append_only();

-- ── 기록하는 트리거 ─────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION governance.log_change() RETURNS trigger AS $fn$
DECLARE
    pk_col  text := TG_ARGV[0];
    b       jsonb := CASE WHEN TG_OP = 'INSERT' THEN NULL ELSE to_jsonb(OLD) END;
    a       jsonb := CASE WHEN TG_OP = 'DELETE' THEN NULL ELSE to_jsonb(NEW) END;
    cols    text[];
BEGIN
    IF TG_OP = 'UPDATE' THEN
        SELECT array_agg(key ORDER BY key) INTO cols
          FROM jsonb_each(a)
         WHERE key NOT IN ('updated_at', 'updated_by')
           AND b -> key IS DISTINCT FROM value;
        --: 값이 안 바뀐 UPDATE 는 이력에도 안 남는다. 002 의 «시각이 안 움직인다»와
        --: 같은 규칙 — 안 그러면 「저장」만 눌러도 이력이 한 줄 는다.
        IF cols IS NULL THEN
            RETURN NULL;
        END IF;
    END IF;

    INSERT INTO governance.change_log
        (table_nm, row_pk, action, changed_columns, before, after, changed_by)
    VALUES (TG_TABLE_NAME, coalesce(a, b) ->> pk_col, TG_OP, cols, b, a, governance.actor());
    RETURN NULL;
END;
$fn$ LANGUAGE plpgsql;

COMMENT ON FUNCTION governance.log_change() IS
    '마스터의 INSERT·UPDATE·DELETE 를 change_log 에 남긴다. 값이 안 바뀐 UPDATE 는 안 남긴다. 인자는 그 표의 PK 컬럼 이름';

-- ══════════════════════════════════════════════════════════════════════
-- 7. 「누가」도 트리거가 찍는다 — `002` 의 touch 를 갈아 끼운다
-- ══════════════════════════════════════════════════════════════════════
-- `002` 는 시각만 찍고 `updated_by` 는 애플리케이션에 맡겼다. §1 의 `actor()` 가
-- 생겼으므로 **둘 다 DB 가 찍는다.** 앱이 잊어도 「누가」가 비지 않는다.
-- 함수 자체는 **이 파일 맨 앞(§1)에서** 갈아 끼운다 — `002` 가 매 실행마다
-- 옛 정의로 되돌려 놓기 때문이다. 아래 DML 이 그 사이에 끼면 「누가」가 빈 채로
-- 들어가려다 NOT NULL 에 걸린다. **순서가 곧 정합성이다.**

-- ── 마스터 전부에 `updated_by` 와 두 트리거 ─────────────────────────
-- **표 이름과 PK 를 한 곳에만 적는다.** 표가 늘 때 여러 군데를 고치면 언젠가
-- 한 군데를 빠뜨리고, 빠뜨린 표는 **조용히 이력이 안 남는다.**
DO $do$
DECLARE
    pair text;
    t    text;
    pk   text;
BEGIN
    FOREACH pair IN ARRAY ARRAY[
        'domain:domain_cd',
        'expression_type:expression_type',
        'rule_policy:rule_policy',
        'rule_type:rule_type',
        'origin:origin',
        'term:term_id',
        'term_expression:expression_id',
        'rule:rule_id',
        'evidence:evidence_id'
    ] LOOP
        t  := split_part(pair, ':', 1);
        pk := split_part(pair, ':', 2);

        EXECUTE format(
            'ALTER TABLE governance.%I ADD COLUMN IF NOT EXISTS updated_by text', t);
        EXECUTE format(
            'UPDATE governance.%I SET updated_by = ''system'' WHERE updated_by IS NULL', t);
        EXECUTE format(
            'ALTER TABLE governance.%I ALTER COLUMN updated_by SET NOT NULL', t);
        EXECUTE format(
            'ALTER TABLE governance.%I ADD COLUMN IF NOT EXISTS updated_at timestamptz', t);
        EXECUTE format(
            'UPDATE governance.%I SET updated_at = created_at WHERE updated_at IS NULL', t);
        EXECUTE format(
            'ALTER TABLE governance.%I ALTER COLUMN updated_at SET NOT NULL', t);

        -- **기본값을 «없앤다».** 기본값이 있으면 트리거가 「부르는 쪽이 값을 줬는지」를
        -- 구별할 수 없다 — DEFAULT 가 이미 채워 넣은 뒤라 항상 「줬다」로 보인다.
        -- 빈 채로 오면 트리거가 채우므로 NOT NULL 은 그대로 지켜진다.
        EXECUTE format('ALTER TABLE governance.%I ALTER COLUMN updated_at DROP DEFAULT', t);
        EXECUTE format('ALTER TABLE governance.%I ALTER COLUMN updated_by DROP DEFAULT', t);

        -- ① 시각·사람. **INSERT 와 UPDATE 를 나눠 건다** —
        --    UPDATE 쪽에만 `WHEN` 을 걸 수 있기 때문이다(INSERT 에는 OLD 가 없다).
        --    그 `WHEN` 이 「아무것도 안 바뀐 저장」이 수정일을 밀어 올리는 것을 막는다.
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_touch', t);
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_touch_ins', t);
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_touch_upd', t);
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE INSERT ON governance.%I'
            ' FOR EACH ROW EXECUTE FUNCTION governance.touch_updated_at()',
            t || '_touch_ins', t);
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE UPDATE ON governance.%I'
            ' FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)'
            ' EXECUTE FUNCTION governance.touch_updated_at()',
            t || '_touch_upd', t);

        -- ② 이력. AFTER 다 — 실제로 저장된 것만 남긴다.
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_log', t);
        EXECUTE format(
            'CREATE TRIGGER %I AFTER INSERT OR UPDATE OR DELETE ON governance.%I'
            ' FOR EACH ROW EXECUTE FUNCTION governance.log_change(%L)', t || '_log', t, pk);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 8. 주석
-- ══════════════════════════════════════════════════════════════════════
COMMENT ON TABLE governance.origin IS
    '이 줄이 어디서 왔나 — AGENT(문서에서 발견) · HUMAN(화면에서 등록) · IMPORT(용어집을 실어 옴). 후보와 승인된 것이 한 표에 살므로 이 구분이 승인 판단의 첫 재료다';
COMMENT ON TABLE governance.evidence IS
    '「어디서 봤나」. 제안이 아니라 «대상 자체»에 붙는다 — 승인해도 id 가 안 바뀌므로 근거가 끊기지 않는다. 셋 중 정확히 하나를 가리키고, 그것을 DB 가 집행한다';

COMMENT ON COLUMN governance.term.status IS
    'CANDIDATE | ACTIVE | INACTIVE | REJECTED. 승인은 행을 옮기는 것이 아니라 이 값이 바뀌는 것이다 — id 가 안 변하므로 근거와 이력이 그대로 이어진다. 판정은 이 컬럼을 직접 보지 않고 governance.active_* 뷰를 본다';
COMMENT ON COLUMN governance.term.origin IS
    '누가 만들었나 — AGENT 면 discovery_reason 이 필수다 (CHECK)';
COMMENT ON COLUMN governance.term.discovery_reason IS
    '에이전트가 «왜» 제안했나. 사람이 읽고 승인/무시를 판단하는 한 줄';
COMMENT ON COLUMN governance.term.confidence IS
    '에이전트의 확신. 우선순위를 매기는 값이지 판정에 쓰는 값이 아니다 — 이것으로 자동 승인하면 「사람이 승인한다」가 무너진다';
COMMENT ON COLUMN governance.term.reviewed_by IS
    '누가 검토했나. reviewed_at 과 «같이» 있거나 «같이» 없다 (CHECK) — 한쪽만 있는 이력은 이력이 아니다';
