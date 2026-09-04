-- ══════════════════════════════════════════════════════════════════════
-- orc_ 프리픽스 — 공유 스키마 안에서 «소유»를 이름이 말하게 한다
-- ══════════════════════════════════════════════════════════════════════
--
-- `ardp` 스키마는 커넥터와 같이 쓴다. 표 목록을 열면 `connections`(커넥터)와
-- `job`(우리)이 섞여 있고, 어느 컴포넌트의 표인지는 이 파일을 연 사람만 안다.
-- 컴포넌트별 프리픽스를 정했다 — 오케스트레이터는 `orc_` 다.
--
--     component        → orc_component          job             → orc_job
--     component_module → orc_component_module   run             → orc_run
--     run_type         → orc_run_type           job_connection  → orc_job_connection
--
-- ── 001~005 를 고치지 않는 이유 ────────────────────────────────────
-- 이미 적용된 파일이다 (003 · 005 와 같은 이유). 대신 여기서 RENAME 한다 —
-- 새 DB 는 001~005 가 옛 이름으로 만들고 이 파일이 바꾸므로,
-- 이미 배포된 DB 와 **끝 상태가 같다.** 데이터는 행째로 따라온다.
--
-- ── 제약·인덱스·시퀀스도 같이 바꾸는 이유 ──────────────────────────
-- RENAME TABLE 은 자동 생성된 이름(`job_pkey` · `job_job_id_seq`)을 안 바꾼다.
-- 안 바꾸면 에러 메시지와 \d 목록에 옛 이름이 남아 「이 제약이 어느 표 것인가」를
-- 다시 찾게 된다. 여기서 전부 바꾸면 새 DB 와 기존 DB 의 이름이 하나로 모인다.
--
-- ── 안 바꾸는 것 ──────────────────────────────────────────────────
-- `ardp.run_identity()` — 테이블이 아니라 함수다. 이름을 바꾸면 등록 SQL 과
-- `identity.py` 대조 테스트가 같이 움직여야 해서 이번 범위에서 뺐다. **미정.**
-- 적용 기록 표(`orchestrator_migrations` → `orc_migrations`)는 이 파일보다
-- 먼저 있어야 하므로 `__main__.apply_pending` 이 바꾼다.

-- ── 테이블 ─────────────────────────────────────────────────────────
ALTER TABLE ardp.component        RENAME TO orc_component;
ALTER TABLE ardp.component_module RENAME TO orc_component_module;
ALTER TABLE ardp.run_type         RENAME TO orc_run_type;
ALTER TABLE ardp.job              RENAME TO orc_job;
ALTER TABLE ardp.run              RENAME TO orc_run;
ALTER TABLE ardp.job_connection   RENAME TO orc_job_connection;

-- ── 제약 — PK 와 FK 의 자동 이름 ───────────────────────────────────
ALTER TABLE ardp.orc_component        RENAME CONSTRAINT component_pkey        TO orc_component_pkey;
ALTER TABLE ardp.orc_component_module RENAME CONSTRAINT component_module_pkey TO orc_component_module_pkey;
ALTER TABLE ardp.orc_run_type         RENAME CONSTRAINT run_type_pkey         TO orc_run_type_pkey;
ALTER TABLE ardp.orc_job              RENAME CONSTRAINT job_pkey              TO orc_job_pkey;
ALTER TABLE ardp.orc_run              RENAME CONSTRAINT run_pkey              TO orc_run_pkey;
ALTER TABLE ardp.orc_job_connection   RENAME CONSTRAINT job_connection_pkey   TO orc_job_connection_pkey;

ALTER TABLE ardp.orc_component_module
    RENAME CONSTRAINT component_module_component_id_fkey TO orc_component_module_component_id_fkey;
ALTER TABLE ardp.orc_run
    RENAME CONSTRAINT run_job_id_fkey            TO orc_run_job_id_fkey;
ALTER TABLE ardp.orc_run
    RENAME CONSTRAINT run_module_id_fkey         TO orc_run_module_id_fkey;
ALTER TABLE ardp.orc_run
    RENAME CONSTRAINT run_run_type_fkey          TO orc_run_run_type_fkey;
ALTER TABLE ardp.orc_run
    RENAME CONSTRAINT run_job_connection_id_fkey TO orc_run_job_connection_id_fkey;
ALTER TABLE ardp.orc_job_connection
    RENAME CONSTRAINT job_connection_job_id_fkey TO orc_job_connection_job_id_fkey;

-- ── 인덱스 — 001 · 003 · 005 가 이름을 직접 지은 것들 ──────────────
ALTER INDEX ardp.component_module_owner_idx       RENAME TO orc_component_module_owner_idx;
ALTER INDEX ardp.job_status_idx                   RENAME TO orc_job_status_idx;
ALTER INDEX ardp.run_one_open_attempt_idx         RENAME TO orc_run_one_open_attempt_idx;
ALTER INDEX ardp.run_dispatch_idx                 RENAME TO orc_run_dispatch_idx;
ALTER INDEX ardp.run_requested_idx                RENAME TO orc_run_requested_idx;
ALTER INDEX ardp.run_history_idx                  RENAME TO orc_run_history_idx;
ALTER INDEX ardp.run_module_idx                   RENAME TO orc_run_module_idx;
ALTER INDEX ardp.run_barrier_idx                  RENAME TO orc_run_barrier_idx;
ALTER INDEX ardp.run_job_idx                      RENAME TO orc_run_job_idx;
ALTER INDEX ardp.run_type_idx                     RENAME TO orc_run_type_idx;
ALTER INDEX ardp.run_input_idx                    RENAME TO orc_run_input_idx;
ALTER INDEX ardp.job_connection_source_idx        RENAME TO orc_job_connection_source_idx;
ALTER INDEX ardp.job_connection_destination_idx   RENAME TO orc_job_connection_destination_idx;
ALTER INDEX ardp.component_nm_key                 RENAME TO orc_component_nm_key;
ALTER INDEX ardp.component_module_nm_key          RENAME TO orc_component_module_nm_key;

-- ── 시퀀스 — bigserial 이 만든 것들 ────────────────────────────────
ALTER SEQUENCE ardp.component_component_id_seq
    RENAME TO orc_component_component_id_seq;
ALTER SEQUENCE ardp.component_module_module_id_seq
    RENAME TO orc_component_module_module_id_seq;
ALTER SEQUENCE ardp.job_job_id_seq
    RENAME TO orc_job_job_id_seq;
ALTER SEQUENCE ardp.job_connection_job_connection_id_seq
    RENAME TO orc_job_connection_job_connection_id_seq;

-- ── 카탈로그를 사실에 맞춘다 (004 와 같은 이유) ────────────────────
-- 004 가 넣은 설명이 옛 이름(`ardp.job_connection`)을 말하고 있다.
-- 선언이 사실과 다르면 그것을 읽는 사람이 틀린 요청을 만든다. `||` 라 몇 번을
-- 돌려도 결과가 같다.
UPDATE ardp.orc_component_module m
   SET parameters = m.parameters || '{
        "job_connection_id": {"type": "integer", "required": true,
                              "description": "어느 접속 정보 사본으로 접속할지. ardp.orc_job_connection 의 PK 이고 오케스트레이터가 채운다"}
     }'::jsonb
  FROM ardp.orc_component c
 WHERE c.component_id = m.component_id
   AND c.component_nm = 'ardp-connector'
   AND m.module_nm IN ('main', 'deliver');
