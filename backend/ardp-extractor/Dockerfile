# ardp-extractor — 문서 파싱 프로세서 (ADR 0015)
#
# ── 왜 이 Dockerfile 만 `build/` 가 아니라 컴포넌트 안에 있나 ─────────
# 이 컴포넌트는 **워크스페이스 밖**이다 (`tests/architecture/test_01_boundary.VENDORED`).
# 루트 `uv.lock` 이 이 의존성을 고정하지 않으므로 빌드 컨텍스트가 리포 루트가
# 아니라 **이 폴더**여야 한다. 「자기를 세우는 데 필요한 것이 전부 자기 안에」가
# 독립 배포 단위의 뜻이다 (CLAUDE.md 8장).
#
#   docker build -t ardp-extractor backend/ardp-extractor
#
# ── 모델을 이미지에 «굽는» 이유 ──────────────────────────────────────
# 배포처가 내부망이라 런타임 다운로드가 불가능하다 (`MODELS_DOWNLOAD.md`).
# 마운트로 넣으면 「인프라 담당자가 먼저 뭘 해줘야 서는 컴포넌트」가 되고,
# 그것은 독립 가동이 아니다 (ADR 0006).
#
# 대가 — 이미지가 ~160MB 커진다. 그 값에 「받아 놓기만 하면 뜬다」를 산다.

FROM python:3.11-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# opencv-python-headless 가 libGL 없이도 뜨지만 libglib 는 필요하다.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 의존성 먼저 — 소스가 바뀌어도 이 레이어는 캐시된다.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project

# 모델과 사전. **없으면 doctor 가 빨개진다.**
COPY models/ models/
COPY dicts/ dicts/

COPY src/ src/
RUN uv sync --frozen \
    && useradd --system --uid 10003 ardp \
    && chown -R 10003 /app

USER 10003

# 설정은 마운트로 들어온다 — 이미지에 굽지 않는다 (규칙 2).
# 이 컨테이너가 읽는 키는 셋뿐이다: ARDP_EXTRACTOR_PORT · ARDP_EXTRACTOR_CONCURRENCY
# · ARDP_LOG_LEVEL. **스토리지 설정도 자격증명도 없다** — 주소는 요청이 준다.
EXPOSE 8101

# 「받을 수 있는가」에 답한다. 큐가 차면 503 이므로 오케스트레이터가 안 보낸다.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8101/health',timeout=3).status==200 else 1)"

ENTRYPOINT ["uv", "run", "python", "-m", "pipeline.service"]
CMD ["serve"]
