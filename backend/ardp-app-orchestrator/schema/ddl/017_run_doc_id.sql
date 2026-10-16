-- ══════════════════════════════════════════════════════════════════════
-- 017 — orc_run.doc_id, 이 run 이 다루는 문서의 신원
-- ══════════════════════════════════════════════════════════════════════
-- 문서의 신원은 계보의 뿌리인 «수집(커넥터) run_id» 다. 의미 분석 · 관계 분석 계약이
-- 이미 그 값을 `document_id` 로 쓴다 (`DC-IF-001` · `DC-IF-002`). 지금까지는 그 값을
-- 쓸 때마다 간선(`orc_run_edge`)을 커넥터까지 거슬러 올라가 계산했다 (`roots_of`).
--
-- ── 001 규칙 ②(계산되는 것은 저장하지 않는다)의 예외다 ─────────────
-- 간선으로 계산할 수 있는 값이다. 그래도 저장하는 이유는 둘이다.
--   · 패키저가 읽는다. 패키저는 오케스트레이터 표를 읽기 전용으로 직접 읽는데
--     (봉인 설계서 §3), 문서별 run 을 고르려고 재귀 질의를 들고 있으면 간선의 모양이
--     바뀔 때마다 그쪽이 깨진다. 컬럼 하나면 `GROUP BY doc_id` 로 끝난다
--   · 한 번 정해지면 바뀌지 않는다. run 을 여는 순간 앞 run 에서 물려받고, 그 뒤로
--     어떤 전이도 이 값을 고치지 않는다
--
-- ── 값 ──────────────────────────────────────────────────────────────
--   커넥터 run            자기 run_id
--   extractor · 의미 분석  자기를 연 «바로 앞 단계» run 의 doc_id (`open_next`)
--   재시도 행             이전 시도 행의 값 그대로
--   n-file run            NULL — 판 스냅샷 · 관계 분석 · 봉인 · 발행은 Job 단위다
--
-- **판 스냅샷에서는 받지 않는다.** 의미 분석 run 은 보내기 직전에 판 스냅샷을 두 번째
-- 부모 간선으로 얻는다 (`_deliver_policy`, 015). 그래서 값은 간선이 아니라 run 을 여는
-- 자리에서 앞 run 의 값으로 정하고, 백필도 커넥터에서 «아래로» 1-file run 만 따라간다.
--
-- 인덱스를 만들지 않는다. 읽는 쪽은 `job_id` 로 거른 뒤 묶을 뿐이다.

ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS doc_id uuid;

-- 기존 행 백필. 커넥터 run 에서 시작해 1-file 자식만 따라 내려간다 — n-file 인
-- 판 스냅샷은 출발점도 경유지도 아니므로 그 간선은 결과에 섞이지 않는다.
WITH RECURSIVE chain AS (
    SELECT r.run_id, r.run_id AS doc_id
      FROM ardp.orc_run r
      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
      JOIN ardp.orc_component c ON c.component_id = m.component_id
     WHERE c.component_nm = 'ardp-connector' AND m.module_nm = 'main'
    UNION
    SELECT e.child_run_id, ch.doc_id
      FROM chain ch
      JOIN ardp.orc_run_edge e ON e.parent_run_id = ch.run_id
      JOIN ardp.orc_run cr
        ON cr.run_id = e.child_run_id AND cr.attempt_seq = e.child_attempt_seq
     WHERE cr.run_type = '1-file'
)
UPDATE ardp.orc_run r
   SET doc_id = ch.doc_id
  FROM chain ch
 WHERE r.run_id = ch.run_id
   AND r.run_type = '1-file'
   AND r.doc_id IS NULL;

COMMENT ON COLUMN ardp.orc_run.doc_id IS
    '이 run 이 다루는 문서의 신원 — 계보의 뿌리인 수집(커넥터) run_id. 커넥터 run 은 자기 run_id, 뒤 1-file 단계는 자기를 연 앞 run 의 값을 물려받는다. n-file run(판 스냅샷 · 관계 분석 · 봉인 · 발행)은 NULL 이다. 간선으로 계산되지만 패키저가 읽으므로 저장한다 (001 규칙 ②의 예외, 017)';
