# ARDP — AI Ready Data Platform

문서를 넣으면 **AI Ready Data**(큐레이션 + 리니지 + 거버넌스 판정)가 나온다.

```bash
make env && make install && make install-modules   # 설정 · 검사환경 · 모듈별 런타임환경
make infra-up                                      # Postgres(둘) + SeaweedFS
make doctor                                        # 여섯 컴포넌트가 «자기 환경에서» 서는가
make check                                         # 구조 · 계약 · 수직슬라이스
make dev                                           # `ardp-app-api`(:8000) + 화면(:3000)
```

> **문서는 [`docs/`](docs/) 에 있다.**
> [`docs/architecture.md`](docs/architecture.md) — **전체 그림** (mermaid)
> [`docs/guide/`](docs/guide/) — 컴포넌트별 **개발 전 가이드**
> [`docs/components/`](docs/components/) — 컴포넌트별 **개발 후 사실** · `drift.md`
> [`contracts/interface.md`](contracts/interface.md) — **인터페이스 명세** (외주가 읽는 계약)
> [`docs/adr/`](docs/adr/) — 왜 그렇게 정했는가. 각 결정은 그것을 집행하는 테스트를 갖는다
>
> 구조 축소(모듈 17개 → 6개, 설정 4겹 → `.env` 하나)는 적용이 끝났다 —
> [ADR 0004](docs/adr/0004-structure-reduction.md). 파싱·임베딩·도메인 분석은
> **외주 컨테이너**의 몫이라 아직 붙지 않았다 —
> [인터페이스 명세](contracts/interface.md).

---

## 두 개의 선

이 리포에서 굵은 선은 둘뿐이다.

```
① 프론트와 백엔드 사이 — 문이 하나다 (ardp-app-api)
② 우리 코드와 남의 코드 사이 — 남의 것은 전부 컨테이너 · 접속 정보는 .env
```

나머지는 선이 아니라 폴더다. 예전에는 포트 · 어댑터 · 스타터 · 자동조립으로
선을 여러 겹 그었는데, **교체 단위가 파이썬 모듈이 아니라 컨테이너로 바뀌면서**
그 겹들이 비용만 남겼다. 지금은 컨테이너를 갈아끼우고 `.env` 를 고친다.

---

## 최상위에서 경계가 보인다

```
ardp/
├── .env             ← 유일한 설정 소스. 접속 정보 · 엔드포인트 전부 여기
├── pyproject.toml   부모 프로젝트 — 모듈 목록 + 버전 고정. 코드 없음
├── backend/         파이썬 모듈들 (ardp-*)
├── frontend/        Next.js — 화면만. BFF 없음
├── contracts/       두 경계가 공유하는 유일한 것 (openapi.json)
├── build/           Dockerfile + Nuitka 인자  ← 아티팩트를 만드는 곳
├── infra/           docker compose — 로컬에서 흉내낼 때만
├── deploy/          Kubernetes — 앱 Deployment + 작업 Job
└── seed/  tests/  tools/  docs/
```

**상태 있는 것은 개발 서버, 실행되는 것은 `deploy/`.**
PostgreSQL · 벡터DB · 그래프DB · S3 호환 스토리지(SeaweedFS)는 개발 서버에
이미 설치되어 떠 있다. 우리가 프로비저닝하지 않고, 추상화 계층도 얹지 않는다.
아는 것은 `.env` 의 접속 정보뿐이다.

### backend/ — 워크스페이스 «안» 넷, «밖» 둘

```
backend/
├── ardp-app-api/          FastAPI 리버스 프록시  ← 유일한 문
├── ardp-app-orchestrator/ Dagster 배선           ← 순서와 트리거만
├── ardp-governance/       판정
├── ardp-packager/         AIReadyDataPack 봉인
│
├── ardp-connector-v2/     수집        ← 워크스페이스 «밖». 자기 uv.lock · 자기 tests/
└── ardp-extractor/        파싱·청크    ← 외주가 준 것. 한 줄도 고치지 않는다
```

**패키지 이름은 컴포넌트가 «선언한다»** — 공유 네임스페이스(`ardp.`)는
`ardp-core` 와 함께 없어졌다. 정본은 각 `pyproject.toml` 의
`[tool.hatch.build.targets.wheel] packages` 이고, `tests/architecture/test_01` 의
`package_name()` 이 그것을 읽는다. **표를 손으로 맞추지 않는다.**

