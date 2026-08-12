# ARDP — AI Ready Data Platform

문서를 넣으면 **AI Ready Data**(큐레이션 + 리니지 + 거버넌스 판정)가 나온다.
고객사 어느 데이터플랫폼 위에도 **모듈처럼 얹힌다.**

```bash
make install                              # uv 워크스페이스 + pnpm
make check                                # 구조·계약·수직슬라이스 — 인프라 없이 돈다
make run                                  # seed/ → AIReadyDataPack (인프라 없이)
make lineage RUN_ID=run-…                 # 산출물 → 원본 역추적
```

**기본 프로파일(`local`)은 아무것도 띄우지 않는다.** `seed/` 아래 문서가
아홉 단계를 지나 `AIReadyDataPack` 까지 간다 — DB도 오브젝트 스토리지도 모델
게이트웨이도 필요 없다. 첫 실행에 마찰이 있으면 수직 슬라이스는 «가끔 도는 것»이
되고, 그러면 회귀를 못 잡는다.

인프라를 붙여 보려면 `make infra-up && make run PROFILE=compose`. **코드는 한 줄도
다르지 않다** — 두 프로파일로 `make doctor` 를 각각 돌려 비교하면 그것이 보인다.

---

## 구조는 Spring Boot, 도구는 파이썬 네이티브

Maven 을 흉내내지 않는다. **Spring Boot 의 «모듈 구조와 부팅 규약»만 가져오고,
구현은 파이썬 표준 도구로 한다.**

| Spring Boot | ARDP (파이썬 네이티브) |
|---|---|
| parent `pom.xml` 의 `<modules>` | 루트 `pyproject.toml` 의 `[tool.uv.workspace] members` |
| `<dependencyManagement>` (BOM) | 루트의 `[tool.uv] constraint-dependencies` |
| 모듈 `pom.xml` | 모듈 `pyproject.toml` |
| Maven profile `<profiles>` | `[project.optional-dependencies]` (extra) |
| `src/main/java/com/x/y` | `src/ardp/x/y` (PEP 420 네임스페이스 패키지) |
| `src/main/resources/application.yml` | `src/ardp/x/y/resources/application.yaml` |
| `src/test/java` | 모듈별 `tests/` |
| `spring-boot-starter-*` | `ardp-starter` (코드 없는 메타 패키지) |
| `AutoConfiguration.imports` / `spring.factories` | `[project.entry-points."ardp.autoconfiguration"]` |
| `@ConditionalOnProperty` | `@conditional_on_property` |
| `@Bean` 메서드 | 모듈의 `autoconfigure(props)` 함수 |
| `Environment` / `PropertySource` | `ardp.autoconfigure.Environment` |
| `@ConfigurationProperties(prefix=)` | `env.sub("stores.vector")` |
| `ApplicationContext` | `ardp.autoconfigure.bootstrap()` |
| `spring.profiles.active` | `ARDP_PROFILE` |

**컴포넌트 스캐닝은 쓰지 않는다.** Spring Boot 도 자동설정은 스캐닝이 아니라
«선언 목록»으로 한다. 파이썬의 entry points 가 정확히 그 자리다 —
설치된 것만 후보가 되고, 조건을 만족한 하나만 조립된다.

---

## 최상위에서 경계가 보인다

```
ardp/
├── pyproject.toml   부모 프로젝트 — 모듈 목록 + 버전 고정. 코드 없음
├── backend/         파이썬 모듈들 (ardp-*)
├── frontend/        Next.js — 화면 + BFF
├── contracts/       두 경계가 공유하는 유일한 것 (openapi.json)
├── config/          application.yaml + 프로파일
├── build/           Dockerfile 3벌 + Nuitka 인자  ← 아티팩트를 만드는 곳
├── infra/           docker compose — 상태 있는 것 (DB · 스토리지)
├── deploy/          Kubernetes — 앱 Deployment + 작업 Job
├── product/  customer/  tests/  tools/  docs/
```

**상태 있는 것은 `infra/`, 실행되는 것은 `deploy/`.** 이 리포의 가장 굵은 선이다.

### backend/ — 모듈 목록

