# ardp-extractor — 문서 추출 (:8101). 샘플 구현(stub) — 외주 이미지가 오면 교체한다.
#
# 워크스페이스 «밖»이라 빌드 컨텍스트가 이 폴더다 (ardp-connector 와 같은 모양):
#   docker build -t ardp-extractor backend/ardp-extractor
#   docker compose up -d --build extractor          # 루트 compose
FROM python:3.11-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

# 의존성 먼저 — 소스가 바뀌어도 이 레이어는 캐시된다.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

COPY src ./src
RUN uv sync --frozen && useradd --system --uid 10003 ardp

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
USER 10003
EXPOSE 8101

# 「받을 수 있는가」 — 큐가 차면 503 이라 오케스트레이터가 안 보낸다.
HEALTHCHECK --interval=15s --timeout=5s --start-period=15s \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8101/health', timeout=3)"

CMD ["ardp-extractor"]
