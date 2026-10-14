"""Jira 의 렌더링 HTML 을 Markdown 으로 바꾼다. jira-collector 에서 이식했다."""

from __future__ import annotations

import math
import re
from typing import Any, cast
from urllib.parse import quote

from markdownify import markdownify

_SRC_REF = re.compile(
    r'(?P<attr>src|href)="(?P<url>[^"]*?/secure/(?:attachment|thumbnail)/(?P<id>\d+)/[^"]*)"'
)

_IMG_TAG = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
_SRC_ATTR = re.compile(r'src\s*=\s*"([^"]*)"', re.IGNORECASE)
_ALT_ATTR = re.compile(r'alt\s*=\s*"([^"]*)"', re.IGNORECASE)

#: 이슈 키 끝의 번호만 뽑는다. issues.py 는 이식 대상이 아니라서 여기서 자체로 둔다.
_NUMBER = re.compile(r"(\d+)$")


def _issue_number(issue_key: str) -> str:
    match = _NUMBER.search(issue_key or "")
    if not match:
        raise ValueError(f"이슈 키에서 번호를 찾을 수 없다: {issue_key}")
    return match.group(1)


def rewrite_image_sources(html: str | None, local_paths: dict[str, str]) -> str:
    """첨부 참조를 이슈 폴더 기준 상대경로로 바꾼다.

    `src` 와 `href` 를 모두 본다. JIRA 는 이미지가 아닌 첨부(PDF 등)를
    `<a href>` 로 그려 주므로 src 만 보면 그 링크가 서버 경로로 남는다.
    썸네일 경로도 원본 이미지의 로컬 경로로 바꾼다. 썸네일을 따로 저장하지 않는다.
    값이 절대주소(받지 않은 첨부의 원본 주소)면 이미 인코딩된 것이라 그대로 쓴다.
    목록에 없는 ID 는 건드리지 않고 원래 URL 을 남긴다.
    """
    if not html:
        return ""

    def replace(match: re.Match[str]) -> str:
        local = local_paths.get(match.group("id"))
        if not local:
            return match.group(0)
        if not local.startswith(("http://", "https://")):
            local = quote(local, safe="/")
        return '{}="{}"'.format(match.group("attr"), local)

    return _SRC_REF.sub(replace, html)


def strip_icon_images(html: str | None) -> str:
    """`/images/icons/` 를 가리키는 `<img>` 를 issue.md 변환 전에 걷어낸다.

    장식 아이콘과 이모티콘은 서버 정적 자산이라 로컬로 옮겨지지 않아 그대로 두면
    깨진 링크가 된다. alt 문구가 있으면 남기고 없으면 지운다. 실제 첨부 이미지는
    `/secure/attachment/`, `/secure/thumbnail/` 경로라 이 치환 대상이 아니다.
    """
    if not html:
        return ""

    def replace(match: re.Match[str]) -> str:
        tag = match.group(0)
        src_match = _SRC_ATTR.search(tag)
        src = src_match.group(1) if src_match else ""
        if "/images/icons/" not in src:
            return tag
        alt_match = _ALT_ATTR.search(tag)
        return alt_match.group(1) if alt_match else ""

    return _IMG_TAG.sub(replace, html)


def html_to_markdown(html: str | None) -> str:
    if not html:
        return ""
    return markdownify(html, heading_style="ATX")


def to_markdown(html: str | None, local_paths: dict[str, str]) -> str:
    """치환을 먼저, 변환을 나중에 한다. 순서를 바꾸면 src 가 사라져 ID 를 못 찾는다.

    장식 아이콘 제거는 첨부 치환과 마크다운 변환 사이 어디에 두어도 된다.
    아이콘 src 는 첨부 치환 대상이 아니기 때문이다.
    """
    html = strip_icon_images(rewrite_image_sources(html, local_paths))
    return html_to_markdown(html).strip()


def person(user: dict[str, Any] | None) -> str:
    if not user:
        return ""
    display = (user.get("displayName") or "").strip()
    name = (user.get("name") or "").strip()
    if display and name:
        return f"{display} ({name})"
    return cast(str, display or name)


def named(value: dict[str, Any] | None) -> str:
    return cast(str, (value or {}).get("name", "") or "")


def named_list(values: list[dict[str, Any]] | None) -> list[str]:
    return [named(item) for item in (values or []) if named(item)]


def subtask_keys(fields: dict[str, Any]) -> list[str]:
    return [item.get("key", "") for item in fields.get("subtasks") or []]


