# API 타입 생성

Node 생성기와 테스트는 이 패키지의 `scripts/`에 있으며 `openapi-typescript`도
이 패키지의 개발 의존성입니다. Python 추출기는 저장소 루트의
`tools/export_api_schema.py`에 있습니다. 아래 명령은 frontend 루트와 이 패키지
디렉터리 모두에서 실행할 수 있습니다.

`pnpm codegen`은 각 FastAPI 앱의 `openapi()`를 별도 Python 프로세스에서 실행하고
stdout으로 받은 객체를 `openapi-typescript`에 전달합니다. 서버, HTTP 요청,
중간 OpenAPI JSON 파일은 사용하지 않습니다.

```sh
pnpm codegen
pnpm codegen:check
pnpm typecheck
```

`codegen:check`는 파일을 쓰지 않고 생성 결과를 비교합니다. 불일치, 서비스 추출 실패,
중복 경로, OpenAPI 변환 오류는 종료 코드 1입니다. 모든 서비스 변환을 완료한 뒤에만
출력 파일을 갱신하므로 추출 실패 시 기존 생성물이 유지됩니다.

## Python 환경

Python 3.12 이상과 각 서비스의 잠금 파일에 맞춘 의존성이 필요합니다.
생성 자체는 설치나 네트워크 접근을 수행하지 않습니다. CI의 의존성 설치 단계에서
`uv sync --frozen` 등으로 환경을 준비한 뒤 실행합니다.

| 서비스       | 진입점                 | Python override             |
| ------------ | ---------------------- | --------------------------- |
| app-api      | src.main:app           | CODEGEN_PYTHON_APP_API      |
| connector    | src.api.app:create_app | CODEGEN_PYTHON_CONNECTOR    |
| governance   | src.api.app:app        | CODEGEN_PYTHON_GOVERNANCE   |
| orchestrator | src.api:create_app     | CODEGEN_PYTHON_ORCHESTRATOR |

override에는 Python 실행 파일의 절대 경로를 지정합니다. 미지정 시 서비스의 `.venv`,
루트 `.venv` 순으로 탐색합니다. Connector는 루트 환경에 포함되지 않아 서비스 환경이
없으면 `frontend/.venv-codegen`도 확인합니다.

각 서비스는 독립 프로세스이며 해당 소스를 import 경로의 앞에 둡니다.
여러 서비스의 최상위 패키지 이름이 `src`여도 서로 섞이지 않습니다.
임시 빈 디렉터리에서 실행해 로컬 `.env`를 읽지 않으며, `ARDP_*` 환경변수는
추출 전용 값으로 교체합니다. lifespan은 실행하지 않고 socket 연결·bind·DNS 접근도
차단합니다. 필요한 설정이 늘어나면 루트 `tools/export_api_schema.py`의 추출 설정을 갱신합니다.

## 생성물과 경로

- `packages/api-client/generated/*.schema.d.ts`: 서비스별 생성 타입
- `packages/api-client/schema.d.ts`: 통합 paths 및 모델 타입 진입점

서비스별 모듈로 참조를 격리하므로 JSON의 모델명이나 `$ref`를 다시 쓰지 않습니다.
통합 모델 별칭은 `DataConnector_*`, `Governance_*`, `Orchestrator_*`입니다.
게이트웨이 prefix는 생성기의 `services` 목록에서 지정하며 배포 라우팅과 일치해야 합니다.
Packager에는 FastAPI 앱이 없어 제외했고 Extractor는 프론트 게이트웨이 대상이 아니므로
제외했습니다. 새 서비스는 목록에 진입점과 prefix를 추가합니다.

## CI

1. Python 3.12+, Node 22, pnpm 9 준비
2. 루트 및 독립 서비스 잠금 파일로 의존성 설치, 필요 시 위 Python override 지정
3. `pnpm install --frozen-lockfile`
4. `pnpm codegen:check`
5. `pnpm typecheck`

생성물을 커밋하고 일반 프론트 빌드는 커밋된 타입을 사용합니다.
루트의 예전 `make codegen` 대신 프론트의 위 명령을 직접 사용합니다.
기존 `contracts/openapi.json`, 서비스별 JSON, `tools/export_openapi.py`는 이 흐름에서
읽지 않습니다. 기존 파일의 다른 소비자 정리는 별도 작업입니다.
