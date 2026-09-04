-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 판정 기준을 «봉인»한다: policy_version   (2026-09-01)
-- ══════════════════════════════════════════════════════════════════════
-- ── 이 파일의 한 문장 ───────────────────────────────────────────────
-- **마스터는 계속 바뀌고, 판정은 «바뀌지 않는 사본» 위에서 일어난다.
--   그 사본 한 벌이 `policy_version` 이다.**
--
-- ── 왜 필요한가 — 도는 job 이 흔들린다 ──────────────────────────────
-- 지금 판정 재료는 `active_rule` 뷰이고, 그 뷰는 «마스터를 직접» 본다.
-- 그래서 누가 화면에서 후보 하나를 승인하는 순간 **이미 돌고 있는 job 의
-- 다음 단계가 다른 기준으로 판정된다.** 파일 100개짜리 job 의 앞 30개와
-- 뒤 70개가 서로 다른 규칙으로 걸리고, 그 팩은 「어떤 기준으로 만들어졌나」에
-- 답할 수 없다.
--
-- 실행이 1분~1시간이고 예측 불가라는 것(CLAUDE.md 3장)이 이 문제를 크게 만든다.
-- **job 은 시작할 때 판을 하나 집어 들고, 끝날 때까지 그것만 본다.**
--
-- ── 계약은 이미 이 값을 «요구»하고 있었다 ───────────────────────────
--     Decision.policy_version      없으면 __post_init__ 이 예외를 던진다
--     PolicyBundle.policy_version  컴포넌트 간 캐시가 갈렸는지 이 값으로 안다
--     팩의 governance 구획         packager 가 이 값을 봉인해 내보낸다
--
-- 받는 쪽은 다 지어져 있는데 **내는 쪽이 없었다.** `001_init.sql` 이
-- 「정책 번들 스냅샷 … **003_ 로 온다**」고 적어 두고 오지 않았던 것이 이것이다.
--
-- ── 왜 «사본»인가 — 재구성하지 않는다 ───────────────────────────────
-- `change_log` 가 append-only 로 before/after 를 통째로 갖고 있으니 시각만
-- 적어 두고 되감아 재구성할 수도 있다. **그러지 않는다.**
--
--   > 나중에 재구성하면 그건 추정이다.  — `bundle.py` 머리말
--
-- 감사에서 「6개월 전 이 문서가 왜 대외비였나」에 추정으로 답할 수는 없다.
-- 재구성 코드에 버그가 있으면 «틀린 답을 확신 있게» 내놓는다.
--
-- 무게는 재 보고 정했다: 규칙 200 · 표현 2000 이면 판 하나가 0.31MB 이고,
-- **릴리스 300회에 0.09GB** 다. 이것은 job 수가 아니라 «릴리스 수»에 비례한다 —
-- job 마다 뜨는 것이 아니다.
--
-- ── 왜 표 셋이 아니라 뷰 둘을 뜨나 ──────────────────────────────────
-- `003` 이 「판정은 표가 아니라 `active_*` 뷰만 본다」를 못 박았다. 그러니
-- **봉인할 것은 그 뷰의 출력**이다. `rule` 표를 뜨면 `active_rule` 이 대상
-- 용어의 `status` 까지 보는 것을 놓쳐서, 재현했을 때 그때와 달라진다.
--
-- 그래서 `003` 의 그 문장은 여기서 한 단계 올라간다:
--
--     003   판정은 마스터가 아니라 active_* 뷰를 본다
--     007   판정은 active_* 도 아니라 «봉인된 판»을 본다
--           active_* 는 이제 「다음 봉인에 들어갈 후보」다
--
-- ── 왜 `sealed_at` 이지 `updated_at` 이 아닌가 ─────────────────────
-- 다른 표는 감사 컬럼이 `updated_at`·`updated_by` 둘이다. **여기는 고쳐지지
-- 않는 표**라 「마지막으로 언제 고쳤나」라는 질문 자체가 없다. 있는 사실은
-- 「언제 봉인됐나」 하나뿐이고, 그것을 `updated_at` 이라 부르면 **고칠 수 있는
-- 것처럼 읽힌다.** 이름이 그 표의 성질을 말해야 한다.
--
-- ── 이 파일이 «하지 않는» 것 ────────────────────────────────────────
-- 여기까지는 **판을 만들어 보관하는 자리**다. 「job 중간에 안 바뀐다」가 실제로
-- 성립하려면 둘이 더 있어야 하고, 둘 다 여기서 못 한다:
--
--   ① 오케스트레이터가 job 시작 시 판을 «고정»한다 — `ardp.run` 에 컬럼 하나.
--      **다른 컴포넌트의 스키마**라 여기서 손대지 않는다 (규칙 2)
--
--   ② 판정이 이 표를 읽는다. **이것은 배선이 아니라 새 설계다** —
--      지금 이 컴포넌트 «안에 규칙 모델이 둘»이고 서로 안 이어져 있다:
--
--        governance.rule    rule_type · pattern · term_id   화면이 관리하는 기준
--        bundle.py 의 YAML  when.matches · classification   판정 엔진이 쓰는 규칙
--
--      `bundle.py` 는 `governance.rule` 을 읽은 적이 없다. 그래서 이 봉인은
--      **아직 아무도 안 읽는다.** 둘을 잇는 것이 다음 결정이고, 그때까지
--      `doctor` 는 이 표를 «실패가 아니라 사실»로 보고한다. **미정.**
-- ══════════════════════════════════════════════════════════════════════

