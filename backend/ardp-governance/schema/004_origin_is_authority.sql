-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — origin 은 「누가」가 아니라 「어느 집단의 권위인가」 (2026-09-01)
-- ══════════════════════════════════════════════════════════════════════
-- ── 이 파일의 한 문장 ───────────────────────────────────────────────
-- **`origin` 은 이 줄을 «믿을 근거가 어느 집단에서 오는가» 를 답하고,
--   그 집단의 «어느 산출물»인지는 `source_ref` 가 답한다.**
--
-- ── 왜 어휘를 갈아 끼우나 — `003` 의 세 값은 축이 섞여 있었다 ────────
--
--     AGENT    누가 만들었나 (기계)        ← 행위자 축
--     HUMAN    누가 만들었나 (사람)        ← 행위자 축
--     IMPORT   어떻게 들어왔나 (실어 옴)   ← 경로 축
--
-- 축이 둘이면 분류가 겹친다 — 「전문가가 만든 용어집을 실어 왔다」는 셋 중
-- 어느 것으로도 읽힌다. **겹치는 분류는 값이 채워져 있어도 아무도 못 믿는다.**
--
-- 새 셋은 한 축이다 — **이 줄의 권위가 어느 집단에서 오는가.**
--
--     AGENT    기계가 문서에서 추론했다
--     EXPERT   레거시 조직 «밖»의 전문가 집단이 만들어 패치로 보냈다
--     LEGACY   레거시 조직이 가진 것이다 — 시스템이 실어 왔든 사람이 등록했든
--
-- `003` 이 「승인 판단의 첫 재료」라고 적은 것이 이 축이다. 승인자가 묻는 것은
-- 「누가 타이핑했나」가 아니라 **「이걸 얼마나 믿을 수 있나」**이고,
-- 그 답은 개인이 아니라 집단이 정한다.
--
-- ── `LEGACY` 를 「시스템」과 「사람」으로 쪼개지 «않는» 이유 ──────────
-- 레거시 용어집을 배치가 실어 왔든 레거시 조직 사람이 한 줄 넣었든
-- **권위의 출처가 같다** — 승인 판단이 달라지지 않는다. 축이 다른 것을 같은
-- 컬럼의 값으로 늘리면 그 컬럼은 두 질문에 반쯤씩 답하게 된다.
--
-- 「일괄로 들어왔나」는 `source_ref` 가 답한다 — 배치는 자기가 어느 패치에서
-- 왔는지 말하고, 손으로 넣은 줄은 말할 것이 없다(NULL).
-- **계정 이름 규칙(`svc-%`)에 기대지 않는다** — 그 규칙은 DB 가 모르고,
-- 언젠가 누가 서비스 계정을 사람 이름으로 지으면 조용히 깨진다.
--
-- ── 왜 `origin_ref` 가 아니라 `source_ref` 인가 ─────────────────────
-- **같은 논리에 다른 물리명을 만들지 않는다.** `evidence.source_ref` 가 이미
-- 「이 스키마 «밖»의 무언가를 가리키는 식별자」다 (003: 「FK 가 없다 — 파일과
-- 블록은 extractor 의 개념이고 우리 DB 에 그 표가 없다」).
--
-- 여기 넣는 값도 정확히 같은 종류다 — 패치 번호 · run_id 는 우리가 발급하지
-- 않는다. 이름을 새로 지으면 **같은 것을 두 이름으로 부르게 되고**, 다음 사람은
-- 둘이 왜 다른지 찾다가 「다른 것이겠거니」 하고 셋째 이름을 만든다.
--
-- `origin_ref` 라는 이름은 그 위에 오해까지 하나 얹는다 — `origin` 표를
-- 가리키는 FK 처럼 읽히는데, **가리키지 않는다.**
--
-- ── `source_ref` 가 «필요한» 이유 — 패치는 한 번이 아니다 ───────────
-- EXPERT 는 v1 · v2 · v3 로 반복해서 들어온다. 어느 패치에서 온 줄인지 모르면
--   · 같은 패치를 두 번 돌렸는지 확인할 수 없다
--   · 「이 용어집은 전문가 패치 2026-09 기준이다」를 말할 수 없다
--   · 되돌릴 수 없다 — 어느 줄이 그 패치 소관인지 모르므로
-- 그래서 **EXPERT 면 `source_ref` 가 필수**다 (CHECK). `AGENT` 에
-- `discovery_reason` 을 요구하는 것과 같은 모양 — **출처를 말했으면 지목까지 한다.**
--
-- `AGENT` 에는 아직 강제하지 않는다. domain-agent 가 `run_id` 를 실어 보내기
-- 시작하면 그때 같은 CHECK 를 건다. **못 채울 값을 먼저 강제하면 그 자리에
-- 가짜가 들어가고, 가짜가 들어간 컬럼은 있으나 마나다.**
--
-- ── 이력에 남는 것 ─────────────────────────────────────────────────
-- `change_log` 는 append-only 라 **이 시점 «이전» 이력의 jsonb 안에는
-- `"origin": "IMPORT"` 가 영원히 남는다.** 그때는 정말 그 값이었으므로 옳다.
-- 옛 이력을 읽을 때는 **`IMPORT` 를 `EXPERT` 로, `HUMAN` 을 `LEGACY` 로** 읽는다.
--
-- ── 왜 이 개명 «자체»는 이력에 안 남기나 ────────────────────────────
-- 개명은 «어휘 교체»이지 데이터 변경이 아니다 — 그 줄의 내용은 하나도 안 바뀐다.
-- 세 마스터의 `_log` 를 켠 채로 돌리면 **행마다 한 줄씩** 「origin 이 바뀜」이
-- 쌓이는데, 그것은 이력이 아니라 소음이다. **이 개명의 이력은 이 파일이다.**
--
-- `_touch_upd` 도 끈다. 안 끄면 수백 행의 `updated_at` 이 오늘로 밀려
-- 목록 화면(`ORDER BY updated_at DESC`)이 **전부 방금 고쳐진 것처럼** 보인다.
--
-- `origin` 코드표의 `_log` 까지 끄는 이유는 다르다 — `migrate` 는 매 실행마다
-- 모든 파일을 다시 돌리고 `003` 이 그때마다 옛 두 값을 되살린다(§5 가 다시
-- 지운다). 켜 두면 **migrate 한 번에 네 줄씩 영원히 쌓인다.**
--
-- ── 순서가 곧 정합성이다 (`003` §7 과 같은 이유) ────────────────────
-- 이 파일은 `003` «뒤에» 돈다. `003` 은 매 실행마다 `HUMAN`·`IMPORT` 를
-- 되살려 놓으므로, 지우는 것도 매 실행마다 여기서 한다.
-- ══════════════════════════════════════════════════════════════════════

