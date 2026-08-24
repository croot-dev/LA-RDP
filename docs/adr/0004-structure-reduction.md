# ADR 0004 — 구조 축소: 모듈을 지우고 경계를 두 개만 남긴다

- 상태: 채택 (Accepted)
- 날짜: 2026-08-12
- 대체하는 것: ADR 0001~0002 의 «모듈 + starter + autoconfigure» 조립 모델 (해당 부분)

## 맥락

초기 설계는 Spring Boot 의 모듈 구조를 그대로 옮겼다 — `ardp-core` 위에
포트별 모듈(store 4종 · extractor · llm · domain-agent · runner)을 벌려 놓고,
`ardp-autoconfigure` 가 entry point 를 읽어 조건부로 조립하고,
`ardp-starter` 가 고객사별 조합을 담고, `product/` + `customer/` 오버레이가
제품 정의를 병합했다.

문제는 **그 유연성을 아직 아무도 요구하지 않았다는 것**이다. 교체 가능한
구현은 대부분 스캐폴드(`NotImplementedError`)로 남아 있고, 고객사는 아직
한 곳도 없다. 반면 비용은 이미 실재한다 — 모듈 17개의 pyproject,
설정이 흐르는 4겹(모듈 리소스 → application.yaml → 프로파일 → 환경변수),
포트/어댑터/자동조립 3중 간접, 그리고 그것을 지키는 아키텍처 테스트 11벌.

동시에 두 가지 사실이 확정됐다.

1. **파싱 · 청크 · 임베딩 · 도메인 분석은 외주 업체가 만들고, 도커 이미지로 받는다.**
   우리 리포 안에 있을 코드가 아니다.
2. **스토리지는 개발 서버에 이미 설치되어 떠 있다** (PostgreSQL · 벡터 · 그래프 ·
   S3 호환 SeaweedFS). 우리가 프로비저닝하지도, 추상화 계층을 얹지도 않는다.

즉 «교체 가능성»을 포트로 표현할 이유가 사라졌다. 교체 단위는 이제
파이썬 모듈이 아니라 **컨테이너**이고, 결합점은 **`.env` 의 접속 정보**다.

## 결정

### 1. 삭제

| 대상 | 이유 |
|---|---|
| `customer/` | 고객사 오버레이 계층. 고객사가 없고, 폴더는 규칙을 집행하지 않는다 |
| `product/` | 제품 정의 병합 계층. 오버레이가 사라지면 병합할 대상이 없다 |
| `backend/ardp-store-relational` · `-vector` · `-graph` · `-object` | 저장소는 개발 서버의 기성 제품. 접속 정보는 `.env` 가 갖는다 |
| `backend/ardp-extractor` · `ardp-llm` · `ardp-domain-agent` | 외주 도커 서비스가 담당 |
| `backend/ardp-runner` | 실행 단위가 컨테이너로 바뀌어 `JobRunnerPort` 의 자리가 없다 |
| `backend/ardp-starter` | 조합할 구현이 없으면 메타 패키지도 없다 |
| `backend/ardp-autoconfigure` | 조건부 조립을 포기한다 (아래 2번) |
| `backend/ardp-app-cli` | 진입점을 `ardp-app-api` 하나로 모은다 |
| `config/` | 설정 계층을 `.env` 하나로 접는다 (아래 2번) |

### 2. 설정은 **전역 `.env` 하나**

모듈 리소스 → `config/application.yaml` → `application-<profile>.yaml` → 환경변수
로 흐르던 4겹을 폐기한다. 루트 `.env` 가 유일한 설정 소스다.

- 스토리지 접속 정보(PostgreSQL · 벡터 · 그래프 · S3/SeaweedFS)도 여기 들어간다.
- 외주 컨테이너의 엔드포인트도 여기 들어간다.
- `ARDP_PROFILE` · `@conditional_on_property` · entry point 조회는 모두 사라진다.
- 각 모듈은 `pydantic-settings` 로 필요한 값을 직접 읽는다.

새 설정 값을 모듈 로컬에 두지 않는다. 설정이 두 곳에 생기는 순간 «어느 쪽이
이겼는지»를 실행해 봐야 알게 되고, 그것이 원래 지우려던 비용이다.

### 3. `backend/ardp-app-api` = **FastAPI 리버스 프록시, 유일한 문**

백엔드로 들어오는 문은 하나다. 프론트엔드는 **오직 여기만** 바라본다.

