# ARDP. 여기 있는 타겟은 전부 검증 수단과 짝을 이룬다 — 편의 스크립트가 아니다.
# 설정은 루트 `.env` 하나다 (ADR 0004). ARDP_PROFILE 은 없다.
SHELL   := /bin/bash
# compose 파일은 루트 docker-compose.yml «하나»다 — 앱과 인프라가 같이 있다 (2026-09-14).
# 인프라만 다루는 타겟은 서비스 이름을 골라 부른다. `--env-file .env` 는 루트에서 돌면
# 자동으로 읽히지만, 다른 폴더에서 -C 로 부를 때를 위해 명시한다.
COMPOSE := docker compose --env-file .env
INFRA_SERVICES := postgres seaweedfs ftp

# ── 임시 디렉터리를 «우리가» 정하는 이유 ─────────────────────────
# MSYS make 는 레시피 환경에서 TMP·TEMP·USERPROFILE 을 지운다. uv 는 그 셋이
# 없으면 GetTempPath 의 마지막 후보인 C:\WINDOWS 로 떨어지고, 거기에 쓰려다
# «액세스가 거부되었습니다 (os error 5)» 로 죽는다. venv 를 «새로» 만들 때만
# 나타나므로, 두 번째 실행부터 되는 것처럼 보여 원인을 찾기 어렵다.
#
# cygpath 가 없는 곳(리눅스 CI)에서는 /tmp 로 떨어진다.
$(shell mkdir -p .ardp/tmp)
export TMP  := $(shell cygpath -w "$(CURDIR)/.ardp/tmp" 2>/dev/null || echo /tmp)
export TEMP := $(TMP)

.DEFAULT_GOAL := help

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	 | awk 'BEGIN{FS=":.*?## "};{printf "  \033[36m%-18s\033[0m %s\n",$$1,$$2}'

env:  ## .env 가 없으면 예시에서 만든다 — 설정의 유일한 소스
	@[ -f .env ] || (cp .env.example .env && echo "  .env 생성됨 — 접속 정보를 채운다")
	@[ -f .env ] && echo "  .env 있음"

# ── 환경 — «락은 한 벌, 환경은 모듈별» ───────────────────────────
# 루트 .venv 는 «검사용»이다. 테스트와 lint 가 모듈을 가로질러 보기 때문에
# 전부가 한곳에 있어야 한다.
#
# 모듈별 .venv 는 «런타임용»이다. ardp-connector 가 fastapi 없이도 도는지는
# fastapi 가 없는 환경에서만 알 수 있다. 공유 venv 에서는 형제 모듈이 깔아 둔
# 패키지 덕에 «선언하지 않은 의존성»이 조용히 동작하고, 그 사실은 컨테이너를
# 만들고 나서야 드러난다.
#
# 락파일은 워크스페이스 «안»에서는 하나(uv.lock)다. 모듈마다 프로젝트를 쪼개면
# 락이 여러 벌이 되고 버전이 갈린다 — 루트의 constraint-dependencies 가 막는 것이 그것이다.
# `ardp-connector` · `ardp-extractor` 는 워크스페이스 «밖»이라 자기 락을 갖는다.
MODULES := ardp-app-api ardp-app-orchestrator ardp-governance ardp-packager

# 워크스페이스 «밖»이라 `uv sync --package` 가 안 먹는 것들 — 자기 폴더에서
# 자기 락으로 따로 돈다. 그래서 MODULES 에 넣을 수 없고, 넣을 수 없으니
# **사람이 기억해야 하는 자리**가 된다. 기억에 맡기면 이런 일이 난다 —
# `pnpm codegen` 은 커넥터 venv 가 없으면 루트 .venv 로 조용히 폴백하고,
# 루트 락에는 커넥터 의존성이 없어 `ModuleNotFoundError: asyncpg` 로 죽는다.
# 선언이 틀린 것이 아니라 «환경이 비어 있는 것»인데, 메시지는 그렇게 안 읽힌다.
#
# `ardp-extractor` 는 넣지 않는다 — 외주 컨테이너이고 codegen 대상도 아니다.
# 모델 의존성이 무거워 「환경 한 번 맞추려다 수 GB」가 된다. 컨테이너로 띄운다.
STANDALONE_MODULES := ardp-connector

