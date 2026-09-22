"""Jira 접속 하나. 이슈를 받아 파일 여러 개로 낸다. 스토리지는 모른다."""

from __future__ import annotations

import json
from typing import Any

import httpx

from src.drivers.base import SinkFactory
from src.drivers.jira.files import (
    CATEGORY_ATTACHMENT,
    SKIP_LARGER_THAN,
    Slot,
    classify_attachments,
    file_records,
    place_filename,
    should_skip,
)
from src.drivers.jira.render import (
    comment_pairs,
    render_attachments,
    render_comments,
    render_details_table,
    render_worklog,
    to_markdown,
)
from src.enums import CollectErrorCode
from src.errors import CollectFailure

#: 첨부는 메모리에 모으지 않는다. 실측에서 가장 큰 첨부가 35MB 였다 (설계서 6.4).
_CHUNK = 64 * 1024
FILES_DIR = "files"


def collect_error_of(exc: Exception) -> CollectErrorCode:
    """수집 중의 예외를 우리 분류로 옮긴다. 표는 설계서 7절이다."""
    if isinstance(exc, httpx.HTTPStatusError):
        status = exc.response.status_code
        if status in (401, 403):
            return CollectErrorCode.AUTH_FAILED
        if status == 404:
            return CollectErrorCode.SOURCE_NOT_FOUND
        if status == 429 or status >= 500:
            return CollectErrorCode.SOURCE_BUSY
        return CollectErrorCode.UNKNOWN
    if isinstance(exc, httpx.TimeoutException):
        return CollectErrorCode.TIMEOUT
    if isinstance(exc, httpx.TransportError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN


class JiraSession:
    """이슈 하나를 raw/issue.json 과 files/* 와 issue.md 로 낸다.

    `issue.md` 를 마지막에 쓴다. 첨부의 최종 이름이 정해져야 링크를 적을 수 있다
    (설계서 6.4).
    """

    def __init__(self, client: httpx.AsyncClient, base_url: str) -> None:
        self._client = client
        self._base_url = base_url

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """이슈 하나를 파일 여럿으로 낸다. 실패는 분류를 붙여 낸다."""
        try:
            return await self._collect(source_path, open_sink)
        except httpx.HTTPError as exc:
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc
        except ValueError as exc:
            raise CollectFailure(CollectErrorCode.UNKNOWN, f"응답이 JSON 이 아니다: {exc}") from exc

    async def _collect(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        issue = await self._issue(source_path)

        async with open_sink("raw/issue.json") as sink:
            sink.write(json.dumps(issue, ensure_ascii=False, indent=2).encode() + b"\n")

        fields = issue.get("fields") or {}
        rendered = issue.get("renderedFields") or {}
        pairs = comment_pairs(issue)
        attachments = fields.get("attachment") or []
        slots = classify_attachments(
            [item.get("id") for item in attachments],
            rendered.get("description"),
            [(index, html) for index, _, html in pairs],
        )

        local_paths, skipped_links = await self._place_attachments(attachments, slots, open_sink)

        body_md = to_markdown(rendered.get("description"), local_paths)
        env_md = to_markdown(rendered.get("environment"), local_paths)
        files = file_records(attachments, slots, local_paths, skipped_links)
        text = self._issue_md(issue, body_md, env_md, files, local_paths)

        async with open_sink("issue.md", role="primary") as sink:
            sink.write(text.encode())

        return {
            "jira": {
                "skipped_attachments": _skipped_attachments(attachments, skipped_links),
                "comments_truncated": bool(_truncations(issue)),
            }
        }

    async def _issue(self, issue_key: str) -> dict[str, Any]:
        """이슈 하나를 통째로 받는다. 무손실 보존을 위해 응답을 그대로 쓴다."""
        response = await self._client.get(
            f"/rest/api/2/issue/{issue_key}",
            params={"fields": "*all", "expand": "renderedFields"},
        )
        response.raise_for_status()
        result: dict[str, Any] = response.json()
        return result

    async def _place_attachments(
        self,
        attachments: list[dict[str, Any]],
        slots: dict[str, Slot],
        open_sink: SinkFactory,
    ) -> tuple[dict[str, str], dict[str, str]]:
        """첨부를 files/ 밑에 평평하게 놓는다. 하나라도 실패하면 이슈 전체가 실패다.

        `taken` 은 이슈마다 빈 집합에서 시작한다. 대소문자만 다른 이름이 조용히
        덮어쓰이는 것을 막는다.
        """
        taken: set[str] = set()
        local_paths: dict[str, str] = {}
        skipped_links: dict[str, str] = {}

        for attachment in attachments:
            attachment_id = str(attachment.get("id"))
            slot = slots.get(attachment_id)
            if slot is None:
                continue
            if slot.category == CATEGORY_ATTACHMENT and should_skip(attachment):
                skipped_links[attachment_id] = attachment.get("content") or ""
                continue

            name = place_filename(attachment.get("filename") or "", attachment_id, taken)
            await self._stream(attachment.get("content") or "", f"{FILES_DIR}/{name}", open_sink)
            local_paths[attachment_id] = f"{FILES_DIR}/{name}"

        return local_paths, skipped_links

    async def _stream(self, url: str, name: str, open_sink: SinkFactory) -> None:
        """받는 대로 흘려보낸다. 메모리에 모으지 않는다."""
        async with self._client.stream("GET", url) as response:
            response.raise_for_status()
            async with open_sink(name) as sink:
                async for chunk in response.aiter_bytes(_CHUNK):
                    sink.write(chunk)

    def _issue_md(
        self,
        issue: dict[str, Any],
        body_md: str,
        env_md: str,
        files: list[dict[str, Any]],
        local_paths: dict[str, str],
    ) -> str:
        """제목과 Issue Info 표와 본문, 그 뒤에 내용이 있는 절만 잇는다.

        frontmatter 를 두지 않는다. `---` 블록은 파일 맨 앞에 있을 때만 frontmatter 로
        읽히는데, H1 제목이 그 앞을 차지하면 사람에게도 기계에게도 안 읽힌다.
        """
        fields = issue.get("fields") or {}
        text = "# {} {}\n\n".format(issue.get("key", ""), fields.get("summary") or "")
        text += "## Issue Info\n\n" + render_details_table(issue, self._base_url)
        text += "\n## Description\n\n" + body_md + "\n"

        for warning in _truncations(issue):
            text += f"\n> 주의: {warning}\n"

        stored = sum(1 for record in files if record.get("path") or record.get("url"))
        sections = (
            ("Environment", env_md),
            (f"Attachments ({stored})", render_attachments(files)),
            ("Comments", render_comments(issue, local_paths)),
            ("Work Log", render_worklog(issue)),
        )
        for heading, body in sections:
            if not body:
                continue
            # 줄바꿈으로 끝나지 않으면 뒤의 --- 와 붙어 수평선이 아니라 setext
            # 제목 밑줄로 읽힌다. 한 줄을 보장해서 막는다.
            tail = body if body.endswith("\n") else body + "\n"
            text += f"\n---\n\n## {heading}\n\n" + tail
        return text


def _skipped_attachments(
    attachments: list[dict[str, Any]], skipped_links: dict[str, str]
) -> list[dict[str, object]]:
    """건너뛴 첨부를 이름·크기·이유·원본 주소로 담는다. status_msg 의 `jira` 키로 나간다."""
    result: list[dict[str, object]] = []
    for attachment in attachments:
        attachment_id = str(attachment.get("id"))
        if attachment_id not in skipped_links:
            continue
        result.append(
            {
                "name": attachment.get("filename") or "",
                "bytes": attachment.get("size"),
                "reason": _skip_reason(attachment),
                "url": skipped_links[attachment_id],
            }
        )
    return result


def _skip_reason(attachment: dict[str, Any]) -> str:
    """크기 초과와 확장자 차단 중 먼저 걸리는 쪽을 고른다. `should_skip` 과 판정 순서를 맞춘다."""
    size = attachment.get("size")
    if isinstance(size, int) and size > SKIP_LARGER_THAN:
        return "size"
    return "extension"


def _truncations(issue: dict[str, Any]) -> list[str]:
    """서버가 알려 준 총건수보다 적게 왔으면 잘린 것이다.

    페이징하지 않는다. 잘렸다는 사실만 붙잡아 issue.md 에 남긴다. 총건수 원본은
    raw/issue.json 에 그대로 있다.
    """
    comment = (issue.get("fields") or {}).get("comment") or {}
    total = comment.get("total")
    returned = len(comment.get("comments") or [])
    if isinstance(total, int) and total > returned:
        return [f"댓글이 잘렸습니다. 서버가 {total}건이라는데 응답에 {returned}건만 왔습니다"]
    return []
