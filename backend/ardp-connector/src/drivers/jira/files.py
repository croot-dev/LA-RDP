"""JIRA 첨부파일을 분류하고 산출물 파일 이름을 정한다.

첨부는 본문 이미지, 댓글 이미지, 참조되지 않은 첨부로 나누고, 파일명이 아니라 첨부 ID 로 대조한다.
jira-collector 의 `files.py` 와 `storage.py`(`safe_filename`, `place_filename`)를 옮겨 왔다.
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
    """렌더링된 HTML 에서 참조된 첨부 ID 를 처음 나온 순서대로 중복 없이 추출한다."""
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
    """첨부마다 분류 하나를 배정한다.

    한 첨부가 여러 곳에서 참조되면 본문 이미지, 댓글, 미참조 순으로 우선해 한 곳에만 배정한다.
    이슈에 없는 ID 를 가리키는 참조(삭제된 첨부 등)는 무시한다.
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
    """`issue.md` 의 Attachments 표에 쓸 첨부 목록을 원본 순서대로 분류와 함께 만든다.

    `path` 는 산출물 상대 경로이고, 없으면 내려받지 않은 첨부다. 확장자 정책으로 받지 않은 첨부는
    `url` 에 원본 주소를 넣는다. 나머지 필드는 원본 첨부 객체의 값을 그대로 옮긴다.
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
    """API 가 반환한 파일명을 로컬과 스토리지에서 쓸 수 있는 이름으로 바꾼다.

    경로 부분, 금지 문자, Windows 예약 이름을 정리한다. 결과가 비면 `fallback` 을 쓴다.
    """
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


#: 첨부 파일 이름의 최대 길이다. 원본 코드는 Windows 경로 250자에 맞췄지만, 여기서는 하위
#: 폴더가 없어 파일 이름만 제한한다. 넘치면 확장자를 남기고 앞쪽 이름을 자른다.
MAX_NAME = 120


def place_filename(raw_name: str, attachment_id: str, taken: set[str]) -> str:
    """겹치지 않는 최종 첨부 파일 이름을 정해 `taken` 에 등록하고 반환한다.

    이미 쓴 이름과 겹치면 첨부 ID 접두어를 붙인다. 원본 파일명이 이미 그 접두어 형태일 수 있어,
    겹치지 않을 때까지 `ID-번호` 접두어로 다시 시도한다.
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
    """이름이 `MAX_NAME` 을 넘으면 확장자를 남기고 앞쪽 이름을 자른다."""
    if len(name) <= MAX_NAME:
        return name
    stem, dot, suffix = name.rpartition(".")
    if not dot or len(suffix) > 10:
        return name[:MAX_NAME]
    return stem[: MAX_NAME - len(suffix) - 1] + "." + suffix


def download_exts_of(raw: str) -> frozenset[str]:
    """쉼표로 구분한 확장자 목록을 집합으로 만든다. 점과 대소문자는 무시한다."""
    parts = (part.strip().lstrip(".").lower() for part in raw.split(","))
    return frozenset(part for part in parts if part)


def should_skip(attachment: dict[str, Any], download_exts: frozenset[str]) -> bool:
    """첨부의 확장자가 받을 확장자 목록에 없으면 `True` 를 반환한다. 크기는 보지 않는다.

    본문과 댓글에 삽입된 파일에도 적용한다. 본문에 삽입된 대용량 동영상을 받지 않기 위해서다.
    """
    suffix = PurePosixPath(attachment.get("filename") or "").suffix
    return suffix.lstrip(".").lower() not in download_exts