```
backend/
├── ardp-core/            계약만. 인프라 라이브러리 0개
├── ardp-autoconfigure/   설정 해석 + 조건부 조립  ← 여기서만 설정을 읽는다
├── ardp-starter/         기본 조합 메타 패키지    ← 코드 없음
├── ardp-connector/  ardp-extractor/  ardp-domain-agent/  ardp-llm/
├── ardp-governance/ ardp-packager/   ardp-runner/
├── ardp-store-relational/  ardp-store-vector/  ardp-store-graph/  ardp-store-object/
├── ardp-app-api/         REST 표면
├── ardp-app-orchestrator/ 워크플로우 엔진 어댑터  ← 지워도 CLI 가 돈다
└── ardp-app-cli/         엔진 없는 탈출구
```

| 모듈 | 패키지 | 포트 | 구현 |
|---|---|---|---|
| `ardp-connector` | `ardp.connector` | `ConnectorPort` | local, dlt |
| `ardp-extractor` | `ardp.extractor` | `ExtractorPort` | onnx, external |
| `ardp-domain-agent` | `ardp.domain_agent` | `DomainAgentPort` | pydanticai |
| `ardp-llm` | `ardp.llm` | `LLMPort` | openai |
| `ardp-governance` | `ardp.governance` | `GovernancePort` | bundle |
| `ardp-packager` | `ardp.packager` | `PackagerPort` | bundle |
| `ardp-runner` | `ardp.runner` | `JobRunnerPort` | inprocess, k8s |
| `ardp-store-relational` | `ardp.store.relational` | `RelationalStorePort` | postgres |
| `ardp-store-vector` | `ardp.store.vector` | `VectorStorePort` | pgvector, milvus, qdrant |
| `ardp-store-graph` | `ardp.store.graph` | `GraphStorePort` | postgres, typedb |
| `ardp-store-object` | `ardp.store.object` | `ObjectStorePort` | s3 |

---

## 부팅 — Spring Boot 순서 그대로

```
Environment 해석                                 (PropertySource 4겹)
  → entry point "ardp.autoconfiguration" 수집     (spring.factories)
    → @conditional_on_property 판정               (@ConditionalOnProperty)
      → 통과한 것만 호출해 빈 생성                 (@Bean)
        → 조립 안 된 컴포넌트가 있으면 «기동 전» 실패
```

새 구현을 붙이는 절차는 셋이다.

```
1. 모듈에 파일 하나          src/ardp/store/vector/milvus.py
2. pyproject 에 한 줄        "vector.milvus" = "ardp.store.vector.milvus:autoconfigure"
3. config 에서 binding 변경   stores: { vector: { binding: milvus } }
```

**`ApplicationContext` 는 손대지 않는다.** 거기 if 문이 늘어나면 설계가 틀린 것이고,
`test_07_autoconfiguration.py` 가 그것을 잡는다.

---

## 아홉 가지 규칙

| # | 규칙 | 강제 장치 |
|---|------|----------|
| 1 | **`ardp-core` 는 인프라를 모른다** | `test_01_boundary` |
| 2 | **설정을 읽는 곳은 `ardp-autoconfigure` 뿐이다** | `test_02_config` |
| 3 | **`ardp-app-orchestrator` 를 지워도 파이프라인이 돈다** | `test_03_orchestrator_free` |
| 4 | **모듈은 형제 모듈을 import 하지 않는다** | `test_06_module_independence` |
| 5 | **조건 없는 자동조립은 없다** | `test_07_autoconfiguration` |
| 6 | **네이티브 빌드에서 깨질 코드가 없다** | `test_08_native_artifact` |
| 7 | **오케스트레이터가 로직을 갖지 않는다** | `test_09_orchestrator_thinness` |
| 8 | **고객 오버레이가 고정 항목을 덮지 못한다** | `test_10_product_overlay` |
| 9 | **관측은 표준 위에 얹고, SDK 는 조립하는 곳에만** | `test_11_observability` |

아홉 규칙 모두 사람의 주의력이 아니라 **CI가 지킨다.**

규칙 8이 뒤늦게 들어온 이유는 솔직히 적어 둘 만하다. `product/` 와 `customer/` 는
오랫동안 폴더와 README 로만 있었다. **폴더는 규칙을 집행하지 않는다.** 봉투·임베딩·
API·저장·보안이 고객사마다 달라지는 순간 «하나의 제품»이 아니게 되고,
「AI 가 안심하고 소비하는 데이터」라는 주장이 커스터마이징 이야기로 내려앉는다.

---

## 요구사항 ↔ 구조

### 1. 어떤 고객 데이터플랫폼에도 이식된다

고객사에 요구하는 것은 **셋뿐이다** — Kubernetes · PostgreSQL · S3 호환 스토리지.
그 외 전부(벡터DB · 그래프DB · LLM · 임베딩 · 워크플로우 엔진)는 포트 뒤에 있다.

