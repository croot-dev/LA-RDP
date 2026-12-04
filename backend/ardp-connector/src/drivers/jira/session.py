"""JIRA 이슈 하나를 받아 여러 산출물 파일로 쓰는 수집 세션을 구현한다.

스토리지는 알지 못하고 `open_sink` 가 연 출력 대상에만 쓴다.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from src.drivers.base import SinkFactory
from src.drivers.jira.files import (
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

#: 첨부파일을 받을 때 한 번에 읽는 크기다. 실측에서 가장 큰 첨부가 35MB 였으므로 첨부 전체를
#: 메모리에 올리지 않고 이 크기씩 산출물에 쓴다.
_CHUNK = 64 * 1024
FILES_DIR = "files"


def collect_error_of(exc: Exception) -> CollectErrorCode:
    """JIRA 수집 중 발생한 HTTP 예외를 수집 오류 코드로 변환한다.

    401·403 은 AUTH_FAILED, 404 는 SOURCE_NOT_FOUND, 429·5xx 는 재시도 대상인 SOURCE_BUSY 다.
    """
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
    """이슈 하나를 `raw/issue.json`, `files/*`, `issue.md` 산출물로 쓰는 세션이다.

    `issue.md` 는 마지막에 쓴다. 첨부파일의 최종 이름이 정해져야 본문에 링크를 넣을 수 있기
    때문이다.
    """

    def __init__(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        *,
        download_exts: frozenset[str],
        save_raw: bool,
    ) -> None:
        self._client = client
        self._base_url = base_url
        self._download_exts = download_exts
        self._save_raw = save_raw

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """이슈 하나를 산출물 파일로 쓴다.

        실패하면 수집 오류 코드를 붙인 `CollectFailure` 를 낸다.
        """
        try:
            return await self._collect(source_path, open_sink)
        except httpx.HTTPError as exc:
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc
        except ValueError as exc:
            raise CollectFailure(CollectErrorCode.UNKNOWN, f"응답이 JSON 이 아니다: {exc}") from exc

    async def _collect(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        issue = await self._issue(source_path)

        if self._save_raw:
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

        # 본문의 첨부 참조를 바꾼다. 받은 첨부는 산출물 경로로, 받지 않은 첨부는 원본 주소로 바꾼다.
        links = {**local_paths, **skipped_links}
        body_md = to_markdown(rendered.get("description"), links)
        env_md = to_markdown(rendered.get("environment"), links)
        files = file_records(attachments, slots, local_paths, skipped_links)
        text = self._issue_md(issue, body_md, env_md, files, links)

        async with open_sink("issue.md", role="primary") as sink:
            sink.write(text.encode())

        return {
            "jira": {
                "skipped_attachments": _skipped_attachments(attachments, skipped_links),
                "comments_truncated": bool(_truncations(issue)),
            }
        }

    async def _issue(self, issue_key: str) -> dict[str, Any]:
        """이슈 하나의 전체 필드와 렌더링된 HTML 을 조회한다.

        응답은 가공하지 않고 그대로 반환한다.
        """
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
        """받을 첨부파일을 `files/` 아래에 쓰고, 산출물 경로와 건너뛴 첨부의 원본 주소를 반환한다.

        하나라도 실패하면 이슈 전체가 실패한다. `taken` 은 이슈마다 새로 만들어 대소문자만 다른
        이름이 서로 덮어쓰지 않게 한다.
        """
        taken: set[str] = set()
        local_paths: dict[str, str] = {}
        skipped_links: dict[str, str] = {}

        for attachment in attachments:
            attachment_id = str(attachment.get("id"))
            slot = slots.get(attachment_id)
            if slot is None:
                continue
            if should_skip(attachment, self._download_exts):
                skipped_links[attachment_id] = attachment.get("content") or ""
                continue

            name = place_filename(attachment.get("filename") or "", attachment_id, taken)
            await self._stream(attachment.get("content") or "", f"{FILES_DIR}/{name}", open_sink)
            local_paths[attachment_id] = f"{FILES_DIR}/{name}"

        return local_paths, skipped_links

    async def _stream(self, url: str, name: str, open_sink: SinkFactory) -> None:
        """첨부파일을 받는 대로 산출물에 쓴다. 파일 전체를 메모리에 올리지 않는다."""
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
        links: dict[str, str],
    ) -> str:
        """제목, Issue Info 표, 본문 뒤에 내용이 있는 절만 이어 붙여 `issue.md` 내용을 만든다.

        frontmatter 는 두지 않는다. `---` 블록은 파일 맨 앞에 있어야 frontmatter 로 해석되는데,
        H1 제목이 앞에 오므로 frontmatter 로 읽히지 않기 때문이다.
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
            ("Comments", render_comments(issue, links)),
            ("Work Log", render_worklog(issue)),
        )
        for heading, body in sections:
            if not body:
                continue
            # 절 내용이 줄바꿈으로 끝나지 않으면 다음 `---` 가 수평선이 아니라 setext 제목의
            # 밑줄로 해석된다. 그래서 마지막 줄바꿈을 보장한다.
            tail = body if body.endswith("\n") else body + "\n"
            text += f"\n---\n\n## {heading}\n\n" + tail
        return text


def _skipped_attachments(
    attachments: list[dict[str, Any]], skipped_links: dict[str, str]
) -> list[dict[str, object]]:
    """건너뛴 첨부파일의 이름, 크기, 이유, 원본 주소 목록을 만든다.

    콜백 `status_msg` 의 `jira` 키에 들어간다.
    """
    result: list[dict[str, object]] = []
    for attachment in attachments:
        attachment_id = str(attachment.get("id"))
        if attachment_id not in skipped_links:
            continue
        result.append(
            {
                "name": attachment.get("filename") or "",
                "bytes": attachment.get("size"),
                "reason": "extension",
                "url": skipped_links[attachment_id],
            }
        )
    return result


def _truncations(issue: dict[str, Any]) -> list[str]:
    """댓글이 서버가 알려 준 전체 건수보다 적게 왔으면 경고 문장을 반환한다.

    나머지 댓글을 추가로 조회하지 않고, 잘렸다는 사실만 `issue.md` 에 남긴다. 전체 건수 원본은
    `raw/issue.json` 에 그대로 있다.
    """
    comment = (issue.get("fields") or {}).get("comment") or {}
    total = comment.get("total")
    returned = len(comment.get("comments") or [])
    if isinstance(total, int) and total > returned:
        return [f"댓글이 잘렸습니다. 서버가 {total}건이라는데 응답에 {returned}건만 왔습니다"]
    return []
