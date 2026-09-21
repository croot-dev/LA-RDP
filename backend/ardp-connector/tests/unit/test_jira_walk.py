"""스캔은 목록만 만든다. 이슈 본문을 읽지 않는다."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
import pytest

from src.drivers.jira import PAGE_SIZE, JiraConfig, JiraDriver
from src.errors import ScanSourceLost, ScanTargetUnreadable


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
    #: +0900 오프셋이 실제로 읽혔는지 본다. 못 읽으면 모든 이슈가 None 으로 저장된다.
    assert item.modified_at == datetime(
        2020, 2, 13, 13, 12, 43, tzinfo=timezone(timedelta(hours=9))
    )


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
    issue = _issue("XM-1", summary="s", issue_type="Bug", updated="", sizes=[])
    page = {"total": 1, "issues": [issue]}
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
        #: 요청한 수와 무관하게 2건만 돌려준다.
        keys = [f"XM-{start + 1}", f"XM-{start + 2}"]
        issues = [_issue(key, summary="s", issue_type="Bug", updated="", sizes=[]) for key in keys]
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


async def test_a_transfer_that_breaks_mid_scan_is_told_apart_from_a_missing_target():
    """첫 페이지는 받았는데 그다음에 끊기면 남은 전부를 못 읽은 것이지 대상이 없는 것이 아니다."""

    def handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["startAt"])
        if start == 0:
            issue = _issue("XM-1", summary="s", issue_type="Bug", updated="", sizes=[])
            return httpx.Response(200, json={"total": 1803, "issues": [issue]})
        raise httpx.ReadError("connection reset", request=request)

    driver = JiraDriver(transport=httpx.MockTransport(handler))

    with pytest.raises(ScanSourceLost):
        await _collected(driver, _config())


async def test_the_page_size_is_asked_for_explicitly():
    """서버 기본값에 기대지 않는다. 상한 1000 을 그대로 받으면 응답이 3MB 가 된다."""
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.params["maxResults"])
        return httpx.Response(200, json={"total": 0, "issues": []})

    await _collected(JiraDriver(transport=httpx.MockTransport(handler)), _config())

    assert seen == [str(PAGE_SIZE)]


async def test_a_failure_names_the_exception_type():
    """httpx.ReadTimeout 은 str() 이 비어 있다. 타입 이름이 없으면 사유가 사라진다."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("", request=request)

    driver = JiraDriver(transport=httpx.MockTransport(handler))

    with pytest.raises(ScanTargetUnreadable) as caught:
        await _collected(driver, _config())

    assert "ReadTimeout" in caught.value.detail
