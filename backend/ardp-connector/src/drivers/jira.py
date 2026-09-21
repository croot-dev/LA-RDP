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
import logging
import re
from collections.abc import AsyncIterator, Sequence
from datetime import datetime
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from src.drivers.base import Column, ConnectionInfo, Option, ProbeResult, ScannedItem, Session
from src.enums import CollectErrorCode, ProbeCode
from src.errors import (
    CollectFailure,
    ConnectorError,
    InvalidConfig,
    OptionLookupFailed,
    ScanSourceLost,
    ScanTargetUnreadable,
    UnknownFieldName,
)

#: 프로젝트 키는 JQL 에 따옴표 없이 들어간다. 키 문자만 받는다.
PROJECT_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]*")

#: 선택 목록으로 고를 수 있는 칸이다. 모르는 값은 422 로 거절한다.
OPTION_FIELDS = ("project", "statuses")

#: 한 번에 요청하는 건수다. 서버가 이보다 적게 돌려줄 수 있다.
#:
#: 서버 상한은 1000 이지만 그만큼 받으면 응답이 3MB 가 되고, 느린 망에서는 덩어리
#: 사이 간격이 읽기 제한을 넘는다. 100 이면 응답이 290KB 다. 실측에서 1803건을
#: 받는 전체 시간은 두 값이 거의 같았다.
PAGE_SIZE = 100

#: 목록에 필요한 것만 받는다. 본문과 댓글은 스캔에서 읽지 않는다.
WALK_FIELDS = "key,summary,issuetype,updated,attachment"

_log = logging.getLogger("connector.driver.jira")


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
                "host 에는 호스트명만 넣는다. https:// 는 is_ssl 로, "
                "/jira 는 context_path 로 나눈다"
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