| 모듈 | 패키지 | 역할 |
|---|---|---|
| `ardp-app-api` | `src` | 인증 · 라우팅 · 관측. **로직을 갖지 않는다** |
| `ardp-app-orchestrator` | `orchestrator` | 순서 · 트리거 · 상태. 일은 컴포넌트가 한다 |
| `ardp-governance` | `governance` | 규칙 판정 + 근거 + 사용조건 |
| `ardp-packager` | `packager` | 구획 digest 로 팩을 봉인한다 |
| `ardp-connector-v2` | `connector` | 원천에서 문서를 가져온다 |
| `ardp-extractor` | `pipeline` | 파싱 · 구조화 · 청크 (외주) |

**여기 없는 것** — `ardp-core` · `ardp-connector`(v1) · `store-*` · `llm` ·
`domain-agent` · `runner` · `starter` · `autoconfigure` · `app-cli`. 지웠다.
`ardp-core` 는 2026-09-01 에 마지막으로 지워졌고, 그것이 공유하던 `doctor`/`demo`
뼈대 40줄은 컴포넌트마다 `console.py` 로 한 벌씩 들어갔다.

---

## ① 문은 하나다 — `ardp-app-api`

```
브라우저 ──fetch/TanStack Query──► ardp-app-api (FastAPI 리버스 프록시)
                                        ├──► 외주 컨테이너 (파싱 · 청크 · 임베딩 · 분석)
                                        ├──► 스토리지 (개발서버: PG · 벡터 · 그래프 · SeaweedFS)
                                        └──► ardp-app-orchestrator (실행 상태)
```

프론트엔드는 **오직 이 주소 하나**를 안다. 다른 백엔드 주소가 프론트 코드에
나타나면 CI 가 깬다.

문을 하나로 모으면 다음이 한 곳에서 정해진다 — 인증 · 관측 트레이스의 뿌리 ·
레이트리밋 · 에러 응답 형식 · CORS. 여러 곳에 흩어지면 «어디까지 적용됐는지»를
사람이 기억해야 하고, 그건 언젠가 틀린다.

**`ardp-app-api` 는 프록시다.** 여기에 도메인 로직이 들어오면 (`if provider == …`,
저장소 직접 조회) 그것은 프록시가 아니라 또 하나의 백엔드다. 그 순간
「문이 하나」라는 말은 이름만 남는다.

### 프론트에는 BFF 가 없다

Next.js Route Handlers(`app/api`) · Drizzle · `ardp_ui` 스키마 · `server/gateways`
를 **제거했다.** `ardp-app-api` 가 이미 그 일을 하므로 BFF 는 같은 일을 한 겹 더 하면서
배포 단위와 스키마 하나를 더 만들 뿐이었다.

UI 전용 상태(저장한 검색 · 대시보드 배치 · 사용자 설정)가 필요해지면
**`ardp-app-api` 뒤의 API 로 올린다.** Next 서버로 되돌리지 않는다.

---

## ② 설정은 `.env` 하나

```
.env  ─────►  각 모듈이 pydantic-settings 로 직접 읽는다
```

예전에는 넷이었다 — 모듈 리소스 → `config/application.yaml` →
`application-<profile>.yaml` → 환경변수. 그 계층과 `config/` 폴더,
`ardp-autoconfigure` 모듈(entry point 수집 · `@conditional_on_property` ·
`bootstrap()`)을 **전부 지웠다.**

`.env` 가 갖는 것:

```bash
ARDP_PG_DSN=postgresql://…            # 개발서버 PostgreSQL
ARDP_VECTOR_URL=…                     # 개발서버 벡터DB
ARDP_GRAPH_URL=…                      # 개발서버 그래프DB
ARDP_S3_ENDPOINT=…                    # SeaweedFS (S3 호환)
ARDP_S3_ACCESS_KEY=…  ARDP_S3_SECRET_KEY=…
ARDP_EXTRACTOR_URL=http://…           # 외주 컨테이너
ARDP_EMBEDDER_URL=http://…            # 외주 컨테이너
ARDP_OTEL_EXPORTER=…
```

**설정을 두 곳에 두지 않는다.** 겹치는 순간 「어느 쪽이 이겼는지」를
실행해 봐야 알게 되고, 그것이 원래 지우려던 비용이다.
`test_02_config` 가 모듈 안의 `application.yaml`·로컬 config 로더를 금지한다.

`.env` 가 길어져 환경 구분이 필요해지면 `.env.<env>` 파일 분리까지만 되살린다.
4겹으로 돌아가지 않는다.

---

## 남의 코드는 전부 컨테이너

