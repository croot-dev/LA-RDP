"""JIRA 가 렌더링한 HTML 을 Markdown 으로 바꾸고 `issue.md` 의 표와 절을 만든다.

jira-collector 의 코드를 옮겨 왔다.
"""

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

#: 이슈 키 끝의 번호를 추출하는 패턴이다. jira-collector 의 `issues.py` 는 옮겨 오지 않아 여기에
#: 둔다.
_NUMBER = re.compile(r"(\d+)$")


def _issue_number(issue_key: str) -> str:
    match = _NUMBER.search(issue_key or "")
    if not match:
        raise ValueError(f"이슈 키에서 번호를 찾을 수 없다: {issue_key}")
    return match.group(1)


def rewrite_image_sources(html: str | None, local_paths: dict[str, str]) -> str:
    """HTML 의 첨부 참조를 `issue.md` 기준 상대 경로나 원본 주소로 바꾼다.

    이미지가 아닌 첨부는 `<a href>` 로 표시되므로 `src`·`href` 를 모두 바꾸고 썸네일도 원본 경로로
    바꾼다. 절대 주소는 다시 인코딩하지 않고, `local_paths` 에 없는 ID 는 그대로 둔다.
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
    """`/images/icons/` 를 가리키는 `<img>` 태그를 Markdown 변환 전에 제거한다.

    장식 아이콘은 수집하지 않는 서버 정적 파일이라 깨진 링크가 되기 때문이다. `alt` 문구가 있으면
    남기고, 첨부 이미지(`/secure/...`)는 제거하지 않는다.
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
    """HTML 의 첨부 참조를 바꾸고 장식 아이콘을 제거한 뒤 Markdown 으로 변환한다.

    첨부 참조는 Markdown 변환 전에 바꿔야 한다. 변환 후에는 `src` 속성이 사라져 첨부 ID 를
    찾을 수 없기 때문이다.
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
    """댓글마다 (순번, 원본 댓글, 렌더링된 HTML) 을 시간순으로 반환한다.

    렌더링된 댓글은 `id` 로 찾는다. 원본과 렌더링 결과의 순서가 같다고 가정하지 않기 위해서다.
    """
    raw = ((issue.get("fields") or {}).get("comment") or {}).get("comments") or []
    rendered = ((issue.get("renderedFields") or {}).get("comment") or {}).get("comments") or []
    by_id = {item.get("id"): item.get("body") or "" for item in rendered}
    return [
        (index, comment, by_id.get(comment.get("id"), comment.get("body") or ""))
        for index, comment in enumerate(raw, start=1)
    ]


#: Issue Info 표의 고정 22행이다. 각 항목은 (값 이름, JIRA 화면 라벨)이고, 라벨이 None 이면 표에
#: 넣지 않는다(summary 는 H1 제목에 쓴다). 앞의 4행은 이슈를 식별하는 정보라 제목과 겹쳐도 맨
#: 위에 둔다. 표만 따로 봐도 어느 이슈인지 알 수 있게 하기 위해서다.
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
    """프로젝트를 `XCAL Mobile (XM)` 형식으로 표시한다.

    이름과 키 중 하나가 없으면 있는 값만 쓴다.
    """
    project = project or {}
    name = (project.get("name") or "").strip()
    key = (project.get("key") or "").strip()
    if name and key:
        return f"{name} ({key})"
    return cast(str, name or key)


def _browse_url(base_url: str, key: str) -> str:
    """이슈의 브라우저 주소를 만든다.

    접속 주소나 키가 없으면 빈 문자열을 반환한다. 빈 값은 표에 행을 만들지 않으므로 깨진 링크가
    남지 않는다.
    """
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
    """Markdown 표 칸이 깨지지 않도록 줄바꿈을 공백으로 바꾸고 `|` 를 이스케이프한다."""
    text = str(value).replace("\r\n", " ").replace("\n", " ")
    return text.replace("|", "\\|")


def render_details_table(issue: dict[str, Any], base_url: str = "") -> str:
    """`issue.md` 의 Issue Info 표를 만든다. 값이 빈 항목은 행을 만들지 않는다.

    `base_url` 은 URL 행에만 쓴다. 비어 있으면 URL 행만 빠진다.
    """
    values = _fixed_values(issue, base_url)
    rows = [
        (label, values[field_id]) for field_id, label in _FIXED_FIELDS if label and values[field_id]
    ]
    lines = ["| Field | Value |", "| --- | --- |"]
    lines += [f"| {_escape_cell(label)} | {_escape_cell(value)} |" for label, value in rows]
    return "\n".join(lines) + "\n"


def format_size(size: int | None) -> str:
    """바이트 크기를 JIRA 화면과 같은 규칙(B, 정수 kB, 소수 1자리 MB·GB)의 문자열로 바꾼다.

    kB 는 0.5 를 올림한다. 내장 `round()` 는 짝수 쪽으로 반올림해 2.5 kB 를 "2 kB" 로 만들기
    때문이다.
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


#: `files.py` 의 첨부 분류(`CATEGORY_*`)별 표시 문구다. 상수를 import 하지 않고 값을 다시 적는다.
#: `files.py` 가 이 모듈을 import 하므로 순환 import 가 되기 때문이다.
_SOURCE_LABELS = {"image": "Description", "comment": "Comment {}"}
_SOURCE_NONE = "—"


def _source(record: dict[str, Any]) -> str:
    """첨부가 참조된 위치를 Attachments 표의 Source 열 문구로 반환한다.

    `files/` 는 하위 폴더 없이 저장하므로 첨부의 분류를 이 열로 표시한다.
    """
    label = _SOURCE_LABELS.get(cast(str, record.get("category")))
    if label is None:
        return _SOURCE_NONE  # 본문과 댓글 어디에서도 참조되지 않은 첨부
    return label.format(record.get("commentIndex"))


def render_attachments(files: list[dict[str, Any]]) -> str:
    """`## Attachments` 절의 표를 만든다.

    내려받은 첨부(`path`)와 링크만 남긴 첨부(`url`)를 넣는다. `url` 은 완성된 절대 주소라 다시
    인코딩하지 않고 산출물 상대 경로만 인코딩한다.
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
    """`## Comments` 절의 내용을 만든다.

    `local_paths` 의 경로는 `issue.md` 가 있는 위치 기준 상대 경로여야 한다.
    """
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