-- ══════════════════════════════════════════════════════════════════════
-- 1. 개명하는 «동안»에는 이력도 수정일도 안 남긴다
-- ══════════════════════════════════════════════════════════════════════
-- `migrate()` 는 `schema/*.sql` 전부를 **한 트랜잭션**으로 돌린다 — 여기서
-- 실패하면 DISABLE 까지 통째로 롤백되므로 **트리거가 꺼진 채로 남지 않는다.**
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format('ALTER TABLE governance.%I DISABLE TRIGGER %I', t, t || '_log');
        EXECUTE format('ALTER TABLE governance.%I DISABLE TRIGGER %I', t, t || '_touch_upd');
    END LOOP;
END $do$;

ALTER TABLE governance.origin DISABLE TRIGGER origin_log;

-- ══════════════════════════════════════════════════════════════════════
-- 2. 새 어휘 — 한 축 위의 셋
-- ══════════════════════════════════════════════════════════════════════
INSERT INTO governance.origin (origin, description) VALUES
    ('EXPERT', '레거시 조직 «밖»의 전문가 집단이 만들어 패치로 보냈다 — source_ref 가 어느 패치인지 말한다 (필수)'),
    ('LEGACY', '레거시 조직이 가진 것 — 시스템이 실어 왔으면 source_ref 에 그 배치가, 사람이 화면에서 등록했으면 NULL')
ON CONFLICT (origin) DO NOTHING;

-- `AGENT` 는 이름이 그대로지만 **축이 바뀌었다.** 설명도 그 축으로 다시 쓴다 —
-- 옛 설명을 남겨 두면 셋 중 하나만 다른 질문에 답하는 표가 된다.
--
-- `WHERE description <>` 이 붙은 이유: `migrate` 는 매 실행마다 돌고, 조건이
-- 없으면 **바뀐 것이 없는데도** UPDATE 가 나가 `origin` 의 수정일을 밀어 올린다.
UPDATE governance.origin
   SET description = '기계가 문서에서 추론해 제안했다 — 근거(evidence)와 discovery_reason 이 붙는다'
 WHERE origin = 'AGENT'
   AND description IS DISTINCT FROM
       '기계가 문서에서 추론해 제안했다 — 근거(evidence)와 discovery_reason 이 붙는다';

