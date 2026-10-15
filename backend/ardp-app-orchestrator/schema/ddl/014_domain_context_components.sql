-- ══════════════════════════════════════════════════════════════════════
-- 014 — 도메인 에이전트를 컴포넌트 둘로 가른다 (2026-10-15)
-- ══════════════════════════════════════════════════════════════════════
--
--     5  ardp-domain-context-semantic  / semantic_analysis   1-file   의미 분석
--     6  ardp-domain-context-relation  / relation_analysis   n-file   관계 분석   ← 새 컴포넌트
--     7  ardp-governance                                              (6 → 7)
--     8  ardp-packager                 / bundling · publishing        (7 → 8)
--
-- 의미 분석과 관계 분석은 처리량이 커서 이미지가 따로 온다. 교체 단위는 컨테이너라
-- 이미지 하나가 컴포넌트 하나가 된다. `ardp-domain-agent` 는 의미 분석 컴포넌트로
-- 이름을 바꾸고(번호 5 와 모듈 행은 그대로), 관계 분석은 새 컴포넌트가 연다.
--
-- ── 번호를 다시 매기는 이유 ────────────────────────────────────────
-- `component_id` 는 산출물 경로 한 칸(`/{job_id}/{component_id}/{run_id}/`)이라
-- 파이프라인 순서대로 읽히게 맞춘다. 001 이 넣은 governance(6) · packager(7) 를
-- 옮기고 6 을 관계 분석에 준다. 이미 적용된 001 을 고치지 않고 여기서 옮기므로
-- 새 DB 와 이미 배포된 DB 의 끝 상태가 같다 (008 과 같은 원칙).
--
-- 이미 쌓인 산출물 경로는 옮기지 않는다. 옛 Job 의 `/7/` 은 packager 가 쓴 것이고
-- run 마다 전체 주소(`output_uri`)가 저장돼 있어 동작은 깨지지 않는다.
--
-- ── 옛 모듈을 지우지 않는 이유 ─────────────────────────────────────
-- `orc_run.module_id` 가 FK 로 가리킨다 (008 과 같다). `relation_extraction` 은
-- `is_enabled = false` 로 내린다.

-- ── 번호 옮기기 — FK 를 잠시 풀고 이름으로 찾아 옮긴다 ─────────────
ALTER TABLE ardp.orc_component_module
    DROP CONSTRAINT orc_component_module_component_id_fkey;

DO $$
DECLARE
    taken text;
BEGIN
    --: 목표 번호를 «다른» 컴포넌트가 쥐고 있으면 멈춘다. 001 밖에서 컴포넌트가
    --: 늘었다는 뜻이고, 그 행을 조용히 밀어내면 그 경로의 뜻이 바뀐다.
    SELECT string_agg(component_nm || '=' || component_id, ', ') INTO taken
      FROM ardp.orc_component
     WHERE component_id IN (6, 7, 8)
       AND component_nm NOT IN ('ardp-governance', 'ardp-packager');
    IF taken IS NOT NULL THEN
        RAISE EXCEPTION '014: 옮길 번호(6·7·8)를 다른 컴포넌트가 쓰고 있다 — %', taken;
    END IF;
END $$;

--: 겹치지 않게 먼저 비켜 두었다가 제자리로 보낸다.
UPDATE ardp.orc_component_module m
   SET component_id = m.component_id + 1000
  FROM ardp.orc_component c
 WHERE c.component_id = m.component_id
   AND c.component_nm IN ('ardp-governance', 'ardp-packager');
UPDATE ardp.orc_component
   SET component_id = component_id + 1000
 WHERE component_nm IN ('ardp-governance', 'ardp-packager');

UPDATE ardp.orc_component_module m
   SET component_id = v.target
  FROM ardp.orc_component c,
       (VALUES ('ardp-governance', 7), ('ardp-packager', 8)) AS v(component_nm, target)
 WHERE c.component_id = m.component_id
   AND c.component_nm = v.component_nm;
UPDATE ardp.orc_component c
   SET component_id = v.target, updated_at = now()
  FROM (VALUES ('ardp-governance', 7), ('ardp-packager', 8)) AS v(component_nm, target)
 WHERE c.component_nm = v.component_nm;