-- ══════════════════════════════════════════════════════════════════════
-- 1. policy_version — 봉인된 «판»
-- ══════════════════════════════════════════════════════════════════════
CREATE TABLE IF NOT EXISTS governance.policy_version (
    -- `gov-2026-09-01.1`. **사람이 읽고 정렬도 되는 이름**이다 —
    -- uuid 면 「어느 것이 나중 판인가」를 표를 열어야 안다.
    policy_version   text        PRIMARY KEY,

    sealed_at        timestamptz NOT NULL DEFAULT now(),
    sealed_by        text        NOT NULL,

    -- **NOT NULL.** 「무엇이 달라졌나」가 없는 판은 목록에서 구별되지 않고,
    -- 그러면 되돌릴 때 어느 판으로 갈지 아무도 못 고른다.
    note             text        NOT NULL,

    -- 이 판의 «지문». 같은 내용을 두 번 봉인하지 않기 위한 값이다 —
    -- `log_change()` 가 「값이 안 바뀐 UPDATE 는 이력에도 안 남긴다」고 한 것과
    -- 같은 규칙. 안 그러면 「저장」만 눌러도 판이 하나 는다.
    digest           text        NOT NULL,

    -- 세면 나오지만 **여기서는 저장한다.** 규칙 ②(계산되는 것은 저장 안 한다)의
    -- 근거는 「복사본이 갈린다」인데, 봉인은 append-only 라 갈릴 수가 없다.
    rule_count       integer     NOT NULL,
    expression_count integer     NOT NULL
);

CREATE INDEX IF NOT EXISTS policy_version_recent_idx
    ON governance.policy_version (sealed_at DESC);

-- ══════════════════════════════════════════════════════════════════════
-- 2. 그때 «판정이 실제로 읽던 것»의 사본
-- ══════════════════════════════════════════════════════════════════════
-- `rule_id` · `expression_id` 에 **FK 를 걸지 않는다.** `change_log` 와 같은
-- 이유다 — **봉인은 대상보다 오래 산다.** 규칙이 지워져도 그 규칙으로 내려진
-- 판정의 근거는 남아야 하고, CASCADE 로 같이 사라지면 팩이 자기 근거를 잃는다.
CREATE TABLE IF NOT EXISTS governance.policy_rule (
    policy_version text   NOT NULL REFERENCES governance.policy_version(policy_version),
    rule_id        bigint NOT NULL,
    -- `active_rule` 의 그 행 통째로. 컬럼을 골라 담으면 뷰가 컬럼을 늘릴 때
    -- 봉인이 조용히 좁아진다.
    snapshot       jsonb  NOT NULL,
    PRIMARY KEY (policy_version, rule_id)
);

CREATE TABLE IF NOT EXISTS governance.policy_expression (
    policy_version text   NOT NULL REFERENCES governance.policy_version(policy_version),
    expression_id  bigint NOT NULL,
    snapshot       jsonb  NOT NULL,
    PRIMARY KEY (policy_version, expression_id)
);

