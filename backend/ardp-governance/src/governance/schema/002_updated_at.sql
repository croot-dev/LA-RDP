-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 열 표 전부에 `updated_at`, 그리고 **DB 가 채운다**
-- ══════════════════════════════════════════════════════════════════════
-- `001_init.sql` 은 `term` · `rule` 에만 `updated_at` 을 두었다. 「사람이 고치는
-- 화면이 있는 것에만」이 그 규칙이었다.
--
-- **결정이 바뀌었다 (2026-08-31) — 열 표 전부가 갖는다.**
-- 「이 줄이 마지막으로 언제 바뀌었나」는 어느 표에서나 물어볼 수 있어야 한다.
-- 코드표의 `description` 오타 하나를 고쳐도 그것은 기준의 변경이고,
-- 감사에서 「언제부터 그렇게 읽혔나」를 물으면 답할 자리가 필요하다.
--
-- ── 그런데 컬럼만 늘리면 «더 나빠진다» ──────────────────────────────
-- `001` 의 `updated_at` 은 애플리케이션이 채웠다. 그래서 psql 로 직접 UPDATE 하면
-- **조용히 낡는다.** 그 구멍을 여덟 표에 복사하는 것이 이 파일의 위험이었다.
--
-- **그래서 트리거를 같이 넣는다.** 누가 어떤 경로로 고치든 —
-- 애플리케이션이든 psql 이든 마이그레이션이든 — 시각은 DB 가 찍는다.
-- 「갱신을 빠뜨리는 실수」가 가능한 자리를 없앤 것이지, 편의가 아니다.
--
--     updated_at   **DB 가 채운다** (트리거)     — 「언제」
--     updated_by   애플리케이션이 채운다          — 「누가」. 세션이 누구인지
--                  DB 는 모른다. `term` · `rule` 에만 있다 (화면이 그 둘만 보여준다)
--
-- ── 「안 고쳐진 줄」의 값 ───────────────────────────────────────────
-- 기존 행은 `updated_at = created_at` 으로 채운다. `now()` 로 채우면
-- **한 번도 안 고친 줄이 「방금 고쳐졌다」고 말한다** — 마이그레이션이 데이터를
-- 거짓말하게 만드는 자리다.
-- ══════════════════════════════════════════════════════════════════════

-- ── 시각을 찍는 함수 ────────────────────────────────────────────────
-- `updated_by` 를 건드리지 않는 이유 — **DB 는 세션이 누구인지 모른다.**
-- `current_user` 는 접속 계정(`ardp`)이지 화면의 `admin` 이 아니다.
-- 여기서 그것을 채우면 「수정자」 칸에 전부 `ardp` 가 찍힌다.
CREATE OR REPLACE FUNCTION governance.touch_updated_at() RETURNS trigger AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION governance.touch_updated_at() IS
    'UPDATE 마다 updated_at 을 찍는다. 애플리케이션이 채우면 psql 로 고칠 때 조용히 낡는다 — 누가 어떤 경로로 고치든 시각은 DB 가 찍는다. updated_by 는 안 건드린다: DB 는 세션이 누구인지 모른다';

-- ── 열 표에 컬럼과 트리거 ───────────────────────────────────────────
-- **표 이름을 한 곳에만 적는다.** 표가 늘 때 네 군데(ADD · 백필 · NOT NULL ·
-- 트리거)를 각각 고치면 언젠가 한 군데를 빠뜨리고, 빠뜨린 표는 조용히 안 찍힌다.
--
-- 전부 `IF NOT EXISTS` · `CREATE OR REPLACE` 다 — `migrate` 는 매번 돌아도
-- 같은 결과여야 한다.
DO $$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY[
        'domain', 'expression_type', 'rule_policy', 'rule_type', 'candidate_type',
        'term', 'term_expression', 'rule', 'candidate', 'candidate_evidence'
    ] LOOP
        -- **표가 아니면 건너뛴다.** `candidate*` 셋은 `003` 이 내렸고, 그중
        -- `candidate` 는 «뷰»가 그 이름을 이어받았다 — 「있나」만 보면 뷰를 표로 알고
        -- `ALTER TABLE` 이 터진다. 지나간 마이그레이션은 «다시 돌아도» 서야 한다.
        CONTINUE WHEN NOT EXISTS (
            SELECT 1 FROM pg_tables WHERE schemaname = 'governance' AND tablename = t);

        -- ① 컬럼. `term` · `rule` 은 001 이 이미 만들었으므로 건너뛴다.
        EXECUTE format(
            'ALTER TABLE governance.%I ADD COLUMN IF NOT EXISTS updated_at timestamptz', t);

        -- ② 기존 행: 「안 고쳐졌다」를 그대로 적는다. 트리거를 아직 안 달았으므로
        --    이 UPDATE 는 시각을 덮어쓰지 않는다 — 순서가 곧 안전이다.
        EXECUTE format(
            'UPDATE governance.%I SET updated_at = created_at WHERE updated_at IS NULL', t);

        -- ③ 이제 비어 있을 수 없다.
        EXECUTE format(
            'ALTER TABLE governance.%I ALTER COLUMN updated_at SET NOT NULL', t);
        EXECUTE format(
            'ALTER TABLE governance.%I ALTER COLUMN updated_at SET DEFAULT now()', t);

        -- ④ 트리거. **`WHEN (OLD.* IS DISTINCT FROM NEW.*)`** —
        --    아무것도 안 바뀐 UPDATE 는 시각도 안 움직인다. 안 그러면
        --    「저장」만 눌러도 수정일이 오늘로 바뀌어 목록 정렬이 흔들린다.
        EXECUTE format('DROP TRIGGER IF EXISTS %I ON governance.%I', t || '_touch', t);
        EXECUTE format(
            'CREATE TRIGGER %I BEFORE UPDATE ON governance.%I'
            ' FOR EACH ROW WHEN (OLD.* IS DISTINCT FROM NEW.*)'
            ' EXECUTE FUNCTION governance.touch_updated_at()', t || '_touch', t);

        EXECUTE format(
            'COMMENT ON COLUMN governance.%I.updated_at IS %L', t,
            '이 줄이 마지막으로 바뀐 시각. **트리거가 찍는다** — 애플리케이션이'
            ' 채우면 psql 로 고칠 때 조용히 낡는다. 값이 안 바뀌는 UPDATE 는'
            ' 시각도 안 움직인다. 한 번도 안 고친 줄은 created_at 과 같다');
    END LOOP;
END $$;
