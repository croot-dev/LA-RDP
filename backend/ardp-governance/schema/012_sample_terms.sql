-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 새 분류(IND · TEC · BFN)의 첫 판정 기준  (2026-10-20)
-- ══════════════════════════════════════════════════════════════════════
-- `011` 이 옛 도메인(COMMON · DEFENSE)의 용어 · 기준을 모두 내렸다. 그대로 두면 ACTIVE 기준이
-- 0건이라 판 스냅샷이 봉인을 거부하고(policy_not_sealable) 의미 분석은 판 없이 나간다.
-- 축마다 용어 하나와 그 기준 · 변형표현을 넣어 판이 봉인되게 한다. 개발서버에도 같은 판이
-- 서야 하므로 마이그레이션으로 싣는다.
--
--   IND-62010   컴퓨터 프로그래밍 서비스업  제안요청서     기준 1 · 표현 4
--   TEC-300802  SW솔루션                    인공지능 모델  기준 1 · 표현 7 (CODE_VALUE 4 = ENUM 값)
--   BFN-200102  정보기술개발                사업기간       기준 2 · 표현 4
--
-- ── `migrate` 는 이 파일을 매번 다시 돌린다 ───────────────────────────
-- 그래서 «없으면 넣는다»만 한다 (각 표의 유일 키: 용어 (domain_cd, term_nm) · 기준
-- (domain_cd, rule_nm) · 표현 (term_id, expression)). 있는 행은 상태도 내용도 건드리지 않는다 —
-- 화면에서 내리거나 고친 것이 배포마다 되살아나지 않는다.
-- 행은 source_ref = 'seed:012_sample_terms' 로 알아본다.

SELECT set_config('ardp.actor', 'migration:012_sample_terms', true);

INSERT INTO ardp.gov_term (domain_cd, term_nm, description, source_ref) VALUES
    ('IND-62010',  '제안요청서',    '발주기관이 사업 범위 · 요구사항 · 평가기준을 적어 제안을 요청하는 문서 (RFP)', 'seed:012_sample_terms'),
    ('TEC-300802', '인공지능 모델', '데이터로 학습해 예측 · 분류 · 생성을 수행하는 소프트웨어 모델',                'seed:012_sample_terms'),
    ('BFN-200102', '사업기간',      '사업의 시작일부터 종료일까지의 기간',                                          'seed:012_sample_terms')
ON CONFLICT (domain_cd, term_nm) DO NOTHING;

INSERT INTO ardp.gov_rule (domain_cd, rule_nm, rule_policy, rule_type, term_id, pattern, description, source_ref)
SELECT t.domain_cd, r.rule_nm, r.rule_policy, r.rule_type, t.term_id, r.pattern, r.description, 'seed:012_sample_terms'
  FROM (VALUES
    ('IND-62010',  '제안요청서',    '제안요청서 사업명 필수', 'QUALITY',  'REQUIRED', NULL,
     '제안요청서에는 사업명이 있어야 한다'),
    ('TEC-300802', '인공지능 모델', '인공지능 모델 유형',     'STANDARD', 'ENUM',     '분류|회귀|생성|추천',
     '모델 유형은 분류 · 회귀 · 생성 · 추천 중 하나'),
    ('BFN-200102', '사업기간',      '사업기간 형식',          'STANDARD', 'FORMAT',   '^\d{4}\.\d{2}\.\d{2} ~ \d{4}\.\d{2}\.\d{2}$',
     '사업기간은 YYYY.MM.DD ~ YYYY.MM.DD'),
    ('BFN-200102', '사업기간',      '사업기간 필수',          'QUALITY',  'REQUIRED', NULL,
     '사업 문서에는 사업기간이 있어야 한다')
  ) AS r(domain_cd, term_nm, rule_nm, rule_policy, rule_type, pattern, description)
  JOIN ardp.gov_term t ON t.domain_cd = r.domain_cd AND t.term_nm = r.term_nm
ON CONFLICT (domain_cd, rule_nm) DO NOTHING;

INSERT INTO ardp.gov_term_expression (term_id, expression, expression_type, source_ref)
SELECT t.term_id, e.expression, e.expression_type, 'seed:012_sample_terms'
  FROM (VALUES
    ('IND-62010',  '제안요청서',    'RFP',                  'ABBREVIATION'),
    ('IND-62010',  '제안요청서',    'Request for Proposal', 'ENGLISH_NM'),
    ('IND-62010',  '제안요청서',    '제안 요청서',          'SYNONYM'),
    ('IND-62010',  '제안요청서',    'RFP_DOC',              'FIELD_NAME'),
    ('TEC-300802', '인공지능 모델', 'AI 모델',              'SYNONYM'),
    ('TEC-300802', '인공지능 모델', 'AI Model',             'ENGLISH_NM'),
    ('TEC-300802', '인공지능 모델', 'AI_MODEL_TYPE',        'FIELD_NAME'),
    ('TEC-300802', '인공지능 모델', '분류',                 'CODE_VALUE'),
    ('TEC-300802', '인공지능 모델', '회귀',                 'CODE_VALUE'),
    ('TEC-300802', '인공지능 모델', '생성',                 'CODE_VALUE'),
    ('TEC-300802', '인공지능 모델', '추천',                 'CODE_VALUE'),
    ('BFN-200102', '사업기간',      '과업기간',             'SYNONYM'),
    ('BFN-200102', '사업기간',      '수행기간',             'SYNONYM'),
    ('BFN-200102', '사업기간',      'Project Period',       'ENGLISH_NM'),
    ('BFN-200102', '사업기간',      'PRJ_PERIOD',           'FIELD_NAME')
  ) AS e(domain_cd, term_nm, expression, expression_type)
  JOIN ardp.gov_term t ON t.domain_cd = e.domain_cd AND t.term_nm = e.term_nm
ON CONFLICT (term_id, expression) DO NOTHING;
