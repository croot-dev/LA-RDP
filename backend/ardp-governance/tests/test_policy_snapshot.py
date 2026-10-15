"""판 스냅샷 — 받은 output_uri 밑에 gov.json 을 쓰고 콜백으로 「여기에 썼다」를 알린다.

DB 와 S3 없이 확인한다. 판 문서는 `export` 를 갈아 끼워 주고, 저장소는 메모리다.
"""

from __future__ import annotations

import json
from typing import Any

import pytest
from ardp_governance import snapshot
from ardp_governance.api import snapshot as route
from ardp_governance.policy_export import PolicyNotFound
from ardp_governance.snapshot import FILENAME, SnapshotRefused, take

OUT = "s3://ardp/job/24/7/0193a5c1-0000-7000-8000-000000000001/"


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


def test_health_says_which_module_it_opens() -> None:
    from ardp_governance.api.health import health

    assert health().runs == ["policy_snapshot"]
