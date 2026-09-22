"""첨부 분류와 이름 짓기. 이름 충돌과 건너뛰기 기준을 본다."""

from __future__ import annotations

from src.drivers.jira.files import (
    CATEGORY_ATTACHMENT,
    CATEGORY_IMAGE,
    classify_attachments,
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


def test_the_skip_rules_are_constants() -> None:
    assert should_skip({"filename": "a.zip", "size": 1})
    assert should_skip({"filename": "a.pdf", "size": 11 * 1024 * 1024})
    assert not should_skip({"filename": "a.pdf", "size": 1024})


def test_a_name_without_a_dot_is_not_an_extension() -> None:
    """점이 없는 이름을 확장자로 오인하면 받아야 할 첨부를 안 받는다."""
    assert not should_skip({"filename": "zip", "size": 1024})
    assert not should_skip({"filename": "exe", "size": 1024})
    assert not should_skip({"filename": "noext", "size": 1024})
    assert should_skip({"filename": "a.zip", "size": 1024}), "정상 확장자까지 놓쳤다"
