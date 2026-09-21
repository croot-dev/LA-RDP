# ardp-connector Jira 커넥션 유형 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `ardp-connector` 에 `jira` 커넥션 유형을 추가해서, 사용자가 접속을 시험하고
프로젝트와 상태를 목록에서 골라 커넥션으로 등록한 뒤 이슈 목록을 스캔할 수 있게 한다.

**Architecture:** 새 파일 `src/drivers/jira.py` 하나와 `registry.py` 한 줄이 중심이다.
여기에 선택 목록을 원천에 물어보는 유형 중립 엔드포인트 하나와 그것을 받치는
`Driver.options` 프로토콜을 더한다. Jira 를 아는 코드는 `drivers/jira.py` 안에만 있고,
`api/` 와 `services/` 에는 유형별 분기가 생기지 않는다(커넥터 규칙 5).
수집(`copy_to`)은 산출물 형식이 정해지지 않아 이 계획 밖이다.

**Tech Stack:** FastAPI · Pydantic v2 · httpx(AsyncClient · MockTransport) · asyncpg ·
Postgres 16 · pytest · JIRA Server REST API v2

**Spec:** `docs/superpowers/specs/2026-09-21-connector-jira-type-design.md`

## Global Constraints

- 작업 디렉터리는 `backend/ardp-connector` 다. 이 컴포넌트는 루트 워크스페이스
  멤버가 아니고 자기 `CLAUDE.md` 를 따른다. 루트 `CLAUDE.md` 를 참조하지 않는다.
- 설정은 `pydantic-settings` 로만 읽는다. `os.getenv` 금지(커넥터 규칙 2).
  이 계획은 새 설정값을 추가하지 않는다.
- 유형별 분기(`if connection_type == ...`)는 `drivers/` 밖에 만들지 않는다(커넥터 규칙 5).
- DDL 은 `schema/NNN_*.sql` 이다. 파이썬 문자열 금지(규칙 3). 이미 적용한
  마이그레이션을 고치지 않는다(규칙 9). 다음 번호는 `006` 이다.
- 자격증명은 응답 모델에 필드 자체가 없다(규칙 6). `secret` 은 `config` 에도 없다.
- 모르는 값을 0 이나 오늘로 채우지 않는다(규칙 7).
- 경로에 버전을 붙이지 않는다(규칙 8).
- 라우트를 추가하거나 고치면 `docs/contract/api.md` 를 **같은 커밋 안에서** 고친다.
  이것을 대조하던 `tests/contract/` 의 검사는 커밋 34cd403 에서 삭제되었고 지금은
  기계가 잡지 않는다. 사람이 지킨다. 컴포넌트 `CLAUDE.md` 가 요구하는 관례다.
- 문장과 주석은 커넥터 `CLAUDE.md` 의 문체 규칙을 따른다. 강조 기호로 겹화살괄호나
  낫표를 쓰지 않고 백틱이나 평문을 쓴다. 줄표 대신 쉼표나 문장 분리를 쓴다.
  비유 어휘를 쓰지 않는다. 문장은 서술어로 끝낸다. 수량은 아라비아 숫자로 쓴다.
  `tests/architecture/test_rules.py` 가 강조 기호를 기계로 잡는다.
- 종결어미를 나눈다. 라우트 함수의 docstring 은 `~합니다` 이고 Swagger 로 나간다.
  `src/` 의 구현 주석과 나머지 docstring 과 `tests/` 는 `~한다` 다.
- 주석과 docstring 은 1줄에서 3줄로 적는다. 라우트 docstring 은 이 제한 밖이다.
- 커밋은 루트 `commit-style` 스킬을 따른다. 제목은 명사형 한 줄이고 본문은 명사형
  불릿 목록이다. 구분자는 가운뎃점이다. 범위 접두사(`(connector)`)는 경로가 이미
  말해 주므로 붙이지 않는다. **아래 각 Task 의 커밋 명령은 이모지가 빠져 있다.
  그대로 쓰지 말고 커밋 직전에 `commit-style` 스킬을 불러 형식을 맞춘다.**
  `Co-Authored-By` 와 `Claude-Session` 꼬리말을 붙이지 않는다.
- `main` 에 직접 커밋하지 않는다. `feat/connector-jira-type` 브랜치에서 작업한다.
- 단위 테스트는 네트워크를 쓰지 않는다. `httpx.MockTransport` 로 응답을 만든다.
  실제 사내 서버는 CI 에서 닿지 않는다.
- 통합 테스트는 실제 Postgres 위에서 돈다. WSL 도커의 `ardp-connector-postgres-1`
  컨테이너(포트 55433)를 띄우고 `CONNECTOR_TEST_PG_DSN` 을 가리킨다.
  `DROP SCHEMA ardp CASCADE` 를 실행하므로 전용 DB 여야 한다.
- 테스트 실행은 컴포넌트 venv 로 한다.
  `backend/ardp-connector/.venv/Scripts/python.exe -m pytest`

## 파일 구조

| 파일 | 책임 | Task |
|---|---|---|
| `src/drivers/base.py` | `Option` 타입과 `Driver.options` 프로토콜을 선언한다 | 1 |
| `src/drivers/ftp.py` | `options` 를 빈 목록으로 구현한다 | 1 |
| `src/drivers/postgres.py` | `options` 를 빈 목록으로 구현한다 | 1 |
| `src/drivers/jira.py` | Jira 를 아는 모든 코드가 여기에만 있다 | 2 · 3 · 4 · 5 |
| `src/drivers/registry.py` | `jira` 를 등록한다 | 3 |
| `schema/006_connection_type_comment.sql` | 컬럼 주석에 `jira` 를 더한다 | 3 |
| `src/errors.py` | 선택 목록 조회의 실패 두 가지를 선언한다 | 4 |
| `src/api/problem.py` | 새 `code` 의 제목을 더한다 | 4 |
| `src/schemas.py` | 선택 목록의 요청과 응답 모델을 선언한다 | 4 |
| `src/api/connection_types.py` | 선택 목록 라우트를 더한다 | 4 |
| `docs/contract/api.md` | 새 라우트를 기록한다 | 4 |

`src/drivers/jira.py` 가 네 Task 에 걸쳐 자란다. 다른 유형처럼 파일 하나에 유형
하나를 담는 것이 이 저장소의 형태이고, `drivers/postgres.py` 도 비슷한 크기다.

---

### Task 1: `options` 프로토콜과 기존 드라이버의 빈 구현

**Files:**
- Modify: `src/drivers/base.py`
- Modify: `src/drivers/ftp.py`
- Modify: `src/drivers/postgres.py`
- Test: `tests/unit/test_drivers.py`

**Interfaces:**
- Consumes: 없다. 첫 Task 다.
- Produces:
  - `src.drivers.base.Option` — `NamedTuple(value: str, label: str)`
  - `Driver.options(config: dict[str, Any], secret: str | None, *, config_key: str, timeout_seconds: int = 10) -> list[Option]` (async)

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`tests/unit/test_drivers.py` 의 끝에 더한다.

```python
async def test_the_types_without_choices_return_an_empty_list():
    """빈 목록은 이 칸을 직접 입력한다는 뜻이다. 두 유형의 동작이 지금과 같아야 한다."""
    for connection_type in ("ftp", "postgres"):
        driver = get_driver(connection_type)

        assert await driver.options({}, None, config_key="project") == []


def test_the_option_carries_a_value_and_a_label():
    """value 는 config 에 저장할 값이고 label 은 화면에 표시할 글자다."""
    option = Option(value="XM", label="XCAL Mobile")

    assert option.value == "XM"
    assert option.label == "XCAL Mobile"
```

같은 파일 위쪽의 import 를 고친다.

```python
from src.drivers.base import ConnectionInfo, Driver, Option
```

- [ ] **Step 2: 실패를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_drivers.py -v -k option`
Expected: FAIL. `ImportError: cannot import name 'Option'`

- [ ] **Step 3: 프로토콜을 더한다**

`src/drivers/base.py` 의 `ConnectionInfo` 선언 바로 뒤에 더한다.

```python
class Option(NamedTuple):
    """선택 목록의 한 칸이다. 등록 폼이 드롭다운을 그릴 때 쓴다.

    `value` 는 `config` 에 저장될 값이고 `label` 은 화면에 표시할 글자다.
    """

    value: str
    label: str
```

같은 파일의 `Driver` 프로토콜 안, `resolve_path` 바로 뒤에 더한다.

```python
    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        config_key: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """`config_key` 칸에 넣을 수 있는 값을 원천에 물어본다. 없으면 빈 목록이다.

        검증된 모델이 아니라 원본 `dict` 를 받는다. 아직 저장하지 않은 부분 설정으로
        호출하므로 `config_model` 의 필수 필드가 채워져 있지 않다.

        앞 단계에서 고른 값이 `config` 에 들어 있어 단계 선택이 이어진다.
        """
        ...
