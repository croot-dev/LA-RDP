# build/ — 아티팩트를 만드는 곳

**개발 언어와 배포 아티팩트를 분리한다.**

| | 개발 | 빌드 | 아티팩트 | 런타임 |
|---|---|---|---|---|
| `ardp-web` | TypeScript | `next build` | Node.js 번들 | Node.js |
| `ardp-engine` | **Python** | **Nuitka** | **Native Executable** | 없음 (정적) |
| `ardp-orchestrator` | Python | — | Python 이미지 | CPython |

아키텍처 문서상의 언어는 **여전히 Python** 이다. 바뀐 것은 «배포 형식»뿐이며,
C 프로젝트로 전환하는 것이 아니다. 유지보수는 계속 Python 소스로 한다.

---

## ardp-engine 에 무엇이 들어가는가

```
ardp-core  ardp-autoconfigure  ardp-starter
ardp-connector  ardp-extractor  ardp-domain-agent  ardp-llm
ardp-governance  ardp-packager  ardp-runner
ardp-store-*      ardp-app-api   ardp-app-cli
```

**하나의 바이너리, 여러 서브커맨드.** 두 개를 따로 컴파일하지 않는다.

```bash
ardp-engine serve     # REST API (ardp-app-api)
ardp-engine run       # 파이프라인 1회 (ardp-app-cli)
ardp-engine doctor    # 조립 상태
ardp-engine migrate
```

제품의 지적 자산 — 추출 로직, 도메인 에이전트, 거버넌스 규칙, 패키징 — 이
전부 여기 들어간다. 고객사에 나가는 것은 이 바이너리와 `config/` 뿐이다.

## ardp-orchestrator 는 왜 컴파일하지 않는가

Dagster 는 코드 로케이션을 서브프로세스로 띄우고 모듈을 동적으로 로드한다.
정적 컴파일과 궁합이 나쁘고, **컴파일할 이유도 없다** — 이 모듈에는 자산 선언과
순서·풀 설정만 있고 알고리즘이 없다. 보호할 자산이 없는 코드를 컴파일하면
빌드 시간만 늘고 디버깅만 어려워진다.

오케스트레이터는 파이프라인을 «직접 실행하지 않고» 엔진 바이너리를 띄운다.

```
Dagster 자산 → JobRunnerPort(k8s) → K8s Job → ardp-engine run --step extract
```

덕분에 엔진 바이너리는 Dagster 를 import 조차 하지 않는다.
규칙 3(엔진 없이도 도는가)이 여기서 «구조적으로» 보장된다.

---

## 빌드 순서 — AOT 가 먼저다

```bash
uv sync --frozen --all-extras
uv run pytest
uv run python tools/aot_registry.py --out backend/ardp-autoconfigure/src/ardp/autoconfigure
uv run python -m nuitka --mode=standalone @build/nuitka/engine.args
```

**AOT 단계를 빼먹으면 바이너리는 조용히 «컴포넌트 0개»로 부팅에 실패한다.**
entry point 조회는 dist-info 메타데이터를 읽는데, 컴파일된 아티팩트에는 그것이 없다.
Spring Boot 가 GraalVM native-image 를 위해 AOT 처리를 하는 것과 같은 이유다.

공식 문서 권고대로 **`standalone` 을 먼저 통과시킨 뒤** 필요하면 `onefile` 로 간다.
데이터 파일·의존성 누락은 standalone 디렉토리에서 훨씬 찾기 쉽다.

## 검증 — 컴파일은 «되는 것»과 «도는 것»이 다르다

빌드 직후 세 가지를 반드시 확인한다. `build/nuitka/smoke.sh` 가 이것을 한다.

| 확인 | 무엇이 깨지는가 |
|---|---|
| `ardp-engine doctor` 가 전 컴포넌트를 출력 | AOT 레지스트리 누락 |
| `ardp-engine run` 이 시드 문서로 완주 | 데이터 파일·모델 누락 |
| `ldd` 에 예상치 못한 의존성이 없음 | 네이티브 확장 링크 문제 |

`onnxruntime` · `psycopg[binary]` · `boto3` 는 네이티브 확장 또는 대량의 데이터 파일을
동반한다. 새 extra 를 켤 때마다 이 스모크를 다시 돌린다.

## 크로스 아키텍처

`linux/amd64` 와 `linux/arm64` 는 **각각 그 아키텍처에서 컴파일한다.**
Nuitka 는 크로스 컴파일러가 아니다. CI 러너를 아키텍처별로 두거나
QEMU 기반 빌드를 쓰되, 후자는 빌드 시간이 크게 늘어난다는 점을 감안한다.