def issue_links(fields: dict[str, Any]) -> list[str]:
    parts: list[str] = []
    for link in fields.get("issuelinks") or []:
        kind = link.get("type") or {}
        if link.get("outwardIssue"):
            parts.append(
                "{} {}".format(kind.get("outward", ""), link["outwardIssue"].get("key", ""))
            )
        elif link.get("inwardIssue"):
            parts.append("{} {}".format(kind.get("inward", ""), link["inwardIssue"].get("key", "")))
    return [part.strip() for part in parts]


def comment_pairs(issue: dict[str, Any]) -> list[tuple[int, dict[str, Any], str]]:
    """(순번, 원본 댓글, 렌더링 HTML) 을 시간순으로 돌려준다.

    렌더링본은 `id` 로 찾는다. 순서가 같다는 관찰에 기대지 않는다.
    """
    raw = ((issue.get("fields") or {}).get("comment") or {}).get("comments") or []
    rendered = ((issue.get("renderedFields") or {}).get("comment") or {}).get("comments") or []
    by_id = {item.get("id"): item.get("body") or "" for item in rendered}
    return [
        (index, comment, by_id.get(comment.get("id"), comment.get("body") or ""))
        for index, comment in enumerate(raw, start=1)
    ]


#: (값 이름, JIRA UI 라벨) 고정 22칸. 라벨이 None 이면 표에는 싣지 않는다
#: (summary 는 H1 제목이 담는다). 앞의 넷은 이슈를 특정하는 신원 정보라
#: 제목과 겹치더라도 맨 위에 둔다. 표 하나만 떼어 봐도 어느 이슈인지 알 수 있다.
_FIXED_FIELDS: list[tuple[str, str | None]] = [
    ("key", "Key"),
    ("number", "Number"),
    ("project", "Project"),
    ("url", "URL"),
    ("issuetype", "Type"),
    ("summary", None),
    ("status", "Status"),
    ("resolution", "Resolution"),
    ("priority", "Priority"),
    ("reporter", "Reporter"),
    ("assignee", "Assignee"),
    ("created", "Created"),
    ("updated", "Updated"),
    ("duedate", "Due"),
    ("resolutiondate", "Resolved"),
    ("components", "Components"),
    ("versions", "Affects Version/s"),
    ("fixVersions", "Fix Version/s"),
    ("labels", "Labels"),
    ("parent", "Parent"),
    ("subtasks", "Sub-tasks"),
    ("issuelinks", "Linked Issues"),
]


def _project_label(project: dict[str, Any] | None) -> str:
    """`XCAL Mobile (XM)`. 한쪽이 없으면 있는 쪽만 적는다. 빈 괄호를 만들지 않는다."""
    project = project or {}
    name = (project.get("name") or "").strip()
    key = (project.get("key") or "").strip()
    if name and key:
        return f"{name} ({key})"
    return cast(str, name or key)


def _browse_url(base_url: str, key: str) -> str:
    """주소를 모르면 빈 값을 돌려준다. 빈 값은 행이 되지 않으므로 깨진 링크가 남지 않는다."""
    if not base_url or not key:
        return ""
    return "{}/browse/{}".format(base_url.rstrip("/"), key)


def _fixed_values(issue: dict[str, Any], base_url: str = "") -> dict[str, str]:
    fields = issue.get("fields") or {}
    key = issue.get("key", "")
    return {
        "key": key,
        "number": _issue_number(key),
        "project": _project_label(fields.get("project")),
        "url": _browse_url(base_url, key),
        "issuetype": named(fields.get("issuetype")),
        "summary": fields.get("summary") or "",
        "status": named(fields.get("status")),
        "resolution": named(fields.get("resolution")),
        "priority": named(fields.get("priority")),
        "reporter": person(fields.get("reporter")),
        "assignee": person(fields.get("assignee")),
        "created": fields.get("created") or "",
        "updated": fields.get("updated") or "",
        "duedate": fields.get("duedate") or "",
        "resolutiondate": fields.get("resolutiondate") or "",
        "components": ", ".join(named_list(fields.get("components"))),
        "versions": ", ".join(named_list(fields.get("versions"))),
        "fixVersions": ", ".join(named_list(fields.get("fixVersions"))),
        "labels": ", ".join(fields.get("labels") or []),
        "parent": (fields.get("parent") or {}).get("key", ""),
        "subtasks": ", ".join(subtask_keys(fields)),
        "issuelinks": ", ".join(issue_links(fields)),
    }


def _escape_cell(value: str) -> str:
    """마크다운 표 칸이 깨지지 않도록 줄바꿈과 `|` 를 다듬는다."""
    text = str(value).replace("\r\n", " ").replace("\n", " ")
    return text.replace("|", "\\|")


