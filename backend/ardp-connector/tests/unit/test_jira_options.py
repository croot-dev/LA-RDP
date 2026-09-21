"""선택 목록은 저장하지 않은 부분 설정으로 호출된다. 검증된 모델을 받을 수 없다."""

from __future__ import annotations

import httpx
import pytest

from src.drivers.jira import JiraDriver
from src.errors import InvalidConfig, OptionLookupFailed, UnknownFieldName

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
    {
        "id": "1",
        "name": "Bug",
        "statuses": [{"id": "1", "name": "Open"}, {"id": "6", "name": "Closed"}],
    },
    {
        "id": "2",
        "name": "QA",
        "statuses": [{"id": "6", "name": "Closed"}, {"id": "5", "name": "Resolved"}],
    },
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

    found = await driver.options(dict(_CONNECT), "pw", field_name="project")

    assert [(o.value, o.label) for o in found] == [
        ("XM", "XCAL Mobile"),
        ("TWA", "TWA"),
    ]


async def test_the_status_list_narrows_to_the_chosen_project():
    """전역 목록에는 그 프로젝트에서 쓰이지 않는 상태가 있다.

    그것을 고르면 JQL 이 400 이 아니라 200 과 0건을 돌려주어 원인을 알 수 없게 된다.
    """
    driver = _driver(_serving({"/rest/api/2/project/XM/statuses": _PROJECT_STATUSES}))

    found = await driver.options({**_CONNECT, "project": "XM"}, "pw", field_name="statuses")

    assert [o.value for o in found] == ["Open", "Closed", "Resolved"]


async def test_the_status_list_falls_back_to_the_global_list_without_a_project():
    driver = _driver(_serving({"/rest/api/2/status": _GLOBAL_STATUSES}))

    found = await driver.options(dict(_CONNECT), "pw", field_name="statuses")

    assert [o.value for o in found] == ["Open", "Closed", "Need more info"]


async def test_the_status_list_has_no_duplicates():
    """이슈 유형마다 같은 상태가 오므로 이름으로 합친다."""
    driver = _driver(_serving({"/rest/api/2/project/XM/statuses": _PROJECT_STATUSES}))

    found = await driver.options({**_CONNECT, "project": "XM"}, "pw", field_name="statuses")

    assert len({o.value for o in found}) == len(found)


async def test_the_value_and_the_label_are_the_same_for_a_status():
    """Jira 가 상태를 부르는 이름이 하나뿐이라 나온 결과다."""
    driver = _driver(_serving({"/rest/api/2/status": _GLOBAL_STATUSES}))

    for option in await driver.options(dict(_CONNECT), "pw", field_name="statuses"):
        assert option.value == option.label


async def test_an_unknown_field_name_is_refused():
    """빈 목록으로 돌려주면 오타가 선택지 없음으로 보인다."""
    driver = _driver(_serving({}))

    with pytest.raises(UnknownFieldName):
        await driver.options(dict(_CONNECT), "pw", field_name="database")


async def test_a_config_that_cannot_connect_is_refused_before_any_request():
    driver = _driver(_serving({}))

    with pytest.raises(InvalidConfig):
        await driver.options({"username": "docbot"}, "pw", field_name="project")


async def test_a_rejected_password_becomes_a_lookup_failure():
    """연결 시험과 달리 200 으로 끝나지 않는다. 목록을 못 받은 것은 실패다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={})

    with pytest.raises(OptionLookupFailed):
        await _driver(handler).options(dict(_CONNECT), "wrong", field_name="project")


async def test_a_malformed_project_is_refused_instead_of_falling_back():
    """없는 것과 틀린 것은 고칠 곳이 다르다. 조용히 전역 목록을 주면 구분할 수 없다."""
    driver = _driver(_serving({}))

    with pytest.raises(InvalidConfig):
        await driver.options({**_CONNECT, "project": 'XM" OR "1"="1'}, "pw", field_name="statuses")


async def test_a_non_json_response_becomes_a_lookup_failure():
    """SSO 중간 페이지나 리버스 프록시의 SPA 폴백이 200 과 HTML 을 함께 돌려줄 수 있다."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>login</html>")

    with pytest.raises(OptionLookupFailed):
        await _driver(handler).options(dict(_CONNECT), "pw", field_name="project")


async def test_a_malformed_project_makes_no_request():
    """거절은 원천에 묻기 전에 끝난다."""
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.path)
        return httpx.Response(200, json=[])

    with pytest.raises(InvalidConfig):
        await _driver(handler).options({**_CONNECT, "project": "XM 1"}, "pw", field_name="statuses")

    assert calls == []
