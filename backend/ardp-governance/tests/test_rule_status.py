"""상태 전환표, 의견 필수 검증, 동일 상태 재요청을 확인한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import rules_service
from ardp_governance.errors import InvalidStatus, NotFound


def _service(monkeypatch, current_status, *, missing=False):
    """현재 상태가 `current_status` 인 규칙 하나를 가진 서비스를 만든다.

    Returns:
        서비스와 `set_rule_status` 의 대역.
    """
    conn = Mock()

    @contextmanager
    def opened(_pool):
        yield conn

    monkeypatch.setattr(rules_service, "reading", opened)
    monkeypatch.setattr(rules_service, "writing", opened)

    row = None if missing else {"rule_id": 1, "status": current_status, "rule_nm": "금액 형식"}
    monkeypatch.setattr(rules_service.repo, "get_rule", lambda *_: row)
    setter = Mock()
    monkeypatch.setattr(rules_service.repo, "set_rule_status", setter)
    return rules_service.RuleService(Mock()), setter


@pytest.mark.parametrize(
    ("current", "wanted"),
    [
        ("CANDIDATE", "ACTIVE"),
        ("CANDIDATE", "REJECTED"),
        ("ACTIVE", "INACTIVE"),
        ("INACTIVE", "ACTIVE"),
        ("REJECTED", "ACTIVE"),
    ],
)
def test_allowed_transitions(monkeypatch, current, wanted):
    """확정된 전환표의 다섯 경로가 모두 허용된다."""
    subject, setter = _service(monkeypatch, current)
    subject.change_status(1, wanted, "검토함")

    assert setter.call_args.args[1:] == (1, wanted, "검토함")


@pytest.mark.parametrize(
    ("current", "wanted"),
    [
        ("ACTIVE", "REJECTED"),
        ("ACTIVE", "CANDIDATE"),
        ("INACTIVE", "REJECTED"),
        ("REJECTED", "INACTIVE"),
        ("CANDIDATE", "INACTIVE"),
    ],
)
def test_rejected_transitions(monkeypatch, current, wanted):
    """전환표에 없는 경로는 거부되고 상태를 쓰지 않는다."""
    subject, setter = _service(monkeypatch, current)
    with pytest.raises(InvalidStatus):
        subject.change_status(1, wanted, "의견")

    setter.assert_not_called()


def test_no_user_path_back_to_candidate():
    """어느 상태에서도 사용자 동작으로 CANDIDATE 로 돌아가지 않는다."""
    for allowed in rules_service.ALLOWED_TRANSITIONS.values():
        assert "CANDIDATE" not in allowed


@pytest.mark.parametrize("wanted", ["REJECTED", "INACTIVE"])
@pytest.mark.parametrize("comment", [None, "", "   ", "\n\t"])
def test_comment_required_for_reject_and_deactivate(monkeypatch, wanted, comment):
    """반려·비활성화는 공백만 있는 의견도 거부한다."""
    current = "CANDIDATE" if wanted == "REJECTED" else "ACTIVE"
    subject, setter = _service(monkeypatch, current)
    with pytest.raises(InvalidStatus):
        subject.change_status(1, wanted, comment)

    setter.assert_not_called()


def test_comment_optional_for_approval(monkeypatch):
    """승인·활성화·재승인은 의견 없이도 통과하고 빈 의견은 NULL 로 남는다."""
    subject, setter = _service(monkeypatch, "CANDIDATE")
    subject.change_status(1, "ACTIVE", None)

    assert setter.call_args.args[3] is None


def test_comment_is_trimmed(monkeypatch):
    """의견의 앞뒤 공백은 저장 전에 제거된다."""
    subject, setter = _service(monkeypatch, "ACTIVE")
    subject.change_status(1, "INACTIVE", "  오탐이 잦음  ")

    assert setter.call_args.args[3] == "오탐이 잦음"


def test_same_status_is_a_no_op(monkeypatch):
    """같은 상태 재요청은 검토 시각을 갱신하지 않는다."""
    subject, setter = _service(monkeypatch, "ACTIVE")
    result = subject.change_status(1, "ACTIVE", None)

    setter.assert_not_called()
    assert result["status"] == "ACTIVE"


def test_same_status_still_requires_comment(monkeypatch):
    """동일 상태 재요청에서도 반려·비활성화의 의견 검증은 유지된다."""
    subject, setter = _service(monkeypatch, "INACTIVE")
    with pytest.raises(InvalidStatus):
        subject.change_status(1, "INACTIVE", "  ")

    setter.assert_not_called()


def test_unknown_status_rejected(monkeypatch):
    """상태 어휘 밖의 값은 현재 상태를 읽기 전에 걸린다."""
    subject, setter = _service(monkeypatch, "CANDIDATE")
    with pytest.raises(InvalidStatus):
        subject.change_status(1, "APPROVED", "의견")

    setter.assert_not_called()


def test_missing_rule_is_not_found(monkeypatch):
    """없는 규칙의 상태 전환은 404 로 이어진다."""
    subject, _ = _service(monkeypatch, "CANDIDATE", missing=True)
    with pytest.raises(NotFound):
        subject.change_status(1, "ACTIVE", None)


@pytest.mark.parametrize("evidence_failure", [True, False])
def test_deferred_failure_on_transaction_exit(monkeypatch, evidence_failure):
    """Map only the evidence trigger failure, including failures at commit."""
    from psycopg.errors import RaiseException

    class TriggerFailure(RaiseException):
        @property
        def diag(self):
            return Mock(
                context=(
                    "PL/pgSQL function ardp.agent_needs_evidence() line 15 at RAISE"
                    if evidence_failure
                    else "PL/pgSQL function unrelated() at RAISE"
                )
            )

    subject, setter = _service(monkeypatch, "CANDIDATE")

    @contextmanager
    def failing_commit(_pool):
        yield Mock()
        raise TriggerFailure("constraint failure")

    monkeypatch.setattr(rules_service, "writing", failing_commit)
    with pytest.raises(InvalidStatus if evidence_failure else TriggerFailure):
        subject.change_status(1, "ACTIVE", None)
    setter.assert_called_once()
