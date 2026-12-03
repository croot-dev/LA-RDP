# ardp-connector API

`ardp-connector` 는 파일 서버나 데이터베이스 같은 원천에 붙어 그 안에 무엇이
있는지 목록을 만들어 주는 서비스입니다. 커넥션(원천에 대한 접속 정보)을
등록하고, 그 커넥션으로 스캔을 실행해 파일이나 테이블 목록을 수집하고,
수집된 항목 중 실제로 가져올 것을 선택하는 데 씁니다.

기본 포트는 `8110` 입니다. 모든 응답은 `application/json` 이며, 오류 응답만
`application/problem+json` 을 씁니다. 경로에는 버전을 붙이지 않습니다.
앞단 게이트웨이가 무엇을 붙이든 그것은 게이트웨이의 몫입니다.

## 공통 사항

### 오류 응답 형식

오류는 [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457) 의 `problem+json` 형식으로
나갑니다. `code` 는 화면이 분기에 쓰는 안정적인 키이므로, 문구가 바뀌어도
`code` 는 바뀌지 않습니다. 화면은 사람이 읽는 `detail` 문장이 아니라 `code`
로 분기해야 합니다.

```json
{
  "type": "/errors/not-found",
  "title": "Not found",
  "status": 404,
  "detail": "커넥션을 찾지 못했다: 999999",
  "code": "not_found"
}
```

요청 본문이나 쿼리 값 자체가 스키마와 맞지 않아 FastAPI 검증에서 걸린
경우에는 `code` 가 `invalid_request` 이고, 어느 필드가 왜 틀렸는지가
`errors` 배열에 함께 실립니다.

```json
{
  "type": "/errors/invalid-request",
  "title": "Invalid request",
  "status": 422,
  "detail": "요청 본문이나 경로 값이 규격과 맞지 않는다",
  "code": "invalid_request",
  "errors": [
    {
      "type": "value_error",
      "loc": ["body"],
      "msg": "Value error, all 이 true 이거나 item_ids 가 비어 있지 않아야 한다 — 둘 중 하나만",
      "ctx": { "error": {} }
    }
  ]
}
```

`errors` 의 각 항목은 `loc`(위치), `msg`(사유), `type`(오류 종류)으로 이루어집니다.
**보낸 값 자체는 실리지 않습니다.** pydantic 은 필수 필드 누락 오류에 본문 전체를
담는데, 그대로 내보내면 등록 요청의 `secret` 이 응답으로 되돌아가기 때문입니다.
어느 필드를 고쳐야 하는지는 `loc` 로 알 수 있습니다.

### 오류 코드 일람

이 표는 **4xx · 5xx 응답**의 `code` 입니다. 연결 테스트가 200 으로 돌려주는
`code` 는 별개이며 위쪽 `POST /connections/test` 절에 따로 있습니다.

| `code` | HTTP 상태 | 발생 조건 |
|---|---|---|
| `duplicate_name` | 409 | 이미 있는 이름으로 커넥션을 등록하려 함 |
| `unknown_type` | 422 | 레지스트리에 없는 `connection_type` |
| `unsupported_direction` | 400 | 그 유형이 지원하지 않는 `direction_type` (예: `postgres` + `destination`) |
| `direction_unverified` | 422 | 등록·수정하려는 방향으로 실제 접속·권한을 확인하지 못함 |
| `invalid_config` | 422 | 접속 정보(`config`)가 해당 유형의 스키마와 맞지 않음 |
| `invalid_query` | 422 | 쿼리 파라미터가 허용 범위를 벗어남 (예: `size` 가 상한 초과) |
| `unknown_field_name` | 422 | 그 유형에 없는 `field_name` 으로 선택 목록을 요청함 |
| `option_lookup_failed` | 422 | 원천이 거절했거나 닿지 않아 선택 목록을 받지 못함 |
| `not_found` | 404 | 요청한 커넥션이나 스캔이 존재하지 않음. 존재하지 않는 경로를 부른 경우에도 같은 코드입니다 |
| `scan_already_running` | 409 | 이미 `queued` 이거나 `running` 인 스캔을 다시 실행하려 함 |
| `scan_not_cancellable` | 409 | 이미 끝난 스캔(`done` · `failed` · `interrupted`)을 취소하려 함 |
| `scan_target_unreadable` | 422 | 스캔이 지목한 경로 자체를 읽지 못함 |
| `scan_source_lost` | 502 | 스캔 도중 원천과의 연결이 끊김 |
| `invalid_collect_request` | 400 | 수집 요청의 `items` 가 비었거나 상한 초과, `output_uri` 형식 오류, 상태 조회 개수 초과 |
| `unknown_connection_ref` | 400 | 수집 요청의 `job_connection_ref` 로 커넥션을 찾지 못함 |
| `storage_not_configured` | 503 | 오브젝트 스토리지 설정이 없어 수집을 받을 수 없음. 커넥션과 스캔은 정상 동작 |
| `invalid_request` | 422 | 요청 본문이나 경로 값이 FastAPI 검증을 통과하지 못함 |
| `internal_error` | 500 | 예상 못 한 서버 내부 예외. 원인은 응답이 아니라 로그에만 남음 |
| `method_not_allowed` | 405 | 경로는 있으나 그 메서드를 지원하지 않음 |
| `http_error` | 그 밖 | 위에 없는 상태 코드를 프레임워크가 낸 경우 |

`scan_target_unreadable` 과 `scan_source_lost` 는 HTTP 응답으로 직접 나오지
않습니다. 스캔은 `POST /scans` 가 응답을 돌려준 뒤 백그라운드에서 실행되므로,
그 안에서 발생한 실패는 해당 스캔의 `error` 필드에 담겨 `GET /scans/{scan_id}`
로 조회됩니다. 이 표는 그 실패의 원인을 코드 수준에서 구분하기 위한 것이고,
실제 응답에서는 `error` 문자열로만 보입니다.

### 페이지네이션

목록을 반환하는 API 는 모두 같은 방식의 오프셋 페이지네이션을 씁니다.
**정본은 `contracts/interface.md` 의 공통 페이지네이션 절**이고, 아래는 그것을
이 컴포넌트에 옮겨 적은 것입니다. 둘이 어긋나면 정본이 옳습니다.

| 파라미터 | 타입 | 기본값 | 설명 |
|---|---|---|---|
| `page` | integer | 1 | 1부터 시작하는 페이지 번호 |
| `size` | integer | 10 | 페이지당 항목 수. 최대 200. 넘기면 `invalid_query` 422 |

응답은 다음 필드를 공통으로 가집니다.

| 필드 | 타입 | 설명 |
|---|---|---|
| `items` | array | 이번 페이지의 항목 목록 |
| `page` | integer | 요청한 페이지 번호 |
| `size` | integer | 요청한 페이지 크기 |
| `total` | integer | 필터를 적용한 전체 항목 수 |
| `total_pages` | integer | 전체 페이지 수 |

