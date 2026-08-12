# ARDP. 여기 있는 타겟은 전부 검증 수단과 짝을 이룬다 — 편의 스크립트가 아니다.
SHELL   := /bin/bash
COMPOSE := docker compose -f infra/compose/docker-compose.yml
PROFILE ?= local
# 기본 조합은 «인프라 없이 도는 것». 첫 실행에 마찰이 있으면 수직 슬라이스가 죽는다.
EXTRAS  ?= local

.DEFAULT_GOAL := help

help:
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) \
	 | awk 'BEGIN{FS=":.*?## "};{printf "  \033[36m%-18s\033[0m %s\n",$$1,$$2}'

install:  ## 워크스페이스 전체 설치 (부모 pyproject 가 버전을 고정한다)
	uv sync --extra local --extra dev --extra orchestrator
	cd frontend && pnpm install

lock:  ## 잠금 파일 생성 — CI 의 --frozen 이 이것을 요구한다
	uv lock
	cd frontend && pnpm install --lockfile-only

# ── 인프라 (상태 있는 것) ────────────────────────────────────────
# local 프로파일에는 «필요 없다». compose 프로파일에서만 쓴다.
infra-up:    ## DB · 스토리지 · 수집기 기동
	$(COMPOSE) up -d
infra-down:
	$(COMPOSE) down
infra-reset: ## 볼륨까지 지운다 — 콜드스타트 측정용
	$(COMPOSE) down -v

# ── 검사 — 인프라 없이 돈다. 커밋 전에 이것부터 ──────────────────
check: lint test-architecture test-contract test-e2e codegen-check aot-check  ## 구조·계약 전체 검사

test-architecture:  ## 규칙 1~8 + 레지스트리 + 3단 경계 + 제품/고객 오버레이
	uv run pytest tests/architecture -q

test-contract:  ## 포트 적합성 스위트 (구현·조합 공통 1벌)
	uv run pytest tests/contract tests/unit -q

test-e2e:  ## 수직 슬라이스 — 원천에서 DataPack 까지, 인프라 없이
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

# ── 개발 서버 ────────────────────────────────────────────────────
# 포트가 막혀 있으면 «멈추고 알려준다». Next 가 3001 로 슬쩍 옮겨 뜨면
# BFF 는 여전히 3000 을 부르므로 화면이 «정상처럼 보이는 채로» 비어 버린다.
API_PORT ?= 8000
WEB_PORT ?= 3000
export ARDP_API_BASE_URL ?= http://localhost:$(API_PORT)
export ARDP_WEB_ORIGIN   ?= http://localhost:$(WEB_PORT)

# 두 서버를 한 터미널에서 띄우면 «한쪽만 죽는» 문제가 생긴다.
# Ctrl+C 는 포그라운드(API)만 잡고, 백그라운드로 던진 프론트는 살아남는다.
# 그러면 다음 실행에서 3000 이 막혀 있고, 원인이 눈에 안 보인다.
# trap 으로 나갈 때 «둘 다» 정리한다.
dev: dev-check  ## 프론트 + API 동시에 (Ctrl+C 하면 둘 다 내려간다)
	@echo "  API   http://localhost:$(API_PORT)/docs"
	@echo "  화면  http://localhost:$(WEB_PORT)"
	@echo
	@trap 'echo; tools/dev.sh free $(API_PORT) $(WEB_PORT)' EXIT INT TERM; \
	 ( cd frontend && pnpm dev ) & \
	 ARDP_PROFILE=$(PROFILE) uv run uvicorn ardp.app.api.main:app --reload --port $(API_PORT)

dev-api: ## API 만 (8000) — Swagger 는 /docs
	@FORCE=$(FORCE) tools/dev.sh check $(API_PORT)
	ARDP_PROFILE=$(PROFILE) uv run uvicorn ardp.app.api.main:app --reload --port $(API_PORT)

dev-web: ## 화면 + BFF 만 (3000). API 가 떠 있어야 데이터가 찬다
	@FORCE=$(FORCE) tools/dev.sh check $(WEB_PORT)
	cd frontend && pnpm dev

dev-check:
	@FORCE=$(FORCE) tools/dev.sh check $(API_PORT) $(WEB_PORT)

dev-down:  ## 두 포트의 리스너를 종료한다
	@tools/dev.sh free $(API_PORT) $(WEB_PORT)

dev-doctor:  ## 서버가 «어느 파일을» 물고 있는지 — 리로드가 안 먹을 때
	@uv run python -c "import ardp.app.api.main as m; \
	 print('module :', m.__file__); \
	 print('routes :', sorted({r.path for r in m.app.routes}))"

