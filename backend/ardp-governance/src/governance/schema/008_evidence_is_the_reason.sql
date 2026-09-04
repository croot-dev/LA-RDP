-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 제안의 «이유»는 evidence 가 관리한다  (2026-09-02)
-- ══════════════════════════════════════════════════════════════════════
-- ── 이 파일의 한 문장 ───────────────────────────────────────────────
-- **AGENT 는 `term`·`term_expression`·`rule` 에 새것을 «제안»하고,
--   그 제안의 «이유»는 `evidence` 가 갖는다. `ref_type` 은 그 이유의 종류다.**
--
-- ── 축이 둘이고, 성질이 다르다 ──────────────────────────────────────
--
--     대상   어느 제안의 근거인가          term · expression · rule
--            → **안 느는 축.** 거버넌스 마스터는 셋뿐이고 넷째가 생길 일이 없다
--            → 컬럼 셋 + 진짜 FK + exclusive arc. 없는 번호를 못 가리킨다
--
--     이유   어떤 «종류»의 이유인가        doc · block · section · page · chunk
--            → **느는 축.** table · figure · footnote … 계속 는다
--            → `ref_type` · `ref_id`. 늘어도 코드표에 INSERT 한 줄, 표는 그대로
--
-- 옛 판(`003`)은 이유를 `source_ref` · `block_ref` · `page_no` **세 컬럼**으로
-- 적었다. 종류가 하나 늘 때마다 `ALTER TABLE` 이었고, 그 칸들은 대부분의 행에서
-- NULL 이었다. **느는 축을 가로로 놓은 것이 잘못이었다.**
--
-- 반대로 대상까지 세로로 내리면 FK 를 잃는다 — 「없는 `term_id` 를 가리키는
-- 근거」가 저장된다. 안 느는 축을 세로로 놓을 이유가 없다.
--
-- ── `ref_type` ↔ `ref_id` — 이 스키마가 세 번째 쓰는 짝 ────────────
--
--     rule_type ↔ rule.pattern        FORMAT 이면 정규식이다        (001)
--     run_type  ↔ run.input_uri       1-file 이면 파일 하나다       (오케스트레이터)
--     ref_type  ↔ evidence.ref_id     block 이면 블록 식별자다      (여기)
--
-- ── `run_id` — 「어느 실행이 이 이유를 냈나」 ───────────────────────
-- **FK 를 걸지 않는다.** `ardp.run` 은 오케스트레이터의 표이고 컴포넌트는
-- 서로의 표를 참조하지 않는다 (CLAUDE.md 규칙 2).
--
-- ── `discovery_reason` · `confidence` 가 마스터에서 내려온다 ────────
-- 이유는 대상이 아니라 «근거»에 붙는다 — 근거가 다섯이면 이유도 다섯인데
-- 마스터의 한 칸이 그것을 못 받았다. 마스터 셋에서 두 컬럼씩, 여섯 칸이 빠진다.
--
-- ── 그래서 CHECK 하나가 «강해진다» ─────────────────────────────────
-- `003` 은 `CHECK (origin <> 'AGENT' OR discovery_reason IS NOT NULL)` 로
-- **이유 문자열이 채워졌는지**만 봤다 — 「봤다」고 적어 놓고 근거는 없어도
-- 통과했다. 이제는 **evidence 행이 실제로 있어야** 한다. 자식 표의 존재를
-- 요구하는 것이라 CHECK 로는 못 하고 **deferrable constraint trigger** 로
-- 내려간다 — 마스터를 먼저 넣고 이유를 뒤에 넣는 순서가 자연스럽기 때문이다.
--
-- 장치는 내려갔지만 **묻는 것이 「이유를 적었나」에서 「근거가 있나」로 올라갔다.**
-- ══════════════════════════════════════════════════════════════════════

