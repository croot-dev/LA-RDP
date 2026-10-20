-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 옛 도메인(COMMON · DEFENSE)을 내린다  (2026-10-20)
-- ══════════════════════════════════════════════════════════════════════
-- 도메인 코드는 분류표 3종(`010`, IND · TEC · BFN)으로 바뀌었다. 의미 분석 이미지는
-- gov.json 의 terms[].domain_cd 가 `{축}-{코드}` 가 아니면 판 «전체»를 거부한다
-- (GovernanceInvalidError) — 옛 도메인 용어가 하나라도 ACTIVE 로 남으면 모든 Job 의
-- 의미 분석이 실패한다.
--
-- 그래서 옛 도메인은 쓰지 않기로 하고(is_enabled = false) 그 도메인의 ACTIVE 용어 ·
-- 기준을 INACTIVE 로 내린다. 새 분류의 용어는 화면에서 다시 등록한다 (2026-10-20 결정).
--
-- ── 지우지 않는다 ───────────────────────────────────────────────────
-- 행은 그대로 두고 상태만 바꾼다. 봉인된 옛 판(gov_policy_version)이 그 용어를 가리키고,
-- 바뀐 것은 변경 이력(log_change 트리거)에 남는다.
--
-- ── `migrate` 는 이 파일을 매번 다시 돌린다 ───────────────────────────
-- 그래서 이것은 한 번의 작업이 아니라 «규칙»이다: 옛 도메인에는 ACTIVE 가 없다.
-- 이미 내려간 행은 WHERE 에 걸리지 않아 다시 돌려도 아무것도 바꾸지 않는다.

SELECT set_config('ardp.actor', 'migration:011_retire_legacy_domains', true);

UPDATE ardp.gov_domain
   SET is_enabled = false
 WHERE domain_cd IN ('COMMON', 'DEFENSE')
   AND is_enabled;

UPDATE ardp.gov_rule
   SET status = 'INACTIVE'
 WHERE domain_cd IN ('COMMON', 'DEFENSE')
   AND status = 'ACTIVE';

UPDATE ardp.gov_term
   SET status = 'INACTIVE'
 WHERE domain_cd IN ('COMMON', 'DEFENSE')
   AND status = 'ACTIVE';
