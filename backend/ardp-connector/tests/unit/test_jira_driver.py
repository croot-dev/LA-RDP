"""접속하지 못한 것은 오류가 아니라 결과다. 연결 시험은 실패해도 200 이다."""

from __future__ import annotations

import httpx
import pytest

from src.drivers.jira import JiraConfig, JiraDriver, JiraProbeConfig, probe_code_of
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
    driver = _driver(_routes(serverInfo=_ok(_SERVER_INFO), myself=_ok(_MYSELF)))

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
    driver = _driver(_routes(project__XM=_ok(_PROJECT), search=_ok({"total": 1803, "issues": []})))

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

    result = await driver.verify_direction(_config(project="XN"), "pw", direction_type="source")

    assert result.connected is False
    assert result.code == ProbeCode.PATH_NOT_FOUND


async def test_a_path_that_escapes_the_project_segment_is_refused():
    """`path` 는 URL 경로에 그대로 들어간다. walk 의 검사가 여기도 있어야 한다."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"검증 없이 요청이 나갔다: {request.url}")

    result = await _driver(handler).probe(_config(), "pw", path="../../../secure/admin/x")

    assert result.connected is False
    assert result.path_checked is True
    assert result.code == ProbeCode.PATH_NOT_FOUND


async def test_verify_direction_refuses_a_path_that_is_not_a_project_key():
    """JQL 에 그대로 들어가는 자리라 `walk` 와 같은 검사를 거쳐야 한다."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError(f"검증 없이 요청이 나갔다: {request.url}")

    result = await _driver(handler).verify_direction(
        _config(), "pw", direction_type="source", path="XM#) OR project = TWA"
    )

    assert result.connected is False
    assert result.path_checked is True
    assert result.code == ProbeCode.PATH_NOT_FOUND


async def test_a_non_json_response_is_a_result_not_an_error():
    """SSO 중간 페이지나 리버스 프록시의 SPA 폴백이 200 과 HTML 을 함께 돌려줄 수 있다."""
    driver = _driver(_routes(serverInfo=httpx.Response(200, text="<html>login</html>")))

    result = await driver.probe(_config(), "pw")

    assert result.connected is False


async def test_verify_direction_treats_a_non_json_response_as_a_result_not_an_error():
    driver = _driver(_routes(project__XM=httpx.Response(200, text="<html>login</html>")))

    result = await driver.verify_direction(_config(), "pw", direction_type="source")

    assert result.connected is False


async def test_verify_direction_names_the_unknown_status_in_the_400_detail():
    """상태 이름이 서버 전역에 없으면 httpx 원문이 아니라 설명 문장을 받아야 한다."""

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/search"):
            return httpx.Response(400, json={"errorMessages": ["bad status"]})
        if request.url.path.endswith("/status"):
            return httpx.Response(200, json=[{"id": "6", "name": "Closed"}])
        return httpx.Response(200, json=_PROJECT)

    result = await _driver(handler).verify_direction(
        _config(statuses=["Resolved"]), "pw", direction_type="source"
    )

    assert result.connected is False
    assert "Resolved" in result.detail
    assert "HTTPStatusError" not in result.detail


def test_probe_code_of_reports_unknown_for_a_400():
    """다른 400 분기는 있지만 이 값 자체를 부르는 자리가 없어 커버되지 않았다."""
    request = httpx.Request("GET", "https://jira.example/rest/api/2/search")
    response = httpx.Response(400, request=request)

    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        assert probe_code_of(exc) == ProbeCode.UNKNOWN
        return
    raise AssertionError("400 이 예외를 내지 않았다")


async def test_verify_direction_without_a_project_checks_the_login_only():
    """프로젝트를 고르기 전에도 계정과 비밀번호가 맞는지 확인할 수 있어야 한다."""
    driver = _driver(_routes(serverInfo=_ok(_SERVER_INFO), myself=_ok(_MYSELF)))
    config = JiraProbeConfig.model_validate(
        {"host": "jira.company.internal", "context_path": "/jira", "username": "docbot"}
    )

    result = await driver.verify_direction(config, "pw", direction_type="source")

    assert result.connected is True
    assert result.code == ProbeCode.OK
    assert result.path_checked is False
    assert "docbot" in result.detail


async def test_verify_direction_without_a_project_reports_a_rejected_password():
    driver = _driver(_routes(serverInfo=httpx.Response(401, json={})))
    config = JiraProbeConfig.model_validate({"host": "jira.company.internal", "username": "docbot"})

    result = await driver.verify_direction(config, "pw", direction_type="source")

    assert result.connected is False


async def test_the_unsaved_connection_test_accepts_a_jira_config_without_a_project(monkeypatch):
    """`POST /connections/test` 가 쓰는 경로다. 등록은 여전히 프로젝트를 요구한다."""
    from src.errors import InvalidConfig
    from src.services import connections

    driver = _driver(_routes(serverInfo=_ok(_SERVER_INFO), myself=_ok(_MYSELF)))
    monkeypatch.setattr(connections, "get_driver", lambda _: driver)
    service = connections.ConnectionService(repository=None)  # type: ignore[arg-type]
    config = {"host": "jira.company.internal", "username": "docbot"}
    password = "pw"  # noqa: S105 (테스트용 가짜 값이다)

    result, _ = await service.probe_config(
        connection_type="jira", direction_type="source", config=config, secret=password, path=None
    )

    assert result.connected is True
    with pytest.raises(InvalidConfig):
        await service.create(
            name="j",
            connection_type="jira",
            direction_type="source",
            config=config,
            secret=password,
            description="",
        )
