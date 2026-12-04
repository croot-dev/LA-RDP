"""JIRA Server 원천의 연결 테스트, 선택 목록 조회, 이슈 탐색, 세션 생성을 구현한다.

확인한 버전은 6.4.9 다. 아이디와 비밀번호로 인증하고 본문은 `renderedFields` 의 HTML 로 받는다. JIRA
Cloud 는 본문 형식과 페이지 처리가 달라 별도 드라이버로 추가한다.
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

#: 선택 목록 조회를 지원하는 등록 폼 필드다. 그 밖의 필드 이름은 422 로 거절한다.
OPTION_FIELDS = ("project", "statuses")

#: 검색 요청 한 번에 요청하는 이슈 수다. 서버 상한 1000 으로 받으면 응답이 3MB 라 느린 네트워크에서
#: 읽기 제한 시간을 넘을 수 있다. 100 이면 응답이 290KB 이고, 실측한 1803건의 전체 조회 시간은
#: 1000 과 거의 같았다.
PAGE_SIZE = 100

#: 스캔 목록에 필요한 필드만 요청한다. 본문과 댓글은 스캔에서 읽지 않는다.
WALK_FIELDS = "key,summary,issuetype,updated,attachment"

_log = logging.getLogger("connector.driver.jira")


def probe_code_of(exc: Exception) -> ProbeCode:
    """JIRA 요청 실패 예외를 사용자가 조치할 대상에 맞는 연결 테스트 코드로 변환한다.

    검사 순서를 바꾸면 안 된다. `TimeoutException` 은 `TransportError` 의 하위 클래스라 먼저
    확인한다.
    """
    if isinstance(exc, httpx.TimeoutException):
        return ProbeCode.TIMEOUT
    if isinstance(exc, httpx.HTTPStatusError):
        if exc.response.status_code in (401, 403):
            # 비밀번호 오류와 권한 없음을 함께 분류한다. 둘 다 계정 설정을 고쳐야 한다.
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
    #: 이슈를 읽어 오기만 한다. 파일을 받을 수 없으므로 목적지(destination)로 쓸 수 없다.
    supported_directions: frozenset[str] = frozenset({"source"})

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        settings: Settings | None = None,
    ) -> None:
        """테스트용 `transport` 와 `settings` 를 받는다. 운영에서는 둘 다 None 이다.

        설정은 생성 시점이 아니라 세션을 열 때 읽는다. 레지스트리가 import 시점에 드라이버를
        만들기 때문이다.
        """
        self._transport = transport
        self._settings = settings

    def _client(
        self, config: JiraConnectConfig, timeout_seconds: int, secret: str | None
    ) -> httpx.AsyncClient:
        """JIRA REST API 용 HTTP 클라이언트를 만든다.

        제한 시간은 드라이버가 정하지 않고 인자로 받는다. `.env` 설정과 실제 동작을 맞추기 위해서다.
        """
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
        """GET 요청을 보내고 JSON 본문을 반환한다. 4xx·5xx 응답은 예외로 내고 호출자가 분류한다.

        본문이 JSON 이 아니면 `response.json()` 이 `ValueError` 를 낸다. 200 이어도 HTML 페이지가
        올 수 있으므로 호출자는 `httpx.HTTPError` 와 `ValueError` 를 함께 잡는다.
        """
        response = await client.get(url, params=params or None)
        response.raise_for_status()
        return response.json()

    def list_columns(self) -> list[Column]:
        """스캔 목록 열을 반환한다.

        상태 열은 두지 않는다. 커넥션이 수집할 상태를 고정하므로 모든 행의 값이 같기 때문이다.
        """
        return [
            Column("source_path", "이슈키", "text"),
            Column("name", "제목", "text"),
            Column("item_type", "유형", "text"),
            # 이슈 본문 크기는 알 수 없어 첨부파일 크기를 표시한다. 열 이름도 첨부로 둔다.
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
        """JIRA 에 로그인할 수 있는지 확인한다. `path` 가 있으면 그 프로젝트까지 확인한다.

        서버 버전도 함께 조회해 결과 문장에 넣는다. 대상 버전이 아닌 서버에 접속했을 때 바로
        확인할 수 있고, 나중에 Cloud 지원을 분리할 때 참고 기록이 되기 때문이다.
        """
        assert isinstance(config, JiraConnectConfig)

        # 프로젝트 키는 URL 경로에 그대로 들어가므로 형식을 먼저 확인한다. `walk` 와 같은 검사다.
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
        """프로젝트의 이슈를 실제로 읽을 수 있는지 확인한다. 등록과 연결 테스트가 함께 호출한다.

        이슈 수를 조회할 때 `statuses` 를 JQL 에 함께 넣는다. 서버에 없는 상태 이름이면 이
        요청이 400 을 반환하므로 추가 요청 없이 확인할 수 있다.
        """
        assert isinstance(config, JiraProbeConfig)
        assert direction_type == "source"
        target = path or config.project
        # 등록 전 연결 테스트에서 프로젝트를 아직 고르지 않은 경우다. 로그인까지만 확인한다.
        if target is None:
            return await self.probe(config, secret, timeout_seconds=timeout_seconds)
        # 프로젝트 키는 URL 경로와 JQL 에 그대로 들어가므로 형식을 먼저 확인한다. `walk` 와 같은
        # 검사다.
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
                    # 없는 상태 이름 때문인지 없는 프로젝트 때문인지는 `_explain` 이 판별한다.
                    # `walk` 의 스캔 실패와 같은 메시지를 쓰기 위해서다.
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
        """대표 산출물 이름 `issue.md` 를 반환한다.

        실제 산출물 이름은 `JiraSession.copy_all` 이 정한다.
        """
        return "issue.md"

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """원천 안의 항목 이름으로 이슈 키를 그대로 반환한다."""
        return source_path

    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        field_name: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """등록 폼의 `project` 또는 `statuses` 필드에 넣을 수 있는 값을 JIRA 에서 조회한다.

        검증된 모델이 아니라 원본 `dict` 를 받는다. 프로젝트 목록을 요청할 때는 필수 필드인
        `project` 가 아직 없어 `config_model` 검증을 통과할 수 없기 때문이다.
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
        # 프로젝트 키가 없는 경우와 형식이 틀린 경우는 조치가 다르다. 형식이 틀린 값을 전역 상태
        # 목록 조회로 대신 처리하면 오타를 알아챌 수 없으므로, 원천에 요청하기 전에 거절한다.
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
        """상태 선택 목록을 반환한다. 프로젝트가 정해졌으면 그 프로젝트의 상태만 반환한다.

        전역 목록에는 그 프로젝트에서 쓰지 않는 상태도 있다. 그런 상태를 고르면 JQL 이 400 이
        아니라 200 과 0건을 반환해 원인을 알 수 없기 때문이다.
        """
        if project:
            found = await self._get(client, f"/rest/api/2/project/{project}/statuses")
            # 이슈 유형마다 상태 목록이 따로 오고 이름이 겹친다.
            names = [
                status["name"]
                for issue_type in found
                for status in (issue_type.get("statuses") or [])
            ]
        else:
            found = await self._get(client, "/rest/api/2/status")
            names = [status["name"] for status in found]
        # 처음 나온 순서를 유지하면서 같은 이름을 하나로 합친다.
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
        """프로젝트의 이슈 목록을 페이지 단위로 조회해 하나씩 반환한다. 이슈 본문은 읽지 않는다.

        프로젝트 아래에는 계층이 없어 `max_depth` 는 쓰지 않는다.
        """
        assert isinstance(config, JiraConfig)
        target = path or config.project
        if not PROJECT_KEY.fullmatch(target):
            raise ScanTargetUnreadable(f"프로젝트 키 형식이 아니다: {target}")

        jql = jql_of(target, config.statuses)
        start = 0
        # 전체 건수는 첫 페이지 값으로 고정한다. 매 페이지마다 다시 읽으면 `total` 이 빠진
        # 페이지에서 기본값 0 이 되어 종료 조건이 바로 참이 되기 때문이다.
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
                    # 첫 페이지에서 실패하면 `ScanTargetUnreadable`, 일부를 받은 뒤 실패하면
                    # `ScanSourceLost` 를 낸다. `httpx.ReadTimeout` 은 `str()` 이 비어 있어 예외
                    # 타입 이름도 메시지에 넣는다.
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
                # 요청한 수가 아니라 실제로 받은 수만큼 다음 시작 위치를 옮긴다. 서버가 페이지
                # 크기를 줄여 반환할 수 있기 때문이다.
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
        """검색 400 응답의 원인이 상태 이름인지 프로젝트인지 판별해 예외로 반환한다.

        JQL 이 상태 이름을 전역 상태 목록으로 검증하므로 전역 목록과 비교한다. 이 추가 요청은 400 을
        받았을 때만 보낸다.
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
        """HTTP 클라이언트 하나를 만들어 여러 이슈 수집에 재사용하는 세션을 반환한다.

        여기서는 `httpx.AsyncClient` 만 만들고 요청은 보내지 않는다. 실제 요청과 오류 분류는
        `JiraSession.copy_all` 이 한다.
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
