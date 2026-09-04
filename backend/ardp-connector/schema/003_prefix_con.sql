-- ══════════════════════════════════════════════════════════════════════
-- con_ 프리픽스 — 공유 스키마 안에서 소유를 이름이 말하게 한다
-- ══════════════════════════════════════════════════════════════════════
--
-- `ardp` 스키마는 오케스트레이터와 같이 쓴다. 표 목록을 열면 `scans`(우리)와
-- `job`(저쪽)이 섞여 있고, 어느 컴포넌트의 표인지는 이 파일을 연 사람만 안다.
-- 컴포넌트별 프리픽스를 정했다. 커넥터는 `con_` 이고 오케스트레이터는 `orc_` 다
-- (저쪽 `schema/ddl/006_orc_prefix.sql` 이 짝이다).
--
-- ── 001 · 002 를 고치지 않는 이유 ──────────────────────────────────
-- 이미 적용된 파일이다 (CLAUDE.md 규칙 9). 대신 여기서 RENAME 한다.
-- 새 DB 는 001 · 002 가 옛 이름으로 만들고 이 파일이 바꾸므로, 이미 배포된
-- DB 와 끝 상태가 같다. 데이터는 행째로 따라온다.
--
-- ── 제약 · 인덱스 · 시퀀스도 같이 바꾸는 이유 ──────────────────────
-- RENAME TABLE 은 자동 생성된 이름(`scans_pkey` · `scans_scan_id_seq`)을 안 바꾼다.
-- 안 바꾸면 에러 메시지와 psql 의 표 정보에 옛 이름이 남아 이 제약이 어느 표
-- 것인지를 다시 찾게 된다. 여기서 전부 바꾸면 새 DB 와 기존 DB 의 이름이
-- 하나로 모인다.
--
-- ── IF EXISTS 를 안 붙이는 이유 ────────────────────────────────────
-- 대상이 없으면 조용히 지나가는 것이 아니라 멈춰야 한다. 001 · 002 가 만든
-- 것을 바꾸는 파일이라 대상이 없다는 것은 앞 파일이 안 돌았다는 뜻이고,
-- 그대로 진행하면 이름만 반쯤 바뀐 스키마가 남는다.
--
-- ── 안 바꾸는 것 ──────────────────────────────────────────────────
-- 적용 기록 표(`schema_migrations` → `con_migrations`)는 이 파일보다 먼저 있어야
-- 하므로 `migrate._BOOTSTRAP` 이 바꾼다.

-- ── 테이블 ─────────────────────────────────────────────────────────
ALTER TABLE ardp.connections  RENAME TO con_connections;
ALTER TABLE ardp.scans        RENAME TO con_scans;
ALTER TABLE ardp.scan_items   RENAME TO con_scan_items;
ALTER TABLE ardp.collect_runs RENAME TO con_collect_runs;

-- ── 제약 — PK 의 자동 이름 ─────────────────────────────────────────
ALTER TABLE ardp.con_connections  RENAME CONSTRAINT connections_pkey  TO con_connections_pkey;
ALTER TABLE ardp.con_scans        RENAME CONSTRAINT scans_pkey        TO con_scans_pkey;
ALTER TABLE ardp.con_scan_items   RENAME CONSTRAINT scan_items_pkey   TO con_scan_items_pkey;
ALTER TABLE ardp.con_collect_runs RENAME CONSTRAINT collect_runs_pkey TO con_collect_runs_pkey;

-- ── 인덱스 — 001 · 002 가 이름을 직접 지은 것들 ────────────────────
ALTER INDEX ardp.connections_name_key       RENAME TO con_connections_name_key;
ALTER INDEX ardp.connections_by_type        RENAME TO con_connections_by_type;
ALTER INDEX ardp.connections_by_status      RENAME TO con_connections_by_status;
ALTER INDEX ardp.connections_by_created     RENAME TO con_connections_by_created;
ALTER INDEX ardp.scans_by_connection        RENAME TO con_scans_by_connection;
ALTER INDEX ardp.scans_by_status            RENAME TO con_scans_by_status;
ALTER INDEX ardp.scans_resumable            RENAME TO con_scans_resumable;
ALTER INDEX ardp.scan_items_source_path_key RENAME TO con_scan_items_source_path_key;
ALTER INDEX ardp.scan_items_by_type         RENAME TO con_scan_items_by_type;
ALTER INDEX ardp.scan_items_selected        RENAME TO con_scan_items_selected;
ALTER INDEX ardp.collect_runs_claimable     RENAME TO con_collect_runs_claimable;
ALTER INDEX ardp.collect_runs_running       RENAME TO con_collect_runs_running;
ALTER INDEX ardp.collect_runs_unreported    RENAME TO con_collect_runs_unreported;

-- ── 시퀀스 — IDENTITY 가 만든 것들 ────────────────────────────────
ALTER SEQUENCE ardp.connections_connection_id_seq RENAME TO con_connections_connection_id_seq;
ALTER SEQUENCE ardp.scans_scan_id_seq             RENAME TO con_scans_scan_id_seq;
ALTER SEQUENCE ardp.scan_items_item_id_seq        RENAME TO con_scan_items_item_id_seq;
