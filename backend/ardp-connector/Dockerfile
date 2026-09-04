# 멀티스테이지 — 빌드 도구가 최종 이미지에 안 실린다.
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

# `schema/` 도 여기서 복사한다. pyproject 의 force-include 가 프로젝트를 설치할 때
# 이 폴더를 찾으므로, 없으면 `uv sync` 가 「Forced include not found」로 죽는다.
COPY src ./src
COPY schema ./schema
RUN uv sync --frozen --no-dev

FROM python:3.12-slim

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
# **DDL 이 이미지에 같이 실린다** — 배포 전에 이 이미지로 마이그레이션을 돌린다.
# 휠에도 `force-include` 로 실리지만, 이 이미지는 PYTHONPATH 로 `/app/src` 를
# 쓰므로 소스 트리 배치가 그대로 필요하다. `migrate.SCHEMA_DIR` 이 둘 다 본다.
COPY src ./src
COPY schema ./schema

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app \
    PYTHONUNBUFFERED=1

# 루트로 돌지 않는다.
RUN useradd --create-home --uid 10001 connector
USER connector

EXPOSE 8110
CMD ["python", "-m", "src", "serve"]