# 배포 이름 -> import 이름 매핑. dev, doctor, demo, ui 타겟에서 사용.
#
# 원본은 각 컴포넌트의 pyproject [tool.hatch...] packages.
# test_01 이 pyproject 만 검사하므로 여기 값은 수동으로 동기화할 것.
#
# NOTE: 넷 다 top-level `src` 라 한 환경에 하나만 설치 가능.
#       그래서 오케스트레이터 test, ui 는 모듈 venv 에서 실행.
PKG_ardp-app-api          := src
PKG_ardp-app-orchestrator := src
PKG_ardp-governance       := src
PKG_ardp-packager         := src

install: env  ## 검사 환경 (루트 .venv) — 테스트·lint 가 여기서 돈다
	uv sync --extra dev
	cd frontend && pnpm install

install-modules: ## 모듈별 런타임 환경 — 각자 «선언한 것만» 갖는다
	@for m in $(MODULES); do \
	  printf '  → %-24s' "$$m"; \
	  UV_PROJECT_ENVIRONMENT="backend/$$m/.venv" uv sync --package "$$m" --frozen -q \
	    && echo "backend/$$m/.venv"; \
	done
	@for m in $(STANDALONE_MODULES); do \
	  printf '  → %-24s' "$$m"; \
	  (cd "backend/$$m" && UV_PROJECT_ENVIRONMENT=.venv uv sync --frozen -q) \
	    && echo "backend/$$m/.venv  [자기 락]"; \
	done

lock:  ## 잠금 파일 생성 — CI 의 --frozen 이 이것을 요구한다
	uv lock
	cd frontend && pnpm install --lockfile-only

# ── 인프라 (상태 있는 것) ────────────────────────────────────────
# 루트 docker-compose.yml 의 인프라 서비스만 골라 띄운다 (infra/README.md). 로컬도
# 개발서버도 같다 — 옛 별도 스택(~/ardp/infra · infra/compose)은 흡수됐다.
# 로컬에서 otel-collector 까지: `make infra-up COMPOSE_PROFILES=otel`.
infra-up:    ## DB · 스토리지 · FTP 기동 (루트 .env 를 읽는다)
	$(COMPOSE) up -d $(INFRA_SERVICES) $(if $(COMPOSE_PROFILES),otel-collector)
infra-down:  ## 인프라만 내린다 — 앱 컨테이너와 데이터는 남는다
	$(COMPOSE) rm -sf $(INFRA_SERVICES) otel-collector
# 데이터는 named volume 이다 (docker-compose.yml volumes:). 컨테이너를 볼륨째 지운다.
# 옛날엔 호스트 bind mount 라 `down -v` 가 건너뛰어서 컨테이너 안에서 find -delete 를
# 했다 — 지금은 그 우회가 필요 없다. 볼륨 이름은 «프로젝트 이름_키» 다.
infra-reset: ## 데이터까지 지운다 — 콜드스타트용. **되돌릴 수 없다**
	$(COMPOSE) rm -sfv $(INFRA_SERVICES) otel-collector
	docker volume rm -f ardp-dev_pg-data ardp-dev_seaweed-data ardp-dev_ftp-data

# ── LLM 서빙 (Ollama) — 프로파일 llm ─────────────────────────────
# extractor 가 부르는 모델 둘(.env [llm] 절의 ARDP_OLLAMA_MODEL_*). 인프라와 따로 다룬다 —
# infra-reset 이 모델 볼륨(ardp-dev_ollama-data)을 지우면 안 되기 때문이다.
llm-up:      ## Ollama 기동 + 모델 pull (첫 회 약 6GB). 진행은 make llm-logs
	$(COMPOSE) --profile llm up -d ollama ollama-pull
llm-down:    ## Ollama 만 내린다 — 받은 모델(볼륨)은 남는다
	$(COMPOSE) --profile llm rm -sf ollama ollama-pull
llm-logs:    ## 모델 pull 진행 상황
	$(COMPOSE) --profile llm logs -f ollama-pull
llm-ps:      ## 받은 모델 · 지금 메모리에 올라온 모델
	$(COMPOSE) --profile llm exec ollama ollama list
	$(COMPOSE) --profile llm exec ollama ollama ps

# ── 검사 — 커밋 전에 이것부터 ────────────────────────────────────
check: lint arch-model test-architecture test-orchestrator test-contract test-e2e  ## 구조·계약 전체 검사

