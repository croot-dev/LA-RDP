"""ACTIVE 용어의 삭제 거부와 부재·참조 충돌의 구분을 확인한다."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance import repository as repo
from ardp_governance import service
from ardp_governance.errors import DeletionConflict, NotFound
from psycopg.errors import ForeignKeyViolation


def _service(monkeypatch, *, deleted, current):
    """삭제 결과와 현재 행을 고정한 서비스를 만든다."""
    conn = Mock()

    @contextmanager
    def opened(_pool):
        yield conn

    monkeypatch.setattr(service, "writing", opened)
    monkeypatch.setattr(service.repo, "delete_term", lambda *_: deleted)
    monkeypatch.setattr(service.repo, "get_term", lambda *_: current)
    return service.TermService(Mock())


def test_deletes_inactive_term(monkeypatch):
    """비활성 용어는 삭제된다."""
    _service(monkeypatch, deleted=True, current={"status": "INACTIVE"}).delete_term(1)


def test_active_term_is_a_conflict(monkeypatch):
    """ACTIVE 는 삭제 거부되고 비활성화를 안내한다."""
    subject = _service(monkeypatch, deleted=False, current={"status": "ACTIVE"})
    with pytest.raises(DeletionConflict) as failure:
        subject.delete_term(1)

    assert "비활성화" in failure.value.detail
    assert failure.value.status == 409


def test_missing_term_is_not_found(monkeypatch):
    """없는 용어의 삭제는 409 가 아니라 404 다."""
    subject = _service(monkeypatch, deleted=False, current=None)
    with pytest.raises(NotFound):
        subject.delete_term(1)


def test_reference_conflict_is_reported(monkeypatch):
    """다른 용어나 규칙이 참조하면 409 로 옮긴다."""
    conn = Mock()

    @contextmanager
    def opened(_pool):
        yield conn

    def refuse(*_args):
        raise ForeignKeyViolation

    monkeypatch.setattr(service, "writing", opened)
    monkeypatch.setattr(service.repo, "delete_term", refuse)

    with pytest.raises(DeletionConflict) as failure:
        service.TermService(Mock()).delete_term(1)

    assert "참조" in failure.value.detail


def test_repository_enforces_not_active_in_the_statement():
    """삭제 정책이 DELETE 문 안에 있어 조회와 삭제 사이에 끼어들 틈이 없다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = None

    assert repo.delete_term(conn, 1) is False

    sql, params = conn.execute.call_args.args
    assert "status <> 'ACTIVE'" in sql
    assert params == (1,)


def test_expression_delete_is_unaffected():
    """표현 삭제에는 상태 조건이 없다. 용어와 달리 판정 기록이 가리키지 않는다."""
    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"expression_id": 3}

    assert repo.delete_expression(conn, 3) is True

    sql, _ = conn.execute.call_args.args
    assert "status" not in sql
