# ardp-connector Jira 커넥션 유형 설계

**작성일** 2026-09-21
**범위** 커넥션 등록과 스캔까지다. 수집(`copy_to`)은 산출물 형식이 정해지지 않아 제외한다.
**대상 서버** JIRA Server 6.4.9 빌드 64024

---

## 1. 무엇을 만드는가

`ardp-connector` 에 `jira` 커넥션 유형을 추가한다. 사용자는 화면에서 다음 순서로 진행한다.

1. 접속 정보를 넣고 프로젝트 목록을 받아 하나를 고른다. 자격증명이 여기서 검증된다.
2. 그 프로젝트의 상태 목록을 받아 여러 개를 고른다.
3. 연결을 시험한다.
4. 커넥션으로 등록한다.
5. 스캔을 걸면 이슈 목록이 나온다.

3번과 4번과 5번은 이미 있는 API 다. 새로 만드는 것은 1번과 2번이 쓰는 선택 목록
조회 하나와 `drivers/jira.py` 다.

**연결 시험이 1번이 아닌 이유는 7장에 있다.** `POST /connections/test` 는 `project`
없이 부를 수 없어서 자격증명만 먼저 확인하는 용도로 쓸 수 없다.

## 2. 실측 기록

2026-09-21 에 사내 서버에서 확인했다. 확인 방법은 읽기 전용 GET 이다.

| 항목 | 값 |
|---|---|
| `serverInfo` | `version=6.4.9`, `buildNumber=64024`, `deploymentType` 필드가 없다 |
| 인증 | Basic(아이디와 비밀번호)이 동작한다. 중간 인증서 체인이 깨져 있어 검증을 꺼야 한다 |
| 접근 가능 프로젝트 | `XM`, `TWA` |
| XM 상태 | `Open` `In Progress` `Reopened` `Resolved` `Closed` (5개) |
| 전역 상태 | 위 5개에 `Need more info` 를 더한 6개 |
| XM 이슈 유형 | `Add` `Bug` `QA` `New Feature` (4개) |
| XM 총 이슈 | 1827건. `Resolved`+`Closed` 는 1803건 |
| `/search` 페이지 상한 | 1000. 서버가 `maxResults` 를 조용히 깎는다 |
| `/search` 의 `attachment` | 함께 온다. 키는 `author` `content` `created` `filename` `id` `mimeType` `self` `size` `thumbnail` 이다 |

### JQL 의 상태 검증 범위

| 질의 | 결과 |
|---|---|
| `project = XM AND status IN ("Need more info")` (XM 에 없는 상태) | 200, `total=0` |
| `project = XM AND status IN ("Nonexistent Status")` (전역에도 없는 상태) | 400 |
| `project = NOPROJ AND status IN ("Closed")` | 400 |

JQL 은 상태 이름을 전역 목록으로 검증한다. 프로젝트별 목록은 고르기 편하게 하는
용도이고 유효성 기준이 아니다. 이 사실이 두 가지를 정한다.

- 선택 목록은 프로젝트별로 준다. 그 프로젝트에서 쓰이지 않는 상태를 고르면
  오류가 아니라 0건이 되고, 원인을 알 방법이 없기 때문이다.
- 스캔의 상태 검사는 전역 목록으로 한다. 프로젝트별로 검사하면 200으로 끝날
  정상 조합을 거절하게 된다.

## 3. 유형을 하나만 두는 이유

`connection_type` 은 `jira` 하나다. 버전으로 나누지 않는다.

`/rest/api/2/` 경로는 JIRA 5.0부터 현재 Data Center 까지 유지된다. 버전이 올라가면
응답에 필드가 추가되고 새 엔드포인트가 생기지만 기존 경로는 동작한다. 6.4.9 에
`deploymentType` 이 없는 것이 그 예다. 이런 차이는 없는 필드를 `None` 으로 두는
방식으로 흡수한다. `drivers/postgres.py` 가 이미 같은 방식이다. `_ITEM_RELKINDS` 의
`p` 는 PostgreSQL 10부터 존재하는 값인데, 그 아래 버전에서는 오류가 아니라 0건이 된다.

