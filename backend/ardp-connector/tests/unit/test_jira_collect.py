"""Jira 이슈 하나를 옮기는 것. 사내 JIRA 는 CI 에서 닿지 않아 MockTransport 로 돈다."""

from __future__ import annotations

import contextlib
import io
from typing import Any

import httpx
import pytest

from src.drivers.jira.config import JiraConfig
from src.enums import CollectErrorCode
from src.errors import CollectFailure

ISSUE = {
    "key": "XM-1452",
    "fields": {
        "summary": "로그인 실패 시 재시도 정책",
        "attachment": [
            {"id": "10001", "filename": "shot.png", "size": 5, "content": "/a/10001"},
            {"id": "10002", "filename": "big.zip", "size": 20 * 1024 * 1024, "content": "/a/10002"},
        ],
    },
    "renderedFields": {"description": '<img src="/secure/attachment/10001/shot.png">'},
}


def _transport(*, fail_attachment: bool = False, issue_status: int = 200) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        if "/rest/api/2/issue/" in request.url.path:
            if issue_status != 200:
                return httpx.Response(issue_status, json={"errorMessages": ["없다"]})
            return httpx.Response(200, json=ISSUE)
        if request.url.path.startswith("/a/"):
            if fail_attachment:
                return httpx.Response(500, text="boom")
            return httpx.Response(200, content=b"png!!")
        return httpx.Response(404)

    return httpx.MockTransport(handle)


@contextlib.contextmanager
def _collecting(made: list[tuple[str, str, bytes]]):  # type: ignore[no-untyped-def]
    def open_sink(name: str, *, role: str = "artifact"):  # type: ignore[no-untyped-def]
        @contextlib.asynccontextmanager
        async def one():  # type: ignore[no-untyped-def]
            buffer = io.BytesIO()
            yield buffer
            made.append((name, role, buffer.getvalue()))

        return one()

    yield open_sink


def _config() -> JiraConfig:
    return JiraConfig(host="jira.test", project="XM", username="docbot", statuses=[])


@pytest.mark.asyncio
async def test_one_issue_becomes_three_files() -> None:
    """issue.md 가 primary 다. 첨부와 raw/issue.json 은 artifact 다 (설계서 2절)."""
    from src.drivers.jira.driver import JiraDriver

    made: list[tuple[str, str, bytes]] = []
    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting(made) as open_sink:
            await session.copy_all("XM-1452", open_sink)

    names = [name for name, _, _ in made]
    assert len(made) == 3, "산출물이 raw/issue.json · files/shot.png · issue.md 셋이어야 한다"
    assert "raw/issue.json" in names
    assert "files/shot.png" in names
    assert names[-1] == "issue.md", "issue.md 는 첨부 이름이 정해진 뒤에 써야 한다"
    assert [role for name, role, _ in made if name == "issue.md"] == ["primary"]


@pytest.mark.asyncio
async def test_a_skipped_attachment_is_not_placed() -> None:
    """20MB zip 은 놓지 않고 issue.md 에 링크로 남는다 (설계서 6.5)."""
    from src.drivers.jira.driver import JiraDriver

    made: list[tuple[str, str, bytes]] = []
    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting(made) as open_sink:
            await session.copy_all("XM-1452", open_sink)

    assert not [name for name, _, _ in made if "big.zip" in name]
    body = next(data for name, _, data in made if name == "issue.md").decode()
    assert "big.zip" in body


@pytest.mark.asyncio
async def test_the_image_link_points_at_the_file_we_placed() -> None:
    from src.drivers.jira.driver import JiraDriver

    made: list[tuple[str, str, bytes]] = []
    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting(made) as open_sink:
            await session.copy_all("XM-1452", open_sink)

    body = next(data for name, _, data in made if name == "issue.md").decode()
    assert "files/shot.png" in body
    assert "/secure/attachment/" not in body