dev-ports:  ## 지금 누가 잡고 있는지만 본다
	@FORCE=0 tools/dev.sh check $(API_PORT) $(WEB_PORT) && echo "  둘 다 비어 있다"
# OTEL=console  스팬을 콘솔로 (collector 불필요)
# OTEL=otlp     observability.endpoint 로 보낸다 (make infra-up 필요)
OTEL ?= off
_OTEL_ENV = $(if $(filter console,$(OTEL)),ARDP_OBSERVABILITY__ENABLED=true ARDP_OBSERVABILITY__CONSOLE=true,)\
$(if $(filter otlp,$(OTEL)),ARDP_OBSERVABILITY__ENABLED=true,)

run:  ## 파이프라인 1회 — 워크플로우 엔진 없이. OTEL=console 로 스팬을 본다
	$(_OTEL_ENV) ARDP_PROFILE=$(PROFILE) uv run ardp-engine run $(if $(PARTITION),--partition "$(PARTITION)",)

trace:  ## 스팬을 콘솔로 보며 1회 실행 — 계측이 «실제로» 나오는지 확인
	@$(MAKE) run OTEL=console PARTITION="$(PARTITION)"
lineage:  ## 산출물 → 원본 역추적. RUN_ID= 를 준다
	ARDP_PROFILE=$(PROFILE) uv run ardp-engine lineage --run-id "$(RUN_ID)" $(if $(PARTITION),--partition "$(PARTITION)",)
doctor:  ## 지금 어떤 구현이 조립됐는지 한 화면
	ARDP_PROFILE=$(PROFILE) uv run ardp-engine doctor
# ── 워크플로우 엔진 UI ──────────────────────────────────────────
# DAGSTER_HOME 은 «존재하는 절대 경로»여야 한다. 두 가지를 조심한다.
#
#   1. $(PWD) 는 make 의 내장 변수가 아니다. 셸이 export 해 줘야 하는데
#      MSYS make(Git Bash)에는 넘어오지 않아 빈 문자열이 된다. 그러면
#      DAGSTER_HOME=/.ardp/dagster 가 되고 MSYS 가 C:/msys64/... 로 번역한다.
#      make 의 내장 변수는 $(CURDIR) 다.
#   2. $(CURDIR) 은 Git Bash 에서 /d/AIRDP/... 형태의 POSIX 경로다.
#      네이티브 윈도우 파이썬은 이것을 이해하지 못한다.
#
# 그래서 «파이썬에게 물어본다» — 어느 OS 든 자기 규칙의 절대 경로를 돌려준다.
ui:  ## 워크플로우 엔진 UI (오케스트레이터를 «켤» 때만)
	@mkdir -p .ardp/dagster
	@DAGSTER_HOME="$$(uv run python -c 'import pathlib; print(pathlib.Path(".ardp/dagster").resolve())')"; \
	 echo "  DAGSTER_HOME=$$DAGSTER_HOME"; \
	 echo "  UI  http://localhost:3070"; \
	 DAGSTER_HOME="$$DAGSTER_HOME" uv run dagster dev -p 3070 \
	   -m ardp.app.orchestrator.definitions

# ── 아티팩트 — 개발 언어와 배포 형식은 다르다 ────────────────────
aot:  ## AOT 레지스트리 생성 — Nuitka 빌드 «전»에 반드시
	uv run python tools/aot_registry.py --out backend/ardp-autoconfigure/src/ardp/autoconfigure

aot-check:  ## 설치된 entry point 가 모듈 기술서와 일치하는지 (CI용)
	uv run python tools/aot_registry.py --check --out backend/ardp-autoconfigure/src/ardp/autoconfigure

build-engine: aot  ## Python → Nuitka → Native Executable
	uv run python -m nuitka @build/nuitka/engine.args

smoke-engine:  ## 컴파일 성공은 검증이 아니다 — 실제로 도는지 본다
	ARDP_PROFILE=$(PROFILE) build/nuitka/smoke.sh

images:  ## 아티팩트 3벌
	docker build -f build/Dockerfile.engine       --build-arg EXTRAS=$(EXTRAS) -t ardp-engine .
	docker build -f build/Dockerfile.orchestrator -t ardp-orchestrator .
	docker build -f build/Dockerfile.web          -t ardp-web .

# ── 배포 ────────────────────────────────────────────────────────
deploy:  ## PROFILE=dev|prod
	helm upgrade --install ardp deploy/chart -f deploy/values/$(PROFILE).yaml
template:
	helm template ardp deploy/chart -f deploy/values/$(PROFILE).yaml > /dev/null && echo "ok: $(PROFILE)"

clean:  ## 로컬 산출물 제거 (.ardp/ 는 생성물이다)
	rm -rf .ardp
