-- 스키마와 롤을 «같이» 나눈다. 경계를 문서가 아니라 권한으로 못박는다.
--
--   ardp        플랫폼 데이터   ← Python API · 파이프라인만
--   ardp_ui     BFF 데이터      ← Next.js Drizzle 만
--   ardp_meta   엔진 메타데이터  ← 워크플로우 엔진만

CREATE SCHEMA IF NOT EXISTS ardp;
CREATE SCHEMA IF NOT EXISTS ardp_ui;
CREATE SCHEMA IF NOT EXISTS ardp_meta;

CREATE ROLE ardp_app    LOGIN PASSWORD 'ardp_app';
CREATE ROLE ardp_bff    LOGIN PASSWORD 'ardp_bff';
CREATE ROLE ardp_engine LOGIN PASSWORD 'ardp_engine';

GRANT USAGE, CREATE ON SCHEMA ardp      TO ardp_app;
GRANT USAGE, CREATE ON SCHEMA ardp_ui   TO ardp_bff;
GRANT USAGE, CREATE ON SCHEMA ardp_meta TO ardp_engine;

-- BFF 는 플랫폼 스키마를 «볼 수 없다». 경계의 마지막 방어선이다.
REVOKE ALL ON SCHEMA ardp FROM ardp_bff;

CREATE EXTENSION IF NOT EXISTS vector SCHEMA ardp;