-- ══════════════════════════════════════════════════════════════════════
-- 3. 봉인은 고쳐지지 않는다
-- ══════════════════════════════════════════════════════════════════════
-- `change_log` 와 같은 장치다. **고칠 수 있는 봉인은 봉인이 아니다** —
-- 막지 않으면 언젠가 누가 「이 규칙만 살짝」 한다.
CREATE OR REPLACE FUNCTION governance.policy_is_sealed() RETURNS trigger AS $fn$
BEGIN
    RAISE EXCEPTION '봉인된 판은 고치거나 지우지 않는다 — 새 판을 봉인한다 (governance.seal_policy)';
END;
$fn$ LANGUAGE plpgsql;

DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['policy_version', 'policy_rule', 'policy_expression'] LOOP
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_sealed', t);
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON governance.%I'
            ' FOR EACH STATEMENT EXECUTE FUNCTION governance.policy_is_sealed()',
            t || '_sealed', t);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 4. 봉인 — 「무엇을 뜨는가」를 한 곳에만 적는다
-- ══════════════════════════════════════════════════════════════════════
-- 애플리케이션이 이 SELECT 를 들고 있으면, 뷰가 바뀔 때 봉인 범위가 코드와
-- 스키마 두 곳에서 따로 움직인다. **뷰 옆에 둔다.**
CREATE OR REPLACE FUNCTION governance.seal_policy(p_note text)
RETURNS text AS $fn$
DECLARE
    v      text;
    n_rule integer;
    n_expr integer;
    d      text;
    same   text;
BEGIN
    SELECT count(*) INTO n_rule FROM governance.active_rule;
    SELECT count(*) INTO n_expr FROM governance.active_expression;

    -- **빈 판은 봉인하지 않는다.** 규칙이 하나도 없는 판으로 판정하면 전부
    -- default 로 떨어지고, 그것은 「검사했다」가 아니라 「검사를 안 했다」다.
    IF n_rule = 0 THEN
        RAISE EXCEPTION '판정에 쓸 기준이 하나도 없다 — ACTIVE 인 rule 이 0건이라 봉인하지 않는다';
    END IF;

    -- 이 판의 지문. 순서를 고정해야 같은 내용이 같은 값을 낸다.
    SELECT md5(coalesce(string_agg(s, E'\n' ORDER BY s), ''))
      INTO d
      FROM (
            SELECT 'R' || rule_id || to_jsonb(r)::text AS s
              FROM governance.active_rule r
             UNION ALL
            SELECT 'E' || expression_id || to_jsonb(e)::text
              FROM governance.active_expression e
           ) AS all_rows(s);

    -- 내용이 이미 봉인된 판과 같으면 새 판을 만들지 않고 그 판을 돌려준다.
    -- 릴리스 버튼을 두 번 눌러도 판이 둘로 늘지 않는다.
    SELECT policy_version INTO same
      FROM governance.policy_version
     WHERE digest = d
     ORDER BY sealed_at DESC
     LIMIT 1;
    IF same IS NOT NULL THEN
        RETURN same;
    END IF;

    -- 이름은 날짜 + 그날의 순번. 하루에 여러 번 릴리스해도 순서가 보인다.
    SELECT format('gov-%s.%s', to_char(now(), 'YYYY-MM-DD'), 1 + count(*))
      INTO v
      FROM governance.policy_version
     WHERE sealed_at::date = now()::date;

    INSERT INTO governance.policy_version
        (policy_version, sealed_by, note, digest, rule_count, expression_count)
    VALUES (v, governance.actor(), p_note, d, n_rule, n_expr);

    INSERT INTO governance.policy_rule (policy_version, rule_id, snapshot)
    SELECT v, r.rule_id, to_jsonb(r) FROM governance.active_rule r;

    INSERT INTO governance.policy_expression (policy_version, expression_id, snapshot)
    SELECT v, e.expression_id, to_jsonb(e) FROM governance.active_expression e;

    RETURN v;
END;
$fn$ LANGUAGE plpgsql;

-- ══════════════════════════════════════════════════════════════════════
-- 5. 판정이 읽는 자리 — 「이 판의 규칙」
-- ══════════════════════════════════════════════════════════════════════
-- **`active_rule` 을 직접 읽는 길을 남겨 두면 언젠가 누가 그 길로 간다.**
-- 판정은 판 하나를 지목해서 이 함수로 묻는다.
CREATE OR REPLACE FUNCTION governance.rules_of(p_version text)
RETURNS TABLE (rule_id bigint, snapshot jsonb) AS $fn$
    SELECT rule_id, snapshot
      FROM governance.policy_rule
     WHERE policy_version = p_version
     ORDER BY rule_id;