-- ══════════════════════════════════════════════════════════════════════
-- 1. ref_type — «이유의 종류»
-- ══════════════════════════════════════════════════════════════════════
-- 값은 는다. **늘리는 방법이 여기 INSERT 한 줄**이다 (규칙 ③).
CREATE TABLE IF NOT EXISTS governance.ref_type (
    ref_type     text PRIMARY KEY,
    description  text NOT NULL
);

INSERT INTO governance.ref_type (ref_type, description) VALUES
    ('doc',     '문서 하나에서 봤다 — ref_id 는 «완전한 URI» 다 (s3://…). 조립해야 아는 위치는 과거 행이 어디였는지 잃는다'),
    ('block',   '문서 안의 블록에서 봤다 — extractor 가 쪼갠 단위'),
    ('section', '문서 안의 절에서 봤다'),
    ('page',    '몇 쪽에서 봤다 — ref_id 에 쪽 번호'),
    ('chunk',   '임베딩 단위 청크에서 봤다')
ON CONFLICT (ref_type) DO NOTHING;

--: **`term`·`expression`·`rule` 은 여기 «없다».** 그것은 이유의 종류가 아니라
--: 제안의 «대상»이고, evidence 의 세 FK 컬럼이 답한다. 한때 값으로 넣었던 그
--: 세 값은 **§3 ⓑ 가 evidence 를 옮긴 «뒤»에** 지운다 — 먼저 지우면 아직 그
--: 값을 쓰는 행이 남아 있어 FK 가 막는다.

COMMENT ON TABLE governance.ref_type IS
    '**이유의 종류** — 문서에서 봤나 · 블록에서 봤나 · 절에서 봤나. evidence.ref_id 를 읽는 법을 이것이 정한다 (rule_type 이 rule.pattern 을, run_type 이 input_uri 를 정하는 것과 같다). 종류가 늘어도 컬럼이 아니라 이 표에 INSERT 한 줄이다. **제안의 «대상»(term·expression·rule)은 여기 없다** — 그것은 이유가 아니라 대상이고, evidence 의 세 FK 가 답한다';

-- ══════════════════════════════════════════════════════════════════════
-- 2. 옛 뷰를 먼저 내린다
-- ══════════════════════════════════════════════════════════════════════
-- `candidate` 가 마스터의 `discovery_reason`·`confidence` 를 물고 있으면 그
-- 컬럼을 못 지운다. 새 정의는 §6 에서 다시 만든다 — **뷰는 자기가 읽는 것보다 뒤에.**
DROP VIEW IF EXISTS governance.candidate CASCADE;

-- ══════════════════════════════════════════════════════════════════════
-- 3. 옛 판의 evidence 를 새 모양으로
-- ══════════════════════════════════════════════════════════════════════
-- 새 DB 는 `003` 이 이미 새 모양으로 만들었으므로 여기는 **옛 DB 만** 손댄다.
-- 두 가지 옛 모양이 있다:
--
--   ⓐ `003` 원본  — 대상 FK 는 있고, 이유가 source_ref·block_ref·page_no 세 컬럼
--   ⓑ 중간 판     — 전부 세로. `ref_type` 에 term/expression/rule 이 값으로 있고
--                    `parent_evidence_id` 로 묶여 있었다
ALTER TABLE governance.evidence
    ADD COLUMN IF NOT EXISTS term_id        bigint,
    ADD COLUMN IF NOT EXISTS expression_id  bigint,
    ADD COLUMN IF NOT EXISTS rule_id        bigint,
    ADD COLUMN IF NOT EXISTS run_id         uuid,
    ADD COLUMN IF NOT EXISTS ref_type       text,
    ADD COLUMN IF NOT EXISTS ref_id         text,
    ADD COLUMN IF NOT EXISTS ref_reason     text,
    ADD COLUMN IF NOT EXISTS ref_confidence numeric(4,3);