# ── 아키텍처 모델 (LikeC4) ──────────────────────────────────────
# 그림은 손으로 그리지 않는다 — docs/architecture/*.c4 가 모델이고 그림은 거기서 나온다.
# 모델의 «사실»(요소 · 관계 · 배포)은 tools/arch_from_code.py 가 코드에서 생성하고
# (generated/), «뜻»(설명 · 소유)만 meaning.toml 에 사람이 적는다.
# `arch-model` 이 낸 JSON 을 tests/architecture/test_20 이 코드와 대조한다.
# Node 가 없으면 test_20 은 skip 이다 (CI 의 architecture 잡이 그렇다).
LIKEC4 := pnpm dlx likec4@1.59.3
ARCH_DIR := docs/architecture

arch-gen:  ## 코드 → docs/architecture/generated/*.c4 · api.md (표준 라이브러리만. Node 불필요)
	uv run python tools/arch_from_code.py

arch-check:  ## 생성물이 코드와 같은가 — test_20 의 ⓪ 과 같다
	uv run python tools/arch_from_code.py --check

arch-model: arch-gen  ## 생성 → 모델 검증 → JSON 내보내기 (test_20 의 입력)
	$(LIKEC4) validate $(ARCH_DIR)
	$(LIKEC4) export json $(ARCH_DIR) -o $(ARCH_DIR)/.export/model.json

arch-site:  ## 정적 사이트 (.export/site) — 브라우저 없이 만든다
	$(LIKEC4) build $(ARCH_DIR) -o $(ARCH_DIR)/.export/site

arch-png:  ## PNG 내보내기 — 한 번은 `pnpm dlx playwright@1.60.0 install chromium` (likec4 1.59.3 이 그 버전을 쓴다)
	$(LIKEC4) export png $(ARCH_DIR) -o $(ARCH_DIR)/.export/png

arch-dev:  ## 실시간 미리보기 (:5173). VS Code 확장(likec4.likec4-vscode)도 같은 것을 보여 준다
	# --listen 0.0.0.0 — 기본은 127.0.0.1 이라 개발서버 밖(10.240.1.10:5173)에서 안 열린다
	$(LIKEC4) start $(ARCH_DIR) --listen 0.0.0.0

test-architecture:  ## 규칙 1~9 (경계 · .env 단일 소스 · ardp-app-api · 프론트)
	uv run pytest tests/architecture -q

test-contract:  ## 포트 구현이 «실제» 인프라에서 약속을 지키는가 (없으면 건너뛴다)
	uv run pytest tests/contract -q

test-e2e:  ## 수직 슬라이스 — 원천에서 DataPack 까지
	uv run pytest tests/e2e -q

# check 에 «들어 있다». 여기 있는 것은 Job 이 안 닫히는 경로·무한 재시도처럼
# 조용한 결함을 막는 테스트다 — check 밖에 두면 커밋 전 검사가 그것을 안 본다.
test-orchestrator:  ## 실패 분류 · Job 종료 경로 (워크플로우 엔진 없이) — 자기 환경에서
	UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
	  uv run --package ardp-app-orchestrator --with pytest pytest \
	  backend/ardp-app-orchestrator/tests backend/ardp-app-orchestrator/integration-tests -q

test-packager:  ## 팩 봉인 · 서비스 API. 통합 테스트는 DB · S3 가 없으면 skip — 자기 환경에서
	UV_PROJECT_ENVIRONMENT="backend/ardp-packager/.venv" \
	  uv run --package ardp-packager --with pytest pytest backend/ardp-packager/tests -q

test-governance:  ## 규칙 · 용어 관리 서비스 — 자기 환경에서
	UV_PROJECT_ENVIRONMENT="backend/ardp-governance/.venv" \
	  uv run --package ardp-governance --with pytest --with httpx2 pytest backend/ardp-governance/tests -q

test-extractor:  ## 추출 본체 · 서비스 표면 (S3 · LLM 없이) — 자기 환경(워크스페이스 밖, 자기 락)에서
	cd backend/ardp-extractor && uv run --frozen --extra dev pytest -q

test-connector:  ## 수집 드라이버 · 설정 · 구조 (DB 없이) — 자기 환경(워크스페이스 밖, 자기 락)에서
	cd backend/ardp-connector && uv run --frozen --extra dev pytest tests/unit tests/architecture -q

