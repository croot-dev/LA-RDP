"""URI 규칙.

여기서 지키려는 것은 하나다. **위치는 「지금 설정으로 계산하면 여기일 것이다」가
아니라 「실제로 여기에 썼다」여야 한다.** 그래서 버킷이 URI 안에 들어간다.
"""

from __future__ import annotations

import pytest

from ardp.app.pipeline import uri


def test_storage_uri_carries_the_bucket() -> None:
    """버킷을 빼고 키만 저장하면, 버킷을 한 번 바꾼 뒤 과거 행이 어디 있는지 모른다."""
    value = uri.raw_uri("ardp", 1, 10, "a.pdf")
    assert value.startswith("s3://ardp/")
    assert uri.parse(value).bucket == "ardp"


def test_raw_key_is_scoped_by_job_then_file() -> None:
    """`job_id → file_id` 폴더링 — 다른 Job 의 파일과 절대 겹치지 않는다."""
    assert uri.parse(uri.raw_uri("ardp", 1, 10, "a.pdf")).key == "job/1/raw/10/a.pdf"


def test_extract_and_analyze_keys_follow_the_same_shape() -> None:
    assert uri.parse(uri.extract_uri("ardp", 1, 10, "a.pdf")).key == "job/1/extract/10/a.pdf"
    assert uri.parse(uri.analyze_uri("ardp", 1, 10, "a.pdf")).key == "job/1/analyze/10/a.pdf"


def test_the_same_file_id_lands_in_the_same_place() -> None:
    """키가 file_id 기반이라 재시도해도 같은 자리다 — 크래시 재시도가 쓰레기를 남기지 않는다."""
    assert uri.raw_uri("ardp", 1, 10, "a.pdf") == uri.raw_uri("ardp", 1, 10, "a.pdf")


def test_filename_is_the_last_path_segment() -> None:
    assert uri.filename_of("ftp://ftp-dev/data/a.pdf") == "a.pdf"
    assert uri.filename_of("file://demo-local/report.txt") == "report.txt"


def test_filename_of_rejects_a_uri_ending_in_a_slash() -> None:
    with pytest.raises(uri.MalformedUri):
        uri.filename_of("ftp://ftp-dev/data/")


def test_source_authority_is_the_connection_name_not_a_host() -> None:
    """소스 URI 의 authority 는 «커넥션 이름»이다. 호스트가 아니다."""
    value = uri.source_uri("ftp", "ftp-dev", "/data/a.pdf")
    assert value == "ftp://ftp-dev/data/a.pdf"
    assert uri.parse(value).connection == "ftp-dev"


def test_drivers_get_the_path_not_the_whole_uri() -> None:
    """FTP `RETR` 에 URI 전체를 넘기면 안 된다."""
    assert uri.source_path("ftp://ftp-dev/data/a.pdf") == "/data/a.pdf"


def test_an_uri_without_a_scheme_is_rejected() -> None:
    with pytest.raises(uri.MalformedUri):
        uri.parse("/data/a.pdf")


def test_an_uri_without_an_authority_is_rejected() -> None:
    """버킷이나 커넥션이 빠진 URI 는 위치를 잃은 것과 같다."""
    with pytest.raises(uri.MalformedUri):
        uri.parse("s3:///key-without-a-bucket")


def test_an_unknown_source_type_is_rejected() -> None:
    with pytest.raises(uri.MalformedUri):
        uri.source_uri("gopher", "somewhere", "/a")


def test_output_prefix_keeps_the_bucket() -> None:
    """버킷 없는 상대경로만 넘기면 외주가 어디 쓸지 모른다 — 아직 정해지지 않았다."""
    target = uri.extract_uri("ardp", 1, 10, "a.pdf")
    assert uri.output_prefix(target).startswith("s3://ardp/")
