# ADR 0006 — 락은 한 벌, 환경은 모듈별

- 상태: 채택 (Accepted)
- 날짜: 2026-08-13

## 맥락

`uv` 워크스페이스는 멤버 전부를 **루트 `.venv` 한 곳**에 설치한다. 그래서 이런 일이 생긴다.

- `ardp-connector` 가 `httpx` 를 import 하면서 `pyproject.toml` 에 적지 않아도,
  `ardp-app-api` 가 깔아 둔 것을 그대로 쓴다.
- 로컬에서는 전부 초록이고, **그 모듈만 담은 컨테이너를 만들고 나서야** 드러난다.

「따로 빌드되고 따로 떼어낼 수 있어야 한다」(ADR 0004 의 컨테이너 단위 교체)를
말로만 지키고 있었던 셈이다.

## 결정

### 1. 모듈마다 자기 `.venv` 를 갖는다

```bash
UV_PROJECT_ENVIRONMENT="backend/<모듈>/.venv" uv sync --package <모듈> --frozen
```

`make install-modules` 가 이것을 여섯 번 돈다. 결과:

| 환경 | 패키지 | boto3 | fastapi | dagster |
|---|---:|:---:|:---:|:---:|
| `ardp-core/.venv` | 7 | · | · | · |
| `ardp-connector/.venv` | 30 | ✓ | ✓ | · |
| `ardp-governance/.venv` | 8 | · | · | · |
| `ardp-packager/.venv` | 8 | · | · | · |
| `ardp-app-api/.venv` | 22 | · | ✓ | · |
| `ardp-app-orchestrator/.venv` | 63 | · | · | ✓ |
| 루트 `.venv` (검사용) | 119 | ✓ | ✓ | ✓ |

(2026-08-13 기준. 숫자보다 **무엇이 없는가**가 요점이다 — 오케스트레이터에 `boto3` 가
없고 커넥터에 `dagster` 가 없다.)

### 2. 락파일은 **하나**다

모듈을 독립 프로젝트로 쪼개면 `uv.lock` 도 여섯 벌이 되고 같은 라이브러리가 모듈마다
다르게 고정된다. 그 어긋남은 두 모듈이 같은 객체를 주고받을 때
(«직렬화는 됐는데 필드가 없다») 드러난다. 버전 고정은 루트
`[tool.uv] constraint-dependencies` 한 곳이다.

### 3. 루트 `.venv` 는 «검사용»으로 남는다

테스트와 lint 는 모듈을 가로질러 본다(아키텍처 검사가 여섯 모듈의 소스를 전부 훑는다).
그래서 전부가 한곳에 있는 환경이 하나 필요하다. 그것이 루트다.

### 4. 실행 결과가 «어느 환경에서 나왔는지» 스스로 말한다

```
[ardp-core] doctor
  env  …\backend\ardp-core\.venv  [자기 환경]
```

루트에서 돌리면 `[공유 환경 — 형제 패키지가 섞여 있다]` 로 나온다. 이 표시가 없으면
공유 환경의 초록을 「배포 가능」으로 읽게 되고, 그것이 이 ADR 이 막으려는 함정이다.

## 무엇을 포기했는가

| 채택하지 않은 대안 | 왜 |
|---|---|
| **모듈마다 독립 프로젝트 (`uv.lock` 여섯 벌)** | 버전이 갈린다. 지금 루트 constraint 가 하는 일이 사라진다 |
| **워크스페이스 그대로, 격리는 컨테이너 빌드 때만** | 「선언하지 않은 의존성」이 CI 의 이미지 빌드에서야 발견된다. 개발 중에 잡히지 않으면 고치는 비용이 커진다 |
| **모듈 venv 를 `.ardp/envs/` 에 모아 둔다** | IDE 가 `backend/<모듈>` 의 인터프리터를 자동으로 못 찾는다 |

**잃는 것** — 디스크. 여섯 환경이 패키지를 복사한다(이 머신은 하드링크가 안 돼 실제 복사).
`make clean-modules` 로 지운다.

## 이 결정이 틀렸다면 무엇을 보고 아는가

- **`make install-modules` 를 아무도 안 돌린다** — 계약 검사가 「환경이 없다」로
  건너뛰기만 하면 이 장치는 꺼진 것이다.
- **모듈 pyproject 에 버전 핀이 생긴다** — 락이 한 벌이라는 전제가 깨지는 신호다.
- **모듈에 `uv.lock` 이 생긴다** — 누군가 독립 프로젝트로 쪼개고 있는 것이다.

## 어떤 테스트가 이 결정을 집행하는가

| 규칙 | 테스트 |
|---|---|
| 각 모듈이 **자기가 선언한 의존성만으로** 모든 하위 모듈을 import 한다 | `tests/contract/test_module_environments.py` |
| 락파일은 루트 하나다 (모듈에 `uv.lock` 이 없다) | 〃 |
| 버전은 부모에서만 고정한다 | `tests/architecture/test_06_module_independence.py` |
| 모듈은 형제를 import 하지 않는다 | 〃 |
| 아키텍처 스캐너가 `.venv`·`site-packages` 를 훑지 않는다 | `tests/architecture/test_01_boundary.py` (`python_sources`) |