```

같은 파일 위쪽의 import 에 `Any` 를 더한다.

```python
from typing import Any, NamedTuple, Protocol, runtime_checkable
```

- [ ] **Step 4: FTP 와 PostgreSQL 에 빈 구현을 더한다**

`src/drivers/ftp.py` 의 `FtpDriver.resolve_path` 바로 뒤에 더한다.

```python
    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        config_key: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """목록에서 고를 값이 없다. 빈 목록은 직접 입력한다는 뜻이다."""
        return []
```

`src/drivers/postgres.py` 의 `PostgresDriver.resolve_path` 바로 뒤에 같은 메서드를
더한다. 내용은 위와 같다.

두 파일의 import 를 고친다.

```python
# ftp.py
from typing import Any
from src.drivers.base import Column, ConnectionInfo, Option, ProbeResult, ScannedItem, Session, Sink

# postgres.py
from typing import Any
from src.drivers.base import Column, ConnectionInfo, Option, ProbeResult, ScannedItem, Session, Sink
```

기존 import 줄에 이미 있는 이름은 그대로 두고 `Option` 만 더한다. `typing` 에서
이미 가져오는 이름이 있으면 같은 줄에 `Any` 를 더한다.

- [ ] **Step 5: 통과를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_drivers.py -v`
Expected: PASS. 기존 테스트도 전부 통과한다.

- [ ] **Step 6: 타입 검사를 돌린다**

Run: `.venv/Scripts/python.exe -m mypy src`
Expected: 새 오류가 없다. 기존 오류가 있으면 그대로 둔다.

- [ ] **Step 7: 커밋한다**

```bash
git add src/drivers/base.py src/drivers/ftp.py src/drivers/postgres.py tests/unit/test_drivers.py
git commit -m "feat : 드라이버 선택 목록 프로토콜 추가"
```

---

### Task 2: `JiraConfig` 와 정적 선언

**Files:**
- Create: `src/drivers/jira.py`
- Test: `tests/unit/test_jira_config.py`

**Interfaces:**
- Consumes: Task 1 의 `Option`
- Produces:
  - `src.drivers.jira.JiraConnectConfig` — `host` `port` `context_path` `username` `is_ssl` `verify_ssl` 만 갖고 `extra="ignore"` 다
  - `src.drivers.jira.JiraConfig(JiraConnectConfig)` — 위에 `project`(필수) `statuses`(목록)를 더하고 `extra="forbid"` 다
  - `src.drivers.jira.JiraDriver` — `connection_type="jira"` · `label="JIRA"` ·
    `config_model=JiraConfig` · `supported_directions=frozenset({"source"})` ·
    `list_columns()` · `summarize()` · `resolve_path()` · `output_name()` · `open_session()`
  - `src.drivers.jira.base_url_of(config: JiraConnectConfig) -> str`
  - `src.drivers.jira.PROJECT_KEY` — `re.Pattern`

이 Task 는 `registry.py` 를 건드리지 않는다. 네트워크를 쓰는 메서드가 아직 없어서
등록하면 `/connections/test` 가 깨진다.

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`tests/unit/test_jira_config.py` 를 만든다.

```python
"""접속 정보의 모양을 드라이버가 정한다. 등록 폼이 이 선언으로 그려진다."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.drivers.jira import JiraConfig, JiraConnectConfig, JiraDriver, base_url_of

#: scan_items 가 실제로 갖는 컬럼이다. 컬럼 선언이 이 밖을 가리키면 화면이 빈 칸을 그린다.
ITEM_FIELDS = {"source_path", "name", "item_type", "size_bytes", "modified_at", "is_archive"}


def _config(**overrides) -> JiraConfig:
    values = {
        "host": "jira.company.internal",
        "context_path": "/jira",
        "username": "docbot",
        "project": "XM",
    }
    values.update(overrides)
    return JiraConfig.model_validate(values)


def test_the_host_refuses_a_whole_browser_address():
    """브라우저 주소를 통째로 붙여넣는 것이 가장 흔한 실수다. 조용히 고치지 않는다."""
    with pytest.raises(ValidationError):
        _config(host="https://jira.company.internal/jira")


def test_the_host_refuses_a_path():
    with pytest.raises(ValidationError):
        _config(host="jira.company.internal/jira")


def test_the_project_is_required():
    """커넥션 하나가 프로젝트 하나를 본다. 비우면 등록 시점에 검증할 대상이 없다."""
    with pytest.raises(ValidationError):
        JiraConfig.model_validate(
            {"host": "jira.company.internal", "username": "docbot"}
        )


def test_the_project_refuses_characters_that_break_jql():
    """프로젝트 키는 JQL 에 따옴표 없이 들어간다."""
    with pytest.raises(ValidationError):
        _config(project='XM" OR "1"="1')


def test_the_statuses_refuse_a_double_quote():
    """상태 이름은 JQL 에 큰따옴표로 감싸 넣는다."""
    with pytest.raises(ValidationError):
        _config(statuses=['Closed" OR "1"="1'])


def test_the_statuses_default_to_every_status():
    assert _config().statuses == []


def test_an_unknown_field_is_refused():
    """값을 넘기지 않은 것과 넘겼는데 무시된 것을 구분할 수 있어야 한다."""
    with pytest.raises(ValidationError):
        _config(api_token="secret")


def test_the_connect_config_does_not_need_a_project():
    """선택 목록을 받는 시점에는 프로젝트가 아직 없다."""
    connect = JiraConnectConfig.model_validate(
        {"host": "jira.company.internal", "username": "docbot", "project": "XM"}
    )

    assert connect.host == "jira.company.internal"


def test_the_base_url_joins_the_scheme_port_and_context_path():
    assert base_url_of(_config()) == "https://jira.company.internal:443/jira"


def test_the_base_url_drops_the_scheme_when_ssl_is_off():
    assert base_url_of(_config(is_ssl=False, port=8080)) == "http://jira.company.internal:8080/jira"


def test_the_list_columns_point_at_real_item_fields():
    for column in JiraDriver().list_columns():
        assert column.field in ITEM_FIELDS, column.field


def test_the_summary_shows_the_project_and_the_chosen_statuses():
    info = JiraDriver().summarize(_config(statuses=["Resolved", "Closed"]))

    assert info.primary == "jira.company.internal:443/jira"
    assert "XM" in info.secondary
    assert "Resolved, Closed" in info.secondary


def test_the_summary_says_every_status_when_none_are_chosen():
    assert "전체" in JiraDriver().summarize(_config()).secondary


def test_the_path_falls_back_to_the_connection_project():
    driver = JiraDriver()

    assert driver.resolve_path(_config(), None) == "XM"
    assert driver.resolve_path(_config(), "TWA") == "TWA"


def test_this_type_is_read_only():
    """이슈를 수집해 오기만 한다. 목적지가 될 수 없다."""
    assert JiraDriver().supported_directions == frozenset({"source"})
```

- [ ] **Step 2: 실패를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_config.py -v`
Expected: FAIL. `ModuleNotFoundError: No module named 'src.drivers.jira'`

- [ ] **Step 3: `src/drivers/jira.py` 를 만든다**

```python
"""JIRA 드라이버.

JIRA Server 6.4.9 를 겨냥한다. 이 버전은 API 토큰이 없어 아이디와 비밀번호를 쓰고,
본문은 `renderedFields` 로 HTML 이 온다.

온프레미스의 다른 버전은 `/rest/api/2/` 경로가 같아 대체로 동작한다. 실측한 것은
6.4.9 하나뿐이다. 버전 차이는 없는 필드를 `None` 으로 두는 방식으로 흡수한다.

Cloud 는 본문이 ADF(JSON)라 여기 렌더링 코드를 한 줄도 쓸 수 없고 검색의 `startAt`
이 폐기되어 페이지네이션이 다르다. Cloud 가 필요해지면 이 파일을 고치지 않고
`jira_cloud.py` 를 더한다.
"""

from __future__ import annotations

import contextlib
import re
from collections.abc import AsyncIterator, Sequence

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.drivers.base import Column, ConnectionInfo, Session
from src.enums import CollectErrorCode
from src.errors import CollectFailure

#: 프로젝트 키는 JQL 에 따옴표 없이 들어간다. 키 문자만 받는다.
PROJECT_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