-- 이관하는 동안에는 「셋 중 하나」가 깨진 상태를 지나므로 잠시 내린다.
ALTER TABLE governance.evidence
    DROP CONSTRAINT IF EXISTS evidence_points_at_exactly_one;

-- ── ⓐ 세 컬럼짜리 이유를 «행»으로 편다 ──────────────────────────────
-- 한 행에 「어느 파일 · 어느 블록 · 몇 쪽」이 같이 있었다. 그대로 옮기면 셋 중
-- 하나만 남기고 버려야 하므로 **버리지 않고 편다** — 각각이 하나의 이유가 된다.
DO $do$
DECLARE
    old record;
    r   record;
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema='governance' AND table_name='evidence' AND column_name='block_ref'
    ) THEN
        RETURN;
    END IF;

    FOR old IN EXECUTE $q$
        SELECT e.evidence_id, e.term_id, e.expression_id, e.rule_id,
               e.source_ref, e.block_ref, e.page_no, e.updated_by,
               coalesce(t.discovery_reason, x.discovery_reason, u.discovery_reason) AS why,
               coalesce(t.confidence,       x.confidence,       u.confidence)       AS conf
          FROM governance.evidence e
          LEFT JOIN governance.term            t ON t.term_id       = e.term_id
          LEFT JOIN governance.term_expression x ON x.expression_id = e.expression_id
          LEFT JOIN governance.rule            u ON u.rule_id       = e.rule_id
         WHERE e.ref_type IS NULL
    $q$ LOOP
        FOR r IN
            SELECT v.ref_type, v.ref_id FROM (VALUES
                ('doc',   old.source_ref),
                ('block', old.block_ref),
                ('page',  old.page_no::text)
            ) AS v(ref_type, ref_id) WHERE v.ref_id IS NOT NULL
        LOOP
            INSERT INTO governance.evidence
                (term_id, expression_id, rule_id, ref_type, ref_id,
                 ref_reason, ref_confidence, updated_by)
            VALUES (old.term_id, old.expression_id, old.rule_id, r.ref_type, r.ref_id,
                    old.why, old.conf, old.updated_by);
        END LOOP;
        DELETE FROM governance.evidence WHERE evidence_id = old.evidence_id;
    END LOOP;
END $do$;

-- ── ⓑ 세로로 내려갔던 대상을 컬럼으로 되올린다 ──────────────────────
-- 중간 판에서는 대상이 `ref_type='term'` 같은 «뿌리 행»이었고 위치 행이
-- `parent_evidence_id` 로 그것을 가리켰다. 뿌리가 갖고 있던 대상·이유·확신을
-- 위치 행으로 내리고, 뿌리는 지운다 — 대상은 이제 컬럼이 답한다.
DO $do$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
         WHERE table_schema='governance' AND table_name='evidence'
           AND column_name='parent_evidence_id'
    ) THEN
        RETURN;
    END IF;

    EXECUTE $q$
        UPDATE governance.evidence child
           SET term_id        = CASE WHEN root.ref_type = 'term'       THEN root.ref_id::bigint END,
               expression_id  = CASE WHEN root.ref_type = 'expression' THEN root.ref_id::bigint END,
               rule_id        = CASE WHEN root.ref_type = 'rule'       THEN root.ref_id::bigint END,
               ref_reason     = coalesce(child.ref_reason, root.ref_reason),
               ref_confidence = coalesce(child.ref_confidence, root.ref_confidence)
          FROM governance.evidence root
         WHERE child.parent_evidence_id = root.evidence_id
    $q$;

    --: 뿌리 행은 이제 할 일이 없다. 자식이 먼저 끊긴 상태여야 지워진다.
    EXECUTE $q$
        DELETE FROM governance.evidence
         WHERE ref_type IN ('term', 'expression', 'rule')
    $q$;
END $do$;

-- ── 이제 옛 세 값을 코드표에서 지운다 ──────────────────────────────
-- 위 ⓑ 가 그 값을 쓰던 행을 다 옮긴 뒤라야 FK 가 안 막는다.
DELETE FROM governance.ref_type WHERE ref_type IN ('term', 'expression', 'rule');