```
브라우저 ──REST──► ardp-app-api (FastAPI 리버스 프록시)
                        ├──► 외주 컨테이너 (파싱 · 임베딩 · 분석)
                        ├──► 스토리지 (개발서버: PostgreSQL · 벡터 · 그래프 · SeaweedFS)
                        └──► ardp-app-orchestrator (실행 상태)
```

문이 하나라서 인증 · 관측 · 레이트리밋 · 에러 형식이 한 곳에서 정해진다.
외주 컨테이너의 API 가 바뀌어도 프론트는 `ardp-app-api` 의 계약만 본다.

### 4. 프론트엔드: BFF 제거, `frontend/web` 로 평탄화

- **BFF 를 없앤다.** Next.js Route Handlers(`app/api`) · Drizzle · `ardp_ui`
  스키마 · `server/gateways` 를 제거하고 브라우저가 `ardp-app-api` 를 직접 호출한다.
  `ardp-app-api` 가 이미 그 역할이므로 BFF 는 같은 일을 한 겹 더 하는 것이었다.
- ~~**경로를 평탄화한다.** `frontend/apps/web/src/**` → `frontend/web/**`.~~
  **(2026-08-20 되돌림)** — 지금은 `frontend/apps/portal` 이다. 독립 배포가 필요한 화면이
  생기면 `frontend/apps/<새 앱>` 으로 늘린다 (CLAUDE.md 4장). 아래 「무엇을 포기했는가」의
  「두 번째 앱이 생기면 되돌리면 된다」가 실제로 실행됐다.

## 결과

남는 백엔드 모듈은 여섯이다.

```
backend/
├── ardp-core/             doctor·demo 뼈대 · 로깅 형식   ← 2026-08-21 축소 (CLAUDE.md 1장)
├── ardp-app-api/          FastAPI 리버스 프록시 ← 유일한 문
├── ardp-app-orchestrator/ Dagster 자산 (얇음)
├── ardp-connector/        수집
├── ardp-governance/       판정
└── ardp-packager/         AIReadyDataPack 봉인
```

**지키는 것** — 계보(~~`ArtifactRef.digest`~~ ([ADR 0012 §5(a)](0012-execution-unit-job-file.md) 로 삭제) ·
`StepRequest.inputs` · `OperationManifest`)와 `AIReadyDataPack` 의 봉인 구조는 그대로다.
이것이 제품 가치이고, 이번 축소는 그 주변의 «조립 기계»만 걷어낸 것이다.

## 무엇을 포기했는가

| 채택하지 않은 대안 | 왜 |
|---|---|
| **포트/어댑터를 남기고 어댑터만 도커 호출로 교체** | 구현이 하나뿐인 포트는 간접만 남은 인터페이스다. 두 번째 구현이 실제로 생길 때 되살리는 편이 싸다 |
| **`.env` 대신 `config/application.yaml` 유지** | 접속 정보 · 엔드포인트가 대부분 시크릿이라 어차피 환경변수로 주입된다. 두 소스가 겹치면 «어느 쪽이 이겼는지»를 실행해 봐야 안다 |
| **BFF 유지, 게이트웨이만 `ardp-app-api` 로 통일** | `ardp-app-api` 가 이미 인증 · 집계 · 에러 형식을 갖는다. BFF 는 같은 일을 한 겹 더 하면서 배포 단위만 늘린다 |
| **`frontend/apps/web` 모노레포 구조 유지** | 두 번째 앱이 생기면 되돌리면 된다. 앱 하나에 3단 중첩은 경로 비용만 낸다 |

**잃는 것** — 구현을 설정으로 갈아끼우는 능력. 지금은 컨테이너를 갈아끼운다.
없어서 아쉬운 편이, 있는데 아무도 안 쓰는 편보다 낫다.

## 이 결정이 틀렸다면 무엇을 보고 아는가

- **두 번째 고객사가 다른 벡터DB/그래프DB 를 요구하는데** `.env` 의 접속 정보
  변경으로 끝나지 않고 코드를 고쳐야 한다 → 저장소 포트를 지운 것이 이르다.
- **외주 컨테이너를 호출하는 코드가 `ardp-app-api` 안에서 분기하기 시작한다**
  (`if provider == …`) → `ardp-app-api` 가 프록시를 넘어 로직을 갖기 시작한 것이다.