고객사별 조합은 **별도 starter** 로 만든다.

```bash
uv add ardp-starter                 # 기본 (pgvector · onnx · inprocess)
uv add ardp-starter[milvus,k8s]     # 벡터는 Milvus, 실행은 K8s Job
```

안 고른 구현의 라이브러리는 **설치조차 되지 않는다.**

### 2. 로컬·개발·운영 차이는 설정 파일뿐

```
모듈 리소스 → config/application.yaml → application-<profile>.yaml → 환경변수
```

```bash
ARDP_PROFILE=prod ARDP_STORES__VECTOR__BINDING=milvus ardp doctor
```

코드에 환경 분기가 나타나면 `test_02_config` 가 CI를 깬다.

### 3. 프론트와 백엔드 경계가 분리된다

```
브라우저 ──fetch/TanStack Query──► Next.js Route Handlers ──REST──► Python API
                                        │
                                   Drizzle → ardp_ui 스키마 «전용»
```

Drizzle 이 플랫폼 테이블을 읽는 순간 경계는 이름만 남는다. 그래서 세 겹으로 막는다 —
CI 검사 · 스키마 분리 · **DB 롤 분리**(`ardp_bff` 는 `ardp` 스키마에 `REVOKE ALL`).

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
| Frontend | HTTP Client | fetch |
| BFF | 서버 구성 | Next.js Route Handlers (REST) |
| BFF | GraphQL Client | graphql-request |
| BFF | DB/ORM | Drizzle (`ardp_ui` 스키마 전용) |
| **Application** | **개발 언어** | **Python 3.11+** |
| **Application** | **Build Compiler** | **Nuitka** |
| **Application** | **배포 Artifact** | **Native Executable** |
| 공통 | JS Package Manager | pnpm |
| Application | Python Package Manager | uv |
| 공통 | 테스트 | Vitest / Playwright / pytest |
| 배포 | Web/BFF Runtime | Node.js |
| 배포 | Application Runtime | Native Executable (인터프리터 없음) |
| 배포 | Packaging | OCI Container |

**아키텍처 문서상의 언어는 여전히 Python 이다.** 바뀐 것은 배포 형식뿐이며,
C 프로젝트로 전환하는 것이 아니다. 유지보수는 계속 Python 소스로 한다.

```
Python Source → Nuitka → (C 컴파일 과정) → Native Executable
```

이지, 「Python → C++ 소스 프로젝트 → 이제부터 C++ 유지보수」가 아니다.

---

## 아티팩트 3벌

```
ardp-web@sha256:AAA           TypeScript  →  next build     →  Node.js
ardp-engine@sha256:BBB        Python      →  Nuitka         →  Native Executable
ardp-orchestrator@sha256:CCC  Python      →  (컴파일 안 함)  →  CPython
```

| | 무엇이 들어가는가 | 왜 |
|---|---|---|
| `ardp-engine` | core · autoconfigure · 전 컴포넌트 · 저장소 · api · cli | 제품의 지적 자산 전부. 소스 비노출 |
| `ardp-orchestrator` | 자산 선언 · 순서 · 풀 설정 | 알고리즘이 없어 보호할 것이 없고, Dagster 는 동적 로딩이라 컴파일과 궁합이 나쁘다 |

**엔진은 하나의 바이너리에 서브커맨드로 담는다.** 두 개를 따로 컴파일하지 않는다.

```bash
ardp-engine serve      # REST API
ardp-engine run        # 파이프라인 1회 — 워크플로우 엔진 없이
ardp-engine doctor     # 조립 상태 (빌드 검증에 쓴다)
```

오케스트레이터는 파이프라인을 «직접 실행하지 않고» 엔진 바이너리를 띄운다.

```
Dagster 자산 → JobRunnerPort(k8s) → K8s Job → ardp-engine run --step extract
```

덕분에 엔진 바이너리는 Dagster 를 **import 조차 하지 않는다.**
규칙 3이 문서가 아니라 «빌드 산출물 수준»에서 보장된다.

### 고객사 조합은 빌드 인자로 고정된다

```bash
docker build -f build/Dockerfile.engine --build-arg EXTRAS=milvus,onnx,k8s .
```

안 고른 구현은 **바이너리에 존재하지 않는다.** 설치 여부가 아니라 «있고 없고»다.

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