---

## 시스템

### GET /health — 헬스 체크

프로세스가 살아 있는지만 확인합니다. 저장소 등 의존 자원의 상태는 보지
않습니다. 이 API 가 DB 연결까지 확인하면, DB 가 잠깐 끊기는 순간 정상 동작
중인 프로세스가 재시작 대상으로 오인될 수 있기 때문입니다.

**응답 예시 · 200 OK**

```json
{
  "status": "ok",
  "component": "ardp-connector",
  "component_version": "0.1.0",
  "runs": ["main"]
}
```

`component` 와 `component_version` 은 모든 컴포넌트가 같은 이름으로 냅니다
(루트 `contracts/interface.md` 2.1절). `runs` 는 이 컴포넌트가 여는 모듈이고
`POST /{이름}/execute` 로 부릅니다.

### GET /ready — 준비 상태 확인

저장소(Postgres) 연결을 시도해 그 결과로 응답합니다. `GET /health` 와는
다른 질문입니다. `/health` 는 프로세스 생존을, `/ready` 는 지금 요청을
처리할 수 있는지를 봅니다.

**응답 예시 · 200 OK**

```json
{
  "status": "ready"
}
```

**오류**

| 상태 | 조건 |
|---|---|
| 503 | 저장소에 연결하지 못함 |

---

## 커넥션 유형

### GET /connection-types — 커넥션 유형 목록 조회

등록 가능한 커넥션 유형과 유형별 설정 스키마, 목록 컬럼 정의를 반환합니다.
화면은 이 응답으로 커넥션 등록 폼을 그리고, 스캔 결과 목록의 컬럼 머리를
구성합니다. 저장소를 조회하지 않으므로 DB 연결 상태와 무관하게 항상
응답합니다.

**응답 예시 · 200 OK**

```json
{
  "types": [
    {
      "connection_type": "ftp",
      "label": "FTP",
      "config_schema": {
        "additionalProperties": false,
        "properties": {
          "host": { "title": "Host", "type": "string", "minLength": 1 },
          "port": { "title": "Port", "type": "integer", "default": 21 },
          "base_path": { "title": "Base Path", "type": "string", "minLength": 1 },
          "username": { "title": "Username", "type": "string", "minLength": 1 },
          "is_passive": { "title": "Is Passive", "type": "boolean", "default": true }
        },
        "required": ["host", "base_path", "username"],
        "title": "FtpConfig",
        "type": "object"
      },
      "list_columns": [
        { "field": "name", "label": "파일명", "type": "text" },
        { "field": "source_path", "label": "경로", "type": "text" },
        { "field": "item_type", "label": "형식", "type": "text" },
        { "field": "size_bytes", "label": "크기", "type": "bytes" },
        { "field": "modified_at", "label": "수정일", "type": "datetime" }
      ]
    },
    {
      "connection_type": "postgres",
      "label": "PostgreSQL",
      "config_schema": {
        "additionalProperties": false,
        "properties": {
          "host": { "title": "Host", "type": "string", "minLength": 1 },
          "port": { "title": "Port", "type": "integer", "default": 5432 },
          "database": { "title": "Database", "type": "string", "minLength": 1 },
          "username": { "title": "Username", "type": "string", "minLength": 1 },
          "is_ssl": { "title": "Is Ssl", "type": "boolean", "default": true }
        },
        "required": ["host", "database", "username"],
        "title": "PostgresConfig",
        "type": "object"
      },
      "list_columns": [
        { "field": "name", "label": "테이블명", "type": "text" },
        { "field": "source_path", "label": "스키마.테이블", "type": "text" },
        { "field": "item_type", "label": "종류", "type": "text" },
        { "field": "size_bytes", "label": "크기", "type": "bytes" }
      ]
    }
  ]
}
```

`config_schema` 는 JSON Schema이며 등록 폼의 입력 필드를 정의합니다.
`list_columns` 는 해당 유형의 스캔 결과에서 어떤 컬럼을 어떤 이름으로
보여줄지 정의합니다. 자격증명(비밀번호 등)은 어느 유형의 스키마에도
포함되지 않습니다.

## 커넥션

커넥션은 원천 하나에 대한 접속 정보입니다. `connection_type` 에 따라
`config` 의 모양이 다르며, 그 모양은 `GET /connection-types` 가 알려줍니다.

### POST /connections — 커넥션 등록

새 커넥션을 등록합니다. `config` 는 `connection_type` 에 맞는 스키마로
검증되고, `secret` 은 이후 어떤 응답에도 그대로 노출되지 않습니다.

**등록 시점에 실제로 접속합니다.** `direction_type` 이 `source` 면 읽기 권한을,
`destination` 이면 쓰기 권한을 확인하고, 확인하지 못하면 저장하지 않고 422
(`direction_unverified`) 를 반환합니다. 유형이 그 방향을 아예 지원하지 않으면
400 (`unsupported_direction`) 입니다. 저장하기 전에 값만 시험해 보려면
`POST /connections/test` 를 먼저 호출하세요.

**Request Body**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `name` | string | O | | 커넥션 이름. 1~100자, 중복 불가 |
| `connection_type` | string | O | | `ftp`, `postgres` 등 등록된 유형 |
| `direction_type` | string | O | | `source`(수집 원천) 또는 `destination`(적재 목적지) |
| `config` | object | X | `{}` | 유형별 접속 정보. 모양은 `config_schema` 참고 |
| `secret` | string | X | `null` | 비밀번호 등 자격증명. 응답에는 실리지 않음 |
| `description` | string | X | `""` | 설명 |

**요청 예시**

```http
POST /connections
Content-Type: application/json

{
  "name": "고객상담 NAS",
  "connection_type": "ftp",
  "config": {
    "host": "10.0.1.20",
    "port": 21,
    "base_path": "/data",
    "username": "svc_ftp"
  },
  "secret": "hunter2",
  "description": "고객상담팀 파일 서버"
}
```

**응답 예시 · 201 Created**

응답 헤더의 `Location` 에 `/connections/{connection_id}` 가 실립니다.

```json
{
  "connection_id": 1,
  "name": "고객상담 NAS",
  "connection_type": "ftp",
  "config": {
    "host": "10.0.1.20",
    "port": 21,
    "username": "svc_ftp",
    "base_path": "/data",
    "is_passive": true
  },
  "description": "고객상담팀 파일 서버",
  "status": "unverified",
  "info_primary": "10.0.1.20:21",
  "info_secondary": "Path: /data",
  "last_tested_at": null,
  "last_latency_ms": null,
  "last_error": null,
  "created_at": "2026-08-25T01:39:38.941021Z",
  "updated_at": "2026-08-25T01:39:38.941021Z"
}
```