- **`.env` 가 100줄을 넘고 «어느 환경의 값인지» 주석으로 구분해야 한다**
  → 프로파일 계층을 지운 대가가 나타난 것이다. 그때는 `.env.<env>` 파일 분리로
  최소한만 되살린다 — `application.yaml` 4겹으로 돌아가지 않는다.
- **프론트에 서버 전용 상태(저장한 검색 · 대시보드 배치)가 필요해진다**
  → BFF 를 지운 대가. 그 상태는 `ardp-app-api` 뒤의 API 로 올린다, Next 서버로 되돌리지 않는다.

## 어떤 테스트가 이 결정을 집행하는가

| 규칙 | 테스트 |
|---|---|
| `ardp-core` 는 인프라를 모른다 | `test_01_boundary` (유지) |
| 설정을 읽는 경로는 `.env` 뿐이다 — 모듈 로컬 `config`/`application.yaml` 금지 | `test_02_config` (**전면 재작성**) |
| `ardp-app-orchestrator` 를 지워도 파이프라인이 돈다 | `test_03_orchestrator_free` — **현행 규칙표에서 내려감** (CLAUDE.md 2장). 설계 원칙으로는 유지 |
| 모듈은 형제 모듈을 import 하지 않는다 | `test_06_module_independence` (유지) |
| 오케스트레이터가 로직을 갖지 않는다 | `test_09_orchestrator_thinness` (유지) |
| 관측 SDK 는 조립하는 곳에만 | `test_11_observability` (**대상 모듈 교체** — autoconfigure → app-api) |
| **프론트는 `ardp-app-api` 외의 백엔드 주소를 모른다** | `test_05_frontend_boundary` (**재작성** — BFF 겹 검사 → `ardp-app-api` 단일 주소 검사). eslint `no-restricted-syntax` 가 `lib/` 밖의 절대 URL 리터럴을 함께 막는다 |
| **`ardp-app-api` 는 프록시다** — 도메인 로직/저장소 직접 접근 금지 | **신규** |

전제가 사라져 **제거**하는 테스트:
`tests/architecture/test_04_port_registry.py` · `test_07_autoconfiguration.py` ·
`test_10_product_overlay.py` · `tests/unit/test_product_overlay.py` ·
`tests/contract/test_port_conformance.py` · `tests/contract/test_object_store_s3.py` ·
`tests/e2e/test_cli_console.py`

## 적용

삭제는 `rm` 이 아니라 **`_to_delete/` 로 이동**한다. 확인은 사람이 하고,
되살릴 것이 없다고 판단한 뒤에 통째로 지운다.

```powershell
git switch -c chore/adr-0004-structure-reduction
pwsh -File tools/cleanup-adr-0004.ps1 -DryRun   # 무엇이 움직이는지 먼저 본다
pwsh -File tools/cleanup-adr-0004.ps1
make env && make install
```

**이미 반영된 것** — `README.md` · `frontend/README.md` · `pyproject.toml` ·
`Makefile` · `.gitignore` · `.env.example` · `frontend/pnpm-workspace.yaml` ·
`frontend/package.json` · `frontend/web/*`(설정 · `lib/api.ts` · `layout.tsx` ·
개요 페이지 · 두 loader) · `frontend/packages/ui`.

**남은 것** — 스크립트 실행 후 손대야 한다:

- `backend/ardp-app-api` — 실제 리버스 프록시 구현 (지금은 REST 표면)
- `backend/ardp-core` — `.env` 를 `pydantic-settings` 로 직접 읽도록. 사라진
  `ardp.autoconfigure.bootstrap()` / `Environment` 참조 제거
- `tests/architecture/` — `test_02_config` · `test_05_frontend_boundary` ·
  `test_11_observability` 재작성, `ardp-app-api` 프록시 규칙 신규 1건
- `build/` — `Dockerfile.engine` 의 `EXTRAS` 인자, AOT 단계 제거
- `contracts/openapi.json` → `make codegen` 재생성
- `deploy/` — 사라진 모듈을 참조하는 values/차트
- `infra/compose` — 개발 서버를 로컬에서 흉내내는 용도로만 남긴다

### 옛 규칙 3 이 비는 문제

`ardp-runner`(`JobRunnerPort`)를 지우면 「오케스트레이터를 지워도 파이프라인이
돈다」를 **무엇이 보장하는지**가 빈다. 지금 문서는 Dagster 자산이 K8s Job 으로
엔진 바이너리를 직접 띄우는 것으로 적었다. 이 부분은 별도 ADR 로 정리한다.