```
Dagster 자산 (얇음)          ← ardp-orchestrator 이미지, 컴파일 안 함
    │  runner.submit(step="extract")
    ▼
JobRunnerPort
    ├── inprocess  → 같은 프로세스에서 엔진 코드 호출        (로컬)
    └── k8s        → ardp-engine run --step extract  (Job)  (개발서버 · 운영)
                          ▲
                   컴파일된 바이너리. Dagster 를 import 조차 하지 않는다
```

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

```python
@dg.graph_asset(...)
def extracted_chunks(raw_documents: StepResult) -> StepResult:
    return ops.embed_chunks(ops.chunk_documents(ops.parse_documents()))
```

하류가 보는 것은 «추출이 끝난 상태» 하나다. 그 안이 세 번의 호출이라는 사실은
자산 그래프에 드러나지 않는다. 나누는 이유는 셋이다 —
**임베딩만 따로 재시도**, **파싱(CPU)과 임베딩(GPU 대기)의 풀 분리**,
**op 마다 다른 파드 크기**(`k8s_job_executor`).

호출이 한 번뿐인 단계는 op 로 쪼개지 않는다. 6단계 중 둘만 `@graph_asset` 이다.

**op 에는 «기능»이 아니라 «호출»만 담는다.** 파싱·임베딩 로직을 op 에 넣으면
그 소스가 컴파일되지 않은 오케스트레이터 이미지로 따라 들어오고,
엔진을 컴파일해 감춘 의미가 사라진다. `test_09` 가 op 본문 12줄 상한과
러너 호출 여부를 강제한다.

### IOManager 는 «봉투»만 나른다

기본 `fs_io_manager` 는 반환값을 로컬 디스크에 쓴다. `K8sRunLauncher` 에서는 단계마다
파드가 달라 앞 단계의 파일을 읽지 못한다 — **로컬에서는 되고 운영에서만 깨진다.**

`PointerIOManager` 가 `ObjectStorePort` 에 위임해 `artifact_uri` 만 건넨다.
실제 데이터는 엔진이 이미 저장소에 썼고 Dagster 는 다시 옮기지 않는다.
봉투에 16KB 상한을 두어, 데이터를 태우려 하면 그 자리에서 실패한다.

### `config/` 와 `deploy/dagster/` 를 섞지 않는 이유

`config/application-*.yaml` 은 **ARDP 의 설정 스키마**다 — 우리가 소유한다.
`dagster.yaml` 은 **Dagster 제품의 설정 스키마**다 — 우리가 소유하지 않는다.

엔진을 Argo 로 바꾸면 `deploy/dagster/` 는 통째로 사라지고 `config/` 는 그대로여야 한다.
한 파일에 넣으면 그것이 불가능해진다.

---

## 네이티브 빌드에서 반드시 지킬 것

Nuitka standalone 은 아래 셋을 그대로 두면 **조용히** 실패한다.
빌드는 성공하고 실행도 되는데 컴포넌트가 0개다.

| 함정 | 대응 | 검사 |
|---|---|---|
| entry point 조회 — 아티팩트에 dist-info 가 없다 | 빌드 전 **AOT 레지스트리 생성** | `test_08` |
| 리포 구조를 가정한 경로 (`__file__` 부모 거슬러 올라가기) | `ARDP_CONFIG_DIR` 주입 | `test_08` |
| 패키지 리소스를 `open()` 으로 읽기 | `importlib.resources` | `test_08` |

```bash
uv run python tools/aot_registry.py --out backend/ardp-autoconfigure/src/ardp/autoconfigure
uv run python -m nuitka @build/nuitka/engine.args
```

**AOT 단계를 빼먹으면 후보가 0개가 된다.** Spring Boot 가 GraalVM native-image 를 위해
AOT 처리를 하는 것과 정확히 같은 문제이고, 같은 해법이다 — 개발은 동적, 배포는 정적.

공식 문서 권고대로 `standalone` 을 먼저 통과시킨 뒤 필요하면 `onefile` 로 간다.
자세한 것은 [`build/README.md`](build/README.md).

---

## 계보는 «장식»이 아니라 자료구조다

ARDP 가 파는 것은 청크 묶음이 아니다. 그건 어느 파이프라인이나 만든다.
상품이 되는 지점은 소비하는 쪽이 다음에 답을 얻을 때다.

```
Source ──▶ Artifact ──▶ Operation ──▶ Artifact ──▶ … ──▶ AIReadyDataPack
```

이 사슬을 **1급 객체로** 만든 것이 `ardp.core.contract` 다.

