"""판 스냅샷 — 지금의 기준을 봉인하고 받은 output_uri 밑에 gov.json 을 쓴 뒤 콜백으로 알린다.

DB 와 S3 없이 확인한다. 판 문서는 `export` 를, 봉인은 `seal` 을 갈아 끼우고 저장소는 메모리다.
봉인 자체(SQL 호출 · 거절)는 가짜 커넥션으로 본다.
"""

from __future__ import annotations

import json
from typing import Any

import psycopg
import pytest
from ardp_governance import snapshot
from ardp_governance.api import snapshot as route
from ardp_governance.policy_export import PolicyNotFound
from ardp_governance.snapshot import FILENAME, SEAL_NOTE, SnapshotRefused, seal, take

OUT = "s3://ardp/job/24/7/0193a5c1-0000-7000-8000-000000000001/"


@pytest.fixture(autouse=True)
def sealed(monkeypatch) -> list[str]:
    """판을 지정하지 않은 요청은 먼저 봉인한다. 누가 봉인했는지를 남긴다."""
    calls: list[str] = []

    def fake(conn: Any, *, actor: str) -> str:
        calls.append(actor)
        return "gov-2026-10-12.2"

    monkeypatch.setattr(snapshot, "seal", fake)
    return calls


class MemoryStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, uri: str, data: bytes, content_type: str) -> None:
        self.objects[uri] = data


def _document(verified: bool = True) -> dict[str, Any]:
    return {
        "format": "ardp.governance.policy/1",
        "policy_version": "gov-2026-10-12.2",
        "digest": {"algorithm": "md5", "value": "d" * 32, "verified": verified},
        "counts": {"terms": 13, "rules": 4, "expressions": 54},
        "terms": [],
        "rules": [],
        "expressions": [],
    }


def _export(document: dict[str, Any] | Exception):
    def fake(conn: Any, version: str | None) -> dict[str, Any]:
        if isinstance(document, Exception):
            raise document
        return document

    return fake


def test_the_snapshot_lands_under_the_given_prefix(monkeypatch) -> None:
    monkeypatch.setattr(snapshot, "export", _export(_document()))
    store = MemoryStorage()

    written, info = take(None, store, output_uri=OUT, version=None, tool="ardp-governance/test")

    assert written.uri == OUT + FILENAME
    assert json.loads(store.objects[written.uri])["policy_version"] == "gov-2026-10-12.2"
    assert info["outputs"][0]["uri"] == written.uri and info["outputs"][0]["role"] == "primary"
    assert info["outputs"][0]["sha256"] == written.sha256
    assert info["policy_version"] == "gov-2026-10-12.2"


def test_an_unverified_seal_is_not_written(monkeypatch) -> None:
    monkeypatch.setattr(snapshot, "export", _export(_document(verified=False)))
    store = MemoryStorage()

    with pytest.raises(SnapshotRefused) as refused:
        take(None, store, output_uri=OUT, version=None, tool="t")

    assert refused.value.error_code == "policy_digest_unverified"
    assert store.objects == {}


def test_no_sealed_policy_is_a_refusal(monkeypatch) -> None:
    monkeypatch.setattr(snapshot, "export", _export(PolicyNotFound("봉인된 판이 없다")))

    with pytest.raises(SnapshotRefused) as refused:
        take(None, MemoryStorage(), output_uri=OUT, version=None, tool="t")

    assert refused.value.error_code == "policy_not_found"


def test_without_a_version_the_current_criteria_are_sealed_first(monkeypatch, sealed) -> None:
    asked: list[str | None] = []

    def export(conn: Any, version: str | None) -> dict[str, Any]:
        asked.append(version)
        return _document()

    monkeypatch.setattr(snapshot, "export", export)

    take(None, MemoryStorage(), output_uri=OUT, version=None, tool="ardp-governance/0.1.0")

    assert sealed == ["ardp-governance/0.1.0"], "행위자는 스냅샷을 만든 도구다"
    assert asked == ["gov-2026-10-12.2"], "봉인한 바로 그 판을 내보낸다"


def test_a_given_version_is_used_as_is_without_sealing(monkeypatch, sealed) -> None:
    asked: list[str | None] = []

    def export(conn: Any, version: str | None) -> dict[str, Any]:
        asked.append(version)
        return _document()

    monkeypatch.setattr(snapshot, "export", export)

    take(None, MemoryStorage(), output_uri=OUT, version="gov-2026-10-01.1", tool="t")

    assert sealed == [] and asked == ["gov-2026-10-01.1"]


class _Conn:
    """`seal` 이 부르는 SQL 만 흉내. `seal_policy` 의 결과나 예외를 정해 준다."""

    def __init__(self, result: str | Exception) -> None:
        self.result = result
        self.sql: list[tuple[str, tuple]] = []
        self.committed = self.rolled_back = False

    def execute(self, sql: str, params: tuple = ()):
        self.sql.append((sql, params))
        if "seal_policy" in sql and isinstance(self.result, Exception):
            raise self.result
        return self

    def fetchone(self) -> dict[str, str]:
        return {"version": self.result}

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True


def test_seal_calls_the_sql_function_with_the_actor_and_commits() -> None:
    conn = _Conn("gov-2026-10-15.1")

    assert seal(conn, actor="ardp-governance/0.1.0") == "gov-2026-10-15.1"

    (actor_sql, actor), (seal_sql, note) = conn.sql
    assert "ardp.actor" in actor_sql and actor == ("ardp-governance/0.1.0",)
    assert "ardp.seal_policy" in seal_sql and note == (SEAL_NOTE,)
    assert conn.committed


def test_nothing_to_seal_is_a_refusal() -> None:
    conn = _Conn(psycopg.errors.RaiseException("판정에 쓸 기준이 하나도 없다"))

    with pytest.raises(SnapshotRefused) as refused:
        seal(conn, actor="t")

    assert refused.value.error_code == "policy_not_sealable"
    assert conn.rolled_back and not conn.committed


class _Pool:
    """`pool.connection()` 만 흉내. 연결은 쓰지 않는다 (`export` 를 갈아 끼웠다)."""

    def connection(self):
        from contextlib import nullcontext

        return nullcontext(None)


def test_execute_answers_202_and_calls_back_with_the_written_uri(monkeypatch) -> None:
    monkeypatch.setattr(snapshot, "export", _export(_document()))
    sent: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(route, "_callback", lambda url, body: sent.append((url, body)))
    store = MemoryStorage()

    route._run(
        _Pool(),
        store,
        route.ExecuteIn(
            input_uri="s3://ardp/job/24/", output_uri=OUT, callback_url="http://cb/x", parameters={}
        ),
    )

    ((url, body),) = sent
    assert url == "http://cb/x"
    assert body["status"] == "COMPLETED"
    assert body["output_uri"] == OUT + FILENAME
    assert json.loads(body["status_msg"])["policy_version"] == "gov-2026-10-12.2"


def test_a_refusal_is_called_back_as_failed(monkeypatch) -> None:
    monkeypatch.setattr(snapshot, "export", _export(PolicyNotFound("없다")))
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(route, "_callback", lambda url, body: sent.append(body))

    route._run(
        _Pool(),
        MemoryStorage(),
        route.ExecuteIn(input_uri="s3://ardp/job/24/", output_uri=OUT, callback_url="http://cb"),
    )

    (body,) = sent
    assert body["status"] == "FAILED" and body["output_uri"] is None
    assert json.loads(body["status_msg"])["error_code"] == "policy_not_found"


def test_health_says_which_modules_it_opens() -> None:
    from ardp_governance.api.health import health

    assert health().runs == ["policy_snapshot", "proposal_import"]