ALTER TABLE ardp.orc_component_module
    ADD CONSTRAINT orc_component_module_component_id_fkey
    FOREIGN KEY (component_id) REFERENCES ardp.orc_component(component_id);

-- ── 의미 분석 — 이름만 바꾼다. 번호 5 · 모듈 행(module_id)은 그대로 ──
UPDATE ardp.orc_component c
   SET component_nm = v.component_nm,
       description  = v.description,
       updated_at   = now()
  FROM (VALUES
    ('ardp-domain-context-semantic', 'ardp-domain-agent',
     '의미 분석(semantic_analysis) — 문서별로 도메인 어휘를 읽는다')
  ) AS v(component_nm, old_nm, description)
 WHERE c.component_nm = v.old_nm;

-- ── 관계 분석 — 새 컴포넌트 6 ─────────────────────────────────────
INSERT INTO ardp.orc_component (component_id, component_nm, owner, description)
SELECT v.component_id, v.component_nm, v.owner, v.description
  FROM (VALUES
    ('ardp-domain-context-relation', 6, 'outsourced',
     '관계 분석(relation_analysis) — Job 의 문서들 사이 관계를 뽑는다')
  ) AS v(component_nm, component_id, owner, description);

SELECT setval('ardp.orc_component_component_id_seq',
              (SELECT max(component_id) FROM ardp.orc_component));

-- ── 모듈 ───────────────────────────────────────────────────────────
-- `documents` 는 오케스트레이터가 채운다 — 읽을 대상의 정본 목록이다. `input_uri`
-- 프리픽스 안에는 실패하거나 재시도된 run 의 흔적도 있어서 폴더만으로는 고를 수 없다.
--
-- `governance_uri` 를 뺀다. 판정 기준(gov.json)은 주소로 주지 않고 의미 분석
-- run 의 `output_uri` 바로 밑에 고정 이름으로 놓는다. 관계 분석에는 주지 않는다.
UPDATE ardp.orc_component_module m
   SET parameters = (m.parameters - 'governance_uri') || v.added::jsonb
  FROM ardp.orc_component c,
       (VALUES
         ('ardp-domain-context-semantic', 'semantic_analysis', '{
            "documents": {"type": "array", "required": true,
                          "description": "[{document_id, uri}] — document_id 는 수집 run_id, uri 는 앞 run 이 보고한 output_uri. 오케스트레이터가 채운다"}
          }')
       ) AS v(component_nm, module_nm, added)
 WHERE c.component_id = m.component_id
   AND c.component_nm = v.component_nm
   AND m.module_nm = v.module_nm;

UPDATE ardp.orc_component_module m
   SET is_enabled  = false,
       description = m.description || ' (2026-10-15 비활성 — ardp-domain-context-relation/relation_analysis 로 옮겼다)'
  FROM ardp.orc_component c
 WHERE c.component_id = m.component_id
   AND c.component_nm = 'ardp-domain-context-semantic'
   AND m.module_nm = 'relation_extraction'
   AND m.is_enabled;

INSERT INTO ardp.orc_component_module (component_id, module_nm, description, parameters)
SELECT c.component_id, m.module_nm, m.description, m.parameters::jsonb
  FROM ardp.orc_component c
  JOIN (VALUES
    ('ardp-domain-context-relation', 'relation_analysis', '관계 분석 — 의미 분석 결과에서 문서들 사이 관계를 뽑는다', '{
        "domain_code": {"type": "string", "required": true,
                      "description": "어느 도메인의 어휘로 관계를 볼지"},
        "documents": {"type": "array", "required": true,
                      "description": "[{document_id, uri}] — document_id 는 수집 run_id, uri 는 의미 분석 run 이 보고한 output_uri. 오케스트레이터가 채운다"}
     }')
  ) AS m(component_nm, module_nm, description, parameters)
    ON m.component_nm = c.component_nm
ON CONFLICT (component_id, module_nm) DO UPDATE
   SET description = EXCLUDED.description,
       parameters  = EXCLUDED.parameters,
       is_enabled  = true;
