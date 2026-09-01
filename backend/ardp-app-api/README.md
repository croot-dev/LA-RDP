# ardp-app-api

프론트엔드가 사용하는 단일 API 진입점입니다. 클라이언트 요청을 각 백엔드 컴포넌트로
전달하고 CORS, 관측, 공통 헤더 및 오류 응답과 같은 횡단 관심사를 처리합니다.

도메인 로직은 app-api에서 처리하지 않습니다. 데이터 조회와 변경은 요청을 전달받은
컴포넌트가 담당합니다.

## 요청 흐름

```mermaid
flowchart LR
    frontend[Frontend] --> appApi["ardp-app-api<br/>:3001"]

    appApi -->|/api/v1/data-connector/*| connector[ardp-connector-v2]
    appApi -->|/api/v1/governance/*| governance[ardp-governance]
    appApi -->|/api/v1/packager/*| packager[ardp-packager]
    appApi -->|/api/v1/jobs/definitions/*| orchestrator[ardp-app-orchestrator]
```

외부 공개 경로와 컴포넌트 내부 주소는 루트 `.env`에서 설정합니다. Gateway는 공개 경로의
컴포넌트 prefix를 제거한 뒤 나머지 경로를 컴포넌트로 전달합니다.

```text
GET /api/v1/data-connector/connections
  → GET http://localhost:8001/connections
```

## 디렉터리 구조

```text
src/
├─ __init__.py             패키지 설명
├─ __main__.py             `python -m src` 실행 진입점
├─ cli.py                  doctor, demo 명령
├─ main.py                 FastAPI 애플리케이션 조립
├─ settings.py             app-api와 CORS 설정
├─ observability.py        OpenTelemetry 설정 및 FastAPI 계측
├─ swagger.py              컴포넌트별 OpenAPI 중계와 Swagger UI
└─ gateway/
   ├─ __init__.py          Gateway 공개 객체
   ├─ config.py            컴포넌트 URL과 공개 prefix 설정
   ├─ router.py            컴포넌트별 wildcard route 등록
   └─ client.py            HTTP 요청 전달과 공통 헤더·오류 처리
```

### `main.py`

애플리케이션 조립만 담당합니다.

- 설정 생성 또는 외부 설정 주입
- 공용 `httpx.AsyncClient` 생성 및 종료
- CORS middleware 등록
- app-api health endpoint 등록
- Gateway router 등록
- 컴포넌트 선택형 Swagger UI 등록
- OpenTelemetry 초기화

`AppConfig`를 사용하면 API, Gateway, 관측 설정을 함께 주입할 수 있습니다. 테스트나 별도
실행 환경에서 전역 환경변수를 변경하지 않고 앱을 생성할 때 사용합니다.

### `gateway/config.py`

Gateway와 Swagger가 함께 사용하는 컴포넌트 목록을 관리합니다.

`ComponentDefinition`은 다음 정보를 연결합니다.

- 컴포넌트 이름
- 내부 API 주소
- app-api에서 공개할 prefix
- 컴포넌트 OpenAPI 경로

컴포넌트를 추가하거나 제거할 때는 `_COMPONENT_FIELDS`를 수정하고 대응하는 URL과 prefix를
루트 `.env.example`에 추가합니다.

### `gateway/router.py`

각 컴포넌트의 공개 prefix 아래에 wildcard route를 등록합니다. 등록된 경로는 OpenAPI
계약에서 제외하며, 실제 API 목록은 각 컴포넌트의 OpenAPI 스키마를 통해 제공합니다.

현재 전달하는 HTTP method는 다음과 같습니다.

```text
GET, POST, PUT, PATCH, DELETE
```

### `gateway/client.py`

Gateway의 HTTP 전달 정책을 관리합니다.

- 요청 본문과 중복 query parameter 보존
- hop-by-hop header 제거
- 업스트림 상태 코드, 본문 및 응답 header 전달
- 연결 실패를 `502 Bad Gateway`로 변환
- 내부 컴포넌트 URL은 로그에만 기록

향후 인증 토큰, request ID, 공통 요청·응답 header를 적용할 때는 다음 함수를 확장합니다.

```python
_forwarded_request_headers()
_forwarded_response_headers()
```

업스트림 오류의 공통 응답 형식은 `ComponentUnreachable`에서 관리합니다.

### `swagger.py`

물리적인 `openapi.json` 파일을 만들거나 여러 컴포넌트 스키마를 하나로 병합하지 않습니다.
Swagger를 열 때 각 컴포넌트가 제공하는 `/openapi.json`을 app-api가 조회합니다.

```text
GET /docs
GET /docs/specs/app-api
GET /docs/specs/connector
GET /docs/specs/governance
GET /docs/specs/packager
GET /docs/specs/orchestrator
```

컴포넌트 스키마의 `servers`는 app-api의 Gateway 경로로 변경합니다. 따라서 Swagger의
`Try it out` 요청도 컴포넌트를 직접 호출하지 않고 app-api를 통과합니다.

정상적으로 조회한 스키마는 TTL 동안 캐시합니다. 캐시 만료 후 컴포넌트 조회에 실패하면
마지막 정상 스키마를 반환합니다. 정상 조회 이력이 없는 컴포넌트는 `503 Service
Unavailable`을 반환합니다.

### `observability.py`

OpenTelemetry exporter와 FastAPI 계측을 구성합니다.

- `off`: 관측 비활성화
- `console`: span을 콘솔에 출력
- `otlp`: OTLP endpoint로 전송