class JiraConnectConfig(BaseModel):
    """서버에 붙는 데까지 필요한 값이다. 프로젝트와 상태를 요구하지 않는다.

    선택 목록을 받는 시점에는 프로젝트가 아직 정해지지 않았다. 그래서 `extra` 를
    무시로 둔다. 뒤에 더 붙은 키가 있어도 접속에는 상관이 없다.
    """

    model_config = ConfigDict(extra="ignore")

    host: str = Field(min_length=1, description="예: jira.company.internal (호스트명만)")
    port: int = Field(default=443, ge=1, le=65535)
    #: 컨텍스트 경로를 별도 필드로 받는다. host 에 붙이면 어디까지가 호스트인지
    #: 서버마다 달라지고, 이것이 틀리면 모든 요청이 404 가 된다.
    context_path: str = Field(
        default="",
        description='브라우저 주소가 …/jira/secure/Dashboard.jspa 면 "/jira" 입니다',
    )
    username: str = Field(min_length=1, description="예: docbot")
    is_ssl: bool = Field(default=True, description="https 로 접속합니다")
    #: `is_ssl` 과 다른 것이다. 이쪽은 암호화 여부가 아니라 인증서를 믿을지다.
    verify_ssl: bool = Field(
        default=True, description="서버 인증서를 검증합니다. 체인이 불완전한 서버는 끕니다"
    )

    @field_validator("host")
    @classmethod
    def _host_is_not_a_url(cls, value: str) -> str:
        """호스트명만 받는다. 브라우저 주소를 통째로 붙여넣는 것이 가장 흔한 실수다.

        알아서 분리하지 않는다. 그러면 넣은 값과 저장된 값이 달라지고
        `extra="forbid"` 로 지켜 온 기준과 어긋난다.
        """
        if "://" in value or "/" in value:
            raise ValueError(
                "host 에는 호스트명만 넣는다. https:// 는 is_ssl 로, /jira 는 context_path 로 나눈다"
            )
        return value

    @field_validator("context_path")
    @classmethod
    def _context_path_starts_with_a_slash(cls, value: str) -> str:
        """비어 있거나 슬래시로 시작한다. 둘을 이어 붙일 때 경계가 하나여야 한다."""
        if not value:
            return value
        return "/" + value.strip("/")


class JiraConfig(JiraConnectConfig):
    """JIRA 원천에 붙는 데 필요한 접속 정보입니다.

    비밀번호는 이 안에 넣지 않습니다. 요청 본문의 `secret` 으로 따로 보내세요.
    이 서버는 6.4.9 라 API 토큰이 없고 아이디와 비밀번호를 씁니다.
    """

    model_config = ConfigDict(extra="forbid")

    #: 필수다. 커넥션 하나가 프로젝트 하나를 본다. 비울 수 있게 두면 등록 시점에
    #: 검증할 대상이 없어지고, 접속은 되는데 스캔하면 아무것도 나오지 않는다.
    project: str = Field(min_length=1, description="예: XM")
    statuses: list[str] = Field(
        default_factory=list,
        description="수집할 이슈 상태입니다. 비우면 모든 상태입니다",
    )

    @field_validator("project")
    @classmethod
    def _project_is_a_key(cls, value: str) -> str:
        """JQL 에 따옴표 없이 들어가므로 키 문자만 받는다."""
        if not PROJECT_KEY.fullmatch(value):
            raise ValueError("프로젝트 키는 영문자로 시작하는 영숫자와 밑줄이다")
        return value

    @field_validator("statuses")
    @classmethod
    def _statuses_are_quotable(cls, value: list[str]) -> list[str]:
        """JQL 에 큰따옴표로 감싸 넣으므로 따옴표가 든 이름과 빈 값을 거절한다."""
        bad = [name for name in value if '"' in name or not name.strip()]
        if bad:
            raise ValueError(f"상태 이름에 큰따옴표나 빈 값을 넣을 수 없다: {bad}")
        return value


def base_url_of(config: JiraConnectConfig) -> str:
    """접속 주소를 조립한다. 하드코딩된 주소를 두지 않는다."""
    scheme = "https" if config.is_ssl else "http"
    return f"{scheme}://{config.host}:{config.port}{config.context_path}"


def jql_of(project: str, statuses: Sequence[str]) -> str:
    """프로젝트와 상태로 JQL 을 만든다. 상태 이름에 공백이 있어 큰따옴표로 감싼다."""
    clause = f"project = {project}"
    if statuses:
        joined = ", ".join(f'"{name}"' for name in statuses)
        clause += f" AND status IN ({joined})"
    return clause + " ORDER BY created ASC"


class JiraDriver:
    connection_type: str = "jira"
    label: str = "JIRA"
    config_model: type[BaseModel] = JiraConfig
    #: 이슈를 수집해 오기만 한다. 파일을 받을 수 없으므로 목적지가 될 수 없다.
    supported_directions: frozenset[str] = frozenset({"source"})

    def list_columns(self) -> list[Column]:
        """상태 컬럼을 두지 않는다. 커넥션이 상태를 고정해서 모든 행이 같은 값이다."""
        return [
            Column("source_path", "이슈키", "text"),
            Column("name", "제목", "text"),
            Column("item_type", "유형", "text"),
            #: 이슈 본문의 크기는 알 수 없다. 라벨이 첨부라고 말한다.
            Column("size_bytes", "첨부", "bytes"),
            Column("modified_at", "수정일", "datetime"),
        ]

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        assert isinstance(config, JiraConfig)
        statuses = ", ".join(config.statuses) if config.statuses else "전체"
        return ConnectionInfo(
            primary=f"{config.host}:{config.port}{config.context_path}",
            secondary=f"Project: {config.project} · 상태: {statuses}",
        )

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        assert isinstance(config, JiraConfig)
        return path or config.project

    def output_name(self, source_path: str) -> str:
        """산출물 형식이 정해지지 않았다. `open_session` 이 먼저 거절해서 도달하지 않는다."""
        raise NotImplementedError("Jira 수집은 산출물 형식이 정해지지 않았다")

    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        config_key: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """Task 4 가 채운다. 이름이 있어야 `Driver` 프로토콜을 만족한다."""
        raise NotImplementedError

    def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """Task 5 가 채운다. 이름이 있어야 `Driver` 프로토콜을 만족한다."""
        raise NotImplementedError

    @contextlib.asynccontextmanager
    async def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[Session]:
        """수집은 아직 구현하지 않았다. 분류를 붙여 거절한다.

        `NotImplementedError` 를 그대로 흘리면 워커가 분류하지 못한 예외로 끝나고
        오케스트레이터는 이유를 받지 못한다.
        """
        raise CollectFailure(CollectErrorCode.UNKNOWN, "Jira 수집은 아직 구현되지 않았다")
        yield  # pragma: no cover
```

`options` 와 `walk` 가 여기 있는 이유는 `tests/unit/test_drivers.py` 의
`isinstance(driver, Driver)` 검사 때문이다. `runtime_checkable` 프로토콜은 이름이
전부 있는지를 보므로, 하나라도 빠지면 Task 3 에서 레지스트리에 등록하는 순간
그 검사가 실패한다. Task 4 와 Task 5 가 각각 본문을 채운다.

Task 2 의 import 에 `Any` 와 `Option` 과 `ScannedItem` 이 필요하다.

```python
from typing import Any

from src.drivers.base import Column, ConnectionInfo, Option, ScannedItem, Session
```

- [ ] **Step 4: 통과를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_config.py -v`
Expected: PASS. 15개가 통과한다.

- [ ] **Step 5: 문체 검사를 돌린다**

Run: `.venv/Scripts/python.exe -m pytest tests/architecture -v`
Expected: PASS. 강조 기호 검사가 새 파일을 본다.

- [ ] **Step 6: 커밋한다**

```bash
git add src/drivers/jira.py tests/unit/test_jira_config.py
git commit -m "feat : Jira 접속 설정 모델과 정적 선언 추가"
```

---

### Task 3: `probe` 와 `verify_direction` 과 유형 등록

**Files:**
- Modify: `src/drivers/jira.py`
- Modify: `src/drivers/registry.py`
- Create: `schema/006_connection_type_comment.sql`
- Test: `tests/unit/test_jira_driver.py`
- Test: `tests/integration/test_connection_types.py`

**Interfaces:**
- Consumes: Task 2 의 `JiraConfig` · `JiraDriver` · `base_url_of` · `jql_of`
- Produces:
  - `JiraDriver(transport: httpx.AsyncBaseTransport | None = None)` — 테스트가 `MockTransport` 를 끼운다
  - `JiraDriver.probe(...) -> ProbeResult` (async)
  - `JiraDriver.verify_direction(...) -> ProbeResult` (async)
  - `JiraDriver._client(config, timeout_seconds, secret) -> httpx.AsyncClient`
  - `JiraDriver._get(client, url, **params) -> Any` (async)
  - `src.drivers.jira.probe_code_of(exc: Exception) -> ProbeCode`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`tests/unit/test_jira_driver.py` 를 만든다.

