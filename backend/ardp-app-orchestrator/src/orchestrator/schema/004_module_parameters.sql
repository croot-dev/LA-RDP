-- ══════════════════════════════════════════════════════════════════════
-- 카탈로그를 사실에 맞춘다: 커넥터 모듈은 parameters.job_connection_id 를 받는다
-- ══════════════════════════════════════════════════════════════════════
--
-- 계약(contracts/interface.md CN-IF-002)이 확정됐다. 커넥터의 `main` 과 `deliver` 는
-- 공통 본문의 `parameters` 안에서 `job_connection_id` 를 필수로 받고, 그 값은
-- 오케스트레이터가 `run.job_connection_id` 로 채운다 (`stages/external._parameters`).
--
-- 선언이 사실과 다르면 그것을 읽는 사람이 틀린 요청을 만든다 (003 과 같은 이유).
-- 001 · 003 은 이미 적용된 파일이라 고치지 않고 UPDATE 로 얹는다. `||` 라 몇 번을
-- 돌려도 결과가 같다.
UPDATE ardp.component_module m
   SET parameters = m.parameters || '{
        "job_connection_id": {"type": "integer", "required": true,
                              "description": "어느 접속 정보 사본으로 접속할지. ardp.job_connection 의 PK 이고 오케스트레이터가 채운다"}
     }'::jsonb
  FROM ardp.component c
 WHERE c.component_id = m.component_id
   AND c.component_nm = 'ardp-connector'
   AND m.module_nm IN ('main', 'deliver');
