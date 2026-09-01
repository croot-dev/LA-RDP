"""FTP 응답 코드를 우리 분류로 옮기는 부분입니다.

이것이 틀리면 영구 오류를 세 번 반복하거나 일시적 오류를 한 번에 포기합니다.
유형별 판별은 드라이버 안에서 끝나야 하므로 테스트도 드라이버 함수를 봅니다.
"""

import ftplib

import pytest

from connector.drivers.ftp import collect_error_of
from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("421 Too many connections", CollectErrorCode.SOURCE_BUSY),
        ("530 Not logged in", CollectErrorCode.AUTH_FAILED),
        ("550 No such file or directory", CollectErrorCode.SOURCE_NOT_FOUND),
        ("550 Permission denied", CollectErrorCode.SOURCE_UNREADABLE),
    ],
)
def test_ftp_replies_map_to_our_codes(raw: str, expected: CollectErrorCode):
    assert collect_error_of(ftplib.error_perm(raw)) is expected  # noqa: S321 (가짜 실패이며 실제 통신이 아니다)


def test_a_refused_connection_is_temporary():
    """원천이 잠깐 없는 것과 고장난 것은 다른 사건입니다."""
    code = collect_error_of(ConnectionRefusedError())
    assert code in RETRYABLE_ERROR_CODES


def test_a_timeout_is_temporary():
    assert collect_error_of(TimeoutError()) in RETRYABLE_ERROR_CODES


def test_no_space_left_is_temporary():
    """다른 전송이 끝나면 공간이 생깁니다."""
    err = OSError(28, "No space left on device")
    assert collect_error_of(err) is CollectErrorCode.DISK_FULL


def test_an_unclassified_error_is_not_silently_a_success():
    """분류를 못 붙인 것이 조용히 성공처럼 보이지 않게 합니다."""
    assert collect_error_of(RuntimeError("뭔가 이상함")) is CollectErrorCode.UNKNOWN