파싱 · 청크 · 임베딩 · 도메인 분석은 **외주 업체가 만들고 도커 이미지로 받는다.**
우리 리포에 소스가 없다. 그래서 `ardp-extractor` · `ardp-llm` ·
`ardp-domain-agent` 가 사라졌고, 실행 단위가 컨테이너로 바뀌면서
`ardp-runner`(`JobRunnerPort`)의 자리도 없어졌다.

우리가 지키는 것은 **경계의 계약**이다.

| 우리가 정하는 것 | 외주가 정하는 것 |
|---|---|
| 입력/출력 스키마 (`StepRequest` · `StepManifest`) | 내부 구현 · 모델 · 라이브러리 |
| `operation_version` · `model_version` 을 응답에 실을 의무 | 그 값이 무엇인지 |
| 산출물을 어디에 쓰고 어떤 digest 를 돌려줄지 | 어떻게 쓸지 |

버전 값을 안 실어 주는 이미지는 **받지 않는다.** 그것이 없으면 계보가
「기록」이 아니라 「사후 추정」이 되고, 계보를 제품 가치로 내세울 수 없다.

---

## 규칙 — CI 가 지킨다

| # | 규칙 | 강제 장치 |
|---|------|----------|
| 2 | **설정을 읽는 경로는 `.env` 뿐이다** | `test_02_config` |
| 3 | **`ardp-app-orchestrator` 를 지워도 파이프라인이 돈다** | `test_03_orchestrator_free` |
| 4 | **모듈은 형제 모듈을 import 하지 않는다** — **예외 없다** | `test_06_module_independence` |
| 5 | **네이티브 빌드에서 깨질 코드가 없다** | `test_08_native_artifact` |
| 6 | **오케스트레이터가 로직을 갖지 않는다** | `test_09_orchestrator_thinness` |
| 7 | **`ardp-app-api` 는 프록시다** — 도메인 로직·저장소 직접 접근 금지 | 신규 |
| 8 | **프론트는 `ardp-app-api` 외의 주소를 모른다** | 신규 |
| 9 | **관측은 표준 위에 얹고, SDK 는 조립하는 곳에만** | `test_11_observability` |

아홉 규칙 모두 사람의 주의력이 아니라 **CI가 지킨다.**

> 예전 규칙 5(조건 없는 자동조립 없음)·8(고객 오버레이가 고정 항목을 덮지 못함)은
> 자동조립과 `product/`·`customer/` 와 함께 사라졌다. **폴더는 규칙을 집행하지 않는다** —
> 그래서 폴더도 규칙도 같이 지웠다. 고객사별 차이가 실제로 생기면 그때
> 「데이터로 표현되고 테스트로 집행되는」 형태로 다시 만든다.

---

## 기술 스택 — 개발 언어와 배포 아티팩트를 «분리해서» 적는다

| 구분 | 항목 | 기술 |
|---|---|---|
| 공통 | Web 개발 언어 | TypeScript |
| Frontend | 웹 프레임워크 | Next.js (App Router) |
| Frontend | UI 라이브러리 | shadcn/ui |
| Frontend | 스타일링 | Tailwind CSS |
| Frontend | Form | React Hook Form |
| Frontend | 시각화 | Apache ECharts |
| Frontend | 서버 상태 관리 | TanStack Query |
| Frontend | HTTP Client | fetch → **`ardp-app-api` 직접 호출** |
| **`ardp-app-api`** | **프레임워크** | **FastAPI (리버스 프록시)** |
| **Application** | **개발 언어** | **Python 3.11+** |
| **Application** | **Build Compiler** | **Nuitka** |
| **Application** | **배포 Artifact** | **Native Executable** |
| 공통 | JS Package Manager | pnpm |
| Application | Python Package Manager | uv |
| 공통 | 테스트 | Vitest / Playwright / pytest |
| 배포 | Web Runtime | Node.js |
| 배포 | Application Runtime | Native Executable (인터프리터 없음) |
| 배포 | Packaging | OCI Container |

**아키텍처 문서상의 언어는 여전히 Python 이다.** 바뀐 것은 배포 형식뿐이며,
C 프로젝트로 전환하는 것이 아니다. 유지보수는 계속 Python 소스로 한다.

```
Python Source → Nuitka → (C 컴파일 과정) → Native Executable
```

---

## 아티팩트