-- ══════════════════════════════════════════════════════════════════════
-- 3. `source_ref` — 「그 집단의 «어느» 산출물인가」
-- ══════════════════════════════════════════════════════════════════════
--   AGENT   그 추론을 낸 run_id       (아직 CHECK 로 강제하지 않는다)
--   EXPERT  그 패치의 식별자·버전     **필수**
--   LEGACY  실어 온 배치. 손으로 넣었으면 NULL
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format('ALTER TABLE governance.%I ADD COLUMN IF NOT EXISTS source_ref text', t);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 4. 옛 값을 새 값으로 — 자식이 먼저다 (FK)
-- ══════════════════════════════════════════════════════════════════════
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        -- `IMPORT` 로 들어온 줄은 **어느 패치였는지 기록이 없다.** NULL 로 두면
        -- §6 의 CHECK 에 걸리고, 'unknown' 으로 두면 「모른다」가 「안 왔다」와
        -- 구별되지 않는다. **모른다는 사실 자체를 값으로 적는다** — 진짜 패치가
        -- 이 줄을 갱신하면 그때 진짜 값으로 덮인다.
        EXECUTE format($sql$
            UPDATE governance.%I
               SET origin = 'EXPERT', source_ref = coalesce(source_ref, 'pre-004')
             WHERE origin = 'IMPORT'
        $sql$, t);

        EXECUTE format($sql$
            UPDATE governance.%I SET origin = 'LEGACY' WHERE origin = 'HUMAN'
        $sql$, t);

        -- 기본값도 같이 옮긴다. **옛 값을 지우기 «전»에** 해야 한다 —
        -- 없는 값을 가리키는 DEFAULT 는 DDL 시점엔 조용하고 다음 INSERT 에서 터진다.
        --
        -- 화면에서 손으로 넣는 사람이 곧 레거시 조직 사람이므로 `LEGACY` 가 맞다.
        -- **다만 패치 적용 코드는 `origin` 을 «반드시» 명시해야 한다** —
        -- 안 주면 전문가 패치가 조용히 `LEGACY` 로 찍힌다.
        EXECUTE format(
            'ALTER TABLE governance.%I ALTER COLUMN origin SET DEFAULT ''LEGACY''', t);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 5. 옛 값을 지운다 — 드롭다운에 다섯이 뜨면 안 된다
-- ══════════════════════════════════════════════════════════════════════
-- 화면의 필터는 이 표를 읽는다 (`003` 규칙 ③). 안 쓰는 값이 남아 있으면
-- **아무도 안 고르는 선택지가 목록에 영원히 산다.**
DELETE FROM governance.origin WHERE origin IN ('HUMAN', 'IMPORT');

-- ══════════════════════════════════════════════════════════════════════
-- 6. 「출처를 말했으면 지목까지 한다」
-- ══════════════════════════════════════════════════════════════════════
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format(
            'ALTER TABLE governance.%1$I'
            ' DROP CONSTRAINT IF EXISTS %1$s_expert_names_its_source', t);
        EXECUTE format($sql$
            ALTER TABLE governance.%1$I ADD CONSTRAINT %1$s_expert_names_its_source
                CHECK (origin <> 'EXPERT' OR source_ref IS NOT NULL)
        $sql$, t);

        -- 「이 패치가 넣은 줄 전부」 — 재적용과 되돌리기가 묻는 유일한 질의.
        -- 손으로 넣은 줄(NULL)은 안 담는다: 그쪽이 다수라 부분 인덱스가 훨씬 작다.
        EXECUTE format(
            'CREATE INDEX IF NOT EXISTS %1$s_source_ref_idx'
            '     ON governance.%1$I (source_ref) WHERE source_ref IS NOT NULL', t);
    END LOOP;
END $do$;

-- ══════════════════════════════════════════════════════════════════════
-- 7. 트리거를 되살린다
-- ══════════════════════════════════════════════════════════════════════
-- **끄는 것과 켜는 것이 같은 파일에 있어야 한다.** 나뉘면 언젠가 한쪽만 돌고,
-- 그 뒤로 그 표는 조용히 이력을 안 남긴다.
DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format('ALTER TABLE governance.%I ENABLE TRIGGER %I', t, t || '_log');
        EXECUTE format('ALTER TABLE governance.%I ENABLE TRIGGER %I', t, t || '_touch_upd');
    END LOOP;
END $do$;

ALTER TABLE governance.origin ENABLE TRIGGER origin_log;

-- ══════════════════════════════════════════════════════════════════════
-- 8. 주석
-- ══════════════════════════════════════════════════════════════════════
COMMENT ON TABLE governance.origin IS
    '이 줄의 «권위가 어느 집단에서 오나» — AGENT(기계가 추론) · EXPERT(레거시 조직 밖 전문가 집단의 패치) · LEGACY(레거시 조직이 가진 것). 「누가 타이핑했나」가 아니다: 그것은 updated_by 의 일이고, 개인은 분류의 단위가 아니다 — 사람이 나가면 분류가 흔들린다';

DO $do$
DECLARE
    t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['term', 'term_expression', 'rule'] LOOP
        EXECUTE format($sql$
            COMMENT ON COLUMN governance.%I.origin IS
                '어느 집단의 권위인가 — AGENT · EXPERT · LEGACY. 승인 판단의 첫 재료다. LEGACY 를 「시스템/사람」으로 쪼개지 않는 이유: 둘은 권위의 출처가 같아 승인 판단이 안 달라진다 — 그 구분은 source_ref 가 답한다'
        $sql$, t);
        EXECUTE format($sql$
            COMMENT ON COLUMN governance.%I.source_ref IS
                '그 집단의 «어느» 산출물인가 — AGENT 면 run_id, EXPERT 면 패치 버전(필수), LEGACY 면 실어 온 배치이거나 NULL(손으로 등록). NULL 여부가 곧 「일괄로 들어왔나」다: 계정 이름 규칙에 기대지 않고 DB 가 답한다. pre-004 는 「004 이전에 들어와 어느 패치였는지 기록이 없다」는 뜻'
        $sql$, t);
    END LOOP;
END $do$;
