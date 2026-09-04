# 멀티스테이지 — 빌드 도구가 최종 이미지에 안 실린다.
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
# **DDL 이 이미지에 «같이» 실린다** — 배포 전에 이 이미지로 마이그레이션을 돌린다.
# `schema/` 는 패키지 «밖»이라 휠에 안 실린다. 그래서 여기서 따로 싣는다.
# `src/migrate.py` 가 자기 옆(`/app/schema/`)에서 찾는다 — 두 줄의 배치가 짝이다.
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