```python
"""접속하지 못한 것은 오류가 아니라 결과다. 연결 시험은 실패해도 200 이다."""

from __future__ import annotations

import httpx
import pytest

from src.drivers.jira import JiraConfig, JiraDriver
from src.enums import ProbeCode

_SERVER_INFO = {"version": "6.4.9", "versionNumbers": [6, 4, 9], "buildNumber": 64024}
_MYSELF = {"name": "docbot", "displayName": "문서봇", "active": True}
_PROJECT = {"id": "10902", "key": "XM", "name": "XCAL Mobile"}


def _config(**overrides) -> JiraConfig:
    values = {
        "host": "jira.company.internal",
        "context_path": "/jira",
        "username": "docbot",
        "project": "XM",
    }
    values.update(overrides)
    return JiraConfig.model_validate(values)


def _driver(handler) -> JiraDriver:
    return JiraDriver(transport=httpx.MockTransport(handler))


def _ok(payload) -> httpx.Response:
    return httpx.Response(200, json=payload)


def _routes(**by_suffix):
    """경로 끝으로 응답을 고른다. 모르는 경로는 테스트를 실패시킨다."""

    def handler(request: httpx.Request) -> httpx.Response:
        for suffix, response in by_suffix.items():
            if request.url.path.endswith(suffix.replace("__", "/")):
                return response(request) if callable(response) else response
        raise AssertionError(f"준비하지 않은 경로다: {request.url}")

    return handler


async def test_a_login_check_reports_the_server_version():
    """겨냥하지 않는 버전에 붙었을 때 사람이 즉시 확인할 수 있어야 한다."""
    driver = _driver(
        _routes(serverInfo=_ok(_SERVER_INFO), myself=_ok(_MYSELF))
    )

    result = await driver.probe(_config(), "pw")

    assert result.connected is True
    assert result.code == ProbeCode.OK
    assert result.path_checked is False
    assert "6.4.9" in result.detail
    assert "64024" in result.detail


async def test_a_rejected_password_is_a_result_not_an_error():
    driver = _driver(_routes(serverInfo=httpx.Response(401, json={})))

    result = await driver.probe(_config(), "wrong")

    assert result.connected is False
    assert result.code == ProbeCode.AUTH_FAILED


async def test_a_missing_context_path_is_reported_as_a_missing_path():
    driver = _driver(_routes(serverInfo=httpx.Response(404, json={})))

    result = await driver.probe(_config(), "pw")

    assert result.connected is False
    assert result.code == ProbeCode.PATH_NOT_FOUND


async def test_an_unreachable_host_is_reported_as_unreachable():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route to host", request=request)

    result = await _driver(handler).probe(_config(), "pw")

    assert result.connected is False
    assert result.code == ProbeCode.UNREACHABLE


async def test_a_timeout_is_told_apart_from_an_unreachable_host():
    """안내는 같아도 운영 진단이 다르다."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("too slow", request=request)

    result = await _driver(handler).probe(_config(), "pw")

    assert result.code == ProbeCode.TIMEOUT


async def test_a_login_check_with_a_path_also_reads_the_project():
    driver = _driver(
        _routes(serverInfo=_ok(_SERVER_INFO), myself=_ok(_MYSELF), project__XM=_ok(_PROJECT))
    )

    result = await driver.probe(_config(), "pw", path="XM")

    assert result.connected is True
    assert result.path_checked is True
    assert "XCAL Mobile" in result.detail


async def test_verify_direction_counts_the_issues_the_connection_will_see():
    """등록 화면이 이 수를 보여준다. 상태를 건 뒤의 수여야 한다."""
    driver = _driver(
        _routes(project__XM=_ok(_PROJECT), search=_ok({"total": 1803, "issues": []}))
    )

    result = await driver.verify_direction(
        _config(statuses=["Resolved", "Closed"]), "pw", direction_type="source"
    )

    assert result.connected is True
    assert result.path_checked is True
    assert "1803" in result.detail


async def test_verify_direction_puts_the_statuses_into_the_query():
    """상태 이름이 전역에 없으면 여기서 400 이 난다. 추가 요청 없이 잡는다."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search"):
            seen.append(request.url.params["jql"])
            return _ok({"total": 2, "issues": []})
        return _ok(_PROJECT)

    await _driver(handler).verify_direction(
        _config(statuses=["Resolved", "Closed"]), "pw", direction_type="source"
    )

    assert seen == ['project = XM AND status IN ("Resolved", "Closed") ORDER BY created ASC']


async def test_verify_direction_reports_a_missing_project():
    driver = _driver(_routes(project__XN=httpx.Response(404, json={})))

    result = await driver.verify_direction(
        _config(project="XN"), "pw", direction_type="source"
    )

    assert result.connected is False
    assert result.code == ProbeCode.PATH_NOT_FOUND
```

`tests/integration/test_connection_types.py` 에 더한다.

```python
def test_the_jira_form_schema_carries_every_field_the_driver_declares(client: TestClient):
    """등록 폼이 이 선언으로 그려진다. 필드가 빠지면 화면에 칸이 없다."""
    types = {entry["connection_type"]: entry for entry in client.get("/connection-types").json()["types"]}

    properties = types["jira"]["config_schema"]["properties"]
    assert set(properties) == {
        "host",
        "port",
        "context_path",
        "username",
        "is_ssl",
        "verify_ssl",
        "project",
        "statuses",
    }
    assert properties["port"]["default"] == 443
    assert properties["verify_ssl"]["default"] is True
    assert "project" in types["jira"]["config_schema"]["required"]
```

- [ ] **Step 2: 실패를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_driver.py -v`
Expected: FAIL. `TypeError: JiraDriver() takes no arguments`

- [ ] **Step 3: 드라이버에 HTTP 부분을 더한다**

`src/drivers/jira.py` 의 import 를 고친다. `Any` 는 `_get` 의 `**params` 가 쓴다.

```python
import httpx
from typing import Any

from src.drivers.base import Column, ConnectionInfo, ProbeResult, Session
from src.enums import CollectErrorCode, ProbeCode
```

`jql_of` 아래에 더한다.

```python
def probe_code_of(exc: Exception) -> ProbeCode:
    """실패한 이유를 사용자가 무엇을 고쳐야 하는지로 나눈다.

    순서가 규칙이다. `TimeoutException` 이 `TransportError` 의 하위라 먼저 본다.
    """
    if isinstance(exc, httpx.TimeoutException):
        return ProbeCode.TIMEOUT
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code in (401, 403):
            # 비밀번호가 틀린 경우와 권한이 없는 경우가 합쳐진다. 고칠 곳이 같다.
            return ProbeCode.AUTH_FAILED
        if exc.response.status_code == 404:
            return ProbeCode.PATH_NOT_FOUND
        return ProbeCode.UNKNOWN
    if isinstance(exc, httpx.TransportError):
        return ProbeCode.UNREACHABLE
    return ProbeCode.UNKNOWN
```

`JiraDriver` 안, `list_columns` 앞에 더한다.

```python
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        """`transport` 는 테스트가 `MockTransport` 를 끼우는 자리다. 운영에서는 None 이다."""
        self._transport = transport

    def _client(
        self, config: JiraConnectConfig, timeout_seconds: int, secret: str | None
    ) -> httpx.AsyncClient:
        """타임아웃을 드라이버가 정하지 않는다. 설정이 실제와 달라지면 안 된다."""
        return httpx.AsyncClient(
            base_url=base_url_of(config),
            auth=(config.username, secret or ""),
            headers={"Accept": "application/json"},
            timeout=timeout_seconds,
            verify=config.verify_ssl,
            transport=self._transport,
            follow_redirects=True,
        )

    async def _get(self, client: httpx.AsyncClient, url: str, **params: Any) -> Any:
        """4xx 와 5xx 를 예외로 올린다. 부르는 쪽이 분류한다."""
        response = await client.get(url, params=params or None)
        response.raise_for_status()
        return response.json()
```

`resolve_path` 뒤에 더한다.

```python
    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """붙는가. `path` 가 있으면 그 프로젝트까지 확인한다.

        서버 버전을 함께 읽어 결과 문장에 담는다. 겨냥하지 않는 버전에 붙었을 때
        사람이 즉시 확인할 수 있고, 나중에 Cloud 를 분리할 때 기록으로 남는다.
        """
        assert isinstance(config, JiraConnectConfig)

        try:
            async with self._client(config, timeout_seconds, secret) as client:
                info = await self._get(client, "/rest/api/2/serverInfo")
                me = await self._get(client, "/rest/api/2/myself")
                stamp = f"JIRA {info.get('version', '알 수 없음')} 빌드 {info.get('buildNumber', '알 수 없음')}"
                if path is None:
                    return ProbeResult(
                        connected=True,
                        detail=f"{me.get('name') or config.username} 으로 로그인했습니다. ({stamp})",
                        path_checked=False,
                        code=ProbeCode.OK,
                    )
                project = await self._get(client, f"/rest/api/2/project/{path}")
                return ProbeResult(
                    connected=True,
                    detail=f"{project.get('name') or path} 프로젝트를 읽을 수 있습니다. ({stamp})",
                    path_checked=True,
                    code=ProbeCode.OK,
                )
        except httpx.HTTPError as exc:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
                code=probe_code_of(exc),
            )

    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """그 프로젝트를 실제로 읽을 수 있는가. 등록과 연결 시험이 같이 부른다.

        건수를 셀 때 `statuses` 를 JQL 에 함께 넣는다. 상태 이름이 전역에 없으면
        여기서 400 이 나므로 추가 요청 없이 잡힌다.
        """
        assert isinstance(config, JiraConfig)
        assert direction_type == "source"
        target = path or config.project

        try:
            async with self._client(config, timeout_seconds, secret) as client:
                await self._get(client, f"/rest/api/2/project/{target}")
                found = await self._get(
                    client,
                    "/rest/api/2/search",
                    jql=jql_of(target, config.statuses),
                    maxResults=0,
                )
        except httpx.HTTPError as exc:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=True,
                code=probe_code_of(exc),
            )

        return ProbeResult(
            connected=True,
            detail=f"{target} 프로젝트에서 이슈 {found.get('total', 0)}건을 읽을 수 있습니다.",
            path_checked=True,
            code=ProbeCode.OK,
        )
