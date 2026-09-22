"""첨부를 본문 이미지 / 댓글 이미지 / 순수 첨부로 나눈다. 파일명이 아니라 첨부 ID 로 대조한다.

jira-collector 의 files.py 와 storage.py(safe_filename·place_filename) 를 이식했다.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from src.drivers.jira.render import person

CATEGORY_IMAGE = "image"
CATEGORY_COMMENT = "comment"
CATEGORY_ATTACHMENT = "attachment"

_ATTACHMENT_REF = re.compile(r"/secure/(?:attachment|thumbnail)/(\d+)/")


@dataclass(frozen=True)
class Slot:
    category: str
    comment_index: int | None = None


def extract_attachment_ids(html: str | None) -> list[str]:
    """렌더링 HTML 에서 참조된 첨부 ID 를 등장 순서대로, 중복 없이 뽑는다."""
    if not html:
        return []
    found: list[str] = []
    for attachment_id in _ATTACHMENT_REF.findall(html):
        if attachment_id not in found:
            found.append(attachment_id)
    return found


def classify_attachments(
    all_ids: Sequence[str],
    body_html: str | None,
    comment_htmls: Sequence[tuple[int, str]],
) -> dict[str, Slot]:
    """첨부마다 저장 위치를 하나씩 배정한다.

    한 첨부가 여러 곳에서 참조되면 우선순위대로 한 곳에만 둔다:
    본문 이미지 > 댓글 > 미참조. 이슈에 없는 ID 를 가리키는 참조는 무시한다(삭제된 첨부 등).
    """
    known = {str(attachment_id) for attachment_id in all_ids}
    slots: dict[str, Slot] = {}

    for attachment_id in extract_attachment_ids(body_html):
        if attachment_id in known and attachment_id not in slots:
            slots[attachment_id] = Slot(CATEGORY_IMAGE)

    for index, html in comment_htmls:
        for attachment_id in extract_attachment_ids(html):
            if attachment_id in known and attachment_id not in slots:
                slots[attachment_id] = Slot(CATEGORY_COMMENT, index)

    for attachment_id in all_ids:
        attachment_id = str(attachment_id)
        if attachment_id not in slots:
            slots[attachment_id] = Slot(CATEGORY_ATTACHMENT)

    return slots


def file_records(
    attachments: Sequence[dict[str, Any]],
    slots: dict[str, Slot],
    local_paths: dict[str, str],
    skipped_links: dict[str, str],
) -> list[dict[str, Any]]:
    """issue.md 의 Attachments 표가 쓰는 첨부 목록. 목록 순서 그대로, 분류를 함께 담는다.

    `path` 는 상대경로이고 없으면 내려받지 않은 것이다. 정책상 받지 않은 첨부는
    `url` 에 원본 주소가 담긴다. 나머지 필드는 원본 첨부 객체를 그대로 옮긴 것이다.
    """
    records = []
    for attachment in attachments:
        attachment_id = str(attachment.get("id"))
        slot = slots.get(attachment_id)
        if slot is None:
            continue
        records.append(
            {
                "id": attachment_id,
                "name": attachment.get("filename") or "",
                "mimeType": attachment.get("mimeType") or "",
                "size": attachment.get("size"),
                "author": person(attachment.get("author")),
                "created": attachment.get("created") or "",
                "category": slot.category,
                "commentIndex": slot.comment_index,
                "path": local_paths.get(attachment_id),
                "url": skipped_links.get(attachment_id),
            }
        )
    return records


_FORBIDDEN = re.compile(r'[<>:"|?*\x00-\x1f]')
_RESERVED = {"CON", "PRN", "AUX", "NUL"}
_RESERVED |= {f"COM{i}" for i in range(1, 10)}
_RESERVED |= {f"LPT{i}" for i in range(1, 10)}


def safe_filename(name: str, fallback: str) -> str:
    """API 가 준 파일명을 로컬에 쓸 수 있는 이름으로 바꾼다."""
    candidate = (name or "").replace("\\", "/")
    candidate = candidate.split("/")[-1]
    candidate = _FORBIDDEN.sub("_", candidate)
    candidate = candidate.strip()
    candidate = candidate.strip(".")
    candidate = candidate.strip()
    if not candidate:
        return fallback

    root = candidate.split(".")[0]
    if root.upper() in _RESERVED:
        candidate = root + "_" + candidate[len(root) :]
    return candidate


#: S3 키 한 칸의 길이 상한이다. 원본은 Windows 경로 250자를 맞췄는데 우리는
#: 폴더가 없어서 이름만 본다. 확장자를 살리려고 뒤에서 자른다.
MAX_NAME = 120


def place_filename(raw_name: str, attachment_id: str, taken: set[str]) -> str:
    """안전화하고 길이를 맞추고 충돌을 피한다. `taken` 에 등록하고 최종 이름을 돌려준다.

    첨부 ID 접두 한 번으로는 충분하지 않다. 원본 파일명이 이미 다른 ID 접두를
    가진 형태일 수 있어서, 실제로 비어 있는 이름을 찾을 때까지 센다.
    """
    base = _fit(safe_filename(raw_name, "file_" + attachment_id))

    attempt = 0
    candidate = base
    while candidate.lower() in taken:
        attempt += 1
        discriminator = attachment_id if attempt == 1 else f"{attachment_id}-{attempt}"
        following = _fit(f"{discriminator}_{base}")
        if following == candidate:
            raise ValueError(f"파일 이름 충돌을 해소하지 못했다: {base} (첨부 {attachment_id})")
        candidate = following

    taken.add(candidate.lower())
    return candidate


def _fit(name: str) -> str:
    """`MAX_NAME` 을 넘으면 확장자를 남기고 앞쪽을 자른다."""
    if len(name) <= MAX_NAME:
        return name
    stem, dot, suffix = name.rpartition(".")
    if not dot or len(suffix) > 10:
        return name[:MAX_NAME]
    return stem[: MAX_NAME - len(suffix) - 1] + "." + suffix


#: 첨부를 내려받지 않는 기준이다. jira-collector 의 기본값을 그대로 가져왔다.
#: 값이 하나뿐인 설정을 만들지 않는다. 필요해지면 그때 .env 로 올린다(설계서 6.5).
SKIP_LARGER_THAN = 10 * 1024 * 1024
SKIP_EXTENSIONS = frozenset({"exe", "msi", "zip", "7z", "rar", "iso"})


def should_skip(attachment: dict[str, Any]) -> bool:
    """크기나 확장자가 기준에 걸리면 내려받지 않는다.

    본문과 댓글에 삽입된 이미지에는 적용하지 않는다. 부르는 쪽이 순수 첨부일 때만
    부른다.
    """
    size = attachment.get("size")
    if isinstance(size, int) and size > SKIP_LARGER_THAN:
        return True
    suffix = PurePosixPath(attachment.get("filename") or "").suffix
    return suffix.lstrip(".").lower() in SKIP_EXTENSIONS
