-- 008 — con_collect_runs.outputs, run 하나가 놓은 파일 목록
--
-- run 하나가 객체 하나라는 전제를 깬다. Jira 이슈 하나가 issue.md 와 첨부 여러 개와
-- raw/issue.json 을 낸다. 계약의 LINEAGE_INFO 가 그 목록을 요구한다.
--
-- 메모리에 들고 있을 수 없어서 저장한다. 보고 루프(report_once)가 전송이 끝난
-- 뒤에 따로 돌기 때문이다.
--
-- 기존 세 컬럼의 뜻을 좁힌다. 지우지 않는다.
--   output_uri   role 이 primary 인 산출물의 주소다. 계약이 정한 대표 하나다.
--   size_bytes   outputs 의 bytes 합계다.
--   source_hash  계약의 최상위 source_hash 다.
--
-- NULL 은 008 이전에 끝난 run 이다. 보고할 때 기존 세 컬럼으로 한 줄을 만든다.
--
-- 정본 설계는 docs/superpowers/specs/2026-09-21-connector-jira-collect-design.md 다.
ALTER TABLE ardp.con_collect_runs
    ADD COLUMN IF NOT EXISTS outputs jsonb;

COMMENT ON COLUMN ardp.con_collect_runs.outputs IS
    'run 이 놓은 파일 목록이다. 파일마다 uri, name, bytes, sha256, role 을 갖는다. NULL 은 008 이전에 끝난 run 이다.';