class JiraDriver:
    connection_type: str = "jira"
    label: str = "JIRA"
    config_model: type[BaseModel] = JiraConfig
    #: 이슈를 수집해 오기만 한다. 파일을 받을 수 없으므로 목적지가 될 수 없다.
    supported_directions: frozenset[str] = frozenset({"source"})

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
        """4xx 와 5xx 를 예외로 올린다. 부르는 쪽이 분류한다.

        본문이 JSON 이 아니면 `response.json()` 이 `ValueError` 를 낸다. 200 이라도
        HTML 페이지가 오면 발생하므로 부르는 쪽이 `httpx.HTTPError` 와 함께 잡는다.
        """
        response = await client.get(url, params=params or None)
        response.raise_for_status()
        return response.json()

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

        #: URL 경로에 그대로 들어간다. walk 와 같은 검사다.
        if path is not None and not PROJECT_KEY.fullmatch(path):
            return ProbeResult(
                connected=False,
                detail=f"프로젝트 키 형식이 아니다: {path}",
                path_checked=True,
                code=ProbeCode.PATH_NOT_FOUND,
            )

        try:
            async with self._client(config, timeout_seconds, secret) as client:
                info = await self._get(client, "/rest/api/2/serverInfo")
                me = await self._get(client, "/rest/api/2/myself")
                version = info.get("version", "알 수 없음")
                build = info.get("buildNumber", "알 수 없음")
                stamp = f"JIRA {version} 빌드 {build}"
                if path is None:
                    who = me.get("name") or config.username
                    return ProbeResult(
                        connected=True,
                        detail=f"{who} 으로 로그인했습니다. ({stamp})",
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
        except (httpx.HTTPError, ValueError) as exc:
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
        #: URL 경로와 JQL 에 그대로 들어간다. walk 와 같은 검사다.
        if not PROJECT_KEY.fullmatch(target):
            return ProbeResult(
                connected=False,
                detail=f"프로젝트 키 형식이 아니다: {target}",
                path_checked=True,
                code=ProbeCode.PATH_NOT_FOUND,
            )

        try:
            async with self._client(config, timeout_seconds, secret) as client:
                await self._get(client, f"/rest/api/2/project/{target}")
                try:
                    found = await self._get(
                        client,
                        "/rest/api/2/search",
                        jql=jql_of(target, config.statuses),
                        maxResults=0,
                    )
                except httpx.HTTPStatusError as exc:
                    if exc.response.status_code != 400:
                        raise
                    #: 없는 상태 이름인지 없는 프로젝트인지를 _explain 이 가린다.
                    #: walk 가 스캔 실패에 쓰는 것과 같은 문장을 여기서도 쓴다.
                    explained = await self._explain(client, config, target, exc)
                    return ProbeResult(
                        connected=False,
                        detail=explained.detail,
                        path_checked=True,
                        code=probe_code_of(exc),
                    )
        except (httpx.HTTPError, ValueError) as exc:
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

    def output_name(self, source_path: str) -> str:
        """산출물 형식이 정해지지 않았다. `open_session` 이 먼저 거절해서 도달하지 않는다."""
        raise NotImplementedError("Jira 수집은 산출물 형식이 정해지지 않았다")

    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        field_name: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """등록 폼의 한 칸에 넣을 수 있는 값을 원천에 물어본다.

        검증된 모델이 아니라 원본 `dict` 를 받는다. 프로젝트 목록을 요청하는 시점에는
        `project` 가 아직 없는데 그 필드는 필수라 `config_model` 을 통과할 수 없다.
        """
        if field_name not in OPTION_FIELDS:
            known = ", ".join(OPTION_FIELDS)
            raise UnknownFieldName(f"이 유형에 없는 필드 이름이다: {field_name} (아는 것: {known})")

        try:
            connect = JiraConnectConfig.model_validate(config)
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors() if error["loc"])
            raise InvalidConfig(f"접속 정보가 올바르지 않다: {fields}") from exc

        project = str(config.get("project") or "")
        #: 없는 것과 틀린 것은 고칠 곳이 다르다. 형식이 아닌 값을 조용히 전역
        #: 목록으로 물러나면 오타가 섞여도 알 방법이 없어진다. 원천에 묻기 전에 거절한다.
        if field_name == "statuses" and project and not PROJECT_KEY.fullmatch(project):
            raise InvalidConfig(f"프로젝트 키 형식이 아니다: {project}")

        try:
            async with self._client(connect, timeout_seconds, secret) as client:
                if field_name == "project":
                    found = await self._get(client, "/rest/api/2/project")
                    return [
                        Option(value=entry["key"], label=entry.get("name") or entry["key"])
                        for entry in found
                    ]
                return await self._status_options(client, project)
        except (httpx.HTTPError, ValueError) as exc:
            raise OptionLookupFailed(
                f"선택 목록을 받지 못했다: {type(exc).__name__}: {exc}"
            ) from exc

    async def _status_options(self, client: httpx.AsyncClient, project: str) -> list[Option]:
        """프로젝트가 정해졌으면 그 프로젝트의 상태만 돌려준다.

        전역 목록에는 그 프로젝트에서 쓰이지 않는 상태가 있고, 그것을 고르면 JQL 이
        400 이 아니라 200 과 0건을 돌려주어 원인을 알 방법이 없어진다.
        """
        if project:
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
        #: 첫 페이지에서만 고정한다. 이후 페이지가 이 키를 빠뜨려도 매번 다시 읽으면
        #: 그 값이 담은 수와 같아져 언제나 종료 조건을 만족하게 된다.
        total: int | None = None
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
                    #: 첫 페이지도 못 받았으면 대상 자체의 문제다. 이미 몇 건을
                    #: 받은 뒤라면 남은 것을 못 읽은 것이라 사건이 다르다.
                    #: 예외 타입 이름을 함께 넣는다. httpx.ReadTimeout 은 str() 이 비어
                    #: 있어서 이것이 없으면 사용자가 아무 정보도 못 받는다.
                    reason = f"{type(exc).__name__}: {exc}"
                    if start > 0:
                        raise ScanSourceLost(
                            f"{target} 를 읽던 중 전송이 끊겼다: {reason}"
                        ) from exc
                    raise ScanTargetUnreadable(
                        f"{target} 의 목록을 만들지 못했다: {reason}"
                    ) from exc

                if total is None:
                    total = page.get("total", 0)
                issues = page.get("issues") or []
                for issue in issues:
                    yield item_of(issue)
                #: 요청한 수가 아니라 실제로 받은 수만큼 전진한다. 서버가 상한을 깎는다.
                start += len(issues)
                if not issues or start >= total:
                    if start < total:
                        _log.warning(
                            "%s 스캔이 중간에 멈췄다. %d건을 수집했고 서버는 %d건이라고 했다",
                            target,
                            start,
                            total,
                        )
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
