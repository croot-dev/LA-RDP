-- ══════════════════════════════════════════════════════════════════════
-- 018 — 컴포넌트 이름 ardp-app-orchestrator → ardp-handler (2026-10-26)
-- ══════════════════════════════════════════════════════════════════════
--
-- 카탈로그의 이름만 바꾼다. `component_id` 는 그대로다 — 산출물 경로
-- (`/{job_id}/{component_id}/{run_id}/`)와 `run_id` 재료(`module_id`)는 숫자라서
-- 이미 쌓인 run · 산출물 · 계보는 손대지 않아도 같은 것을 가리킨다.
--
-- 이미 적용된 001 을 고치지 않고 여기서 바꾼다 — 새 DB 와 이미 배포된 DB 의
-- 끝 상태가 같다 (008 · 014 와 같은 원칙). 표 접두사 `orc_` 는 바꾸지 않는다
-- (설계 0008 §2.2 — packager 가 이 표들을 직접 읽는다).
--
-- 두 번 돌아도 결과가 같다 — 옛 이름이 없으면 0행이다.

UPDATE ardp.orc_component
   SET component_nm = 'ardp-handler',
       updated_at   = now()
 WHERE component_nm = 'ardp-app-orchestrator';