```

- [ ] **Step 4: 단위 테스트가 통과하는지 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_driver.py -v`
Expected: PASS. 9개가 통과한다.

- [ ] **Step 5: 레지스트리에 등록한다**

`src/drivers/registry.py` 를 고친다.

```python
from src.drivers.base import Driver
from src.drivers.ftp import FtpDriver
from src.drivers.jira import JiraDriver
from src.drivers.postgres import PostgresDriver
from src.errors import UnknownConnectionType

REGISTRY: dict[str, Driver] = {
    driver.connection_type: driver
    for driver in (FtpDriver(), JiraDriver(), PostgresDriver())
}
```

- [ ] **Step 6: 설계서에 유형별 config 표를 더한다**

`tests/architecture/test_rules.py` 의 `test_every_driver_config_field_is_documented_by_type`
가 레지스트리의 모든 유형에 대해 `docs/design/0001-connection-management.md` 의
`#### \`<유형>\`` 절을 찾고, `config_model` 의 필드가 그 절에 백틱으로 있는지 본다.
표가 없으면 등록하는 순간 이 검사가 실패한다.

`docs/design/0001-connection-management.md` 의 `#### \`postgres\`` 절 뒤에 더한다.
형식은 그 절과 똑같이 맞춘다.

```markdown
#### `jira` — `src/drivers/jira.py` 의 `JiraConfig`

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `host` | string | O | | 예: jira.company.internal. 호스트명만 넣습니다 |
| `port` | integer | X | `443` | |
| `context_path` | string | X | `""` | 브라우저 주소가 …/jira/secure/Dashboard.jspa 면 `/jira` 입니다 |
| `username` | string | O | | 예: docbot |
| `is_ssl` | boolean | X | `true` | https 로 접속합니다 |
| `verify_ssl` | boolean | X | `true` | 서버 인증서를 검증합니다. 체인이 불완전한 서버는 끕니다 |
| `project` | string | O | | 예: XM. 등록할 때 읽기 권한을 이 프로젝트로 확인합니다 |
| `statuses` | array | X | `[]` | 수집할 이슈 상태입니다. 비우면 모든 상태입니다 |

**프로젝트가 여기 있다.** PostgreSQL 의 스키마와 다르다. 저쪽은 DB 하나에 스키마가
여럿이라 커넥션이 늘어나는 것을 막으려고 뺐지만, 여기서는 프로젝트마다 커넥션을
두는 것이 의도한 모델이다. 등록할 때 그 프로젝트를 읽을 수 있는지 확인한다.

**비밀번호는 `secret` 으로 따로 간다.** 이 서버는 6.4.9 라 API 토큰이 없고 아이디와
비밀번호를 쓴다.
```

- [ ] **Step 7: 컬럼 주석 마이그레이션을 만든다**

`schema/006_connection_type_comment.sql` 을 만든다.

```sql
-- connection_type 의 주석에 jira 를 더합니다. 004 는 이미 적용되어 고치지 않습니다.
COMMENT ON COLUMN ardp.con_connections.connection_type IS
    'ftp, postgres, jira 중 하나다. 어느 드라이버를 쓸지와 config 에 어떤 키가 필요한지를 이 값이 정한다.';
```

- [ ] **Step 8: 통합 테스트를 돌린다**

WSL 도커의 테스트 DB 를 먼저 띄운다.

```bash
docker start ardp-connector-postgres-1
export CONNECTOR_TEST_PG_DSN="postgresql://postgres:postgres@127.0.0.1:55433/postgres"
```

Run: `.venv/Scripts/python.exe -m pytest tests/integration/test_connection_types.py tests/integration/test_migrate.py -v`
Expected: PASS. `jira` 가 유형 목록에 나오고 마이그레이션 006 이 적용된다.

- [ ] **Step 9: 전체 검사를 돌린다**

Run: `.venv/Scripts/python.exe -m pytest`
Expected: PASS. 기존 테스트가 전부 통과한다. 특히 다음 4개를 확인한다.

- `tests/unit/test_drivers.py::test_the_registry_entries_satisfy_the_protocol`
- `tests/unit/test_drivers.py::test_every_declared_column_points_at_a_real_field`
- `tests/architecture/test_rules.py::test_every_driver_config_field_is_documented_by_type`
- `tests/architecture/test_rules.py::test_no_driver_config_model_declares_a_credential`

넷 다 레지스트리를 순회하므로 `jira` 를 등록하는 이 Task 에서 처음으로 새 유형을 본다.

- [ ] **Step 10: 커밋한다**

```bash
git add src/drivers/jira.py src/drivers/registry.py schema/006_connection_type_comment.sql \
        docs/design/0001-connection-management.md \
        tests/unit/test_jira_driver.py tests/integration/test_connection_types.py
git commit -m "feat : Jira 연결 시험과 유형 등록"
```

---

### Task 4: 선택 목록 조회

**Files:**
- Modify: `src/drivers/jira.py`
- Modify: `src/errors.py`
- Modify: `src/api/problem.py:21-39`
- Modify: `src/schemas.py`
- Modify: `src/api/connection_types.py`
- Modify: `docs/contract/api.md`
- Test: `tests/unit/test_jira_options.py`
- Test: `tests/integration/test_connection_options.py`

**Interfaces:**
- Consumes: Task 1 의 `Option`, Task 3 의 `JiraDriver._client` 와 `_get`
- Produces:
  - `JiraDriver.options(config: dict[str, Any], secret: str | None, *, config_key: str, timeout_seconds: int = 10) -> list[Option]`
  - `src.errors.UnknownOptionKey` — `code="unknown_option_key"` · `status=422`
  - `src.errors.OptionLookupFailed` — `code="option_lookup_failed"` · `status=422`
  - `src.schemas.OptionsIn` · `OptionOut` · `OptionList`
  - 라우트 `POST /connection-types/{connection_type}/options/{config_key}`

- [ ] **Step 1: 실패하는 단위 테스트를 쓴다**

`tests/unit/test_jira_options.py` 를 만든다.

