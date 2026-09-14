#!/bin/bash
# Dagster 저장소용 롤과 데이터베이스를 만든다.
# postgres 이미지는 POSTGRES_DB 로 하나만 만들기 때문에 두 번째는 여기서 만든다.
# 데이터 디렉터리가 비어 있을 때 한 번만 실행된다.
set -e

psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" <<EOSQL
CREATE ROLE "$DAGSTER_PG_USER" LOGIN PASSWORD '$DAGSTER_PG_PASSWORD';
CREATE DATABASE "$DAGSTER_PG_DB" OWNER "$DAGSTER_PG_USER";
EOSQL

echo "[init] database '$DAGSTER_PG_DB' owned by '$DAGSTER_PG_USER' created"