-- ── 옛 컬럼을 걷어낸다 ──────────────────────────────────────────────
ALTER TABLE governance.evidence
    DROP COLUMN IF EXISTS source_ref,
    DROP COLUMN IF EXISTS block_ref,
    DROP COLUMN IF EXISTS page_no,
    DROP COLUMN IF EXISTS context,
    DROP COLUMN IF EXISTS parent_evidence_id;

-- ── 대상도 이유도 비어 있을 수 없다 ─────────────────────────────────
DELETE FROM governance.evidence
 WHERE ref_type IS NULL OR ref_id IS NULL
    OR num_nonnulls(term_id, expression_id, rule_id) <> 1;

ALTER TABLE governance.evidence ALTER COLUMN ref_type SET NOT NULL;
ALTER TABLE governance.evidence ALTER COLUMN ref_id   SET NOT NULL;

ALTER TABLE governance.evidence DROP CONSTRAINT IF EXISTS evidence_ref_type_fkey;
ALTER TABLE governance.evidence ADD CONSTRAINT evidence_ref_type_fkey
    FOREIGN KEY (ref_type) REFERENCES governance.ref_type(ref_type);

-- `003` 이 매 실행마다 다시 걸지만, 옛 DB 에서는 위 이관이 끝난 «뒤»에야
-- 성립하므로 여기서 한 번 더 건다.
ALTER TABLE governance.evidence DROP CONSTRAINT IF EXISTS evidence_points_at_exactly_one;
ALTER TABLE governance.evidence ADD CONSTRAINT evidence_points_at_exactly_one
    CHECK (num_nonnulls(term_id, expression_id, rule_id) = 1);

DO $do$
DECLARE
    fk record;
BEGIN
    FOR fk IN SELECT * FROM (VALUES
        ('term_id',       'term',            'term_id'),
        ('expression_id', 'term_expression', 'expression_id'),
        ('rule_id',       'rule',            'rule_id')
    ) AS v(col, tbl, pk) LOOP
        EXECUTE format(
            'ALTER TABLE governance.evidence DROP CONSTRAINT IF EXISTS %I',
            'evidence_' || fk.col || '_fkey');
        EXECUTE format(
            'ALTER TABLE governance.evidence ADD CONSTRAINT %I FOREIGN KEY (%I)'
            ' REFERENCES governance.%I(%I) ON DELETE CASCADE',
            'evidence_' || fk.col || '_fkey', fk.col, fk.tbl, fk.pk);
    END LOOP;
END $do$;

-- 「이 제안의 이유 전부」 — 화면과 위 트리거가 묻는 질의.
CREATE INDEX IF NOT EXISTS evidence_term_idx ON governance.evidence (term_id)
    WHERE term_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS evidence_expression_idx ON governance.evidence (expression_id)
    WHERE expression_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS evidence_rule_idx ON governance.evidence (rule_id)
    WHERE rule_id IS NOT NULL;

-- 「이 run 이 낸 이유 전부」 — 실행 하나를 되짚을 때.
CREATE INDEX IF NOT EXISTS evidence_run_idx
    ON governance.evidence (run_id) WHERE run_id IS NOT NULL;

-- ── 컬럼 순서를 맞춘다 — 표를 다시 만드는 수밖에 없다 ───────────────
-- `ALTER TABLE ADD COLUMN` 은 언제나 **맨 뒤**에 붙는다. 그래서 옛 DB 는
-- 날짜가 내용보다 앞에 서고, Postgres 에는 컬럼을 옮기는 명령이 없다.
-- 판단 기준은 「`updated_at` 이 `ref_id` 보다 앞이냐」 하나다.
DO $do$
DECLARE
    ord_updated integer;
    ord_ref     integer;