Cloud 는 다르다. 본문이 ADF(JSON)라서 HTML 을 Markdown 으로 바꾸는 코드를 쓸 수
없고, 검색의 `startAt` 이 폐기되어 페이지네이션이 다르다. 파싱 코드가 두 벌이 되므로
그때는 `drivers/jira_cloud.py` 를 새로 만든다. 기존 `jira` 커넥션 행은 건드리지 않는다.

이름을 `jira-server` 가 아니라 `jira` 로 두는 이유는 `connection_type` 이
`con_connections` 에 저장되는 값이어서다. 나중에 이름을 바꾸면 데이터 마이그레이션이다.

## 4. 설정 모델

```python
class JiraConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: jira.company.internal (호스트명만)")
    port: int = Field(default=443, ge=1, le=65535)
    context_path: str = Field(
        default="", description='브라우저 주소가 …/jira/secure/Dashboard.jspa 면 "/jira" 입니다'
    )
    username: str = Field(min_length=1, description="예: docbot")
    is_ssl: bool = Field(default=True, description="https 로 접속합니다")
    verify_ssl: bool = Field(
        default=True, description="서버 인증서를 검증합니다. 체인이 불완전한 서버는 끕니다"
    )
    project: str = Field(min_length=1, description="예: XM")
    statuses: list[str] = Field(
        default_factory=list,
        description="수집할 이슈 상태입니다. 비우면 모든 상태입니다",
    )
```

비밀번호는 `config` 에 넣지 않는다. 요청 본문의 `secret` 으로 따로 보낸다.

접속 주소는 드라이버가 조립한다. `https://{host}:{port}{context_path}` 다.

### 필드를 그렇게 정한 근거

**`context_path` 를 따로 받는다.** 실측한 서버의 응답에 들어 있는 주소가
`https://.../jira/rest/api/2/status/6` 이다. 이 값이 빠지면 모든 요청이 404 가 되고,
그 404 는 프로젝트를 찾지 못한 것처럼 보인다. `host` 에 붙여 받으면 어디까지가
호스트인지 서버마다 달라진다.

**`host` 는 호스트명만 받는다.** 브라우저 주소를 통째로 붙여넣는 것이 가장 흔한
실수다. 알아서 분리하지 않고 422로 거절하며 어디에 넣을지 알려준다. 자동으로
고치면 사용자가 넣은 값과 저장된 값이 달라지고, `extra="forbid"` 로 지켜 온 기준과
어긋난다.

**`is_ssl` 과 `verify_ssl` 은 다른 것이다.** 앞엣것은 https 를 쓸지이고 뒤엣것은
인증서를 믿을지다. 실측한 서버가 중간 인증서 체인을 잘못 보내고 있어서 뒤엣것이
실제로 필요하다.

**`project` 는 필수다.** 커넥션 하나가 프로젝트 하나를 본다. 비울 수 있게 두면
등록 시점에 검증할 대상이 없어지고, 접속은 되는데 스캔하면 아무것도 나오지 않는
커넥션이 만들어진다. `drivers/postgres.py` 의 `schema_name` 이 선택인 이유는
스키마마다 커넥션이 늘어나는 것을 막기 위해서인데, 여기서는 프로젝트마다
커넥션을 두는 것이 의도한 모델이라 그 근거가 적용되지 않는다.

**`statuses` 는 목록이다.** 실측에서 XM 의 1827건 중 `Resolved`+`Closed` 가
1803건이다. 완료된 이슈를 모으려면 두 상태가 함께 필요하다. 하나만 고르게 하면
커넥션이 상태 수만큼 늘어난다.

## 5. 식별자 규칙

JQL 에 그대로 넣을 수 있고 사람이 읽을 수 있는 값을 저장한다. id 는 저장하지 않는다.