```
ardp-web@sha256:AAA           TypeScript  →  next build     →  Node.js
ardp-engine@sha256:BBB        Python      →  Nuitka         →  Native Executable
ardp-orchestrator@sha256:CCC  Python      →  (컴파일 안 함)  →  CPython
+ 외주 이미지들                (우리가 빌드하지 않는다 — digest 로 고정만 한다)
```

| | 무엇이 들어가는가 | 왜 |
|---|---|---|
| `ardp-engine` | core · connector · governance · packager · api | 제품의 지적 자산. 소스 비노출 |
| `ardp-orchestrator` | 자산 선언 · 순서 · 풀 설정 | 알고리즘이 없어 보호할 것이 없고, Dagster 는 동적 로딩이라 컴파일과 궁합이 나쁘다 |

> **이 표는 아직 «목표»다.** 빌드는 미뤄 두었고, 지금 실제로 뜨는 것은
> DataConnector(`:8100`)와 `ardp-app-api`(`:8000`)의 CPython 프로세스다.
> `ardp-engine` CLI 는 [ADR 0005](docs/adr/0005-component-dispatch.md) 로 자리가
> 사라졌다 — 단계를 «어디서 돌릴까»가 아니라 «누가 담당하는가»의 문제가 됐기 때문이다.

**오케스트레이터는 파이프라인을 직접 실행하지 않는다.** 담당 컴포넌트에 HTTP 로
단계를 보낸다.

```
Dagster 자산 → op → StepDispatcher ──POST──▶ 담당 컴포넌트의 /step
                                              collect → DataConnector
                                              parse … → 외주 컨테이너
```

덕분에 오케스트레이터 이미지는 파이프라인 로직도 컴포넌트 구현도 **import 하지
않는다.** 규칙 3이 문서가 아니라 «모듈별 런타임 환경 수준»에서 보장된다 —
`ardp-app-orchestrator/.venv` 에는 `boto3` 도 형제 모듈도 없다
([ADR 0006](docs/adr/0006-per-module-environments.md)).

---

## Dagster 는 «네 조각»으로 나뉜다

「Dagster 파이프라인」이라고 부르는 것 안에 서로 다른 네 가지가 섞여 있다.
각각 다른 곳에 놓아야 엔진을 바꿀 수 있다.

| 무엇 | 어디 | 아티팩트 | Dagster 를 아는가 |
|---|---|---|---|
| **파이프라인 로직** (진짜 일) | `ardp-core/…/pipeline/` | `ardp-engine` (컴파일됨) | 모른다 |
| **자산 선언** (순서 · 풀 · 메타데이터) | `ardp-app-orchestrator/…/assets.py` | `ardp-orchestrator` | 안다 — 유일한 구역 |
| **인스턴스 설정** (스토리지 · 런 런처) | `deploy/dagster/dagster-<env>.yaml` | ConfigMap | Dagster 제품의 스키마 |
| **실행 위치** (Job · 자원) | `deploy/jobs/pipeline-run.yaml` | K8s | 모른다 |

### 자산이 파이프라인 로직을 import 하면 «안 되는» 이유

오케스트레이터 이미지는 컴파일되지 않는다. 자산이 `step_extract` 를 직접 부르면
파이프라인 소스가 그 이미지로 따라 들어오고, **엔진을 컴파일해 감춘 의미가 사라진다.**

그래서 자산은 «무엇을 실행할지»만 말한다. 본문은 항상 한 줄이고,
`test_09_orchestrator_thinness.py` 가 20줄 상한 · 로직 import 금지 · 풀 미지정 금지를 강제한다.

### 자산과 기능을 나눈다 — asset = 상태, op = 호출

```
@asset         엔진 호출이 «한 번»인 단계
@graph_asset   엔진 호출이 «여러 번»인 단계. 안에서 op 들이 이어진다
@op            엔진 호출 «한 번» + 재시도 · 풀 · 파드 크기 정책
```

나누는 이유는 셋이다 — **임베딩만 따로 재시도**, **파싱(CPU)과 임베딩(GPU 대기)의
풀 분리**, **op 마다 다른 파드 크기**(`k8s_job_executor`).

**op 에는 «기능»이 아니라 «호출»만 담는다.**

### IOManager 는 «봉투»만 나른다

기본 `fs_io_manager` 는 반환값을 로컬 디스크에 쓴다. `K8sRunLauncher` 에서는 단계마다
파드가 달라 앞 단계의 파일을 읽지 못한다 — **로컬에서는 되고 운영에서만 깨진다.**

