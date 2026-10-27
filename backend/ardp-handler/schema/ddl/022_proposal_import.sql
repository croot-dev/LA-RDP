-- ══════════════════════════════════════════════════════════════════════
-- 022 — 제안 가져오기 모듈 (2026-10-27)
-- ══════════════════════════════════════════════════════════════════════
--
--     ardp-governance / proposal_import    n-file   Job 당 1건 — 파이프라인 사슬 «밖»
--
-- 의미 분석은 문서마다 제안 묶음(`candidates.json`, `ardp.governance.proposals/1`)을 자기
-- 산출물로 남긴다. 그것을 후보로 등록하는 것은 governance 이고, 다른 컴포넌트와 같은
-- 표면(execute · 콜백)으로 한다 (contracts/interface.md `GV-IF-002`). 의미 분석이 전부
-- 끝나 관계 분석의 배리어가 통과하면 오케스트레이터가 이것을 먼저 연다. 끝나면 관계
-- 분석을 연다 — 새로 만든 후보가 있으면 검수 대기(STANDBY)로 (stages/external.py).
--
-- 사슬 밖인 이유 — 판 스냅샷(015)과 같다. 문서의 앞 단계가 아니라 Job 의 조건이고,
-- 화면 칸(`stage_id`)도 없다. 표 · 컬럼은 더하지 않는다 — 카탈로그에 모듈 한 줄이다.
--
-- `input_uri` 는 의미 분석 컴포넌트의 프리픽스다. 읽을 문서는 `parameters.documents` 가 정한다.

INSERT INTO ardp.orc_component_module (component_id, module_nm, description, parameters)
SELECT c.component_id, m.module_nm, m.description, m.parameters::jsonb
  FROM ardp.orc_component c
  JOIN (VALUES
    ('ardp-governance', 'proposal_import', '제안 가져오기 — 의미 분석의 candidates.json 을 후보로 등록한다 (Job 당 1건)', '{
        "documents": {"type": "array", "required": true,
                      "description": "[{document_id, uri}] — uri 는 의미 분석 run 이 보고한 output_uri"}
     }')
  ) AS m(component_nm, module_nm, description, parameters)
    ON m.component_nm = c.component_nm
ON CONFLICT (component_id, module_nm) DO UPDATE
   SET description = EXCLUDED.description,
       parameters  = EXCLUDED.parameters,
       is_enabled  = true;