```python
"""선택 목록은 저장하지 않은 부분 설정으로 호출된다. 검증된 모델을 받을 수 없다."""

from __future__ import annotations

import httpx
import pytest

from src.drivers.jira import JiraDriver
from src.errors import InvalidConfig, OptionLookupFailed, UnknownOptionKey

_CONNECT = {
    "host": "jira.company.internal",
    "port": 443,
    "context_path": "/jira",
    "username": "docbot",
    "is_ssl": True,
    "verify_ssl": False,
}

_PROJECTS = [
    {"id": "10902", "key": "XM", "name": "XCAL Mobile"},
    {"id": "10500", "key": "TWA", "name": "TWA"},
]

#: 이슈 유형마다 상태 묶음이 따로 오고 이름이 겹친다.
_PROJECT_STATUSES = [
    {"id": "1", "name": "Bug", "statuses": [{"id": "1", "name": "Open"}, {"id": "6", "name": "Closed"}]},
    {"id": "2", "name": "QA", "statuses": [{"id": "6", "name": "Closed"}, {"id": "5", "name": "Resolved"}]},
]

_GLOBAL_STATUSES = [
    {"id": "1", "name": "Open"},
    {"id": "6", "name": "Closed"},
    {"id": "9", "name": "Need more info"},
]


def _driver(handler) -> JiraDriver:
    return JiraDriver(transport=httpx.MockTransport(handler))


def _serving(payload_by_suffix):
    def handler(request: httpx.Request) -> httpx.Response:
        for suffix, payload in payload_by_suffix.items():
            if request.url.path.endswith(suffix):
                return httpx.Response(200, json=payload)
        raise AssertionError(f"준비하지 않은 경로다: {request.url}")

    return handler


async def test_the_project_list_uses_the_key_as_the_value_and_the_name_as_the_label():
    driver = _driver(_serving({"/rest/api/2/project": _PROJECTS}))

    found = await driver.options(dict(_CONNECT), "pw", config_key="project")

    assert [(o.value, o.label) for o in found] == [
        ("XM", "XCAL Mobile"),
        ("TWA", "TWA"),
    ]


async def test_the_status_list_narrows_to_the_chosen_project():
    """전역 목록에는 그 프로젝트에서 쓰이지 않는 상태가 있다.

    그것을 고르면 JQL 이 400 이 아니라 200 과 0건을 돌려주어 원인을 알 수 없게 된다.
    """
    driver = _driver(_serving({"/rest/api/2/project/XM/statuses": _PROJECT_STATUSES}))

    found = await driver.options({**_CONNECT, "project": "XM"}, "pw", config_key="statuses")

    assert [o.value for o in found] == ["Open", "Closed", "Resolved"]


async def test_the_status_list_falls_back_to_the_global_list_without_a_project():
    driver = _driver(_serving({"/rest/api/2/status": _GLOBAL_STATUSES}))

    found = await driver.options(dict(_CONNECT), "pw", config_key="statuses")

    assert [o.value for o in found] == ["Open", "Closed", "Need more info"]


async def test_the_status_list_has_no_duplicates():
    """이슈 유형마다 같은 상태가 오므로 이름으로 합친다."""
    driver = _driver(_serving({"/rest/api/2/project/XM/statuses": _PROJECT_STATUSES}))

    found = await driver.options({**_CONNECT, "project": "XM"}, "pw", config_key="statuses")

    assert len({o.value for o in found}) == len(found)


async def test_the_value_and_the_label_are_the_same_for_a_status():
    """Jira 가 상태를 부르는 이름이 하나뿐이라 나온 결과다."""
    driver = _driver(_serving({"/rest/api/2/status": _GLOBAL_STATUSES}))

    for option in await driver.options(dict(_CONNECT), "pw", config_key="statuses"):
        assert option.value == option.label


async def test_an_unknown_config_key_is_refused():
    """빈 목록으로 돌려주면 오타가 선택지 없음으로 보인다."""
    driver = _driver(_serving({}))

    with pytest.raises(UnknownOptionKey):
        await driver.options(dict(_CONNECT), "pw", config_key="database")


async def test_a_config_that_cannot_connect_is_refused_before_any_request():
    driver = _driver(_serving({}))

    with pytest.raises(InvalidConfig):
        await driver.options({"username": "docbot"}, "pw", config_key="project")


async def test_a_rejected_password_becomes_a_lookup_failure():
    """연결 시험과 달리 200 으로 끝나지 않는다. 목록을 못 받은 것은 실패다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={})

    with pytest.raises(OptionLookupFailed):
        await _driver(handler).options(dict(_CONNECT), "wrong", config_key="project")
```

- [ ] **Step 2: 실패를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_options.py -v`
Expected: FAIL. `ImportError: cannot import name 'OptionLookupFailed'`

- [ ] **Step 3: 오류 두 가지를 더한다**

`src/errors.py` 의 `InvalidQuery` 뒤에 더한다.

```python
class UnknownOptionKey(ConnectorError):
    """이 유형에 없는 설정 키로 선택 목록을 요청했다.

    빈 목록으로 돌려주면 오타가 선택지 없음으로 보인다.
    """

    code = "unknown_option_key"
    status = 422


class OptionLookupFailed(ConnectorError):
    """원천에서 선택 목록을 받지 못했다.

    연결 시험과 달리 200 으로 끝나지 않는다. 여기는 목록을 달라는 요청이고,
    받지 못한 것은 결과가 아니라 실패다.
    """

    code = "option_lookup_failed"
    status = 422
```

`src/api/problem.py` 의 `_TITLES` 에 두 줄을 더한다.

```python
    "unknown_option_key": "Unknown option key",
    "option_lookup_failed": "Option lookup failed",
```

- [ ] **Step 4: 드라이버에 `options` 를 구현한다**

`src/drivers/jira.py` 의 import 를 고친다.

```python
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from src.errors import CollectFailure, InvalidConfig, OptionLookupFailed, UnknownOptionKey
```

`PROJECT_KEY` 선언 아래에 더한다.

```python
#: 선택 목록으로 고를 수 있는 칸이다. 모르는 값은 422 로 거절한다.
OPTION_KEYS = ("project", "statuses")
```

`JiraDriver` 안, `verify_direction` 뒤에 더한다.

```python
    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        config_key: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """등록 폼의 한 칸에 넣을 수 있는 값을 원천에 물어본다.

        검증된 모델이 아니라 원본 `dict` 를 받는다. 프로젝트 목록을 요청하는 시점에는
        `project` 가 아직 없는데 그 필드는 필수라 `config_model` 을 통과할 수 없다.
        """
        if config_key not in OPTION_KEYS:
            known = ", ".join(OPTION_KEYS)
            raise UnknownOptionKey(f"이 유형에 없는 설정 키다: {config_key} (아는 것: {known})")

        try:
            connect = JiraConnectConfig.model_validate(config)
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors() if error["loc"])
            raise InvalidConfig(f"접속 정보가 올바르지 않다: {fields}") from exc

        project = str(config.get("project") or "")
        try:
            async with self._client(connect, timeout_seconds, secret) as client:
                if config_key == "project":
                    found = await self._get(client, "/rest/api/2/project")
                    return [
                        Option(value=entry["key"], label=entry.get("name") or entry["key"])
                        for entry in found
                    ]
                return await self._status_options(client, project)
        except httpx.HTTPError as exc:
            raise OptionLookupFailed(f"선택 목록을 받지 못했다: {type(exc).__name__}: {exc}") from exc

    async def _status_options(self, client: httpx.AsyncClient, project: str) -> list[Option]:
        """프로젝트가 정해졌으면 그 프로젝트의 상태만 돌려준다.

        전역 목록에는 그 프로젝트에서 쓰이지 않는 상태가 있고, 그것을 고르면 JQL 이
        400 이 아니라 200 과 0건을 돌려주어 원인을 알 방법이 없어진다.
        """
        if project and PROJECT_KEY.fullmatch(project):
            found = await self._get(client, f"/rest/api/2/project/{project}/statuses")
            #: 이슈 유형마다 상태 묶음이 따로 오고 이름이 겹친다.
            names = [
                status["name"]
                for issue_type in found
                for status in (issue_type.get("statuses") or [])
            ]
        else:
            found = await self._get(client, "/rest/api/2/status")
            names = [status["name"] for status in found]
        #: 순서를 지키면서 이름으로 합친다.
        return [Option(value=name, label=name) for name in dict.fromkeys(names)]
```

`src/drivers/base.py` 에서 `Option` 을 가져오도록 import 를 고친다.

```python
from src.drivers.base import Column, ConnectionInfo, Option, ProbeResult, Session
```

- [ ] **Step 5: 단위 테스트가 통과하는지 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_options.py -v`
Expected: PASS. 8개가 통과한다.

- [ ] **Step 6: 실패하는 통합 테스트를 쓴다**

`tests/integration/test_connection_options.py` 를 만든다.

```python
"""선택 목록은 유형 중립 라우트 하나다. 유형별 경로를 만들지 않는다."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from src.api.app import create_app
from src.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def test_a_type_without_choices_answers_with_an_empty_list(client: TestClient):
    """FTP 는 목록으로 고를 값이 없다. 저장소도 원천도 건드리지 않는다."""
    response = client.post(
        "/connection-types/ftp/options/base_path", json={"config": {}, "secret": None}
    )

    assert response.status_code == 200
    assert response.json() == {"options": []}


def test_an_unknown_type_is_refused(client: TestClient):
    response = client.post(
        "/connection-types/carrier-pigeon/options/project", json={"config": {}}
    )

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_type"


def test_an_unknown_config_key_is_refused(client: TestClient):
    response = client.post(
        "/connection-types/jira/options/database",
        json={"config": {"host": "jira.local", "username": "docbot"}},
    )

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_option_key"


def test_a_config_that_cannot_connect_is_refused(client: TestClient):
    response = client.post("/connection-types/jira/options/project", json={"config": {}})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"


def test_the_response_never_echoes_the_secret(client: TestClient):
    response = client.post(
        "/connection-types/ftp/options/base_path",
        json={"config": {}, "secret": "hunter2"},
    )

    assert "hunter2" not in response.text
```

- [ ] **Step 7: 스키마와 라우트를 더한다**

`src/schemas.py` 의 `ConnectionTypeList` 뒤에 더한다.

```python
class OptionsIn(BaseModel):
    """선택 목록 요청입니다. 아직 저장하지 않은 접속 정보를 그대로 보냅니다.

    앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
    """

    config: dict[str, Any] = Field(default_factory=dict)
    secret: str | None = None


class OptionOut(BaseModel):
    value: str = Field(description="커넥션의 config 에 저장할 값입니다")
    label: str = Field(description="화면에 표시할 이름입니다")


class OptionList(BaseModel):
    options: list[OptionOut]
```

`src/api/connection_types.py` 의 import 와 라우트를 고친다.

```python
from fastapi import APIRouter, Depends

from src.api.deps import get_settings_dep
from src.config import Settings
from src.drivers.registry import REGISTRY, get_driver
from src.schemas import (
    ColumnOut,
    ConnectionTypeList,
    ConnectionTypeOut,
    OptionList,
    OptionOut,
    OptionsIn,
)
```

