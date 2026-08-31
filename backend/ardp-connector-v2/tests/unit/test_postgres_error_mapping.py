"""asyncpg 예외를 우리 분류로 옮기는 부분입니다.

이것이 틀리면 영구 오류를 세 번 반복하거나 일시적 오류를 한 번에 포기합니다.
유형별 판별은 드라이버 안에서 끝나야 하므로 테스트도 드라이버 함수를 봅니다.
"""

import asyncpg

from connector.drivers.postgres import collect_error_of
from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode


def test_no_permission_is_permanent():
    """권한이 없는 것은 다시 해도 없습니다."""
    code = collect_error_of(asyncpg.InsufficientPrivilegeError("permission denied"))
    assert code is CollectErrorCode.SOURCE_UNREADABLE
    assert code not in RETRYABLE_ERROR_CODES


def test_too_many_connections_is_temporary():
    """다른 전송이 끝나면 자리가 납니다."""
    code = collect_error_of(asyncpg.TooManyConnectionsError("too many clients"))
    assert code is CollectErrorCode.SOURCE_BUSY
    assert code in RETRYABLE_ERROR_CODES


def test_a_refused_connection_is_temporary():
    assert collect_error_of(ConnectionRefusedError()) in RETRYABLE_ERROR_CODES


def test_an_unclassified_error_is_not_silently_a_success():
    assert collect_error_of(RuntimeError("뭔가 이상함")) is CollectErrorCode.UNKNOWN


def test_a_wrong_password_is_permanent():
    """probe 와 «같은» 판단입니다 — 비밀번호를 고쳐야 합니다.

    분류를 안 붙이면 이것이 unknown 으로 나가고, 화면은 원인 문장을 그대로
    보여줄 뿐 무엇을 고치라고 말하지 못합니다.
    """
    code = collect_error_of(asyncpg.InvalidPasswordError("password authentication failed"))
    assert code is CollectErrorCode.AUTH_FAILED
    assert code not in RETRYABLE_ERROR_CODES
