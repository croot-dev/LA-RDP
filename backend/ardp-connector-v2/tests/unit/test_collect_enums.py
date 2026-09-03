"""열거형과 분류 집합이 서로 어긋나지 않는지 봅니다."""

from connector.enums import (
    RETRYABLE_ERROR_CODES,
    TERMINAL_ITEM_STATUS,
    CollectErrorCode,
    ItemStatus,
)


def test_retryable_codes_are_real_codes():
    """오타로 만든 집합이 조용히 비어 있지 않게 합니다."""
    assert RETRYABLE_ERROR_CODES
    assert RETRYABLE_ERROR_CODES <= set(CollectErrorCode)


def test_permanent_codes_are_not_retried():
    """다시 해도 같은 결과인 것을 재시도 목록에 넣지 않습니다."""
    for code in (
        CollectErrorCode.AUTH_FAILED,
        CollectErrorCode.SOURCE_NOT_FOUND,
        CollectErrorCode.SOURCE_UNREADABLE,
        CollectErrorCode.STORAGE_FAILED,
        CollectErrorCode.CONNECTION_NOT_FOUND,
        CollectErrorCode.UNKNOWN,
    ):
        assert code not in RETRYABLE_ERROR_CODES


def test_terminal_statuses_do_not_include_queued_or_running():
    """대기와 진행 중을 종료로 다루면 보고가 두 번 나갑니다."""
    assert ItemStatus.QUEUED not in TERMINAL_ITEM_STATUS
    assert ItemStatus.RUNNING not in TERMINAL_ITEM_STATUS
    assert len(TERMINAL_ITEM_STATUS) == 2