test-connector-integration:  ## 저장소 · API · 수집 경로 (실제 Postgres :55433 — backend/ardp-connector 의 compose)
	cd backend/ardp-connector && uv run --frozen --extra dev pytest tests/integration -q

lint: lint-backend lint-web

lint-backend:
	uv run ruff check backend tools && uv run ruff format --check backend tools

lint-web:
	cd frontend && pnpm lint && pnpm typecheck

# ── 개발 서버 ────────────────────────────────────────────────────
# 포트가 막혀 있으면 «멈추고 알려준다». Next 가 3001 로 슬쩍 옮겨 뜨면
# 화면이 «정상처럼 보이는 채로» 비어 버린다.
API_PORT ?= $(ARDP_API_PORT)
WEB_PORT ?= $(ARDP_PORTAL_PORT)
# export ARDP_API_BASE_URL             ?= http://localhost:$(API_PORT)
# export NEXT_PUBLIC_ARDP_API_BASE_URL ?= http://localhost:$(API_PORT)
# export ARDP_WEB_ORIGIN               ?= http://localhost:$(WEB_PORT)

# 두 서버를 한 터미널에서 띄우면 «한쪽만 죽는» 문제가 생긴다.
# trap 으로 나갈 때 «둘 다» 정리한다.
dev: dev-check  ## 화면 + ardp-app-api 동시에 (Ctrl+C 하면 둘 다 내려간다)
	@echo "  ardp-app-api  http://localhost:$(API_PORT)/docs"
	@echo "  화면  http://localhost:$(WEB_PORT)"
	@echo
	@trap 'echo; tools/dev.sh free $(API_PORT) $(WEB_PORT)' EXIT INT TERM; \
	 ( cd frontend && PORT=$(WEB_PORT) pnpm dev ) & \
	 uv run uvicorn $(PKG_ardp-app-api).main:app --reload --port $(API_PORT)

dev-api: ## ardp-app-api 만 (8000) — Swagger 는 /docs
	@FORCE=$(FORCE) tools/dev.sh check $(API_PORT)
	uv run uvicorn $(PKG_ardp-app-api).main:app --reload --port $(API_PORT)

dev-web: ## 화면만 (3000). ardp-app-api 가 떠 있어야 데이터가 찬다
	@FORCE=$(FORCE) tools/dev.sh check $(WEB_PORT)
	cd frontend && PORT=$(WEB_PORT) pnpm dev

dev-check:
	@FORCE=$(FORCE) tools/dev.sh check $(API_PORT) $(WEB_PORT)

dev-down:  ## 두 포트의 리스너를 종료한다
	@tools/dev.sh free $(API_PORT) $(WEB_PORT)

dev-doctor:  ## ardp-app-api 가 «어느 파일을» 물고 있는지 — 리로드가 안 먹을 때
	@uv run python -c "import $(PKG_ardp-app-api).main as m; \
	 print('module :', m.__file__); \
	 print('routes :', sorted({r.path for r in m.app.routes}))"

dev-ports:  ## 지금 누가 잡고 있는지만 본다
	@FORCE=0 tools/dev.sh check $(API_PORT) $(WEB_PORT) && echo "  둘 다 비어 있다"

# ── 실행 ─────────────────────────────────────────────────────────
# `run` · `trace` · `lineage` 가 여기 있었다. 전부 `ardp-engine` CLI 를 불렀는데,
# ADR 0005 로 단계 실행이 «담당 컴포넌트»로 옮겨가면서 그 CLI 의 자리가 사라졌다.
# 선언된 적도 없어서 부르는 즉시 「명령을 찾을 수 없다」로 죽고 있었다.
#
# 지금 파이프라인을 돌리는 방법은 둘이다.
#   · 컴포넌트를 띄우고 오케스트레이터가 단계를 보낸다 (make ui)
#   · 컴포넌트 하나만 손으로 확인한다             (make doctor · make demo)

doctor:  ## 컴포넌트마다 «자기 환경에서» 설 수 있는지 — 배포 전에 이것부터
	@$(foreach m,$(MODULES), \
	  printf '\n── %s ──\n' "$(m)"; \
	  UV_PROJECT_ENVIRONMENT="backend/$(m)/.venv" \
	    uv run --package "$(m)" --frozen python -m "$(PKG_$(m))" doctor || true;)