`status` 는 등록 직후 항상 `unverified`(테스트 전) 입니다. 이후 연결 테스트
결과에 따라 `ok`, `warning`(응답이 느림), `error` 로 바뀝니다. `info_primary`
와 `info_secondary` 는 목록 화면의 CONNECTION INFO 두 줄이며, 유형별 조립
규칙을 서버가 갖고 있습니다.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 409 | `duplicate_name` | 같은 이름의 커넥션이 이미 있음 |
| 400 | `unsupported_direction` | 그 유형이 `direction_type` 을 지원하지 않음 |
| 422 | `unknown_type` | `connection_type` 이 레지스트리에 없음 |
| 422 | `invalid_config` | `config` 가 해당 유형의 스키마와 맞지 않음 |
| 422 | `direction_unverified` | 그 방향으로 접속·권한을 확인하지 못함 |
| 422 | `invalid_request` | 요청 본문 형식 오류 |

```json
{
  "type": "/errors/unknown-type",
  "title": "Unknown connection type",
  "status": 422,
  "detail": "모르는 커넥션 유형이다: not_a_type (아는 것: ftp, postgres)",
  "code": "unknown_type"
}
```

### GET /connections — 커넥션 목록 조회

등록된 커넥션 목록을 페이지 단위로 조회합니다. 최신 등록 순으로
정렬됩니다.

**Query Parameters**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `q` | string | X | `""` | 이름과 접속 정보로 검색. 비밀번호는 검색 대상 아님 |
| `connection_type` | string | X | `""` | 유형으로 필터링 |
| `direction_type` | string | X | `""` | `source` · `destination` 으로 필터링 |
| `status` | string | X | `""` | `unverified`, `ok`, `warning`, `error` 중 하나로 필터링 |
| `page` | integer | X | 1 | 공통 페이지네이션 참고 |
| `size` | integer | X | 10 | 공통 페이지네이션 참고 |

**응답 예시 · 200 OK**