def render_details_table(issue: dict[str, Any], base_url: str = "") -> str:
    """issue.md 의 유일한 메타데이터 표. 빈 값은 행을 만들지 않는다.

    `base_url` 은 URL 행을 만들 때만 쓴다. 비어 있으면 그 행만 빠진다.
    """
    values = _fixed_values(issue, base_url)
    rows = [
        (label, values[field_id]) for field_id, label in _FIXED_FIELDS if label and values[field_id]
    ]
    lines = ["| Field | Value |", "| --- | --- |"]
    lines += [f"| {_escape_cell(label)} | {_escape_cell(value)} |" for label, value in rows]
    return "\n".join(lines) + "\n"


def format_size(size: int | None) -> str:
    """JIRA 화면과 같은 규칙을 따른다: 1024 미만 B, 그 다음 반올림한 kB, 1024kB
    부터 소수 1자리 MB, 1024MB 부터 소수 1자리 GB. kB 는 half-up 으로 반올림한다
    (Python 내장 round() 는 짝수로 반올림해 2.5 kB 를 "2 kB" 로 만든다).
    """
    if not isinstance(size, int):
        return ""
    if size < 1024:
        return f"{size} B"
    kb = size / 1024
    if kb < 1024:
        return f"{math.floor(kb + 0.5)} kB"
    mb = kb / 1024
    if mb < 1024:
        return f"{mb:.1f} MB"
    return f"{mb / 1024:.1f} GB"


#: files.py 의 분류(CATEGORY_*)를 사람이 읽는 말로 옮긴 것. 값 자체를 import 하면
#: files.py 가 render.py 를 쓰고 있어 순환 import 가 된다.
_SOURCE_LABELS = {"image": "Description", "comment": "Comment {}"}
_SOURCE_NONE = "—"


def _source(record: dict[str, Any]) -> str:
    """이 첨부가 어디에서 참조되는지. 평평한 files/ 가 담지 못하는 분류를 표가 대신 담는다."""
    label = _SOURCE_LABELS.get(cast(str, record.get("category")))
    if label is None:
        return _SOURCE_NONE  # 어디에서도 참조되지 않는 순수 첨부
    return label.format(record.get("commentIndex"))


def render_attachments(files: list[dict[str, Any]]) -> str:
    """`## Attachments` 절 본문(표). 내려받았거나(`path`) 정책상 링크만 남긴(`url`) 것만 싣는다.

    `url` 은 이미 완성된 절대주소라 `quote` 로 다시 인코딩하면 `:`·`?` 같은
    문자가 깨진다. 로컬 상대경로만 인코딩한다.
    """
    stored = [record for record in files if record.get("path") or record.get("url")]
    if not stored:
        return ""

    lines = [
        "| File | Source | Size | Author | Created |",
        "| --- | --- | --- | --- | --- |",
    ]
    for record in stored:
        target = record.get("url") or quote(record["path"], safe="/")
        link = "[{}]({})".format(_escape_cell(record["name"]), target)
        lines.append(
            "| {} | {} | {} | {} | {} |".format(
                link,
                _source(record),
                format_size(record.get("size")),
                _escape_cell(record.get("author") or ""),
                _escape_cell(record.get("created") or ""),
            )
        )
    return "\n".join(lines) + "\n"


def render_comments(issue: dict[str, Any], local_paths: dict[str, str]) -> str:
    """local_paths 는 이슈 폴더 기준 상대경로여야 한다(issue.md 가 거기 있다)."""
    pairs = comment_pairs(issue)
    if not pairs:
        return ""

    blocks: list[str] = []
    for index, comment, html in pairs:
        header = "### {}. {} — {}".format(
            index, person(comment.get("author")), comment.get("created") or ""
        )
        blocks.append(header + "\n\n" + to_markdown(html, local_paths))

    return "\n\n---\n\n".join(blocks) + "\n"


def _worklogs(issue: dict[str, Any]) -> list[dict[str, Any]]:
    result = ((issue.get("fields") or {}).get("worklog") or {}).get("worklogs") or []
    return cast(list[dict[str, Any]], result)


def render_worklog(issue: dict[str, Any]) -> str:
    worklogs = _worklogs(issue)
    if not worklogs:
        return ""

    lines = ["| Author | Started | Time Spent | Comment |", "| --- | --- | --- | --- |"]
    for entry in worklogs:
        lines.append(
            "| {} | {} | {} | {} |".format(
                _escape_cell(person(entry.get("author"))),
                _escape_cell(entry.get("started") or ""),
                _escape_cell(entry.get("timeSpent") or ""),
                _escape_cell(entry.get("comment") or ""),
            )
        )
    return "\n".join(lines) + "\n"
