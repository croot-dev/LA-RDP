#!/bin/bash
# ARDP — 데이터베이스 «둘». 개발서버(infra/docker-compose.yml)와 같은 모양이다.
#
#   ardp     앱 데이터   S3 에 올라간 문서의 메타 + DataConnector 제어면
#   dagster  런 이력     워크플로우 엔진 인스턴스 저장소
#
# ── 스키마가 아니라 DB 로 나누는 이유 ────────────────────────────────
# 워크플로우 엔진의 저장소는 «그 제품의 스키마»다. 우리 테이블과 같은 DB 에 두면
# 엔진을 올릴 때 마이그레이션이 우리 데이터와 같은 잠금 위에서 돈다. 무엇보다
# 엔진을 바꾸기로 하면 남는 것을 골라내야 하는데, DB 가 다르면 통째로 버리면 된다.
#
# ── `.sql` 이 아니라 `.sh` 인 이유 ───────────────────────────────────
# init 의 `.sql` 은 환경변수를 치환하지 못한다. 계정 이름을 컴포즈에서 정하려면
# 셸을 거쳐야 한다. 파일명이 계정을 정하는 상황은 피한다.
#
# ⚠️ 이 스크립트는 데이터 디렉터리가 «비어 있을 때만» 실행된다.
#    계정이나 DB 이름을 바꾸려면 볼륨을 지우고 재기동한다 (make infra-reset).
set -euo pipefail

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE ROLE "${DAGSTER_PG_USER}" LOGIN PASSWORD '${DAGSTER_PG_PASSWORD}';
    CREATE DATABASE "${DAGSTER_PG_DB}" OWNER "${DAGSTER_PG_USER}";
EOSQL

echo "  ardp DB: $POSTGRES_DB (owner $POSTGRES_USER)  ·  엔진 DB: $DAGSTER_PG_DB (owner $DAGSTER_PG_USER)"