$fn$ LANGUAGE sql STABLE;

CREATE OR REPLACE FUNCTION governance.expressions_of(p_version text)
RETURNS TABLE (expression_id bigint, snapshot jsonb) AS $fn$
    SELECT expression_id, snapshot
      FROM governance.policy_expression
     WHERE policy_version = p_version
     ORDER BY expression_id;
$fn$ LANGUAGE sql STABLE;

-- 「지금 job 을 시작하면 어느 판을 잡나」. **오케스트레이터가 job 시작 시
-- 이 값을 한 번 읽어 «고정»한다** — 매 단계 다시 읽으면 job 중간에 판이 바뀐다.
CREATE OR REPLACE FUNCTION governance.current_policy_version()
RETURNS text AS $fn$
    SELECT policy_version FROM governance.policy_version
     ORDER BY sealed_at DESC, policy_version DESC LIMIT 1;
$fn$ LANGUAGE sql STABLE;

-- ══════════════════════════════════════════════════════════════════════
-- 6. 주석
-- ══════════════════════════════════════════════════════════════════════
COMMENT ON TABLE governance.policy_version IS
    '봉인된 판정 기준의 «판». 사람이 릴리스할 때 만들어지고, job 은 시작할 때 판 하나를 잡아 끝까지 그것만 본다 — 진행 중인 job 의 앞뒤가 다른 기준으로 판정되지 않게 하는 장치다. Decision.policy_version · PolicyBundle.policy_version · 팩의 governance 구획이 가리키는 값이 이것이다. append-only 라 updated_* 가 없다: 고쳐지지 않는 표에 「마지막으로 언제 고쳤나」는 질문 자체가 없다';
COMMENT ON COLUMN governance.policy_version.digest IS
    '이 판의 내용 지문. 같은 내용이면 새 판을 만들지 않고 기존 판을 돌려준다 — 릴리스를 두 번 눌러도 판이 둘로 늘지 않는다 (log_change 가 「값이 안 바뀐 UPDATE 는 이력에도 안 남긴다」고 한 것과 같은 규칙)';
COMMENT ON COLUMN governance.policy_version.note IS
    '무엇이 달라졌나. NOT NULL — 없으면 판 목록에서 서로 구별되지 않고, 되돌릴 때 어느 판으로 갈지 고를 수 없다';

COMMENT ON TABLE governance.policy_rule IS
    '그 판에서 판정이 «실제로 읽던» 기준의 사본. active_rule 뷰의 출력을 통째로 뜬다 — 표를 뜨면 그 뷰가 대상 용어의 status 까지 보는 것을 놓친다. rule_id 에 FK 가 없다: 봉인은 대상보다 오래 산다';
COMMENT ON TABLE governance.policy_expression IS
    '그 판에서 매칭이 «실제로 읽던» 표현의 사본. policy_rule 과 같은 규칙';

COMMENT ON FUNCTION governance.seal_policy(text) IS
    '지금의 active_* 를 한 판으로 봉인하고 policy_version 을 돌려준다. 「무엇을 뜨는가」를 뷰 옆 한 곳에만 적기 위해 애플리케이션이 아니라 여기 있다. ACTIVE 기준이 0건이면 봉인하지 않는다 — 전부 default 로 떨어지는 판은 「검사했다」가 아니라 「검사를 안 했다」다';
COMMENT ON FUNCTION governance.current_policy_version() IS
    '지금 job 을 시작하면 잡을 판. 오케스트레이터가 job 시작 시 «한 번» 읽어 고정한다 — 매 단계 다시 읽으면 job 중간에 판이 바뀌어 이 구조를 둔 이유가 사라진다';

-- `003` 의 「판정은 뷰만 본다」가 여기서 한 단계 올라간 것을 뷰 주석에도 남긴다.
COMMENT ON VIEW governance.active_rule IS
    '지금 «봉인하면» 판정에 들어갈 기준. 대상 용어까지 ACTIVE 인 것만. **판정은 이 뷰를 직접 읽지 않는다**(007) — 읽으면 진행 중인 job 이 승인 한 건에 흔들린다. 판정은 governance.rules_of(policy_version) 를 본다';
COMMENT ON VIEW governance.active_expression IS
    '지금 «봉인하면» 매칭에 들어갈 표현. 매칭은 이 뷰가 아니라 governance.expressions_of(policy_version) 를 본다 (007)';