| 대상 | 저장값 | Jira 의 용어 | 표시값 |
|---|---|---|---|
| 프로젝트 | `XM` | key | `XCAL Mobile(...)` |
| 상태 | `Closed` | name | `Closed` (저장값과 같다) |
| 이슈 | `XM-1` | key | 이슈 제목(summary) |

상태에는 key 가 없다. id 와 name 뿐이다. 그래서 전부 key 로 맞추는 것은 불가능하다.
전부 id 로 맞추는 것도 불가능한데, `input_uri` 의 마지막 세그먼트가 오케스트레이터
화면의 산출물 이름이 되기 때문이다(`contracts/interface.md` OR-IF-013). 거기에 이슈
id 가 표시되면 아무도 읽지 못한다.

이 규칙의 대가는 관리자가 상태 이름이나 프로젝트 키를 바꾸면 그 커넥션이 동작을
멈춘다는 것이다. 상태 이름이 바뀌면 JQL 이 400을 내므로 스캔이 실패하고, 실패했을
때만 전역 목록과 대조해서 원인을 문장으로 알려준다. 프로젝트 키가 바뀌면
`verify_direction` 이 등록과 연결 시험에서 잡는다.

## 6. 선택 목록 조회 API

```
POST /connections/options/{connection_type}/{field_name}
     { "config": { ...부분... }, "secret": "..." }
  ->  { "options": [ { "value": "...", "label": "..." } ] }
```

- 유형별 라우트를 만들지 않는다. 라우트는 하나이고 `field_name` 만 달라진다.
  Jira 전용 경로를 만들면 `ardp-app-api` 의 중계 표에도 Jira 전용 줄이 생기고,
  유형별 분기가 `drivers/` 밖으로 나간다(커넥터 규칙 5).
- **`/connections` 아래에 둔다.** `POST /connections/test` 와 같은 가족이기 때문이다.
  저장하지 않은 자격증명을 본문으로 받고, 커넥션 id 가 없고, 외부 서버를 호출해서
  정당하게 실패한다. `GET /connection-types` 는 레지스트리만 읽어 DB 와 네트워크가
  둘 다 죽어도 응답해야 하는 정적 조회이고 성격이 다르다. 그 차이를 `tests/architecture`
  의 `test_the_connection_types_route_never_touches_storage` 가 지킨다.
- `field_name` 은 `config` 의 키 이름 그대로다. 모르는 값은 422다. 빈 목록으로
  돌려주면 오타가 선택지 없음으로 보인다. 이름을 `field_name` 으로 둔 이유는
  값이 필드의 이름이라는 것이 이름에 드러나야 해서다. `field` 는 `ColumnOut.field`
  와, `setting` 은 `src/config.py` 의 `Settings` 와 겹친다.
- POST 인 이유는 저장하지 않은 커넥션의 `secret` 을 본문으로 받아야 해서다.
  URL 에 실으면 접근 로그에 남는다.
- `config` 를 통째로 받으므로 단계 선택이 이어진다. `statuses` 조회가 본문의
  `project` 를 보고 그 프로젝트의 상태만 돌려준다.

`Option.label` 은 언제나 Jira 의 `name` 필드다. `Option.value` 는 `config` 에 저장될
값이다. 상태는 둘이 같은 문자열인데, 그것은 규칙의 예외가 아니라 Jira 가 상태를
부르는 이름이 하나뿐이어서 나온 결과다.

`FtpDriver` 와 `PostgresDriver` 는 빈 목록을 돌려준다. 빈 목록은 이 칸을 직접
입력한다는 뜻이고, 그래서 두 유형의 동작이 지금과 같다.

### 검증된 모델이 아니라 원본 dict 를 받는다

`Driver.options` 의 첫 인자는 `dict` 다. `config_model.model_validate` 를 통과시킬 수
없기 때문이다. 프로젝트 목록을 요청하는 시점에는 `project` 가 아직 없는데 그 필드는
필수다. 드라이버가 자기에게 필요한 최소 모델(`JiraConnectConfig`)로 안에서 검증하고,
앞 단계에서 고른 값은 원본 dict 에서 읽는다.

### 오류 응답