demo:  ## 컴포넌트마다 대표 동작을 한 번 — 눈으로 「맞다/틀리다」를 말한다
	@$(foreach m,$(MODULES), \
	  printf '\n── %s ──\n' "$(m)"; \
	  UV_PROJECT_ENVIRONMENT="backend/$(m)/.venv" \
	    uv run --package "$(m)" --frozen python -m "$(PKG_$(m))" demo || true;)

# ── 워크플로우 엔진 UI ──────────────────────────────────────────
# DAGSTER_HOME 은 «존재하는 절대 경로»여야 한다. $(PWD) 는 MSYS make 에 넘어오지
# 않고 $(CURDIR) 은 /d/AIRDP/... POSIX 경로라 네이티브 파이썬이 못 읽는다.
# 그래서 «파이썬에게 물어본다».
#
# ── `dagster.yaml` 을 «놓는» 이유 ────────────────────────────────
# DAGSTER_HOME 에 그 파일이 없으면 Dagster 는 기본값인 SQLite 로 뜬다. 조용히
# 뜨기 때문에 「Postgres 에 붙었다」고 믿은 채로 런 이력이 로컬 파일에 쌓이고,
# 그 사실은 개발서버와 비교해 볼 때까지 드러나지 않는다. 실제로 그랬다 —
# `deploy/dagster/dagster-local.yaml` 은 있는데 아무도 읽지 않았다.
#
# 매번 덮어쓴다. 정본은 `deploy/dagster/` 이고 DAGSTER_HOME 은 «생성물»이다
# (`.ardp/` 는 make clean 이 지운다). 손으로 고친 것이 살아남으면 그것이 정본이 된다.
#
# `.env` 를 export 하는 이유: yaml 의 `env:` 는 프로세스 환경을 읽고 `.env` 파일을
# 모른다. set -a 로 실어 주면 설정의 소스는 여전히 `.env` 하나다 (ADR 0004).
ui: env  ## 워크플로우 엔진 UI (오케스트레이터를 «켤» 때만)
	@mkdir -p .ardp/dagster
	@cp deploy/dagster/dagster-local.yaml .ardp/dagster/dagster.yaml
	@set -a; . ./.env; set +a; \
	 DAGSTER_HOME="$$(uv run python -c 'import pathlib; print(pathlib.Path(".ardp/dagster").resolve())')"; \
	 echo "  DAGSTER_HOME=$$DAGSTER_HOME  (dagster.yaml ← deploy/dagster/dagster-local.yaml)"; \
	 echo "  스토리지     $${ARDP_DAGSTER_PG_DSN%%\?*}"; \
	 echo "  UI  http://localhost:3070"; \
	 DAGSTER_HOME="$$DAGSTER_HOME" UV_PROJECT_ENVIRONMENT="backend/ardp-app-orchestrator/.venv" \
	   uv run --package ardp-app-orchestrator --extra engine dagster dev -p 3070 \
	   -m $(PKG_ardp-app-orchestrator).definitions

# ── 아티팩트 — 개발 언어와 배포 형식은 다르다 ────────────────────
# AOT 레지스트리 단계는 자동조립과 함께 사라졌다 (ADR 0004).
build-engine:  ## Python → Nuitka → Native Executable
	uv run python -m nuitka @build/nuitka/engine.args

smoke-engine:  ## 컴파일 성공은 검증이 아니다 — 실제로 도는지 본다
	build/nuitka/smoke.sh

images:  ## 아티팩트 3벌 (외주 이미지는 우리가 빌드하지 않는다)
	docker build -f build/Dockerfile.engine       -t ardp-engine .
	docker build -f build/Dockerfile.orchestrator -t ardp-orchestrator .
	docker build -f build/Dockerfile.web          -t ardp-web .

# ── 배포 ────────────────────────────────────────────────────────
ENV ?= dev
deploy:  ## ENV=dev|prod
	helm upgrade --install ardp deploy/chart -f deploy/values/$(ENV).yaml
template:
	helm template ardp deploy/chart -f deploy/values/$(ENV).yaml > /dev/null && echo "ok: $(ENV)"

clean:  ## 로컬 산출물 제거 (.ardp/ 는 생성물이다)
	rm -rf .ardp

clean-modules:  ## 모듈별 런타임 환경 제거 — 루트 .venv 는 건드리지 않는다
	@for m in $(MODULES) $(STANDALONE_MODULES); do rm -rf "backend/$$m/.venv"; done
	@echo "  모듈 환경 제거됨"
