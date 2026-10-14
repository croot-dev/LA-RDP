"""render.py 이식 검사. 사내 JIRA 로 검증된 코드라 동작을 바꾸지 않았는지만 본다."""

from __future__ import annotations

from src.drivers.jira.render import render_attachments, rewrite_image_sources, to_markdown


def test_image_sources_point_at_the_files_we_placed() -> None:
    """본문의 첨부 참조가 실제로 놓은 files/ 이름을 가리킨다 (설계서 8절)."""
    html = '<p>보기</p><img src="/secure/attachment/10001/shot.png" alt="shot">'
    out = to_markdown(html, {"10001": "files/shot.png"})
    assert "files/shot.png" in out
    assert "/secure/attachment/" not in out


def test_an_absolute_url_is_not_reencoded() -> None:
    """받지 않은 첨부는 원본 주소로 바꾼다. 이미 완성된 주소라 다시 인코딩하지 않는다."""
    html = '<a href="/jira/secure/attachment/7/v.mp4">v</a>'
    url = "https://jira.test/jira/secure/attachment/7/a%20b.mp4"
    out = rewrite_image_sources(html, {"7": url})
    assert f'href="{url}"' in out


def test_a_skipped_attachment_keeps_its_original_url() -> None:
    """건너뛴 첨부는 표에 원본 주소로 남는다. 놓지 않은 파일을 놓았다고 적지 않는다."""
    table = render_attachments(
        [{"name": "big.zip", "size": 1, "path": None, "url": "https://jira.test/big.zip"}]
    )
    assert "https://jira.test/big.zip" in table