@pytest.mark.asyncio
async def test_one_failed_attachment_fails_the_whole_issue() -> None:
    """일부만 올리고 성공이라고 하면 팩에 빠진 파일이 생기고 아무도 모른다 (설계서 7절)."""
    from src.drivers.jira.driver import JiraDriver

    driver = JiraDriver(transport=_transport(fail_attachment=True))
    with pytest.raises(CollectFailure) as caught:
        async with driver.open_session(_config(), "pw") as session:
            with _collecting([]) as open_sink:
                await session.copy_all("XM-1452", open_sink)
    assert caught.value.code is CollectErrorCode.SOURCE_BUSY, "첨부 실패가 분류를 안 탄다"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, CollectErrorCode.AUTH_FAILED),
        (403, CollectErrorCode.AUTH_FAILED),
        (404, CollectErrorCode.SOURCE_NOT_FOUND),
        (429, CollectErrorCode.SOURCE_BUSY),
        (503, CollectErrorCode.SOURCE_BUSY),
    ],
)
async def test_status_codes_are_classified(status: int, code: CollectErrorCode) -> None:
    from src.drivers.jira.driver import JiraDriver

    driver = JiraDriver(transport=_transport(issue_status=status))
    with pytest.raises(CollectFailure) as caught:
        async with driver.open_session(_config(), "pw") as session:
            with _collecting([]) as open_sink:
                await session.copy_all("XM-1452", open_sink)
    assert caught.value.code is code


@pytest.mark.asyncio
async def test_copy_all_reports_the_skipped_attachment() -> None:
    """건너뛴 20MB zip 이 이름·크기·이유·원본 주소와 함께 status_msg 부가 정보로 나가야 한다."""
    from src.drivers.jira.driver import JiraDriver

    driver = JiraDriver(transport=_transport())
    async with driver.open_session(_config(), "pw") as session:
        with _collecting([]) as open_sink:
            extra = await session.copy_all("XM-1452", open_sink)

    assert extra["jira"]["skipped_attachments"] == [
        {"name": "big.zip", "bytes": 20 * 1024 * 1024, "reason": "size", "url": "/a/10002"}
    ]
    assert extra["jira"]["comments_truncated"] is False


@pytest.mark.asyncio
async def test_copy_all_reports_no_skips_and_no_truncation() -> None:
    """건너뛴 첨부도 잘림도 없으면 빈 dict 가 아니라 빈 목록과 False 로 나가야 한다."""
    from src.drivers.jira.driver import JiraDriver

    issue = {
        "key": "XM-2000",
        "fields": {
            "summary": "정상 이슈",
            "attachment": [{"id": "1", "filename": "shot.png", "size": 5, "content": "/a/1"}],
            "comment": {"total": 1, "comments": [{}]},
        },
        "renderedFields": {"description": ""},
    }

    def handle(request: httpx.Request) -> httpx.Response:
        if "/rest/api/2/issue/" in request.url.path:
            return httpx.Response(200, json=issue)
        if request.url.path == "/a/1":
            return httpx.Response(200, content=b"png!!")
        return httpx.Response(404)

    driver = JiraDriver(transport=httpx.MockTransport(handle))
    async with driver.open_session(_config(), "pw") as session:
        with _collecting([]) as open_sink:
            extra = await session.copy_all("XM-2000", open_sink)

    assert extra == {"jira": {"skipped_attachments": [], "comments_truncated": False}}


def test_a_truncated_comment_list_is_recorded() -> None:
    """페이징하지 않는 대신 잘렸다는 사실을 issue.md 에 남긴다 (설계서 9절)."""
    from src.drivers.jira.session import _truncations

    issue: dict[str, Any] = {"fields": {"comment": {"total": 300, "comments": [{}, {}]}}}
    assert _truncations(issue) == ["댓글이 잘렸습니다. 서버가 300건이라는데 응답에 2건만 왔습니다"]
    assert _truncations({"fields": {"comment": {"total": 2, "comments": [{}, {}]}}}) == []