연결 시험과 달리 200으로 끝나지 않는다. 여기는 목록을 달라는 요청이고, 받지 못한
것은 결과가 아니라 실패다.

| 상황 | 상태 | `code` |
|---|---|---|
| 모르는 `field_name` | 422 | `unknown_field_name` |
| 접속 정보가 모자라거나 형식이 틀림 | 422 | `invalid_config` |
| 원천이 거절하거나 닿지 않음 | 422 | `option_lookup_failed` |

`ProbeCode` 를 `code` 로 쓰지 않는다. `src/enums.py` 가 적어 둔 대로 그것은 200 응답
안의 값이고 이것은 4xx 응답의 것이라 이름공간이 다르다. 실패한 이유는 `detail` 에
문장으로 담는다.

## 7. 드라이버가 부르는 Jira API

| 우리 쪽 | Jira |
|---|---|
| `probe` (`path` 없음) | `GET /rest/api/2/serverInfo`, `GET /rest/api/2/myself` |
| `probe` (`path` 있음) | 위에 더해 `GET /rest/api/2/project/{key}` |
| `verify_direction` | `GET /rest/api/2/project/{key}`, `GET /rest/api/2/search?jql=...&maxResults=0` |
| `options(field_name="project")` | `GET /rest/api/2/project` |
| `options(field_name="statuses")` | `GET /rest/api/2/project/{key}/statuses`, `project` 가 비었으면 `GET /rest/api/2/status` |
| `walk` | `GET /rest/api/2/search?jql=...&fields=...&maxResults=1000&startAt=N` |

`probe` 가 `serverInfo` 를 함께 부르는 이유는 연결 시험 결과에 서버 버전을 담기
위해서다. 겨냥하지 않는 버전에 붙었을 때 사람이 즉시 확인할 수 있고, 나중에 Cloud 를
분리해야 할 때 어느 서버가 몇 버전인지가 기록으로 남는다.

**`probe` 는 HTTP API 로 닿지 않는다.** `POST /connections/test` 와
`POST /connections/{id}/test` 는 둘 다 `verify_direction` 을 부른다
(`services/connections.py` 의 `_timed`). 그리고 그 앞에서 `config_model` 전체로
검증하므로 `project` 가 없으면 422 `invalid_config` 로 끝난다. 즉 이 API 로는
로그인만 확인할 수 없고 언제나 프로젝트까지 본다. `probe` 는 `__main__.py` 의
`doctor` 와 `demo` 에서만 쓰인다. 2026-09-21 에 실제 서버로 확인했다.

자격증명만 먼저 확인하려면 선택 목록 조회를 쓴다. `field_name=project` 는 접속
정보만으로 부를 수 있고, 비밀번호가 틀리면 422 `option_lookup_failed` 다. 그래서
화면의 순서는 자격증명 확인(프로젝트 목록), 프로젝트 선택, 상태 목록, 연결 시험,
등록이 된다.

`verify_direction` 이 건수를 셀 때 `statuses` 를 JQL 에 함께 넣는다. 상태 이름이
전역에 없으면 여기서 400이 나므로 추가 요청 없이 잡힌다.

### 상태 코드 대응

| Jira 응답 | `ProbeCode` |
|---|---|
| 401, 403 | `AUTH_FAILED` |
| 404 | `PATH_NOT_FOUND` |
| 연결 실패 | `UNREACHABLE` |
| 타임아웃 | `TIMEOUT` |
| 그 밖 | `UNKNOWN` |

## 8. 스캔

`walk` 는 이슈 하나를 항목 하나로 만든다.

```
ScannedItem(
    source_path="XM-1",                       # 이슈 키
    name="Cannot band lock to Band 66",       # summary
    item_type="Bug",                          # 이슈 유형
    size_bytes=226304,                        # 첨부 크기의 합
    modified_at=2020-02-13T13:12:43+09:00,    # updated
    is_archive=False,
)
```

