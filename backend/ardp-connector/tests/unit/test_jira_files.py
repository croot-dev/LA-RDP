"""첨부 분류와 이름 짓기. 이름 충돌과 건너뛰기 기준을 본다."""

from __future__ import annotations

from src.drivers.jira.files import (
    CATEGORY_ATTACHMENT,
    CATEGORY_IMAGE,
    classify_attachments,
    download_exts_of,
    place_filename,
    should_skip,
)


def test_colliding_names_become_different_names() -> None:
    taken: set[str] = set()
    first = place_filename("shot.png", "10001", taken)
    second = place_filename("shot.png", "10002", taken)
    assert first != second
    assert first == "shot.png"
    assert second.endswith("shot.png") and "10002" in second


def test_a_body_image_is_not_a_plain_attachment() -> None:
    slots = classify_attachments(
        ["10001", "10002"],
        '<img src="/secure/attachment/10001/shot.png">',
        [],
    )
    assert slots["10001"].category == CATEGORY_IMAGE
    assert slots["10002"].category == CATEGORY_ATTACHMENT


_IMAGES = frozenset({"png", "jpg", "jpeg"})


def test_the_ext_list_ignores_dots_case_and_spaces() -> None:
    assert download_exts_of(" .PNG, pdf ,,Jpg") == {"png", "pdf", "jpg"}


def test_only_listed_extensions_are_downloaded() -> None:
    """받을 목록에 없으면 건너뛴다. 크기는 따지지 않는다."""
    assert should_skip({"filename": "a.zip", "size": 1}, _IMAGES)
    assert should_skip({"filename": "a.pdf", "size": 1024}, _IMAGES)
    assert not should_skip({"filename": "a.png", "size": 500 * 1024 * 1024}, _IMAGES)
    assert not should_skip({"filename": "A.JPG", "size": 1}, _IMAGES), "대소문자를 가렸다"


def test_a_name_without_a_dot_has_no_extension() -> None:
    """점이 없는 이름을 확장자로 오인하면 `png` 라는 이름의 파일을 그림으로 받는다."""
    assert should_skip({"filename": "png", "size": 1024}, _IMAGES)
    assert should_skip({"filename": "noext", "size": 1024}, _IMAGES)
