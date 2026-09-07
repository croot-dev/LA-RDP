-- ══════════════════════════════════════════════════════════════════════
-- 파이프라인 6단계 — 모듈을 실제 처리 단위로 나눈다 (2026-09-07)
-- ══════════════════════════════════════════════════════════════════════
--
--     1  ardp-connector     / main                 1-file   수집
--     2  ardp-extractor     / main                 1-file   파싱 · 구조 · 청크
--     3  ardp-domain-agent  / semantic_analysis    n-file   의미 분석        ← 배리어
--     4  ardp-domain-agent  / relation_extraction  n-file   관계 추출        ← 배리어
--     5  ardp-packager      / bundling             n-file   팩 봉인          ← 배리어
--     6  ardp-packager      / publishing           n-file   목적지로 발행    ← 배리어 · 목적지
--
-- 코드의 표(`stages/table.py` 의 `PIPELINE`)와 같아야 한다 — 짝이 카탈로그에 없으면
-- 첫 콜백이 다음 run 을 못 열고, Job 등록은 503 이다.
--
-- ── 무엇이 바뀌나 ──────────────────────────────────────────────────
-- `ardp-connector/deliver` 가 사라진다. 팩을 목적지로 보내는 것은 봉인한 쪽
-- (`ardp-packager/publishing`)의 일이다. 도메인 에이전트의 `main` 은 의미 분석과
-- 관계 추출로, 패키저의 `main` 은 봉인과 발행으로 갈라진다.
--
-- ── 옛 모듈을 지우지 않는 이유 ─────────────────────────────────────
-- `orc_run.module_id` 가 FK 로 가리킨다 — 과거 Job 의 run 이 그 행을 본다.
-- `is_enabled = false` 로 내리면 `Transitions.module()` 이 못 찾으므로 새 run 은
-- 안 생기고, 옛 run 의 이름 조인은 그대로 된다. 카탈로그의 «지금»은 `is_enabled` 가 말한다.
--
-- ── 새 DB 와 이미 배포된 DB 의 끝 상태가 같다 ───────────────────────
-- 001 이 옛 씨앗을 넣고 이 파일이 갈라놓는다. `ON CONFLICT (component_id, module_nm)`
-- 이라(005 의 유니크 인덱스) 두 번 돌아도 한 벌이다.

-- ── 컴포넌트 설명을 사실에 맞춘다 ─────────────────────────────────
UPDATE ardp.orc_component SET description = v.description, updated_at = now()
  FROM (VALUES
    ('ardp-connector',    '원천에 접속해 수집한다 — 커넥션 · 스캔 · 수집(main)'),
    ('ardp-extractor',    '파싱 · 구조화 · 청크(main)'),
    ('ardp-domain-agent', '의미 분석(semantic_analysis) · 관계 추출(relation_extraction)'),
    ('ardp-packager',     '팩 봉인(bundling) · 목적지로 발행(publishing)')
  ) AS v(component_nm, description)
 WHERE ardp.orc_component.component_nm = v.component_nm
   AND ardp.orc_component.description IS DISTINCT FROM v.description;

-- ── 새 모듈 넷 ─────────────────────────────────────────────────────
-- `parameters` 는 `POST /{module_nm}/execute` 의 `parameters` 스키마 «선언»이다 (001 참고).
-- 오케스트레이터는 해석하지 않고 전달만 한다 — 안에 든 것은 그 컴포넌트의 어휘다.
INSERT INTO ardp.orc_component_module (component_id, module_nm, description, parameters)
SELECT c.component_id, m.module_nm, m.description, m.parameters::jsonb
  FROM ardp.orc_component c
  JOIN (VALUES
    ('ardp-domain-agent', 'semantic_analysis', '의미 분석 — 청크를 도메인 어휘로 읽는다', '{
        "domain_code": {"type": "string", "required": true,
                      "description": "어느 도메인의 어휘로 분석할지"},
        "governance_uri": {"type": "string", "required": false,
                      "description": "판정 기준 스냅샷의 주소. 본문이 아니라 «주소»만 준다"}
     }'),
    ('ardp-domain-agent', 'relation_extraction', '관계 추출 — 의미 분석 결과에서 개체 사이의 관계를 뽑는다', '{
        "domain_code": {"type": "string", "required": true,
                      "description": "어느 도메인의 어휘로 관계를 볼지"},
        "governance_uri": {"type": "string", "required": false,
                      "description": "판정 기준 스냅샷의 주소. 본문이 아니라 «주소»만 준다"}
     }'),
    ('ardp-packager', 'bundling', '팩 봉인 — Job 의 산출물을 번들 하나로 묶는다', '{
        "pack_format": {"type": "string", "required": false, "default": "tar.gz",
                      "description": "번들 형식"}
     }'),
    ('ardp-packager', 'publishing', '발행 — 봉인한 팩을 목적지 connection 으로 보낸다', '{
        "job_connection_id": {"type": "integer", "required": true,
                      "description": "어느 목적지 사본으로 보낼지. ardp.orc_job_connection 의 PK 이고 오케스트레이터가 채운다"},
        "remote_path": {"type": "string", "required": false,
                      "description": "목적지 안의 경로. 없으면 connection 의 base_path"}
     }')
  ) AS m(component_nm, module_nm, description, parameters)
    ON m.component_nm = c.component_nm
ON CONFLICT (component_id, module_nm) DO UPDATE
   SET description = EXCLUDED.description,
       parameters  = EXCLUDED.parameters,
       is_enabled  = true;

-- ── 옛 모듈 셋을 내린다 ────────────────────────────────────────────
UPDATE ardp.orc_component_module m
   SET is_enabled  = false,
       description = m.description || ' (2026-09-07 비활성 — ' || v.successor || ' 로 갈라졌다)'
  FROM ardp.orc_component c,
       (VALUES
         ('ardp-domain-agent', 'main',    'semantic_analysis · relation_extraction'),
         ('ardp-packager',     'main',    'bundling · publishing'),
         ('ardp-connector',    'deliver', 'ardp-packager/publishing')
       ) AS v(component_nm, module_nm, successor)
 WHERE c.component_id = m.component_id
   AND c.component_nm = v.component_nm
   AND m.module_nm = v.module_nm
   AND m.is_enabled;

COMMENT ON COLUMN ardp.orc_component_module.is_enabled IS
    '«지금» 표에 있는 모듈인가. 내린 모듈은 지우지 않는다 — 과거 run 이 module_id 로 가리킨다 (008)';