| 계약 | 답하는 질문 |
|---|---|
| `ArtifactRef` (uri + **digest**) | 「이게 그때 그 산출물 맞아?」 |
| `StepRequest.inputs` | 「무엇을 읽고 만들었어?」 |
| `OperationManifest` | 「어떤 코드·모델·프롬프트·파라미터였어?」 |
| `StepManifest` | 「그 단계가 무엇을 냈어?」 |
| `DataPackManifest.trace()` | 「원본까지 돌아갈 수 있어?」 |

### 왜 `submit(step, run_id, partition)` 을 버렸나

이전 시그니처는 앞 단계 산출물을 «전달하지 않았다». 엔진이 저장소를 뒤져 찾아야 했고,
그러면 자산 그래프에는 간선이 그려져 있는데 실제 데이터 의존은 암묵적이다.
같은 파티션을 두 번 돌리면 어느 산출물이 어느 실행의 것인지 말할 수 없고,
**계보는 기록이 아니라 사후 추정이 된다.** 계보를 제품 가치로 내세우면서 그럴 수는 없다.

지금은 `submit(StepRequest)` 하나이며 `inputs` 에 참조가 실려 간다.
오케스트레이터가 아는 것은 명시하고, 같은 실행 안에서 이미 확정된 것만
`complete()` 가 매니페스트로 채운다 — 어느 쪽도 추정이 아니다.

### 단계 이름의 단일 진실

`StepName` 열거형 하나. 예전에는 같은 이름이 네 곳(op · 파이프라인 · CLI · 러너)에
문자열로 흩어져 있었고, **서로 어긋나도 아무도 실패하지 않았다.** 실행해야 알 수 있었다.

```python
StepName.COLLECT · PARSE · CHUNK · EMBED
        · ANALYZE_SEMANTICS · ANALYZE_RELATIONS · GOVERN · PACKAGE · PUBLISH
```

`StepRequest` 는 생성 시점에 이름을 검증한다. 오타는 import 나 테스트에서 죽는다.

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
목차만 있으면 팩은 신뢰의 대상이 아니라 «믿어 달라는 부탁»이 된다.

주장을 증명하는 방법은 커맨드 하나다.

```bash
$ make lineage RUN_ID=run-a29d51657ff94ca4
pack=pack-…  classification=confidential

원본 (provenance)
  handbook/ardp-overview.md      sha256:8127c5f843a0…  local

계보 (lineage) — 출력에서 입력으로 접는다
  collect  0입력 → 1출력 · parse 1→1 · chunk 1→1 · embed 1→1 · govern 2→1

실행 (execution)
  embed  v1  engine=dev-unpinned  model=local-hash-384
```

같은 것을 REST 로도 `/api/v1/lineage?uri=…`, 화면으로도 `/lineage` 에서 본다.

---

## product / customer — 폴더가 아니라 로더

```
product/manifest.yaml          제품 정의 (데이터)
  ├── 고정  envelope · embedding · lineage · provenance · api · storage · security
  └── 열림  ui · terms · taxonomy · sources · prompts · features · governance
                    │
customer/<이름>/overlay.yaml ──┘  병합된다 (덮어쓰기가 아니다)
```

`ProductDefinition` 은 부팅 시 한 번 만들어져 `ctx.product` 로 파이프라인·API·화면이
**같은 한 벌**을 본다. 고정 항목을 건드린 오버레이는 **부팅을 실패시킨다** — 경고가
아니다. 경고로 두면 언젠가 아무도 안 보고, 그 순간 고객사마다 다른 팩이 나간다.

집행: `ardp/autoconfigure/product.py` · `product/schemas/customer-overlay.schema.json`
· `tests/architecture/test_10_product_overlay.py`

---

## 지금 실제로 도는 것

| | 상태 |
|---|---|
| 수직 슬라이스 (수집 → 팩 → API → 화면) | **인프라 없이 완주** |
| 조립되는 구현 | connector·extractor·domain_agent·llm·governance·packager·runner + 저장소 4종 |
| 관측 (OTLP 트레이스) | **배선 완료** — HTTP → run → step → artifact 한 트레이스 |
| 아직 스캐폴드 | pgvector · Milvus · Qdrant · TypeDB · S3(SeaweedFS) · ONNX · PydanticAI · K8s 러너 |
| 테스트 | 아키텍처 · 포트 적합성 · 단위 · 수직 슬라이스 · 오케스트레이터 |