같은 파일 끝에 라우트를 더한다.

```python
@router.post(
    "/connection-types/{connection_type}/options/{config_key}",
    response_model=OptionList,
    summary="유형별 선택 목록 조회",
)
async def list_options(
    connection_type: str,
    config_key: str,
    payload: OptionsIn,
    settings: Settings = Depends(get_settings_dep),  # noqa: B008 (FastAPI 는 Depends 를 기본값에 둔다)
) -> OptionList:
    """등록 폼의 한 칸에 넣을 수 있는 값을 원천에 물어 반환합니다.

    아직 저장하지 않은 접속 정보로 호출합니다. 비밀번호를 본문으로 받기 위해
    POST 입니다. URL 에 실으면 접근 로그에 남습니다.

    `config_key` 는 커넥션 `config` 의 키 이름과 같습니다. 어떤 키가 있는지는
    `GET /connection-types` 의 `config_schema` 가 알려줍니다.

    앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
    예를 들어 JIRA 의 상태 목록은 `config.project` 가 있으면 그 프로젝트에서
    실제로 쓰이는 상태만 반환합니다. 없으면 서버 전체의 상태를 반환합니다.

    목록으로 고를 값이 없는 유형은 빈 목록을 반환합니다. 그 칸은 직접 입력합니다.

    거절하는 경우입니다.

    - 모르는 커넥션 유형이면 422 이고 `code` 는 `unknown_type` 입니다.
    - 그 유형에 없는 `config_key` 면 422 이고 `code` 는 `unknown_option_key` 입니다.
    - 접속 정보가 모자라거나 형식이 틀리면 422 이고 `code` 는 `invalid_config` 입니다.
    - 원천이 거절하거나 닿지 않으면 422 이고 `code` 는 `option_lookup_failed` 입니다.
      연결 시험과 달리 200 으로 끝나지 않습니다. 목록을 받지 못한 것은 결과가
      아니라 실패이기 때문입니다.
    """
    driver = get_driver(connection_type)
    found = await driver.options(
        payload.config,
        payload.secret,
        config_key=config_key,
        timeout_seconds=settings.source_timeout_seconds,
    )
    return OptionList(options=[OptionOut(value=option.value, label=option.label) for option in found])
```

- [ ] **Step 8: 계약 문서를 고친다**

`docs/contract/api.md` 의 커넥션 유형 절에 새 라우트를 더한다. 기존 항목의 형식을
그대로 따른다. 경로는 `POST /connection-types/{connection_type}/options/{config_key}`
이고 설명은 위 docstring 의 첫 문단을 쓴다.

- [ ] **Step 9: 통합 테스트를 돌린다**

Run: `.venv/Scripts/python.exe -m pytest tests/integration/test_connection_options.py -v`
Expected: PASS. 5개가 통과한다.

`tests/contract/` 는 비어 있다. 계약 문서를 대조하던 검사가 삭제되어서
`docs/contract/api.md` 갱신은 기계가 잡지 않는다. Step 8 을 건너뛰지 않는다.

- [ ] **Step 10: 전체 검사를 돌린다**

Run: `.venv/Scripts/python.exe -m pytest`
Expected: PASS.

- [ ] **Step 11: 커밋한다**

```bash
git add src/drivers/jira.py src/errors.py src/api/problem.py src/schemas.py \
        src/api/connection_types.py docs/contract/api.md \
        tests/unit/test_jira_options.py tests/integration/test_connection_options.py
git commit -m "feat : 유형별 선택 목록 조회 추가"
```

---

### Task 5: 이슈 목록 스캔

**Files:**
- Modify: `src/drivers/jira.py`
- Test: `tests/unit/test_jira_walk.py`

**Interfaces:**
- Consumes: Task 3 의 `JiraDriver._client` 와 `_get` 과 `jql_of`
- Produces:
  - `JiraDriver.walk(config, secret, *, path, max_depth, timeout_seconds=10) -> AsyncIterator[ScannedItem]`
  - `src.drivers.jira.PAGE_SIZE` — `1000`
  - `src.drivers.jira.WALK_FIELDS` — `"key,summary,issuetype,updated,attachment"`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`tests/unit/test_jira_walk.py` 를 만든다.

```python
"""스캔은 목록만 만든다. 이슈 본문을 읽지 않는다."""

from __future__ import annotations

import httpx
import pytest

from src.drivers.jira import JiraConfig, JiraDriver
from src.errors import ScanTargetUnreadable


def _config(**overrides) -> JiraConfig:
    values = {
        "host": "jira.company.internal",
        "context_path": "/jira",
        "username": "docbot",
        "project": "XM",
    }
    values.update(overrides)
    return JiraConfig.model_validate(values)


def _issue(key: str, *, summary: str, issue_type: str, updated: str, sizes: list[int]):
    return {
        "key": key,
        "fields": {
            "summary": summary,
            "issuetype": {"id": "1", "name": issue_type},
            "updated": updated,
            "attachment": [{"id": str(i), "size": size} for i, size in enumerate(sizes)],
        },
    }


async def _collected(driver: JiraDriver, config: JiraConfig, **kwargs):
    """`path` 는 빈 문자열이다. `base.py` 가 `str` 로 선언했고 커넥션의 프로젝트로 떨어진다."""
    return [item async for item in driver.walk(config, "pw", path="", max_depth=20, **kwargs)]


async def test_an_issue_becomes_one_item():
    page = {
        "total": 1,
        "maxResults": 1000,
        "issues": [
            _issue(
                "XM-1",
                summary="Cannot band lock to Band 66",
                issue_type="Bug",
                updated="2020-02-13T13:12:43.000+0900",
                sizes=[94208, 132096],
            )
        ],
    }
    driver = JiraDriver(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=page)))

    items = await _collected(driver, _config())

    assert len(items) == 1
    item = items[0]
    assert item.source_path == "XM-1"
    assert item.name == "Cannot band lock to Band 66"
    assert item.item_type == "Bug"
    assert item.is_archive is False


async def test_the_size_is_the_sum_of_the_attachments():
    """이슈 본문의 크기는 알 수 없다. 목록 컬럼의 라벨이 첨부라고 말한다."""
    page = {
        "total": 1,
        "issues": [_issue("XM-1", summary="s", issue_type="Bug", updated="", sizes=[100, 250])],
    }
    driver = JiraDriver(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=page)))

    items = await _collected(driver, _config())

    assert items[0].size_bytes == 350


async def test_an_issue_without_attachments_is_zero_not_unknown():
    """첨부가 없는 것은 모르는 것이 아니라 실제로 0 이다."""
    page = {"total": 1, "issues": [_issue("XM-1", summary="s", issue_type="Bug", updated="", sizes=[])]}
    driver = JiraDriver(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=page)))

    items = await _collected(driver, _config())

    assert items[0].size_bytes == 0


async def test_an_unparsable_timestamp_becomes_none():
    """모르는 값을 오늘로 채우지 않는다."""
    page = {
        "total": 1,
        "issues": [_issue("XM-1", summary="s", issue_type="Bug", updated="어제", sizes=[])],
    }
    driver = JiraDriver(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=page)))

    items = await _collected(driver, _config())

    assert items[0].modified_at is None


async def test_the_pages_advance_by_what_the_server_actually_returned():
    """서버가 maxResults 를 깎는다. 요청한 수로 전진하면 이슈를 건너뛴다."""
    seen_starts: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["startAt"])
        seen_starts.append(start)
        #: 1000 을 요청해도 2건만 돌려준다.
        keys = [f"XM-{start + 1}", f"XM-{start + 2}"]
        issues = [
            _issue(key, summary="s", issue_type="Bug", updated="", sizes=[])
            for key in keys
        ]
        return httpx.Response(200, json={"total": 4, "maxResults": 2, "issues": issues})

    driver = JiraDriver(transport=httpx.MockTransport(handler))

    items = await _collected(driver, _config())

    assert seen_starts == [0, 2]
    assert [item.source_path for item in items] == ["XM-1", "XM-2", "XM-3", "XM-4"]


async def test_an_empty_page_ends_the_walk():
    """total 이 실제보다 크게 와도 멈춘다."""
    def handler(request: httpx.Request) -> httpx.Response:
        if int(request.url.params["startAt"]) == 0:
            return httpx.Response(
                200,
                json={
                    "total": 99,
                    "issues": [_issue("XM-1", summary="s", issue_type="Bug", updated="", sizes=[])],
                },
            )
        return httpx.Response(200, json={"total": 99, "issues": []})

    items = await _collected(JiraDriver(transport=httpx.MockTransport(handler)), _config())

    assert [item.source_path for item in items] == ["XM-1"]


async def test_a_renamed_status_is_named_in_the_failure():
    """0건과 상태 이름이 바뀐 것은 고칠 곳이 다르다. 실패했을 때만 가린다."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        if request.url.path.endswith("/search"):
            return httpx.Response(400, json={"errorMessages": ["bad status"]})
        return httpx.Response(200, json=[{"id": "6", "name": "Closed"}])

    driver = JiraDriver(transport=httpx.MockTransport(handler))

    with pytest.raises(ScanTargetUnreadable) as caught:
        await _collected(driver, _config(statuses=["Resolved"]))

    assert "Resolved" in caught.value.detail
    assert any(path.endswith("/rest/api/2/status") for path in calls)


async def test_a_missing_project_is_named_in_the_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search"):
            return httpx.Response(400, json={})
        return httpx.Response(200, json=[{"id": "6", "name": "Closed"}])

    driver = JiraDriver(transport=httpx.MockTransport(handler))

    with pytest.raises(ScanTargetUnreadable) as caught:
        await _collected(driver, _config(statuses=["Closed"]))

    assert "XM" in caught.value.detail


async def test_the_global_status_list_is_not_fetched_on_a_normal_scan():
    """정상 스캔에는 그 요청이 한 번도 나가지 않는다."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json={"total": 0, "issues": []})

    await _collected(JiraDriver(transport=httpx.MockTransport(handler)), _config())

    assert not any(path.endswith("/rest/api/2/status") for path in calls)


async def test_a_path_that_is_not_a_project_key_is_refused():
    """스캔 요청의 경로가 JQL 에 그대로 들어간다."""
    driver = JiraDriver(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))

    with pytest.raises(ScanTargetUnreadable):
        [item async for item in driver.walk(_config(), "pw", path='XM" OR "1"="1', max_depth=20)]
```