```json
{
  "items": [
    {
      "connection_id": 1,
      "name": "고객상담 NAS",
      "connection_type": "ftp",
      "config": {
        "host": "10.0.1.20",
        "port": 21,
        "username": "svc_ftp",
        "base_path": "/data",
        "is_passive": true
      },
      "description": "고객상담팀 파일 서버",
      "status": "unverified",
      "info_primary": "10.0.1.20:21",
      "info_secondary": "Path: /data",
      "last_tested_at": null,
      "last_latency_ms": null,
      "last_error": null,
      "created_at": "2026-08-25T01:39:38.941021Z",
      "updated_at": "2026-08-25T01:39:38.941021Z"
    }
  ],
  "page": 1,
  "size": 10,
  "total": 1,
  "total_pages": 1
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 422 | `invalid_query` | `size` 가 상한(200)을 초과 |

### GET /connections/{connection_id} — 커넥션 단건 조회

커넥션 하나의 상세 정보를 조회합니다. 응답 모양은 목록의 한 항목과
같습니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `connection_id` | integer | 커넥션 ID |

**응답 예시 · 200 OK**

```json
{
  "connection_id": 1,
  "name": "고객상담 NAS",
  "connection_type": "ftp",
  "config": {
    "host": "10.0.1.20",
    "port": 21,
    "username": "svc_ftp",
    "base_path": "/data",
    "is_passive": true
  },
  "description": "고객상담팀 파일 서버",
  "status": "unverified",
  "info_primary": "10.0.1.20:21",
  "info_secondary": "Path: /data",
  "last_tested_at": null,
  "last_latency_ms": null,
  "last_error": null,
  "created_at": "2026-08-25T01:39:38.941021Z",
  "updated_at": "2026-08-25T01:39:38.941021Z"
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `connection_id` |

```json
{
  "type": "/errors/not-found",
  "title": "Not found",
  "status": 404,
  "detail": "커넥션을 찾지 못했다: 999999",
  "code": "not_found"
}
```

### PATCH /connections/{connection_id} — 커넥션 수정

커넥션의 설정을 수정합니다. 모든 필드가 선택이며 보낸 필드만 반영됩니다.
`secret` 을 아예 보내지 않으면 기존 값을 그대로 유지합니다. `config` 를
보내면 커넥션 유형에 맞는 스키마로 다시 검증합니다.

**`config` 나 `secret` 을 보내면 등록 때와 같은 방법으로 실제 접속과 권한을
확인합니다.** 확인하지 못하면 아무것도 바꾸지 않고 422 (`direction_unverified`)
입니다. `name` 과 `description` 만 보내면 원천에 접속하지 않습니다. 원천이 죽어
있는 동안에도 이름은 고칠 수 있어야 하기 때문입니다.

**`name` · `config` · `description` 에 `null` 을 보내면 422 입니다.** 바꾸지
않을 필드는 아예 빼세요. `null` 은 값을 안 바꾼다는 표현이 아닙니다. 값을 비우려면
`description` 은 빈 문자열을 보내고, `name` 은 비울 수 없으며, `config` 는 빈
객체를 보냅니다.

**`secret` 만 다릅니다.** 거기서는 `null` 이 자격증명을 지우라는 뜻이고
그것이 지우는 유일한 길입니다. 빈 문자열은 비밀번호가 빈 문자열이라는 뜻이지
비밀번호가 없다는 뜻이 아닙니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `connection_id` | integer | 커넥션 ID |

**Request Body**

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `name` | string | X | 1~100자 |
| `config` | object | X | 보내지 않으면 기존 값 유지 |
| `secret` | string | X | 보내지 않으면 기존 값 유지. `null` 을 보내면 자격증명을 지웁니다 |
| `description` | string | X | |

**요청 예시**

```http
PATCH /connections/1
Content-Type: application/json

{
  "description": "고객상담팀 파일 서버 (수정)"
}
```

**응답 예시 · 200 OK**

```json
{
  "connection_id": 1,
  "name": "고객상담 NAS",
  "connection_type": "ftp",
  "config": {
    "host": "10.0.1.20",
    "port": 21,
    "username": "svc_ftp",
    "base_path": "/data",
    "is_passive": true
  },
  "description": "고객상담팀 파일 서버 (수정)",
  "status": "unverified",
  "info_primary": "10.0.1.20:21",
  "info_secondary": "Path: /data",
  "last_tested_at": null,
  "last_latency_ms": null,
  "last_error": null,
  "created_at": "2026-08-25T01:39:38.941021Z",
  "updated_at": "2026-08-25T01:39:38.968278Z"
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `connection_id` |
| 422 | `invalid_config` | `config` 가 해당 유형의 스키마와 맞지 않음 |
| 422 | `direction_unverified` | 바꾼 `config` · `secret` 으로 접속·권한을 확인하지 못함 |
| 422 | `invalid_request` | 요청 본문 형식 오류 |

### DELETE /connections/{connection_id} — 커넥션 삭제

커넥션을 삭제합니다. soft delete가 아니라 실제로 행을 지우며, 해당
커넥션에 속한 스캔과 스캔 항목도 함께 삭제됩니다. 삭제는 애플리케이션이
하나의 트랜잭션 안에서 항목, 스캔, 커넥션 순서로 처리합니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `connection_id` | integer | 커넥션 ID |

**응답 · 204 No Content**

본문 없음.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `connection_id` |

### POST /connections/test — 커넥션 설정 테스트

아직 저장하지 않은 접속 정보로 연결을 시도하고 결과를 반환합니다.
커넥션을 등록하기 전에 입력한 값이 실제로 쓸 수 있는지 미리 확인할 때
씁니다. 이 API 는 아무것도 저장하지 않습니다.

**등록과 같은 검사를 합니다.** `direction_type` 이 `source` 면 읽기를,
`destination` 이면 실제로 파일을 썼다 지웁니다. 둘이 다른 판정을 하면
테스트를 통과한 값이 등록에서 거절되고, 어느 쪽을 믿어야 할지 알 수 없습니다.
유형이 그 방향을 지원하지 않으면 400 (`unsupported_direction`) 입니다.

연결에 실패해도 200을 반환합니다. 연결을 시도해서 그 결과가 "연결
안 됨"으로 나온 것이지 요청 자체가 실패한 것이 아니기 때문입니다. 성공
여부는 응답의 `connected` 필드로 판단해야 합니다.

**Request Body**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `connection_type` | string | O | | 등록된 유형 |
| `direction_type` | string | O | | `source`(읽기 확인) 또는 `destination`(쓰기 확인) |
| `config` | object | X | `{}` | 유형별 접속 정보 |
| `secret` | string | X | `null` | 비밀번호 등 자격증명 |
| `path` | string | X | `null` | 지정하면 커넥션이 정한 자리 대신 이 경로를 확인 |

**요청 예시**

```http
POST /connections/test
Content-Type: application/json

{
  "connection_type": "ftp",
  "direction_type": "source",
  "config": {
    "host": "127.0.0.1",
    "port": 2121,
    "base_path": "/",
    "username": "nouser"
  },
  "secret": "x"
}
```

**응답 예시 · 200 OK (연결 실패)**

```json
{
  "connected": false,
  "code": "unreachable",
  "latency_ms": 2035,
  "checked_at": "2026-08-25T01:39:40.974612Z",
  "detail": "ConnectionRefusedError: [WinError 10061] 대상 컴퓨터에서 연결을 거부했으므로 연결하지 못했습니다",
  "path_checked": false
}
```

`latency_ms` 는 원천에 접속하는 데 걸린 시간입니다. `path` 를 보내지
않았거나 접속 자체가 실패하면 `path_checked` 는 `false` 입니다.

#### 연결 테스트 결과 코드 (`code`)

**이 표는 문서 앞쪽의 오류 코드 일람과 다른 이름공간입니다.** 그쪽은 4xx · 5xx
응답의 코드이고, 이것은 **200 응답 안의 값**입니다. 섞어 쓰면 이 코드가 오류인지
결과인지를 화면이 HTTP 상태로 다시 판단해야 합니다.

나누는 기준은 **사용자가 무엇을 고쳐야 하는가**입니다.

| `code` | 언제 | 화면이 안내할 것 |
|---|---|---|
| `ok` | 접속에 성공했습니다. `connected` 가 `true` 일 때의 값입니다 | — |
| `auth_failed` | 자격증명이 거절됐습니다 | 아이디와 비밀번호를 확인하세요 |
| `path_not_found` | 경로나 스키마가 없거나 그 계정에 안 보입니다 | 경로를 확인하세요 |
| `database_not_found` | 데이터베이스 이름이 틀렸습니다 (PostgreSQL 전용) | 데이터베이스 이름을 확인하세요 |
| `unreachable` | 호스트나 포트에 닿지 못했습니다 | 호스트와 포트를 확인하세요 |
| `timeout` | 시간 안에 응답이 없었습니다 | 호스트와 포트를 확인하세요 |
| `unknown` | 위 어디에도 해당하지 않습니다 | `detail` 을 그대로 보여주세요 |

**비밀번호가 틀린 것과 계정이 없는 것은 구분하지 않습니다.** 둘 다
`auth_failed` 입니다. 고쳐야 할 곳이 같고, 원천도 그 둘을 구분해 알려주지
않습니다.

**모르는 `code` 를 받으면 `unknown` 처럼 다루세요.** 값은 앞으로 늘어날 수
있습니다. 처음 보는 값에 화면이 깨지면, 커넥터가 분류를 하나 더 세분화했다는
이유로 연결 테스트 화면이 멈춥니다.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 422 | `unknown_type` | `connection_type` 이 레지스트리에 없음 |
| 422 | `invalid_config` | `config` 가 해당 유형의 스키마와 맞지 않음 |

### POST /connections/options/{connection_type}/{field_name} — 유형별 선택 목록 조회

등록 폼의 한 칸에 넣을 수 있는 값을 원천에 물어 반환합니다.

아직 저장하지 않은 접속 정보로 호출합니다. 비밀번호를 본문으로 받기 위해
POST 입니다. URL 에 실으면 접근 로그에 남습니다.

`field_name` 은 `GET /connection-types` 의 `config_schema.properties` 에 있는
필드 이름입니다.

앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
예를 들어 JIRA 의 상태 목록은 `config.project` 가 있으면 그 프로젝트에서
실제로 쓰이는 상태만 반환합니다. 없으면 서버 전체의 상태를 반환합니다.

목록으로 고를 값이 없는 유형은 빈 목록을 반환합니다. 그 칸은 직접 입력합니다.

**Request Body**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `config` | object | X | `{}` | 아직 저장하지 않은 접속 정보. 앞 단계에서 고른 값을 포함합니다 |
| `secret` | string | X | `null` | 비밀번호 등 자격증명 |

**요청 예시**

```http
POST /connections/options/jira/statuses
Content-Type: application/json

{
  "config": {
    "host": "jira.company.internal",
    "username": "docbot",
    "project": "XM"
  },
  "secret": "x"
}
```

**응답 예시 · 200 OK**

```json
{
  "options": [
    { "value": "Open", "label": "Open" },
    { "value": "Closed", "label": "Closed" }
  ]
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 422 | `unknown_type` | `connection_type` 이 레지스트리에 없음 |
| 422 | `unknown_field_name` | 그 유형에 없는 `field_name` 을 요청함 |
| 422 | `invalid_config` | 접속 정보가 모자라거나 형식이 틀림 |
| 422 | `option_lookup_failed` | 원천이 거절했거나 닿지 않아 목록을 받지 못함. 연결 시험과 달리 200 으로 끝나지 않습니다 |

### POST /connections/{connection_id}/test — 저장된 커넥션 테스트

저장된 커넥션의 접속 정보로 실제 연결을 시도하고 결과를 반환합니다.
`POST /connections/test` 와 응답 모양은 같지만, 이 API 는 검사 결과를
커넥션에 기록하여 목록의 연결 상태 표시(`status`)에 반영합니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `connection_id` | integer | 커넥션 ID |

**Request Body**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `path` | string | X | `null` | 지정하면 접속뿐 아니라 그 경로 접근 가능 여부까지 확인 |

본문 자체를 생략해도 됩니다.

**응답 예시 · 200 OK (연결 실패)**

```json
{
  "connected": false,
  "latency_ms": 10006,
  "checked_at": "2026-08-25T01:39:50.995635Z",
  "detail": "TimeoutError: timed out",
  "path_checked": false
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `connection_id` |

---

## 스캔

스캔은 커넥션 하나와 경로 하나를 지정해 그 아래의 파일이나 테이블 목록을
수집하는 작업입니다. 접수와 실행이 분리되어 있어, 등록 API 는 실제 수집이
끝나기 전에 즉시 응답합니다.

**스캔 상태**

| 값 | 의미 |
|---|---|
| `queued` | 등록됐고 아직 시작 전 |
| `running` | 수집 중 |
| `done` | 정상 종료 |
| `failed` | 원천 문제로 실패. 접속 정보를 고쳐야 할 수 있음 |
| `cancelled` | 사용자가 취소 |
| `interrupted` | 서비스가 재시작되어 중단됨. 다시 실행하면 됨 |

### POST /scans — 스캔 요청

커넥션에 연결해 파일 목록을 수집하는 작업을 등록합니다. 요청을 접수하면
즉시 응답하고, 실제 수집은 백그라운드에서 진행합니다. 파일이 많은 원천은
수집에 수 분이 걸리므로 동기 처리 시 프록시 타임아웃으로 연결이 끊길 수
있어 이렇게 분리했습니다.

진행 상태와 수집된 항목 수는 `GET /scans/{scan_id}` 로 조회합니다.

**Request Body**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `connection_id` | integer | O | | 대상 커넥션 ID |
| `source_path` | string | X | 커넥션 기본 경로 | 수집을 시작할 경로 |

커넥션 상태가 `error` 여도 접수됩니다. 연결 상태는 참고 정보이며 스캔을
막는 조건이 아닙니다.

**요청 예시**

```http
POST /scans
Content-Type: application/json

{
  "connection_id": 1,
  "source_path": "/data"
}
```

**응답 예시 · 202 Accepted**

```json
{
  "scan_id": 1,
  "connection_id": 1,
  "source_path": "/data",
  "status": "queued",
  "item_count": 0,
  "total_bytes": 0,
  "unknown_size_count": 0,
  "error": null,
  "started_at": null,
  "finished_at": null,
  "created_at": "2026-08-25T01:39:50.996755Z"
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `connection_id` |
| 422 | `invalid_request` | 요청 본문 형식 오류 |

### GET /scans/{scan_id} — 스캔 단건 조회

스캔 하나의 진행 상태와 결과 요약을 조회합니다. 화면은 스캔이 진행되는
동안 이 API 를 주기적으로 호출해 진행 상태를 갱신합니다. `status` 가
`running` 인 동안에는 `item_count` 와 `total_bytes` 가 계속 늘어날 수
있습니다.

`total_bytes` 는 크기를 모르는 항목을 0 으로 쳐서 더한 합계입니다.
`unknown_size_count` 는 그 항목의 개수입니다. 화면은 두 값을 함께 써서
예를 들어 "1.2 GB, 3개는 크기 모름"처럼 보여줄 수 있습니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `scan_id` | integer | 스캔 ID |

**응답 예시 · 200 OK (진행 중)**

```json
{
  "scan_id": 1,
  "connection_id": 1,
  "source_path": "/data",
  "status": "running",
  "item_count": 0,
  "total_bytes": 0,
  "unknown_size_count": 0,
  "error": null,
  "started_at": "2026-08-25T01:39:51.004749Z",
  "finished_at": null,
  "created_at": "2026-08-25T01:39:50.996755Z"
}
```

**응답 예시 · 200 OK (정상 종료)**

```json
{
  "scan_id": 1,
  "connection_id": 1,
  "source_path": "/",
  "status": "done",
  "item_count": 4,
  "total_bytes": 350,
  "unknown_size_count": 0,
  "error": null,
  "started_at": "2026-08-25T01:40:50.944359Z",
  "finished_at": "2026-08-25T01:40:51.012424Z",
  "created_at": "2026-08-25T01:40:50.937860Z"
}
```

실패로 끝나면 `status` 가 `failed` 이고 `error` 에 원인이 담깁니다.
`scan_target_unreadable`, `scan_source_lost` 를 포함한 원천 관련 실패가
여기로 나옵니다.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `scan_id` |

```json
{
  "type": "/errors/not-found",
  "title": "Not found",
  "status": 404,
  "detail": "스캔을 찾지 못했다: 999999",
  "code": "not_found"
}
```

### GET /scans — 스캔 목록 조회

등록된 스캔 목록을 페이지 단위로 조회합니다. 최근에 생성된 순서로
정렬됩니다.

**Query Parameters**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `scan_id` | string | X | `""` | 특정 스캔만 조회. `?scan_id=12,13` 처럼 콤마로 구분합니다. 한 번에 최대 200개. 숫자가 아닌 값이 섞이면 422 |
| `connection_id` | integer | X | `null` | 특정 커넥션의 스캔만 조회 |
| `source_path` | string | X | `""` | 특정 경로의 스캔만 조회. 같은 경로를 다시 스캔하기 전에 가장 최근 스캔을 찾는 용도 |
| `status` | string | X | `""` | 스캔 상태로 필터링. 알 수 없는 값이면 422 |
| `page` | integer | X | 1 | 공통 페이지네이션 참고 |
| `size` | integer | X | 10 | 공통 페이지네이션 참고 |

`scan_id` 는 스캔을 요청한 화면이 자기 스캔만 확인하는 용도입니다. `POST /scans` 의
응답으로 받은 `scan_id` 를 들고 있다가 콤마로 이어 넘기면, 같은 커넥션을 다른
사용자가 스캔하고 있어도 결과에 섞이지 않습니다.

반복 파라미터(`?scan_id=12&scan_id=13`)가 아니라 콤마로 받는 이유는 URL 길이입니다.
상한인 200개를 반복 형식으로 넘기면 3천 자를 넘어서 프록시나 게이트웨이 설정에 따라
414로 잘립니다. 콤마 형식은 같은 개수가 1,500자 안쪽입니다.

숫자가 아닌 값이 섞여 있으면 그 값만 버리지 않고 요청 전체를 거절합니다. 골라 쓰면
세 건을 요청하고 두 건을 받고도 그 사실을 알 수 없기 때문입니다. `12,,13` 처럼 빈
칸이 있는 것은 허용합니다.

> 이 서비스는 요청자를 식별하지 않습니다. `scan_id` 를 아는 쪽이 그 스캔을 조회하고
> 취소하고 삭제할 수 있습니다. 접근 제한이 필요하면 게이트웨이에서 처리해야 합니다.

**응답 예시 · 200 OK**

```json
{
  "items": [
    {
      "scan_id": 1,
      "connection_id": 1,
      "source_path": "/data",
      "status": "running",
      "item_count": 0,
      "total_bytes": 0,
      "unknown_size_count": 0,
      "error": null,
      "started_at": "2026-08-25T01:39:51.004749Z",
      "finished_at": null,
      "created_at": "2026-08-25T01:39:50.996755Z"
    }
  ],
  "page": 1,
  "size": 10,
  "total": 1,
  "total_pages": 1
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 422 | `invalid_query` | 알 수 없는 `status` 값, 또는 `size` 상한 초과 |

### POST /scans/{scan_id}/cancel — 스캔 취소

진행 중인 스캔을 취소합니다. 즉시 멈추지 않고 협조적으로 취소됩니다.
실행 중이던 배치 처리 단위가 끝나는 시점에 상태가 `cancelled` 로
바뀌므로, 응답을 받은 직후에도 `status` 가 아직 `running` 으로 보일 수
있습니다.

**취소하면 그때까지 수집된 항목이 삭제됩니다.** `item_count` ·
`total_bytes` · `unknown_size_count` 도 함께 0으로 돌아갑니다. 되돌릴 수
없는 동작입니다.

이미 `cancelled` 인 스캔에 다시 요청하면 그 상태 그대로를 200 으로
반환합니다. 같은 요청을 두 번 보내도 결과가 같습니다.

**이미 끝난 스캔(`done` · `failed` · `interrupted`)은 409 로 거절합니다.**
항목이 적은 원천은 스캔이 1초 안에 끝나기 때문에, 사용자가 취소를 누른
시점에 이미 끝나 있는 경우가 자주 생깁니다. 이때 200 으로 끝난 상태를
그대로 돌려주면 화면이 취소에 성공한 경우와 너무 늦어서 취소하지 못한
경우를 구분할 수 없고, 사용자는 취소가 반영된 것으로 오해합니다.

화면은 `scan_not_cancellable` 코드로 분기해 안내하고, 갱신된 상태가
필요하면 `GET /scans/{scan_id}` 로 다시 조회하십시오.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `scan_id` | integer | 스캔 ID |

**응답 예시 · 200 OK**

```json
{
  "scan_id": 1,
  "connection_id": 1,
  "source_path": "/data",
  "status": "cancelled",
  "item_count": 0,
  "total_bytes": 0,
  "unknown_size_count": 0,
  "error": null,
  "started_at": "2026-08-25T01:39:51.004749Z",
  "finished_at": "2026-08-25T01:39:51.114580Z",
  "created_at": "2026-08-25T01:39:50.996755Z"
}
```

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `scan_id` |
| 409 | `scan_not_cancellable` | 이미 끝난 스캔 — `done` · `failed` · `interrupted` |

```json
{
  "type": "/errors/scan-not-cancellable",
  "title": "Scan is not cancellable",
  "status": 409,
  "detail": "이미 끝난 스캔이라 취소할 수 없다 (done): 17",
  "code": "scan_not_cancellable"
}
```

### POST /scans/{scan_id}/rerun — 스캔 재실행

같은 커넥션과 경로로 새 스캔을 등록합니다. 기존 스캔 행을 덮어쓰지 않고
새 `scan_id` 로 스캔을 하나 더 만듭니다. 이전 스캔의 기록은 그대로
남으므로, 그 결과를 사용한 후속 작업의 이력을 계속 추적할 수 있습니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `scan_id` | integer | 재실행 기준이 되는 이전 스캔 ID |

**응답 예시 · 202 Accepted**

```json
{
  "scan_id": 2,
  "connection_id": 1,
  "source_path": "/data",
  "status": "queued",
  "item_count": 0,
  "total_bytes": 0,
  "unknown_size_count": 0,
  "error": null,
  "started_at": null,
  "finished_at": null,
  "created_at": "2026-08-25T01:39:51.160231Z",
  "previous_scan_id": 1
}
```

`previous_scan_id` 는 이번 재실행의 기준이 된 이전 스캔의 `scan_id` 입니다.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `scan_id` |
| 409 | `scan_already_running` | 이전 스캔이 이미 `queued` 이거나 `running` |

```json
{
  "type": "/errors/scan-already-running",
  "title": "Scan already running",
  "status": 409,
  "detail": "이미 실행 대기 중이거나 도는 스캔이다: 2",
  "code": "scan_already_running"
}
```

### DELETE /scans/{scan_id} — 스캔 삭제

스캔을 삭제합니다. 해당 스캔에 속한 스캔 항목도 함께 삭제됩니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `scan_id` | integer | 스캔 ID |

**응답 · 204 No Content**

본문 없음.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `scan_id` |

### GET /scans/{scan_id}/items — 스캔 항목 목록 조회

스캔으로 수집된 항목 목록을 페이지 단위로 조회합니다. 항목의 컬럼은
커넥션 유형과 무관하게 여섯 개로 같습니다. 어느 컬럼을 어떤 이름으로
보여줄지는 `GET /connection-types` 의 `list_columns` 가 정합니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `scan_id` | integer | 스캔 ID |

**Query Parameters**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `q` | string | X | `""` | 이름과 경로로 검색 |
| `include_archives` | boolean | X | `false` | 압축 파일 포함 여부. 재스캔 없이 즉시 반영되는 조회 필터 |
| `page` | integer | X | 1 | 공통 페이지네이션 참고 |
| `size` | integer | X | 10 | 공통 페이지네이션 참고 |

**응답 예시 · 200 OK**

```json
{
  "items": [
    {
      "item_id": 2,
      "source_path": "/customer_0.csv",
      "name": "customer_0.csv",
      "item_type": "csv",
      "size_bytes": 100,
      "modified_at": "2026-08-25T01:40:50Z",
      "is_archive": false,
      "is_selected": false
    },
    {
      "item_id": 3,
      "source_path": "/customer_1.csv",
      "name": "customer_1.csv",
      "item_type": "csv",
      "size_bytes": 100,
      "modified_at": "2026-08-25T01:40:50Z",
      "is_archive": false,
      "is_selected": false
    }
  ],
  "page": 1,
  "size": 10,
  "total": 3,
  "total_pages": 1,
  "selected_count": 0
}
```

`selected_count` 는 현재 페이지가 아니라 이 스캔 전체에서 선택된 항목
수입니다. 압축 파일(`is_archive: true`)은 `include_archives=true` 를
주지 않으면 목록과 `total` 계산에서 빠집니다.

**압축 파일은 선택되지 않은 상태로 수집됩니다.** 목록에서 기본으로 숨기는
항목이 선택까지 되어 있으면, 화면이 보여주는 개수와 `selected_count` 가
어긋나고 사용자가 본 적 없는 항목이 다음 단계로 넘어갑니다. 압축을 쓰려면
`include_archives=true` 로 조회한 뒤 `PATCH` 로 직접 선택하세요.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `scan_id` |
| 422 | `invalid_query` | `size` 상한 초과 |

### PATCH /scans/{scan_id}/items — 스캔 항목 선택 변경

스캔 결과 항목의 선택 상태를 변경합니다. 선택 대상은 두 가지 방식 중
하나로만 지정합니다.

- `item_ids`: 지정한 항목만 변경합니다. 이때 `q` 와 `include_archives` 는
  적용하지 않습니다.
- `all`: 현재 필터(`q`, `include_archives`)에 해당하는 항목 전체를
  변경합니다. 항목 수가 많을 때 ID 목록을 모두 전송하지 않기 위한
  방식입니다.

두 값을 함께 보내거나 둘 다 생략하면 422를 반환합니다. 대상이 불분명한
요청을 전체 선택으로 처리하면 의도하지 않은 대량 변경이 발생하기
때문입니다.

**Path Parameters**

| 필드 | 타입 | 설명 |
|---|---|---|
| `scan_id` | integer | 스캔 ID |

**Request Body**

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `is_selected` | boolean | O | | 적용할 선택 상태 |
| `item_ids` | array[integer] | X | `null` | 대상 항목 ID 목록. `all` 과 배타적 |
| `all` | boolean | X | `false` | 현재 필터에 해당하는 전체를 대상으로 지정. `item_ids` 와 배타적 |
| `q` | string | X | `""` | `all: true` 일 때 적용할 검색어 |
| `include_archives` | boolean | X | `false` | `all: true` 일 때 압축 파일 포함 여부 |

**요청 예시 (개별 지정)**

```http
PATCH /scans/1/items
Content-Type: application/json

{
  "is_selected": true,
  "item_ids": [2]
}
```

**응답 예시 · 200 OK**

```json
{
  "changed": 1,
  "selected_count": 1
}
```

**요청 예시 (필터 전체 선택)**

```http
PATCH /scans/1/items
Content-Type: application/json

{
  "is_selected": true,
  "all": true
}
```

응답의 `selected_count` 는 필터와 무관하게 해당 스캔에서 선택된 전체
항목 수입니다.

**오류**

| 상태 | code | 발생 조건 |
|---|---|---|
| 404 | `not_found` | 존재하지 않는 `scan_id` |
| 422 | `invalid_request` | `item_ids` 와 `all` 을 함께 보내거나 둘 다 생략 |

```json
{
  "type": "/errors/invalid-request",
  "title": "Invalid request",
  "status": 422,
  "detail": "요청 본문이나 경로 값이 규격과 맞지 않는다",
  "code": "invalid_request",
  "errors": [
    {
      "type": "value_error",
      "loc": ["body"],
      "msg": "Value error, all 이 true 이거나 item_ids 가 비어 있지 않아야 한다 — 둘 중 하나만",
      "input": { "is_selected": true, "all": true, "item_ids": [1] },
      "ctx": { "error": {} }
    }
  ]
}
```

---

## 수집

수집은 원천의 항목 1건을 읽어 오브젝트 스토리지에 올리는 작업입니다. 스캔이
목록만 만드는 것과 달리 실제로 바이트를 옮깁니다.

**이 API 는 오케스트레이터가 부릅니다.** 화면이 직접 부르는 API 가 아닙니다.
요청과 응답의 모양은 모든 컴포넌트가 같고, 정본은 루트 `contracts/interface.md`
2.2절입니다. 파일 1건에 요청 1번이고 묶어 보내지 않습니다.

**오브젝트 스토리지 설정이 없으면 이 절의 API 가 503 을 반환합니다.** 서비스는
정상 기동하며 커넥션 관리와 스캔은 그대로 동작합니다.

**run 상태**

| 값 | 의미 |
|---|---|
| `queued` | 대기 중입니다. 재시도를 기다리는 run 도 여기에 있습니다 |
| `running` | 워커가 옮기고 있습니다 |
| `succeeded` | 옮겼습니다. 콜백의 `status` 가 `COMPLETED` 로 나갑니다 |
| `failed` | 실패했습니다. 콜백의 `status` 가 `FAILED` 로 나가고 `status_msg` 에 사유가 실립니다 |

원천에 닿지 못하는 동안 run 은 `queued` 로 남습니다. 커넥션 층 실패는 재시도
횟수를 쓰지 않으므로, 원천이 오래 뜨지 않으면 그 run 들은 종료 상태가 되지
않고 계속 대기합니다. 종착은 오케스트레이터의 타임아웃 회수입니다.

**실패 코드 (`status_msg.error_code`)**

실패 콜백의 `status_msg` 는 `{"error_code": …, "error": …}` 를 담은 JSON 문자열입니다.

| 값 | 의미 | 커넥터가 다시 시도합니다 |
|---|---|---|
| `source_busy` | 원천이 접속 수를 초과했습니다 | 예 |
| `unreachable` | 원천에 닿지 못했습니다 | 예 |
| `timeout` | 응답이 없습니다 | 예 |
| `disk_full` | 임시 파일을 쓸 공간이 없습니다 | 예 |
| `auth_failed` | 인증에 실패했습니다 | 아니오 |
| `source_not_found` | 그 경로에 파일이 없습니다 | 아니오 |
| `source_unreadable` | 읽을 권한이 없습니다 | 아니오 |
| `storage_failed` | 오브젝트 스토리지에 쓰지 못했습니다 | 아니오 |
| `connection_not_found` | 접속 정보 사본을 찾지 못했습니다 | 아니오 |
| `unknown` | 분류하지 못했습니다 | 아니오 |

### POST /main/execute — 수집 요청 접수

원천의 항목 1건을 옮겨 달라는 요청을 접수합니다. 접수하면 즉시 202 로 응답하고,
실제 전송은 백그라운드 워커가 진행합니다. 끝나면 `callback_url` 로 결과를 1번 보냅니다.

**요청**

```json
{
  "input_uri": "/upload/SFTP-SFTP.jpg",
  "output_uri": "s3://ardp/job/42/3/8ba298ae-bde5-5589-950a-675ae9943658/",
  "callback_url": "http://10.240.1.10:3071/callback/8ba298ae-bde5-5589-950a-675ae9943658?t=fe296dba…",
  "parameters": { "domain_code": "DOM-001", "job_connection_id": 17 }
}
```

| 필드 | 설명 |
|---|---|
| `input_uri` | 원천 안의 주소입니다. FTP 는 경로, PostgreSQL 은 `schema.table` 입니다. URI 로 감싸지 않습니다 |
| `output_uri` | 산출물을 놓을 자리입니다. 슬래시로 끝나는 `s3://버킷/키/` 프리픽스이고, 그 안의 파일 이름은 커넥터가 정합니다. FTP 는 원본 이름 그대로, PostgreSQL 은 `schema.table.csv` 입니다 |
| `callback_url` | 끝났을 때 결과를 보낼 주소입니다. 경로의 마지막 세그먼트가 run_id 이고 그것이 이 요청의 신원입니다 |
| `parameters.job_connection_id` | 어느 접속 정보로 원천에 접속할지입니다. 오케스트레이터 `ardp.orc_job_connection` 의 PK 이고 **비밀번호는 요청에 실리지 않습니다** |
| `parameters` 의 다른 키 | 오케스트레이터 어휘입니다. 커넥터는 읽지 않고 거절하지도 않습니다 |

**응답: 202 Accepted**

```json
{ "accepted": true, "component_version": "0.1.0" }
```

받았다는 뜻이지 끝났다는 뜻이 아닙니다.

**같은 run 을 다시 보내도 안전합니다.** `callback_url` 의 run_id 로 판단합니다.

| 그 run 의 상태 | 하는 일 |
|---|---|
| 없음 | 큐에 넣습니다 |
| `queued` · `running` | 아무것도 하지 않습니다 |
| `failed` | 다시 큐에 넣습니다. 오케스트레이터가 재시도를 만든 것입니다 |
| `succeeded` | 전송하지 않고 콜백만 다시 보냅니다. 콜백이 유실된 것입니다 |

**거절하는 경우**

| 상황 | 코드 | `code` |
|---|---|---|
| `parameters.job_connection_id` 가 없거나 정수가 아닙니다 | 422 | `invalid_request` |
| `callback_url` 의 마지막 경로 세그먼트가 UUID 가 아닙니다 | 422 | `invalid_execute_request` |
| `output_uri` 가 슬래시로 끝나지 않거나 `s3://버킷/키/` 형태가 아닙니다 | 422 | `invalid_execute_request` |
| `job_connection_id` 에 해당하는 행이 없습니다 | 400 | `unknown_job_connection` |
| 접속 정보를 조회하는 것 자체가 실패했습니다 (DB 에 못 닿거나 표가 없음) | 503 | `job_connection_unavailable` |
| 오브젝트 스토리지 설정이 없습니다 | 503 | `storage_not_configured` |

4xx 는 다시 보내도 같다는 뜻이고, 503 은 지금은 못 받는다는 뜻입니다. 오케스트레이터는
앞엣것을 영구 실패로, 뒤엣것을 다음 주기 재시도로 해석합니다. 조회 실패를 400 으로
내면 설정 문제 하나로 그 배치가 통째로 영구 실패가 됩니다.

### 콜백 — POST {callback_url}

전송이 끝나면 접수할 때 받은 `callback_url` 로 결과를 보냅니다. run 마다 1번이고,
2xx 를 받을 때까지 보고 주기(`ARDP_CONNECTOR_COLLECT_REPORT_INTERVAL_SECONDS`)마다 다시 보냅니다.

**성공**

```json
{
  "status": "COMPLETED",
  "status_msg": "{\"outputs\": [{\"uri\": \"s3://ardp/job/42/3/8ba298ae-…/SFTP-SFTP.jpg\", \"name\": \"SFTP-SFTP.jpg\", \"bytes\": 284719, \"sha256\": \"sha256:…\", \"role\": \"primary\"}], \"inputs\": [{\"uri\": \"/incoming/SFTP-SFTP.jpg\"}], \"steps\": [{\"name\": \"collect\", \"tool\": \"ardp-connector/0.1.0\", \"started_at\": \"2026-09-21T10:00:00+00:00\", \"ended_at\": \"2026-09-21T10:00:05+00:00\", \"inputs\": [\"/incoming/SFTP-SFTP.jpg\"], \"outputs\": [\"SFTP-SFTP.jpg\"]}], \"source_hash\": \"sha256:…\", \"size_bytes\": 284719, \"source\": {\"type\": \"ftp\", \"connection_info\": \"ftp.company.internal:21\", \"path\": \"/incoming/SFTP-SFTP.jpg\"}}",
  "output_uri": "s3://ardp/job/42/3/8ba298ae-…/SFTP-SFTP.jpg",
  "component_version": "0.1.0"
}
```

`status_msg` 는 계약 2.2절의 LINEAGE_INFO 를 JSON 문자열로 실은 것입니다. `outputs` 는
이 run 이 놓은 파일마다 하나씩이고, Jira 처럼 이슈 하나가 파일 여럿이 되는 원천은
이 목록이 여러 줄입니다. `output_uri` 와 최상위 `size_bytes`·`source_hash` 는
`outputs` 중 `role` 이 `primary` 인 항목의 값입니다. 오케스트레이터가 `output_uri` 가
접수할 때 준 프리픽스 아래인지 확인합니다.

`source` 는 원천의 유형과 상관없이 항상 같은 3개 칸으로 나갑니다. `type` 은 커넥션 유형
(`ftp` · `postgres` · `jira`), `connection_info` 는 커넥션 목록의 접속 정보 열과 같은 값(호스트와
포트이며 자격증명은 들어가지 않음), `path` 는 원천 안에서 그 항목을 가리키는 전체 이름입니다.
FTP 는 파일 경로, Jira 는 이슈 키로 `inputs[0].uri` 와 같습니다. PostgreSQL 은 같은 호스트의
다른 DB 와 구분하려고 DB 이름을 앞에 붙여 `database.schema.table` 이 되고, `inputs[0].uri` 는
그대로 `schema.table` 입니다. 유형마다 있거나 없는 값(수정 시각, MIME 등)은 여기 넣지 않습니다.
이 칸이 생기기 전에 끝난 run 의 콜백에는 `source` 가 없습니다.

**실패**

```json
{
  "status": "FAILED",
  "status_msg": "{\"error_code\": \"auth_failed\", \"error\": \"530 Login incorrect\"}",
  "output_uri": null,
  "component_version": "0.1.0"
}
```

`status_msg` 는 두 경우 모두 JSON 문자열입니다. 받는 쪽이 문자열로 저장하기 때문입니다.
