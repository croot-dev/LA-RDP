-- ══════════════════════════════════════════════════════════════════════
-- 015 — 판 스냅샷 모듈 (2026-10-15)
-- ══════════════════════════════════════════════════════════════════════
--
--     ardp-governance / policy_snapshot    n-file   Job 당 1건 — 파이프라인 사슬 «밖»
--
-- 의미 분석은 판정 기준(gov.json)을 자기 run 의 output_uri 밑에서 읽는다
-- (contracts/interface.md `DC-IF-001`). 그 판을 만드는 것은 governance 이고, 다른
-- 컴포넌트와 같은 표면(execute · 콜백)으로 자기 run 폴더에 쓴다. Job 이 시작될 때
-- 한 번 열려 Job 의 판을 고정하고, 의미 분석 run 을 보내기 직전에 오케스트레이터가
-- 그 파일을 의미 분석 run 폴더로 복사한다 (서버 쪽 복사, stages/external.py).
--
-- 사슬 밖인 이유 — 문서 하나하나의 앞 단계가 아니라 Job 의 «조건»이다. 판정은
-- 단계가 아니다 (CLAUDE.md 거버넌스의 방향). 화면 칸(`stage_id`)도 없다.
--
-- `input_uri` 는 Job 프리픽스다. 읽는 것이 아니라 run 의 신원 재료라 Job 당 하나가 된다.

INSERT INTO ardp.orc_component_module (component_id, module_nm, description, parameters)
SELECT c.component_id, m.module_nm, m.description, m.parameters::jsonb
  FROM ardp.orc_component c
  JOIN (VALUES
    ('ardp-governance', 'policy_snapshot', '판 스냅샷 — 봉인된 판 하나를 gov.json 으로 run 폴더에 쓴다 (Job 당 1건)', '{
        "policy_version": {"type": "string", "required": false,
                      "description": "어느 판을 쓸지. 없으면 가장 최근에 봉인된 판"}
     }')
  ) AS m(component_nm, module_nm, description, parameters)
    ON m.component_nm = c.component_nm
ON CONFLICT (component_id, module_nm) DO UPDATE
   SET description = EXCLUDED.description,
       parameters  = EXCLUDED.parameters,
       is_enabled  = true;
