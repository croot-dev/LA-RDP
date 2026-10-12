-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 판은 «용어»도 봉인한다   (2026-10-12)
-- ══════════════════════════════════════════════════════════════════════
-- ── 이 파일의 한 문장 ───────────────────────────────────────────────
-- **판정의 기준은 표현이 아니라 용어다. 용어가 판에 없으면 「판에 없는 용어 =
--   없는 용어」로 읽힌다.**
--
-- ── 007 이 놓친 것 ───────────────────────────────────────────────────
-- `007` 은 `active_rule` · `active_expression` 둘을 떴다. 용어는 그 두 행에
-- `term_nm` 으로 «붙어서만» 나왔고, 그래서 셋이 빠졌다:
--
--   ① 표현이 하나도 없는 ACTIVE 용어 — 판에 아예 없다
--   ② 용어의 정의(`description`) — 같은 이름의 다른 뜻을 가를 재료
--   ③ 상위 용어(`parent_term_id`, `006`) — 관계 추출이 기준과 맞춰 볼 계층
--
-- 받는 쪽(domain-agent)은 「이 말은 어느 표준용어인가」를 찾는다. 그 기준이
-- 표현 목록에서 거꾸로 모은 이름이면, 표현이 없는 용어는 존재하지 않는다.
--
-- ── 상위 용어가 꺼져 있으면 끊는다 ──────────────────────────────────
-- `parent_term_id` 가 INACTIVE 용어를 가리키면 판 «밖»을 가리키게 된다.
-- 받는 쪽은 그 번호를 판 안에서 찾을 수 없다. **판 안의 참조는 판 안에서
-- 닫혀야 한다** — 뷰에서 NULL 로 내린다. 마스터의 값은 그대로 둔다.
--
-- 같은 이유로 `active_rule` · `active_expression` 의 `term_id` 는 이미 닫혀
-- 있다. 둘 다 용어가 ACTIVE 인 행만 내므로, 그 `term_id` 는 전부 이 뷰에 있다.
--
-- ── 옛 판의 지문은 그대로 맞는다 ────────────────────────────────────
-- 지문 식에 `'T' || term_id || 사본` 줄이 늘었다. 옛 판은 용어 사본이 0행이라
-- 그 줄이 하나도 없고, 다시 계산해도 봉인 때 값과 같다.
-- 반대로 이 파일 뒤 첫 봉인은 내용이 같아도 새 판이 된다 — 지문에 용어가
-- 들어갔으니 «내용이 같다»의 범위가 넓어졌다.
--
-- `term_count` 는 옛 판에서 NULL 이다. 0 이 아니다 — 「용어가 0개였다」가 아니라
-- 「용어를 봉인하지 않던 때의 판」이다.
-- ══════════════════════════════════════════════════════════════════════

-- ══════════════════════════════════════════════════════════════════════
-- 1. active_term — 지금 «봉인하면» 판에 들어갈 용어
-- ══════════════════════════════════════════════════════════════════════
CREATE OR REPLACE VIEW ardp.active_term AS
    SELECT t.term_id, t.domain_cd, t.term_nm, t.description,
           CASE WHEN p.status = 'ACTIVE' THEN t.parent_term_id END AS parent_term_id
      FROM ardp.gov_term t
      LEFT JOIN ardp.gov_term p ON p.term_id = t.parent_term_id
     WHERE t.status = 'ACTIVE';

COMMENT ON VIEW ardp.active_term IS
    '지금 «봉인하면» 판에 들어갈 표준용어. ACTIVE 만. 상위 용어가 INACTIVE 면 parent_term_id 를 NULL 로 내린다 — 판 안의 참조가 판 밖을 가리키지 않게 (009). 판정은 이 뷰가 아니라 ardp.terms_of(policy_version) 를 본다';

-- ══════════════════════════════════════════════════════════════════════
-- 2. 그 판의 용어 사본
-- ══════════════════════════════════════════════════════════════════════
-- `007` 의 두 사본 표와 같은 모양 · 같은 이유 — `term_id` 에 FK 를 걸지 않는다.
-- 봉인은 대상보다 오래 산다.
CREATE TABLE IF NOT EXISTS ardp.gov_policy_term (
    policy_version text   NOT NULL REFERENCES ardp.gov_policy_version(policy_version),
    term_id        bigint NOT NULL,
    snapshot       jsonb  NOT NULL,
    PRIMARY KEY (policy_version, term_id)
);

ALTER TABLE ardp.gov_policy_version
    ADD COLUMN IF NOT EXISTS term_count integer;

