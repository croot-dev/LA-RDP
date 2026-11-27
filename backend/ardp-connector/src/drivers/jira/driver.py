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
from collections.abc import AsyncIterator
from typing import Any

import httpx
from pydantic import BaseModel, ValidationError

from src.config import Settings, get_settings
from src.drivers.base import Column, ConnectionInfo, Option, ProbeResult, ScannedItem, Session
from src.drivers.jira.config import (
    PROJECT_KEY,
    JiraConfig,
    JiraConnectConfig,
    JiraProbeConfig,
    base_url_of,
    item_of,
    jql_of,
)
from src.drivers.jira.files import download_exts_of
from src.drivers.jira.session import JiraSession
from src.enums import ProbeCode
from src.errors import (
    ConnectorError,
    InvalidConfig,
    OptionLookupFailed,
    ScanSourceLost,
    ScanTargetUnreadable,
    UnknownFieldName,
)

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
    probe_config_model: type[BaseModel] = JiraProbeConfig
    #: 이슈를 수집해 오기만 한다. 파일을 받을 수 없으므로 목적지가 될 수 없다.
    supported_directions: frozenset[str] = frozenset({"source"})

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        settings: Settings | None = None,
    ) -> None:
        """`transport` 와 `settings` 는 테스트가 끼우는 자리다. 운영에서는 둘 다 None 이다.

        설정은 세션을 열 때 읽는다. 레지스트리가 import 시점에 드라이버를 만들기 때문이다.
        """
        self._transport = transport
        self._settings = settings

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
        assert isinstance(config, JiraProbeConfig)
        assert direction_type == "source"
        target = path or config.project
        #: 등록 전 연결 테스트에서 프로젝트를 아직 고르지 않았다. 로그인까지만 확인한다.
        if target is None:
            return await self.probe(config, secret, timeout_seconds=timeout_seconds)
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
        """대표 산출물이다. 실제 이름은 `JiraSession.copy_all` 이 정한다."""
        return "issue.md"

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """이슈 키가 곧 원천 안의 이름이다."""
        return source_path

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
        config: JiraProbeConfig,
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
        """접속 하나를 열어 둔다. 이슈 여러 건을 같은 클라이언트로 받는다.

        오류 분류는 `JiraSession.copy_all` 이 한다. 여기서는 `httpx.AsyncClient`
        를 만들기만 하고 실제 요청은 전부 `copy_all` 안에서 일어난다.
        """
        assert isinstance(config, JiraConnectConfig)
        settings = self._settings or get_settings()
        async with self._client(config, timeout_seconds, secret) as client:
            yield JiraSession(
                client,
                base_url_of(config),
                download_exts=download_exts_of(settings.jira_download_attachment_ext),
                save_raw=settings.jira_save_raw,
            )
