FROM python:3.11-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY backend/ backend/

RUN uv sync --frozen --package ardp-governance \
    && useradd --system --uid 10004 ardp

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1

USER 10004
EXPOSE 8103
CMD ["ardp-governance"]