BEGIN
    --: 기준은 둘이다 — 대상(`term_id`)이 맨 앞에 있나, 날짜가 맨 뒤에 있나.
    --: 옛 DB 는 `ALTER ... ADD COLUMN` 이 붙인 순서라 둘 다 어긋나 있다.
    SELECT ordinal_position INTO ord_updated FROM information_schema.columns
     WHERE table_schema='governance' AND table_name='evidence' AND column_name='updated_at';
    SELECT ordinal_position INTO ord_ref FROM information_schema.columns
     WHERE table_schema='governance' AND table_name='evidence' AND column_name='term_id';
    IF ord_updated IS NULL OR ord_ref IS NULL OR ord_updated > ord_ref THEN
        RETURN;   --: 이미 맞다 — 대상이 날짜보다 앞이다
    END IF;

    CREATE TABLE governance.evidence_reordered (
        evidence_id    bigserial   PRIMARY KEY,
        term_id        bigint,
        expression_id  bigint,
        rule_id        bigint,
        run_id         uuid,
        ref_type       text        NOT NULL,
        ref_id         text        NOT NULL,
        ref_reason     text,
        ref_confidence numeric(4,3),
        updated_at     timestamptz NOT NULL DEFAULT now(),
        updated_by     text        NOT NULL DEFAULT 'system'
    );
    INSERT INTO governance.evidence_reordered
        (evidence_id, term_id, expression_id, rule_id, run_id,
         ref_type, ref_id, ref_reason, ref_confidence, updated_at, updated_by)
    SELECT evidence_id, term_id, expression_id, rule_id, run_id,
           ref_type, ref_id, ref_reason, ref_confidence, updated_at, updated_by
      FROM governance.evidence;
    PERFORM setval('governance.evidence_reordered_evidence_id_seq',
                   greatest(coalesce((SELECT max(evidence_id) FROM governance.evidence), 1), 1));

    DROP TABLE governance.evidence CASCADE;
    ALTER TABLE governance.evidence_reordered RENAME TO evidence;
    ALTER SEQUENCE governance.evidence_reordered_evidence_id_seq
        RENAME TO evidence_evidence_id_seq;

    ALTER TABLE governance.evidence ADD CONSTRAINT evidence_points_at_exactly_one
        CHECK (num_nonnulls(term_id, expression_id, rule_id) = 1);
    ALTER TABLE governance.evidence ADD CONSTRAINT evidence_ref_type_fkey
        FOREIGN KEY (ref_type) REFERENCES governance.ref_type(ref_type);
    ALTER TABLE governance.evidence ADD CONSTRAINT evidence_term_id_fkey
        FOREIGN KEY (term_id) REFERENCES governance.term(term_id) ON DELETE CASCADE;
    ALTER TABLE governance.evidence ADD CONSTRAINT evidence_expression_id_fkey
        FOREIGN KEY (expression_id) REFERENCES governance.term_expression(expression_id) ON DELETE CASCADE;
    ALTER TABLE governance.evidence ADD CONSTRAINT evidence_rule_id_fkey
        FOREIGN KEY (rule_id) REFERENCES governance.rule(rule_id) ON DELETE CASCADE;
    CREATE INDEX evidence_term_idx       ON governance.evidence (term_id)       WHERE term_id IS NOT NULL;
    CREATE INDEX evidence_expression_idx ON governance.evidence (expression_id) WHERE expression_id IS NOT NULL;
    CREATE INDEX evidence_rule_idx       ON governance.evidence (rule_id)       WHERE rule_id IS NOT NULL;
    CREATE INDEX evidence_run_idx        ON governance.evidence (run_id)        WHERE run_id IS NOT NULL;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 4. 이유와 확신이 마스터에서 내려간다
