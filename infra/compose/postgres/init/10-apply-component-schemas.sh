#!/bin/bash
# 컴포넌트가 소유한 DDL 을 콜드스타트에서 «부른다». 정본은 컴포넌트 안이다 (CLAUDE.md 8장).
#
# ⚠️ 데이터 디렉터리가 비어 있을 때만 돈다 — 운영에는 영원히 안 간다.
#    운영은 배포 «전»에 그 이미지로 `python -m ardp.<컴포넌트> migrate` 를 돌린다.
#    여기만 두면 로컬은 초록인데 배포하면 테이블이 없다.
#
# 마운트 규약 — 컴포넌트마다 폴더 하나:
#   /opt/ardp/component-schema/<컴포넌트>/001_*.sql
#
# 초기화 폴더 «밖»에 두는 이유는 docker-compose.yml 의 마운트 주석에 있다 —
# /docker-entrypoint-initdb.d 가 :ro 라 그 밑에는 중첩 마운트를 걸 수 없다.
#
# 파일명 오름차순으로 적용한다. 001 → 002 → 003 의 순서가 그 정렬 하나에 걸려 있다.
set -euo pipefail

root=/opt/ardp/component-schema
if [ ! -d "$root" ]; then
    echo "  컴포넌트 스키마 마운트 없음 ($root) — 테이블 0개로 뜬다"
    exit 0
fi

applied=0
for dir in "$root"/*/; do
    [ -d "$dir" ] || continue
    for sql in $(ls "$dir"*.sql 2>/dev/null | sort); do
        echo "  적용: ${sql#"$root"/}"
        psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -f "$sql"
        applied=$((applied + 1))
    done
done

# 0건은 «성공»이 아니다. 마운트를 빠뜨린 채로 초록을 내면 첫 SQL 에서 죽는다.
if [ "$applied" -eq 0 ]; then
    echo "  ⚠️ $root 밑에 .sql 이 하나도 없다 — docker-compose.yml 의 마운트를 확인한다" >&2
    exit 1
fi
echo "  컴포넌트 스키마 ${applied}개 적용됨"
