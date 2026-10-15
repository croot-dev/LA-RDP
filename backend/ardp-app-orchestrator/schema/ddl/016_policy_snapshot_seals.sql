-- ══════════════════════════════════════════════════════════════════════
-- 016 — 판 스냅샷은 판을 지정하지 않으면 지금의 기준을 봉인한다 (2026-10-15)
-- ══════════════════════════════════════════════════════════════════════
--
-- 015 는 「없으면 가장 최근에 봉인된 판」이라고 적었다. 봉인된 판이 하나도 없는 환경(개발서버)
-- 에서 첫 Job 이 판 없이 돌았고, 승인한 기준이 사람이 다시 봉인할 때까지 반영되지 않았다.
-- 그래서 governance 가 스냅샷마다 ACTIVE 기준을 봉인한다 — 내용이 같으면 이미 있는 판을 쓴다.
-- 카탈로그의 설명(사람과 화면이 읽는 자리)을 그 사실에 맞춘다. 적용된 015 는 고치지 않는다.

UPDATE ardp.orc_component_module m
   SET parameters = jsonb_set(m.parameters, '{policy_version,description}', to_jsonb(v.description))
  FROM ardp.orc_component c,
       (VALUES
         ('ardp-governance', 'policy_snapshot',
          '어느 판을 쓸지. 없으면 지금의 ACTIVE 기준을 봉인한 판 — 내용이 같으면 이미 있는 판')
       ) AS v(component_nm, module_nm, description)
 WHERE c.component_id = m.component_id
   AND c.component_nm = v.component_nm
   AND m.module_nm = v.module_nm
   AND m.parameters ? 'policy_version';