**스캐폴드로 남은 어댑터는 「조립되면 터진다」** — `NotImplementedError` 를 그대로 둔다.
조용히 통과하는 가짜보다 시끄럽게 실패하는 빈칸이 낫다. 프로파일이 그것을 고르면
부팅에서 죽고, 그것이 정확한 신호다.

---

## 관측 — 계약이 곧 스팬 속성이다

```
POST /api/v1/runs                          ← HTTP 요청이 트레이스의 뿌리
 └─ ardp.pipeline.run        run_id · partition · engine_digest
     └─ ardp.step.embed      step · operation_version · model_version
        │                    ardp.input.digests  ← 무엇을 «읽고» 돌았나
        │                    ardp.artifact.digest ← 무엇을 «냈나»
        ├─ ardp.artifact.read   kind · digest
        └─ ardp.artifact.write  kind · bytes · record_count
```

계보 계약(`ArtifactRef.digest`·`operation_version`·`model_version`)이 **그대로 스팬
속성**이다. 그래서 「이 실행이 무엇을 읽고 돌았나」를 DataPack 을 열지 않고 트레이스에서
바로 묻는다. 같은 단계가 두 번 돌았을 때 입력 digest 가 다르면 다른 실행이라는 것도
트레이스만 보고 구분된다.

```bash
make trace                 # 스팬을 콘솔로 — collector 없이 계측 확인
make infra-up && make run PROFILE=compose OTEL=otlp
                           # → otel-collector, zPages: localhost:55679/debug/tracez
```

**`ardp-core` 는 OTel API 만 안다.** SDK 도 exporter 도 없으면 API 는 no-op 이라
관측을 안 쓰는 고객사가 OTel 을 깔 필요가 없다. SDK 를 고르는 곳은 설정을 읽는 곳
(`ardp-autoconfigure`) 하나뿐이며, `test_11_observability` 가 그 경계를 집행한다.

`registry.yaml` 은 `TelemetryPort` 를 **포트가 아니라고** 선언한다 — OTel API 자체가
이미 벤더 중립 계약이라 그 위에 포트를 얹으면 교체 가능성은 그대로인데 결합만 늘기
때문이다. 백엔드 교체는 Collector 의 exporter 설정이 보장한다.

> 참고: `observability.enabled` 는 오랫동안 **설정에만 있고 읽는 코드가 없었다.**
> 켜져 있다고 믿게 만드는 값이었고, 그런 것은 장애가 난 뒤에 발견된다.
> `test_11_observability` 에 「선언된 관측 설정은 전부 읽히는가」 검사를 넣은 이유다.

---

## 초등학생 버전

- **ardp-core** = 레고 블록 규격서. 구멍 모양만 정해 놓은 것.
- **모듈** = 블록 상자. 상자가 따로따로라 필요한 것만 꺼낸다.
- **starter** = 세트 상품. "기본 세트 주세요" 하면 알아서 담아준다.
- **autoconfigure** = 조립 설명서를 읽고 맞는 블록만 골라주는 사람.
- **config** = 그 설명서. 집에서 만들 때와 학교에서 만들 때 설명서만 바꾼다.
- **BFF** = 통역사. 화면은 통역사하고만 말하고 부엌에는 들어가지 않는다.
- **infra** = 냉장고. 안 움직이고 늘 그 자리에 있다.
- **deploy** = 요리사. 필요할 때 부르고 끝나면 간다.
- **Nuitka** = 레시피를 통째로 외운 로봇. 요리책(소스)을 안 들고 다녀도 요리를 한다.
- **ArtifactRef** = 물건에 붙인 «봉인 스티커». 스티커가 있으니 바꿔치기하면 들킨다.
- **lineage** = 요리 영수증. 어느 밭에서 온 재료를 누가 어떻게 손질했는지 다 적혀 있다.
- **DataPack** = 도시락. 반찬만 있는 게 아니라 영수증과 성분표가 같이 들어 있다.
- **product/customer** = 기본 도시락과 «회사별 주문서». 반찬은 바꿔도 도시락통은 못 바꾼다.
- **span** = 「이 일을 몇 시부터 몇 시까지 했다」는 쪽지. 쪽지를 이어 붙이면 하루가 보인다.
- **OTel** = 그 쪽지의 «표준 양식». 양식이 같으니 어느 회사 서류함에 넣어도 읽힌다.
- **Collector** = 서류함. 서류함을 바꿔도 쪽지 쓰는 법은 안 바뀐다.