`PointerIOManager` 가 S3(SeaweedFS)에 위임해 `artifact_uri` 만 건넨다.
실제 데이터는 엔진이 이미 저장소에 썼고 Dagster 는 다시 옮기지 않는다.
봉투에 16KB 상한을 두어, 데이터를 태우려 하면 그 자리에서 실패한다.

### `.env` 와 `deploy/dagster/` 를 섞지 않는 이유

`.env` 는 **ARDP 의 설정**이다 — 우리가 소유한다.
`dagster.yaml` 은 **Dagster 제품의 설정 스키마**다 — 우리가 소유하지 않는다.

엔진을 Argo 로 바꾸면 `deploy/dagster/` 는 통째로 사라지고 `.env` 는 그대로여야 한다.

---

## 네이티브 빌드에서 반드시 지킬 것

Nuitka standalone 은 아래를 그대로 두면 **조용히** 실패한다.

| 함정 | 대응 | 검사 |
|---|---|---|
| 리포 구조를 가정한 경로 (`__file__` 부모 거슬러 올라가기) | `.env` 경로를 환경변수로 주입 | `test_08` |
| 패키지 리소스를 `open()` 으로 읽기 | `importlib.resources` | `test_08` |

> entry point 조회 함정(dist-info 부재)과 그 대응인 **AOT 레지스트리 생성 단계는
> 자동조립과 함께 사라졌다.** `tools/aot_registry.py` 는 존재 이유가 없다.

공식 문서 권고대로 `standalone` 을 먼저 통과시킨 뒤 필요하면 `onefile` 로 간다.
자세한 것은 [`build/README.md`](build/README.md).

---

## 계보는 «장식»이 아니라 자료구조다

ARDP 가 파는 것은 청크 묶음이 아니다. 그건 어느 파이프라인이나 만든다.
상품이 되는 지점은 소비하는 쪽이 다음에 답을 얻을 때다.

```
Source ──▶ Artifact ──▶ Operation ──▶ Artifact ──▶ … ──▶ AIReadyDataPack
```

**이 사슬은 축소 대상이 아니다.** 오히려 처리를 외주 컨테이너에 맡기면서
더 중요해졌다 — 남이 만든 이미지가 무엇을 했는지 말할 수 있는 유일한 근거다.

계보를 «기록»으로 만드는 것은 셋이다.

| 어디 | 답하는 질문 |
|---|---|
| `pipeline_file_event` (오케스트레이터 소유) | 「이 파일이 언제 어느 상태를 지났어?」 |
| `JobReport.component_version` (응답 의무) | 「어떤 버전이 처리했어?」 |
| `DataPackManifest` 의 구획 digest (packager 소유) | 「내가 받은 것이 만들어진 그것인가?」 |

> **2026-08-20 — 이 셋은 `ardp.core` 에 있지 않다.** 각각을 «내는» 컴포넌트가 소유한다.
> 컴포넌트끼리는 HTTP+JSON 으로 만나고 외주는 우리 파이썬을 import 할 수 없으므로,
> 파이썬 dataclass 는 계약이 아니라 «우리 쪽 표현»이다. **계약의 정본은
> [`contracts/interface.md`](contracts/interface.md)** 이고, `component_version` 을
> 응답에 싣는 것이 외주와의 협상 조건이다.
> 옛 계약(`ArtifactRef` · `StepRequest` · `OperationManifest` · `StepManifest`)은
> ADR 0012 로 대체됐다 — [`docs/components/ardp-core/drift.md`](docs/components/ardp-core/drift.md).

### 단계 이름의 단일 진실

`Step` 열거형 하나 (`orchestrator/state.py`). 예전에는 같은 이름이 여러 곳에 문자열로
흩어져 있었고, **서로 어긋나도 아무도 실패하지 않았다.**

전이는 그 이름들이 아니라 **파일 한 행의 `status` 컬럼**으로 이어진다.

```
DISCOVERED → INGESTED → EXTRACT_SUBMITTED → EXTRACTED
           → ANALYZE_SUBMITTED → ANALYZED → DELIVERED      (실패는 FAILED)
```

**모르는 이름을 만나면 죽지 않고 `None` 을 준다** (`Step.parse()`). 롤링 중에는
옛 컴포넌트와 새 컴포넌트가 같이 떠 있고, 담당이 아닌 단계 이름 때문에 죽을 이유가
없다 — [ADR 0011](docs/adr/0011-replaceable-without-downtime.md) §2.

---

## AIReadyDataPack — 봉인된 산출물