**페이지 전진은 요청한 수가 아니라 실제로 받은 수만큼 한다.** 실측에서 서버가
`maxResults` 를 1000으로 깎는다. 요청한 수로 전진하면 이슈를 건너뛴다.

**`size_bytes` 는 첨부 크기의 합이다.** 이슈 본문의 크기는 알 수 없다. 그래서
목록 컬럼의 라벨을 `첨부` 로 둔다. 첨부가 없는 이슈는 모르는 것이 아니라 실제로
0이므로 `None` 이 아니라 0을 넣는다.

**상태 컬럼을 만들지 않는다.** 커넥션이 상태를 고정하므로 목록의 모든 행이 같은
값이고, 컬럼을 만들면 같은 글자가 1803번 반복된다. 고른 상태는 커넥션의
`info_secondary` 에 표시한다. `statuses` 를 비운 커넥션은 목록에서 상태를 확인할 수
없는데, `ScannedItem` 에 칸을 늘리는 것은 프로토콜 변경이라 이 범위 밖이다.

목록 컬럼은 이슈키, 제목, 유형, 첨부, 수정일 5개다.

### 스캔 요청

`source_path` 를 보내지 않는다. 커넥션이 프로젝트를 고정한다. 보내면
`resolve_path` 가 그 값을 쓰는데(`path or config.project`), 막지는 않는다. 막으려면
새 규칙과 새 오류 코드가 필요한데 막지 않아도 결과가 올바르고,
`FtpDriver` 및 `PostgresDriver` 와 동작이 같아진다.

## 9. 수집은 이 범위 밖이다

산출물을 zip 한 개로 할지 폴더로 할지 아직 협의 중이다. 그 결정이
`output_name` 과 `copy_to` 를 정하고, 폴더로 정해지면 스캔 항목도 이슈 단위가
아니라 파일 단위가 되어야 한다.

`open_session` 은 `CollectFailure` 로 거절한다. `NotImplementedError` 를 그대로
흘리면 워커가 분류하지 못한 예외로 끝나고 오케스트레이터는 이유를 받지 못한다.
`output_name` 은 `open_session` 이 먼저 거절하므로 도달하지 않는다.

첨부 목록이 검색 응답에 함께 오므로, 폴더로 정해져도 파일 단위 스캔의 요청 수는
이슈 단위와 같다.

## 10. 이름 대응

| 계층 | FTP | PostgreSQL | Jira |
|---|---|---|---|
| `config` 의 대상 | `base_path` | `schema_name` | `project` |
| `config` 의 범위 | 없다 | 없다 | `statuses` |
| 연결 시험 API | `path` | `path` | `path` |
| 스캔 API | `source_path` | `source_path` | `source_path` |
| 선택 목록의 `field_name` | 없다 | 없다 | `project`, `statuses` |

`config` 는 그 유형의 어휘를 쓴다. 등록 폼에 경로라고 적혀 있으면 Jira 사용자는
무엇을 넣을지 알 수 없다. API 는 유형을 모르므로 일반적인 이름을 쓴다. 둘을 잇는
것이 `Driver.resolve_path` 다.

## 11. 이 설계가 하지 않는 것

- 프론트엔드는 이 범위가 아니다. 다만 `frontend/apps/portal/lib/api/connection-uri.ts`
  의 `PATH_KEYS` 에 `"project"` 를 더해야 커넥션 목록의 주소에 프로젝트가 표시된다.
  프론트 담당자에게 전달할 사항이다.
- 수집(`copy_to`)은 9절의 이유로 제외한다.
- 상태를 스캔마다 바꾸는 기능은 만들지 않는다. 커넥션이 프로젝트와 상태를 고정하는
  것이 확인된 사용 방식이다. 나중에 필요하면 `source_path` 에 JQL 을 허용하는 길이
  있고, 그때도 `"XM"` 은 프로젝트 키로 해석되므로 기존 값이 깨지지 않는다.
- `__main__.py` 의 `doctor` 와 `demo` 는 PostgreSQL 을 직접 지정하고 있어 새 유형을
  자동으로 보지 않는다. 이 범위에서 고치지 않는다.