관측 패키지가 설치되지 않았거나 exporter가 비활성화되어도 app-api는 정상적으로
기동합니다. 활성화 여부는 `/api/v1/health` 응답의 `observability`에서 확인할 수 있습니다.

### `cli.py`

운영 및 개발 과정에서 현재 설정을 확인하는 명령을 제공합니다.

```bash
python -m src doctor
python -m src demo
```

- `doctor`: 설정된 컴포넌트의 `/health` 연결 상태와 관측 설정 확인
- `demo`: 외부 Gateway 경로와 실제 전달 대상, app-api 자체 계약 경로 출력

컴포넌트가 실행 중이지 않아도 `doctor`는 결과를 출력한 뒤 정상 종료합니다. 컴포넌트
장애가 app-api 자체의 기동을 막지 않기 때문입니다.

## 실행

저장소 루트에서 실행합니다.

```bash
uv run --package ardp-app-api uvicorn src.main:app --reload --port 3001
```

실행 후 다음 주소에서 상태와 문서를 확인할 수 있습니다.

```text
http://localhost:3001/api/v1/health
http://localhost:3001/docs
```

루트 `/` 요청은 `/docs`로 이동합니다.

## 설정

설정은 저장소 루트의 `.env`에서 읽습니다. `.env.example`을 설정 키의 기준으로 사용합니다.

### app-api 설정

| 환경변수 | 설명 |
|---|---|
| `ARDP_WEB_ORIGIN` | CORS를 허용할 프론트엔드 origin 목록 |
| `ARDP_OUTSOURCED_TIMEOUT_S` | 일반 Gateway 요청 제한 시간 |
| `ARDP_COMPONENT_SPEC_TIMEOUT_S` | 컴포넌트 OpenAPI 조회 제한 시간 |
| `ARDP_COMPONENT_SPEC_CACHE_TTL_S` | 정상 OpenAPI 스키마 캐시 시간 |

### 컴포넌트 설정

| 환경변수 | 설명 |
|---|---|
| `ARDP_CONNECTOR_URL` | Connector 내부 API 주소 |
| `ARDP_CONNECTOR_PREFIX` | Connector 외부 공개 prefix |
| `ARDP_GOVERNANCE_URL` | Governance 내부 API 주소 |
| `ARDP_GOVERNANCE_PREFIX` | Governance 외부 공개 prefix |
| `ARDP_PACKAGER_URL` | Packager 내부 API 주소 |
| `ARDP_PACKAGER_PREFIX` | Packager 외부 공개 prefix |
| `ARDP_ORCHESTRATOR_URL` | Orchestrator 내부 API 주소 |
| `ARDP_ORCHESTRATOR_PREFIX` | Orchestrator 외부 공개 prefix |

컴포넌트 URL은 Gateway 요청뿐 아니라 `/health`와 `/openapi.json` 조회에도 사용합니다.
따라서 관리 UI가 아니라 실제 API 서버 주소를 설정해야 합니다. 예를 들어 Orchestrator의
FastAPI 서버를 사용하는 경우 Dagster UI 포트가 아닌 API 포트를 지정합니다.

환경변수를 수정한 후에는 app-api를 재시작해야 합니다. Uvicorn의 `--reload`는 `.env`
변경을 항상 감지하지 않습니다.

## 오류 처리

| 상황 | app-api 응답 |
|---|---|
| 등록되지 않은 Gateway 경로 | `404 Not Found` |
| 컴포넌트가 반환한 4xx/5xx | 상태 코드와 본문을 그대로 전달 |
| 컴포넌트 연결 실패 또는 timeout | `502 Bad Gateway` |
| 등록되지 않은 Swagger 컴포넌트 | `404 Not Found` |
| OpenAPI 최초 조회 실패 | `503 Service Unavailable` |
| OpenAPI 갱신 실패, 정상 캐시 존재 | 마지막 정상 스키마 반환 |

응답에는 내부 컴포넌트 주소를 포함하지 않습니다. 상세 대상 URL과 예외 유형은 app-api
로그에서 확인합니다.

## 테스트

저장소 루트에서 app-api 관련 테스트를 실행합니다.

```bash
uv run --extra dev pytest \
  tests/unit/test_app_api_swagger.py \
  tests/e2e/test_api_surface.py -q
```

정적 검사는 다음 명령으로 실행합니다.

```bash
uv run --extra dev ruff check \
  backend/ardp-app-api/src \
  tests/unit/test_app_api_swagger.py \
  tests/e2e/test_api_surface.py
```

주요 테스트 항목은 다음과 같습니다.

- 등록된 컴포넌트 prefix만 외부에 공개되는지 확인
- 요청 본문, 경로 및 중복 query parameter 보존 확인
- 업스트림 상태 코드, 본문 및 응답 header 보존 확인
- 연결 실패 시 내부 URL을 노출하지 않고 502를 반환하는지 확인
- Swagger 컴포넌트 선택, 스키마 변환 및 last-known-good 캐시 확인

## 변경 시 확인 사항

- app-api에 컴포넌트의 도메인 로직을 추가하지 않습니다.
- 컴포넌트의 내부 URL을 응답이나 Swagger HTML에 노출하지 않습니다.
- Gateway prefix는 컴포넌트로 전달하기 전에 제거합니다.
- 요청과 응답의 데이터 형식을 app-api에서 임의로 변경하지 않습니다.
- 운영 편의를 위한 endpoint는 app-api OpenAPI 계약에서 제외합니다.
- 설정 키를 추가하면 루트 `.env.example`과 로컬 `.env`를 함께 갱신합니다.
