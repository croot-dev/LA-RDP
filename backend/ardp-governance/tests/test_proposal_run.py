"""제안 가져오기 실행 — 문서마다 candidates.json 을 등록하고 합계를 콜백으로 알린다.

DB 와 S3 없이 확인한다. 등록(`apply`)은 갈아 끼우고 저장소는 메모리다. 등록 자체의 규칙은
`test_proposal_import.py` 가 본다.
"""

from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any

import pytest
from ardp_governance.api import proposals_run as route
from ardp_governance.api.health import RUNS
from ardp_governance.proposal_import import ImportReport, Outcome
from ardp_governance.proposals import FORMAT

SEMANTIC = "s3://ardp/job/24/5/"
OUT = "s3://ardp/job/24/7/0193a5c1-0000-7000-8000-000000000002/"


class MemoryStorage:
    def __init__(self, objects: dict[str, bytes] | None = None) -> None:
        self.objects = dict(objects or {})

    def put(self, uri: str, data: bytes, content_type: str) -> None:
        self.objects[uri] = data

    def get(self, uri: str) -> bytes | None:
        return self.objects.get(uri)


class Pool:
    @contextmanager
    def connection(self):
        yield object()


def _batch(batch_id: str) -> bytes:
    return json.dumps(
        {"format": FORMAT, "batch_id": batch_id, "proposed_by": "ardp-domain-context 0.1.8"}
    ).encode()


def _report(batch_id: str, *outcomes: Outcome, applied: bool = True) -> ImportReport:
    return ImportReport(batch_id=batch_id, applied=applied, outcomes=list(outcomes))


def _send(monkeypatch, store: MemoryStorage, documents: list[dict[str, str]]) -> dict[str, Any]:
    sent: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(route, "_callback", lambda url, body: sent.append((url, body)))
    route._run(
        Pool(),
        store,
        route.ExecuteIn(
            input_uri=SEMANTIC,
            output_uri=OUT,
            callback_url="http://handler:3071/callback/x?t=1",
            parameters={"documents": documents},
        ),
    )
    ((_, body),) = sent
    return body


@pytest.fixture
def applied(monkeypatch) -> dict[str, ImportReport]:
    """batch_id 별로 돌려줄 결과. 등록을 부른 순서를 남긴다."""
    reports: dict[str, ImportReport] = {}

    def fake(conn: Any, batch: Any, *, actor: str, dry_run: bool) -> ImportReport:
        assert not dry_run and actor == "agent:ardp-domain-context 0.1.8"
        return reports[str(batch.batch_id)]

    monkeypatch.setattr(route, "apply", fake)
    return reports


def test_the_module_is_announced_on_health() -> None:
    assert route.MODULE in RUNS, "오케스트레이터는 /health 의 runs 에 없는 모듈로 보내지 않는다"


def _copy(doc: str) -> str:
    """오케스트레이터가 놓아 둔 묶음 사본 — 자기 run 폴더 안이다."""
    return f"{OUT}candidates/{doc}.json"


def test_created_candidates_are_counted_and_reported(monkeypatch, applied) -> None:
    a, b = "6f1c2a9e-0000-4000-8000-00000000000a", "6f1c2a9e-0000-4000-8000-00000000000b"
    applied[a] = _report(a, Outcome("term", "DEFENSE/t", "created", 1))
    applied[b] = _report(
        b, Outcome("term", "DEFENSE/t", "skipped", 1), Outcome("rule", "R", "created", 9)
    )
    store = MemoryStorage({_copy("d1"): _batch(a), _copy("d2"): _batch(b)})

    body = _send(
        monkeypatch,
        store,
        [{"document_id": "d1", "uri": _copy("d1")}, {"document_id": "d2", "uri": _copy("d2")}],
    )

    assert body["status"] == "COMPLETED"
    message = json.loads(body["status_msg"])
    assert message["created"] == 2 and message["skipped"] == 1 and message["documents"] == 2
    assert body["output_uri"] == OUT + route.REPORT
    report = json.loads(store.objects[OUT + route.REPORT])
    assert [d["result"] for d in report["documents"]] == ["applied", "applied"]


def test_no_documents_means_nothing_new(monkeypatch, applied) -> None:
    """제안을 낸 문서가 하나도 없으면 오케스트레이터는 빈 목록을 보낸다."""
    body = _send(monkeypatch, MemoryStorage(), [])

    assert body["status"] == "COMPLETED" and json.loads(body["status_msg"])["created"] == 0


def test_nothing_new_is_zero_created(monkeypatch, applied) -> None:
    a = "6f1c2a9e-0000-4000-8000-00000000000a"
    applied[a] = _report(a, Outcome("term", "DEFENSE/t", "skipped", 1))
    store = MemoryStorage({_copy("d1"): _batch(a)})

    body = _send(monkeypatch, store, [{"document_id": "d1", "uri": _copy("d1")}])

    assert body["status"] == "COMPLETED" and json.loads(body["status_msg"])["created"] == 0


def test_only_its_own_run_folder_is_read(monkeypatch, applied) -> None:
    """다른 컴포넌트의 경로는 읽지 않는다 — 거기 묶음이 있어도 거부한다."""
    a = "6f1c2a9e-0000-4000-8000-00000000000a"
    applied[a] = _report(a, Outcome("term", "DEFENSE/t", "created", 1))
    elsewhere = SEMANTIC + "r1/candidates.json"
    store = MemoryStorage({elsewhere: _batch(a)})

    body = _send(monkeypatch, store, [{"document_id": "d1", "uri": elsewhere}])

    assert body["status"] == "FAILED"
    assert json.loads(body["status_msg"])["created"] == 0
    report = json.loads(store.objects[OUT + route.REPORT])
    assert "폴더 밖" in report["documents"][0]["reason"]


def test_a_rejected_batch_fails_the_run_but_keeps_the_others(monkeypatch, applied) -> None:
    a, b = "6f1c2a9e-0000-4000-8000-00000000000a", "6f1c2a9e-0000-4000-8000-00000000000b"
    applied[a] = _report(a, Outcome("term", "DEFENSE/t", "created", 1))
    applied[b] = _report(b, Outcome("rule", "R", "rejected", reason="코드표에 없다"), applied=False)
    store = MemoryStorage(
        {_copy("d1"): _batch(a), _copy("d2"): _batch(b), _copy("d3"): b"{not json"}
    )

    body = _send(
        monkeypatch,
        store,
        [{"document_id": f"d{i}", "uri": _copy(f"d{i}")} for i in (1, 2, 3, 4)],
    )

    assert body["status"] == "FAILED"
    message = json.loads(body["status_msg"])
    assert message["created"] == 1, "다른 문서의 후보는 들어갔다"
    assert message["rejected"] == 3 and message["error_code"] == "proposals_rejected"
    report = json.loads(store.objects[OUT + route.REPORT])
    assert report["documents"][1]["rejected"][0]["reason"] == "코드표에 없다"
    assert report["documents"][3]["reason"] == "놓였다던 묶음이 없다"


def test_without_storage_the_run_fails(monkeypatch) -> None:
    sent: list[dict[str, Any]] = []
    monkeypatch.setattr(route, "_callback", lambda url, body: sent.append(body))

    route._run(
        Pool(),
        None,
        route.ExecuteIn(input_uri=SEMANTIC, output_uri=OUT, callback_url="http://h/cb"),
    )

    assert sent[0]["status"] == "FAILED"
    assert json.loads(sent[0]["status_msg"])["error_code"] == "storage_unconfigured"