```
datapack.json
├── manifest        ← 나머지 전부를 구획 digest 로 «봉인»한다
├── data            청크 · 임베딩
├── semantic        엔티티 · 관계 · 분류체계
├── governance      판정 + 규칙 + 근거 + 사용조건
├── provenance      원천 URI · 원본 해시 · 수집 시각 · 생산자
├── lineage         입력 digest → 연산 → 출력 digest
└── execution       엔진 digest · 연산 버전 · 모델/프롬프트 버전
```

**manifest 는 목차가 아니라 봉인이다.** 구획마다 digest 를 담으므로 팩을 받은 쪽이
우리에게 묻지 않고 「내가 받은 것이 만들어진 그것인가」를 혼자 확인한다.

```bash
# 계보 조회 명령은 `ardp-engine` 과 함께 사라졌다 (ADR 0005).
# 팩을 소유하는 컴포넌트가 생기면 `ardp-app-api` 의 /lineage 로 돌아온다.
$ <계보 조회>  RUN_ID=run-a29d51657ff94ca4
pack=pack-…  classification=confidential

원본 (provenance)
  handbook/ardp-overview.md      sha256:8127c5f843a0…  local

계보 (lineage) — 출력에서 입력으로 접는다
  collect  0입력 → 1출력 · parse 1→1 · chunk 1→1 · embed 1→1 · govern 2→1

실행 (execution)
  embed  v1  engine=dev-unpinned  model=local-hash-384
```

`ardp-app-api` 의 `/api/v1/lineage` 와 화면의 `/lineage` 도 같은 것을 보여준다 — **다만 지금은
비어 있다.** 그 라우트는 삭제된 저장소 포트에 기대고 있어 [ADR 0009](docs/adr/0009-api-as-gateway.md)
로 지웠고, 팩을 소유하는 컴포넌트가 생길 때 중계로 돌아온다.

---

## 관측 — 계약이 곧 스팬 속성이다

```
POST /api/v1/runs                          ← `ardp-app-api` 의 HTTP 요청이 트레이스의 뿌리
 └─ ardp.pipeline.run        run_id · partition · engine_digest
     └─ ardp.step.embed      step · operation_version · model_version
        │                    ardp.input.digests  ← 무엇을 «읽고» 돌았나
        │                    ardp.artifact.digest ← 무엇을 «냈나»
        ├─ ardp.artifact.read   kind · digest
        └─ ardp.artifact.write  kind · bytes · record_count
```

계보 계약이 **그대로 스팬 속성**이다. 그래서 「이 실행이 무엇을 읽고 돌았나」를
DataPack 을 열지 않고 트레이스에서 바로 묻는다. 외주 컨테이너 호출도
`ardp-app-api` 에서 시작한 같은 트레이스에 붙는다 — 트레이스 컨텍스트 전파가
그 계약의 일부다.

**`ardp-core` 는 OTel API 만 안다.** SDK 도 exporter 도 없으면 API 는 no-op 이다.
SDK 를 고르는 곳은 **`ardp-app-api` 하나뿐**이며,
`test_11_observability` 가 그 경계를 집행한다.

---

## 초등학생 버전

- **ardp-core** = 레고 블록 규격서. 구멍 모양만 정해 놓은 것.
- **`ardp-app-api`** = 건물 정문. 손님은 정문으로만 들어오고, 경비도 거기 한 명만 있으면 된다.
- **.env** = 열쇠 꾸러미. 어느 창고 문을 어떤 열쇠로 여는지 여기 다 적혀 있다.
- **외주 컨테이너** = 밖에서 사 오는 반찬. 우리가 만들지 않지만 «성분표는 꼭 받는다».
- **infra(개발서버)** = 냉장고. 안 움직이고 늘 그 자리에 있다.
- **deploy** = 요리사. 필요할 때 부르고 끝나면 간다.
- **Nuitka** = 레시피를 통째로 외운 로봇. 요리책(소스)을 안 들고 다녀도 요리를 한다.
- **ArtifactRef** = 물건에 붙인 «봉인 스티커». 스티커가 있으니 바꿔치기하면 들킨다.
- **lineage** = 요리 영수증. 어느 밭에서 온 재료를 누가 어떻게 손질했는지 다 적혀 있다.
- **DataPack** = 도시락. 반찬만 있는 게 아니라 영수증과 성분표가 같이 들어 있다.
- **span** = 「이 일을 몇 시부터 몇 시까지 했다」는 쪽지. 쪽지를 이어 붙이면 하루가 보인다.
- **OTel** = 그 쪽지의 «표준 양식». 양식이 같으니 어느 회사 서류함에 넣어도 읽힌다.
