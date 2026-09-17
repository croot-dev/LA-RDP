"""서비스 표면 — interface.md §2.2 의 모양을 지키는가 (오케스트레이터 없이)"""

from __future__ import annotations

import json

from ardp_packager import service
from ardp_packager.settings import PackagerSettings
from ardp_packager.storage import Obj
from fastapi.testclient import TestClient


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def list(self, prefix):
        return [
            Obj(uri=u, name=u[len(prefix) :], size=len(b))
            for u, b in self.objects.items()
            if u.startswith(prefix)
        ]

    def get(self, uri):
        return self.objects[uri]

    def put(self, uri, data):
        self.objects[uri] = data


def _client(store):
    settings = PackagerSettings(
        orchestrator_callback_url="http://orchestrator.test:3071",
        s3_endpoint="http://s3.test",
        _env_file=None,
    )
    return TestClient(service.create_app(settings, storage=store))


def test_health_names_the_runs_it_opens() -> None:
    body = _client(FakeStorage()).get("/health").json()
    assert body["component"] == "ardp-packager" and body["runs"] == ["bundling", "publishing"]
    assert body["status"] == "ok" and body["component_version"]


def test_bundling_refuses_an_output_uri_that_is_not_a_run_prefix() -> None:
    r = _client(FakeStorage()).post(
        "/bundling/execute",
        json={
            "input_uri": "s3://ardp/job/1/",
            "output_uri": "s3://ardp/job/1/",
            "callback_url": "http://cb",
        },
    )
    assert r.status_code == 422 and r.json()["accepted"] is False


def test_publishing_leaves_a_pointer_and_calls_back(monkeypatch) -> None:
    store = FakeStorage()
    manifest = json.dumps({"pack_id": "pack-x"}).encode()
    store.put("s3://ardp/job/1/7/aaaa/manifest.json", manifest)
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(service, "_callback", lambda url, body: sent.append((url, body)))

    r = _client(store).post(
        "/publishing/execute",
        json={
            "input_uri": "s3://ardp/job/1/7/aaaa/manifest.json",
            "output_uri": "s3://ardp/job/1/7/bbbb/",
            "callback_url": "http://cb",
            "parameters": {"destination_connection_id": 5},
        },
    )
    assert r.status_code == 202 and r.json()["accepted"] is True
    ((url, body),) = sent
    assert url == "http://cb" and body["status"] == "COMPLETED"
    assert body["output_uri"] == "s3://ardp/job/1/7/bbbb/published.json"
    pointer = json.loads(store.get(body["output_uri"]))
    assert pointer["pack_id"] == "pack-x" and pointer["delivered"] is False, (
        "전송 안 했는데 «됐다»로 꾸몄다"
    )
    assert pointer["destination_connection_id"] == 5