DROP TRIGGER IF EXISTS gov_policy_term_sealed ON ardp.gov_policy_term;
CREATE TRIGGER gov_policy_term_sealed BEFORE UPDATE OR DELETE ON ardp.gov_policy_term
    FOR EACH STATEMENT EXECUTE FUNCTION ardp.policy_is_sealed();

-- ══════════════════════════════════════════════════════════════════════
-- 3. 봉인 — 용어까지
-- ══════════════════════════════════════════════════════════════════════
-- `007` 의 같은 함수를 대체한다. `migrate` 는 매번 전 파일을 이름순으로 돌리므로
-- `007` 이 옛 정의를 깔고 이 파일이 마지막에 덮는다.
CREATE OR REPLACE FUNCTION ardp.seal_policy(p_note text)
RETURNS text AS $fn$
DECLARE
    v      text;
    n_rule integer;
    n_expr integer;
    n_term integer;
    d      text;
    same   text;
BEGIN
    SELECT count(*) INTO n_rule FROM ardp.active_rule;
    SELECT count(*) INTO n_expr FROM ardp.active_expression;
    SELECT count(*) INTO n_term FROM ardp.active_term;

    IF n_rule = 0 THEN
        RAISE EXCEPTION '판정에 쓸 기준이 하나도 없다 — ACTIVE 인 rule 이 0건이라 봉인하지 않는다';
    END IF;

    SELECT md5(coalesce(string_agg(s, E'\n' ORDER BY s), ''))
      INTO d
      FROM (
            SELECT 'R' || rule_id || to_jsonb(r)::text AS s
              FROM ardp.active_rule r
             UNION ALL
            SELECT 'E' || expression_id || to_jsonb(e)::text
              FROM ardp.active_expression e
             UNION ALL
            SELECT 'T' || term_id || to_jsonb(t)::text
              FROM ardp.active_term t
           ) AS all_rows(s);

    SELECT policy_version INTO same
      FROM ardp.gov_policy_version
     WHERE digest = d
     ORDER BY sealed_at DESC
     LIMIT 1;
    IF same IS NOT NULL THEN
        RETURN same;
    END IF;

    SELECT format('gov-%s.%s', to_char(now(), 'YYYY-MM-DD'), 1 + count(*))
      INTO v
      FROM ardp.gov_policy_version
     WHERE sealed_at::date = now()::date;

    INSERT INTO ardp.gov_policy_version
        (policy_version, sealed_by, note, digest, rule_count, expression_count, term_count)
    VALUES (v, ardp.actor(), p_note, d, n_rule, n_expr, n_term);

    INSERT INTO ardp.gov_policy_rule (policy_version, rule_id, snapshot)
    SELECT v, r.rule_id, to_jsonb(r) FROM ardp.active_rule r;

    INSERT INTO ardp.gov_policy_expression (policy_version, expression_id, snapshot)
    SELECT v, e.expression_id, to_jsonb(e) FROM ardp.active_expression e;

    INSERT INTO ardp.gov_policy_term (policy_version, term_id, snapshot)
    SELECT v, t.term_id, to_jsonb(t) FROM ardp.active_term t;

    RETURN v;
END;
$fn$ LANGUAGE plpgsql;

-- ══════════════════════════════════════════════════════════════════════
-- 4. 판정이 읽는 자리 — 「이 판의 용어」
-- ══════════════════════════════════════════════════════════════════════
CREATE OR REPLACE FUNCTION ardp.terms_of(p_version text)
RETURNS TABLE (term_id bigint, snapshot jsonb) AS $fn$
    SELECT term_id, snapshot
      FROM ardp.gov_policy_term
     WHERE policy_version = p_version
     ORDER BY term_id;
$fn$ LANGUAGE sql STABLE;

-- ══════════════════════════════════════════════════════════════════════
-- 5. 주석
-- ══════════════════════════════════════════════════════════════════════
COMMENT ON TABLE ardp.gov_policy_term IS
    '그 판에서 판정이 «실제로 읽던» 표준용어의 사본. active_term 뷰의 출력을 통째로 뜬다 — 정의(description) · 상위 용어(parent_term_id)까지. term_id 에 FK 가 없다: 봉인은 대상보다 오래 산다 (009)';
COMMENT ON COLUMN ardp.gov_policy_version.term_count IS
    '그 판의 용어 수. 009 이전 판은 NULL — 0 이 아니라 「용어를 봉인하지 않던 때의 판」이다';
COMMENT ON FUNCTION ardp.seal_policy(text) IS
    '지금의 active_* (rule · expression · term) 를 한 판으로 봉인하고 policy_version 을 돌려준다. 「무엇을 뜨는가」를 뷰 옆 한 곳에만 적기 위해 애플리케이션이 아니라 여기 있다. ACTIVE 기준이 0건이면 봉인하지 않는다 (007 · 009)';
