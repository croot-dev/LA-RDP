# ARDP. 여기 있는 타겟은 전부 검증 수단과 짝을 이룬다 — 편의 스크립트가 아니다.
# 설정은 루트 `.env` 하나다 (ADR 0004). ARDP_PROFILE 은 없다.
SHELL   := /bin/bash
COMPOSE := docker compose -f infra/compose/docker-compose.yml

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
# 락파일은 하나(uv.lock)다. 모듈마다 프로젝트를 쪼개면 락도 6벌이 되고
# 버전이 갈린다 — 루트의 constraint-dependencies 가 막고 있는 것이 그것이다.
MODULES := ardp-core ardp-connector ardp-governance ardp-packager \
           ardp-app-api ardp-app-orchestrator

install: env  ## 검사 환경 (루트 .venv) — 테스트·lint 가 여기서 돈다
	uv sync --extra dev --extra orchestrator
	cd frontend && pnpm install

install-modules: ## 모듈별 런타임 환경 — 각자 «선언한 것만» 갖는다
	@for m in $(MODULES); do \
	  printf '  → %-24s' "$$m"; \
	  UV_PROJECT_ENVIRONMENT="backend/$$m/.venv" uv sync --package "$$m" --frozen -q \
	    && echo "backend/$$m/.venv"; \
	done

lock:  ## 잠금 파일 생성 — CI 의 --frozen 이 이것을 요구한다
	uv lock
	cd frontend && pnpm install --lockfile-only

# ── 인프라 (상태 있는 것) ────────────────────────────────────────
# 운영/개발서버에는 이미 떠 있다. 이것은 «로컬에서 흉내낼 때»만 쓴다.
infra-up:    ## DB · 스토리지 · 수집기 기동 (로컬 전용)
	$(COMPOSE) up -d
infra-down:
	$(COMPOSE) down
infra-reset: ## 볼륨까지 지운다 — 콜드스타트 측정용
	$(COMPOSE) down -v

# ── 검사 — 커밋 전에 이것부터 ────────────────────────────────────
check: lint test-architecture test-unit test-contract test-e2e codegen-check  ## 구조·계약 전체 검사

test-architecture:  ## 규칙 1~9 (경계 · .env 단일 소스 · ardp-app-api · 프론트)
	uv run pytest tests/architecture -q

test-unit:
	uv run pytest tests/unit -q

test-contract:  ## 포트 구현이 «실제» 인프라에서 약속을 지키는가 (없으면 건너뛴다)
	uv run pytest tests/contract -q

test-e2e:  ## 수직 슬라이스 — 원천에서 DataPack 까지
	uv run pytest tests/e2e -q

test-orchestrator:  ## 자산이 «요청만» 하는지 (워크플로우 엔진 없이)
	uv run pytest backend/ardp-app-orchestrator/tests -q

lint:
	uv run ruff check backend tools && uv run ruff format --check backend tools
	cd frontend && pnpm lint && pnpm typecheck

# ── 생성 — 손으로 두 번 적지 않는다 ─────────────────────────────
codegen:  ## 응답 모델 → contracts/openapi.json → frontend api-client
	uv run python tools/export_openapi.py
	cd frontend && pnpm codegen
codegen-check:
	uv run python tools/export_openapi.py --check

# 정본은 `contracts/interface.md` 다. docx 는 «배포본»이고 손으로 고치면 다음
# 생성 때 사라진다 — 계약 문서를 diff 할 수 없는 형식에 두면 「언제 이렇게 됐지?」에
# 답할 수 없기 때문이다.
interface:  ## contracts/interface.md → interface.docx (외주에 보내는 배포본)
	uv run python tools/md_to_docx.py contracts/interface.md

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
	 uv run uvicorn ardp.app.api.main:app --reload --port $(API_PORT)

dev-api: ## ardp-app-api 만 (8000) — Swagger 는 /docs
	@FORCE=$(FORCE) tools/dev.sh check $(API_PORT)
	uv run uvicorn ardp.app.api.main:app --reload --port $(API_PORT)

dev-web: ## 화면만 (3000). ardp-app-api 가 떠 있어야 데이터가 찬다
	@FORCE=$(FORCE) tools/dev.sh check $(WEB_PORT)
	cd frontend && PORT=$(WEB_PORT) pnpm dev

dev-check:
	@FORCE=$(FORCE) tools/dev.sh check $(API_PORT) $(WEB_PORT)

dev-down:  ## 두 포트의 리스너를 종료한다
	@tools/dev.sh free $(API_PORT) $(WEB_PORT)

dev-doctor:  ## ardp-app-api 가 «어느 파일을» 물고 있는지 — 리로드가 안 먹을 때
	@uv run python -c "import ardp.app.api.main as m; \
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
	@for m in $(MODULES); do \
	  UV_PROJECT_ENVIRONMENT="backend/$$m/.venv" \
	    uv run --package "$$m" --frozen python -m "$$(echo $$m | sed 's/^ardp-//; s/-/./g; s/^/ardp./')" doctor \
	    || true; \
	done

demo:  ## 컴포넌트마다 대표 동작을 한 번 — 눈으로 「맞다/틀리다」를 말한다
	@for m in $(MODULES); do \
	  UV_PROJECT_ENVIRONMENT="backend/$$m/.venv" \
	    uv run --package "$$m" --frozen python -m "$$(echo $$m | sed 's/^ardp-//; s/-/./g; s/^/ardp./')" demo \
	    || true; \
	done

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
	 DAGSTER_HOME="$$DAGSTER_HOME" uv run dagster dev -p 3070 \
	   -m ardp.app.orchestrator.definitions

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
	@for m in $(MODULES); do rm -rf "backend/$$m/.venv"; done
	@echo "  모듈 환경 제거됨"
