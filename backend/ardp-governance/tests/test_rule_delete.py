"""ACTIVE 삭제 거부, 참조 충돌, 근거 연쇄 삭제 조건을 확인한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import rules_repository as repo
from ardp_governance import rules_service
from ardp_governance.errors import DeletionConflict, NotFound
from psycopg.errors import ForeignKeyViolation


def _service(monkeypatch, *, deleted, current):
    """삭제 결과와 현재 행을 고정한 서비스를 만든다."""
    conn = Mock()

    @contextmanager
    def opened(_pool):
        yield conn

    monkeypatch.setattr(rules_service, "writing", opened)
    monkeypatch.setattr(rules_service.repo, "delete_rule", lambda *_: deleted)
    monkeypatch.setattr(rules_service.repo, "get_rule", lambda *_: current)
    return rules_service.RuleService(Mock())


def test_deletes_inactive_rule(monkeypatch):
    """비활성 규칙은 삭제된다."""
    _service(monkeypatch, deleted=True, current={"status": "INACTIVE"}).delete_rule(1)


def test_active_rule_is_a_conflict(monkeypatch):
    """ACTIVE 는 삭제 거부되고 비활성화를 안내한다."""
    subject = _service(monkeypatch, deleted=False, current={"status": "ACTIVE"})
    with pytest.raises(DeletionConflict) as failure:
        subject.delete_rule(1)

    assert "비활성화" in failure.value.detail
    assert failure.value.status == 409


def test_missing_rule_is_not_found(monkeypatch):
    """없는 규칙의 삭제는 409 가 아니라 404 다."""
    subject = _service(monkeypatch, deleted=False, current=None)
    with pytest.raises(NotFound):
        subject.delete_rule(1)


def test_reference_conflict_is_reported(monkeypatch):
    """다른 기록이 참조하면 409 로 옮긴다."""
    conn = Mock()

    @contextmanager
    def opened(_pool):
        yield conn

    def refuse(*_args):
        raise ForeignKeyViolation

    monkeypatch.setattr(rules_service, "writing", opened)
    monkeypatch.setattr(rules_service.repo, "delete_rule", refuse)

    with pytest.raises(DeletionConflict):
        rules_service.RuleService(Mock()).delete_rule(1)


def test_repository_enforces_not_active_in_the_statement():
    """삭제 정책이 DELETE 문 안에 있어 조회와 삭제 사이에 끼어들 틈이 없다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = None

    assert repo.delete_rule(conn, 1) is False

    sql, params = conn.execute.call_args.args
    assert "status <> 'ACTIVE'" in sql
    assert params == (1,)