-- ══════════════════════════════════════════════════════════════════════
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format(
            'ALTER TABLE governance.%1$I DROP CONSTRAINT IF EXISTS %1$s_agent_says_why', t);
        EXECUTE format('ALTER TABLE governance.%I DROP COLUMN IF EXISTS discovery_reason', t);
        EXECUTE format('ALTER TABLE governance.%I DROP COLUMN IF EXISTS confidence', t);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 5. 「기계가 제안했으면 이유가 있어야 한다」
-- ══════════════════════════════════════════════════════════════════════
CREATE OR REPLACE FUNCTION governance.agent_needs_evidence() RETURNS trigger AS $fn$
DECLARE
    id_col text := TG_ARGV[0];
    n      integer;
BEGIN
    IF NEW.origin <> 'AGENT' THEN
        RETURN NULL;
    END IF;
    EXECUTE format('SELECT count(*) FROM governance.evidence WHERE %I = $1', id_col)
      INTO n USING (to_jsonb(NEW) ->> id_col)::bigint;

    IF n = 0 THEN
        RAISE EXCEPTION
            '기계가 제안한 줄에는 이유가 있어야 한다 — evidence 에 %.% = % 가 없다',
            TG_TABLE_NAME, id_col, to_jsonb(NEW) ->> id_col;
    END IF;
    RETURN NULL;
END;
$fn$ LANGUAGE plpgsql;

COMMENT ON FUNCTION governance.agent_needs_evidence() IS
    'AGENT 가 제안한 줄을 가리키는 evidence 행이 하나도 없으면 커밋을 막는다. 003 의 agent_says_why(이유 «문자열»이 채워졌나)를 대신한다 — 묻는 것이 「이유를 적었나」에서 「이유가 있나」로 올라갔다. DEFERRABLE 인 이유: 마스터를 먼저 넣고 이유를 뒤에 넣는 순서가 자연스럽다';

DO $do$
DECLARE
    pair text;
    t    text;
    pk   text;
BEGIN
    FOREACH pair IN ARRAY ARRAY[
        'term:term_id', 'term_expression:expression_id', 'rule:rule_id'
    ] LOOP
        t  := split_part(pair, ':', 1);
        pk := split_part(pair, ':', 2);
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_agent_evidence', t);
        EXECUTE format(
            'CREATE CONSTRAINT TRIGGER %I AFTER INSERT OR UPDATE ON governance.%I'
            ' DEFERRABLE INITIALLY DEFERRED'
            ' FOR EACH ROW EXECUTE FUNCTION governance.agent_needs_evidence(%L)',
            t || '_agent_evidence', t, pk);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 6. candidate 뷰 — `003` 에서 옮겨 왔다