- [ ] **Step 2: 실패를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_walk.py -v`
Expected: FAIL. `AttributeError: 'JiraDriver' object has no attribute 'walk'`

- [ ] **Step 3: `walk` 를 구현한다**

`src/drivers/jira.py` 의 import 를 고친다.

```python
from collections.abc import AsyncIterator, Sequence
from datetime import datetime

from src.drivers.base import (
    Column,
    ConnectionInfo,
    Option,
    ProbeResult,
    ScannedItem,
    Session,
)
from src.errors import (
    CollectFailure,
    ConnectorError,
    InvalidConfig,
    OptionLookupFailed,
    ScanTargetUnreadable,
    UnknownOptionKey,
)
```

`OPTION_KEYS` 아래에 더한다.

```python
#: 한 번에 요청하는 건수다. 서버가 이보다 적게 돌려줄 수 있다.
PAGE_SIZE = 1000

#: 목록에 필요한 것만 받는다. 본문과 댓글은 스캔에서 읽지 않는다.
WALK_FIELDS = "key,summary,issuetype,updated,attachment"


def parsed_at(raw: str | None) -> datetime | None:
    """`2020-02-13T13:12:43.000+0900` 형식이다. 읽지 못하면 None 이다."""
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def item_of(issue: dict[str, Any]) -> ScannedItem:
    """이슈 하나를 항목 하나로 만든다. `source_path` 는 스캔 안에서 유일한 이슈 키다."""
    fields = issue.get("fields") or {}
    attachments = fields.get("attachment") or []
    return ScannedItem(
        source_path=issue["key"],
        name=fields.get("summary") or issue["key"],
        item_type=(fields.get("issuetype") or {}).get("name") or "",
        #: 첨부 크기의 합이다. 첨부가 없으면 모르는 것이 아니라 실제로 0 이다.
        size_bytes=sum(int(entry.get("size") or 0) for entry in attachments),
        modified_at=parsed_at(fields.get("updated")),
        is_archive=False,
    )
```

`JiraDriver` 안, `_status_options` 뒤에 더한다.

```python
    async def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """프로젝트의 이슈 목록을 만든다. 이슈 본문은 읽지 않는다.

        `max_depth` 는 여기서 의미가 없다. 프로젝트 아래에 계층이 없기 때문이다.
        """
        assert isinstance(config, JiraConfig)
        target = path or config.project
        if not PROJECT_KEY.fullmatch(target):
            raise ScanTargetUnreadable(f"프로젝트 키 형식이 아니다: {target}")

        jql = jql_of(target, config.statuses)
        start = 0
        async with self._client(config, timeout_seconds, secret) as client:
            while True:
                try:
                    page = await self._get(
                        client,
                        "/rest/api/2/search",
                        jql=jql,
                        fields=WALK_FIELDS,
                        maxResults=PAGE_SIZE,
                        startAt=start,
                    )
                except httpx.HTTPStatusError as exc:
                    raise await self._explain(client, config, target, exc) from exc
                except httpx.HTTPError as exc:
                    raise ScanTargetUnreadable(
                        f"{target} 의 목록을 만들지 못했다: {exc}"
                    ) from exc

                issues = page.get("issues") or []
                if not issues:
                    return
                for issue in issues:
                    yield item_of(issue)
                #: 요청한 수가 아니라 실제로 받은 수만큼 전진한다. 서버가 상한을 깎는다.
                start += len(issues)
                if start >= page.get("total", start):
                    return

    async def _explain(
        self,
        client: httpx.AsyncClient,
        config: JiraConfig,
        target: str,
        exc: httpx.HTTPStatusError,
    ) -> ConnectorError:
        """400 의 원인이 상태 이름인지 프로젝트인지 여기서만 가린다.

        JQL 은 상태 이름을 전역 목록으로 검증한다. 프로젝트별로 대조하면 200 으로
        끝날 정상 조합을 거절하게 된다. 정상 스캔에는 이 요청이 나가지 않는다.
        """
        fallback = ScanTargetUnreadable(f"{target} 의 목록을 만들지 못했다: {exc}")
        if exc.response.status_code != 400:
            return fallback
        try:
            found = await self._get(client, "/rest/api/2/status")
        except httpx.HTTPError:
            return fallback

        known = {status.get("name") for status in found}
        unknown = [name for name in config.statuses if name not in known]
        if unknown:
            return ScanTargetUnreadable(
                f"이 서버에 없는 상태다: {', '.join(unknown)}. "
                f"관리자가 이름을 바꿨을 수 있다. 커넥션의 상태 선택을 다시 하라"
            )
        return ScanTargetUnreadable(f"프로젝트를 찾지 못했다: {target}")
```

- [ ] **Step 4: 통과를 확인한다**

Run: `.venv/Scripts/python.exe -m pytest tests/unit/test_jira_walk.py -v`
Expected: PASS. 10개가 통과한다.

- [ ] **Step 5: 전체 검사를 돌린다**

Run: `.venv/Scripts/python.exe -m pytest`
Expected: PASS.

Run: `.venv/Scripts/python.exe -m ruff check src tests`
Expected: 통과한다.

Run: `.venv/Scripts/python.exe -m mypy src`
Expected: 새 오류가 없다.

- [ ] **Step 6: 커밋한다**

```bash
git add src/drivers/jira.py tests/unit/test_jira_walk.py
git commit -m "feat : Jira 이슈 목록 스캔"
```

---

## 사람이 직접 확인할 것

자동 검사로 덮이지 않는 것이다. 사내 서버가 필요하므로 CI 에서 돌지 않는다.

- [ ] `.env` 에 사내 JIRA 접속 정보를 넣고 커넥터를 띄운다.
- [ ] `GET /connection-types` 에 `jira` 가 나오고 `config_schema` 에 8개 필드가 있다.
- [ ] `POST /connections/test` 가 `JIRA 6.4.9 빌드 64024` 를 담은 문장으로 성공한다.
- [ ] 비밀번호를 틀리면 200 에 `code` 가 `auth_failed` 다.
- [ ] `host` 에 `https://...` 를 넣으면 422 가 나고 문구가 어디에 넣을지 알려준다.
- [ ] `POST /connection-types/jira/options/project` 가 실제 프로젝트 목록을 돌려준다.
- [ ] 그 중 하나를 `config.project` 에 담아 `options/statuses` 를 부르면 그 프로젝트의
      상태만 돌아온다. 전역 목록보다 적어야 한다.
- [ ] 커넥션을 등록하면 `info_secondary` 에 프로젝트와 고른 상태가 보인다.
- [ ] 스캔을 걸면 이슈가 나오고 건수가 `verify_direction` 이 말한 수와 같다.
- [ ] 첨부가 있는 이슈의 `size_bytes` 가 0 이 아니다.

## 이 계획이 하지 않는 것

- 수집(`copy_to`)은 산출물 형식이 정해지지 않아 제외한다. `open_session` 이
  `CollectFailure` 로 거절하므로 오케스트레이터가 이유를 받는다.
- 프론트엔드는 범위 밖이다. `frontend/apps/portal/lib/api/connection-uri.ts` 의
  `PATH_KEYS` 에 `"project"` 를 더해야 커넥션 목록의 주소에 프로젝트가 표시된다.
  프론트 담당자에게 전달한다.
- `__main__.py` 의 `doctor` 와 `demo` 는 PostgreSQL 을 직접 지정하고 있어 새 유형을
  자동으로 보지 않는다. 고치지 않는다.