-- ══════════════════════════════════════════════════════════════════════
-- **여기 있는 이유**: 이 뷰가 `evidence.ref_confidence` 를 세는데 그 컬럼을
-- 만드는 것이 이 파일이다. 뷰는 자기가 읽는 것보다 뒤에 온다.
DROP VIEW IF EXISTS governance.candidate CASCADE;
CREATE VIEW governance.candidate AS
    SELECT 'TERM'::text  AS candidate_type,
           t.term_id     AS subject_id,
           t.domain_cd,
           t.term_nm     AS discovered_text,
           t.description AS proposal_detail,
           NULL::bigint  AS target_term_id,
           t.origin,
           --: 「왜 그렇게 봤나」와 「얼마나 확신하나」는 대상이 아니라 «이유»에
           --: 붙는다 (`008`). 목록은 **세어서** 낸다 — 저장하면 이유가 하나 늘
           --: 때마다 갈린다 (규칙 ②). 이유 자체는 대상을 열어 evidence 를 본다.
           (SELECT count(*) FROM governance.evidence ev WHERE ev.term_id = t.term_id)
                         AS evidence_count,
           (SELECT max(ev.ref_confidence) FROM governance.evidence ev
             WHERE ev.term_id = t.term_id)
                         AS confidence,
           t.status,
           t.review_comment, t.reviewed_by, t.reviewed_at, t.updated_at
      FROM governance.term t
     WHERE t.status = 'CANDIDATE' OR t.reviewed_at IS NOT NULL

    UNION ALL

    SELECT 'EXPRESSION', e.expression_id, t.domain_cd, e.expression,
           e.expression_type, e.term_id,
           e.origin,
           (SELECT count(*) FROM governance.evidence ev
             WHERE ev.expression_id = e.expression_id),
           (SELECT max(ev.ref_confidence) FROM governance.evidence ev
             WHERE ev.expression_id = e.expression_id),
           e.status,
           e.review_comment, e.reviewed_by, e.reviewed_at, e.updated_at
      FROM governance.term_expression e
      JOIN governance.term t ON t.term_id = e.term_id
     WHERE e.status = 'CANDIDATE' OR e.reviewed_at IS NOT NULL

    UNION ALL

    SELECT 'RULE', r.rule_id, r.domain_cd, r.rule_nm, r.pattern, r.term_id,
           r.origin,
           (SELECT count(*) FROM governance.evidence ev WHERE ev.rule_id = r.rule_id),
           (SELECT max(ev.ref_confidence) FROM governance.evidence ev
             WHERE ev.rule_id = r.rule_id),
           r.status,
           r.review_comment, r.reviewed_by, r.reviewed_at, r.updated_at
      FROM governance.rule r
     WHERE r.status = 'CANDIDATE' OR r.reviewed_at IS NOT NULL;

COMMENT ON VIEW governance.candidate IS
    '「Candidate 검토」 화면이 보는 것. 표가 아니라 «세 마스터의 한 상태»다 — 승인은 행을 옮기는 것이 아니라 status 가 바뀌는 것이라, 승인 뒤에도 id·이유·이력이 그대로 이어진다. 어휘는 status 하나뿐이다. 이유 수와 확신은 evidence 를 세어서 낸다 (008)';

-- ══════════════════════════════════════════════════════════════════════
-- 7. 주석
-- ══════════════════════════════════════════════════════════════════════
COMMENT ON TABLE governance.evidence IS
    'AGENT 가 제안한 것의 «이유». 대상(term·expression·rule)은 셋 중 하나를 가리키는 진짜 FK 다 — 안 느는 축이므로 컬럼이고, 없는 번호를 가리키면 저장이 안 된다. 이유의 «종류»는 ref_type 이 말하므로 종류가 늘어도 컬럼이 아니라 행이 는다 (008)';
COMMENT ON COLUMN governance.evidence.run_id IS
    '이 이유를 낸 실행. FK 가 없다 — ardp.run 은 오케스트레이터의 표이고 컴포넌트는 서로의 표를 참조하지 않는다 (규칙 2)';
COMMENT ON COLUMN governance.evidence.ref_type IS
    '**이유의 종류** — doc · block · section · page · chunk. ref_id 를 읽는 법을 이것이 정한다 (rule_type ↔ pattern 과 같은 짝). 종류가 늘면 governance.ref_type 에 INSERT 한 줄이고 표는 안 바뀐다';
COMMENT ON COLUMN governance.evidence.ref_id IS
    '그 종류의 신원. doc 이면 «완전한 URI» 다 — 버킷·호스트를 조립하면 과거 행이 어디였는지 알 수 없다 (오케스트레이터 uri.py 와 같은 규칙)';
COMMENT ON COLUMN governance.evidence.ref_reason IS
    '왜 이것이 이유가 되나. 마스터의 discovery_reason 이 여기로 내려왔다 — 이유는 대상이 아니라 근거에 붙는다: 근거가 다섯이면 이유도 다섯인데 마스터의 한 칸은 그것을 못 받는다';
COMMENT ON COLUMN governance.evidence.ref_confidence IS
    '이 «이유 하나»의 확신. 대상 전체의 확신은 세어서 낸다 — 저장하면 이유가 하나 늘 때마다 갈린다 (규칙 ②)';
