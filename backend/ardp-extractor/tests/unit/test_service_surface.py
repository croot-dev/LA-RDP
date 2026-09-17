"""HTTP 표면 — 202/400/404/429 와 콜백 규약 (component-surface.md §2~§4)."""

from __future__ import annotations

import json
import time
import urllib.error

from fastapi.testclient import TestClient
from src.extract import Job
from src.service import create_app, notify
from src.version import COMPONENT_VERSION


def body(pdf, tmp_path, **over):
    return {
        "input_uri": str(pdf),
        "output_uri": f"{tmp_path}/out/",
        "callback_url": "",
        "parameters": {},
        **over,
    }


def test_health_says_it_can_take_work(settings):
    with TestClient(create_app(settings)) as client:
        r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["component"] == "ardp-extractor"
    assert r.json()["component_version"] == COMPONENT_VERSION
    assert r.json()["runs"] == ["main"]


def test_execute_accepts_with_202_and_the_worker_writes_outputs(settings, pdf, tmp_path):
    with TestClient(create_app(settings)) as client:
        r = client.post("/main/execute", json=body(pdf, tmp_path, extra_field="무시"))
        assert r.status_code == 202
        assert r.json() == {"accepted": True, "component_version": COMPONENT_VERSION}
        target = tmp_path / "out" / "document.json"
        for _ in range(100):  # 워커가 뒤에서 처리한다 — 202 는 «받았다»일 뿐
            if target.is_file():
                break
            time.sleep(0.05)
    assert target.is_file()


def test_unknown_module_is_404(settings, pdf, tmp_path):
    with TestClient(create_app(settings)) as client:
        r = client.post("/parse/execute", json=body(pdf, tmp_path))
    assert r.status_code == 404 and r.json()["runs"] == ["main"]


def test_output_uri_must_be_a_prefix(settings, pdf, tmp_path):
    with TestClient(create_app(settings)) as client:
        r = client.post("/main/execute", json=body(pdf, tmp_path, output_uri=f"{tmp_path}/out"))
    assert r.status_code == 400


def test_local_paths_are_refused_unless_enabled(settings, pdf, tmp_path):
    strict = settings.model_copy(update={"extractor_allow_local_paths": False})
    with TestClient(create_app(strict)) as client:
        r = client.post("/main/execute", json=body(pdf, tmp_path))
    assert r.status_code == 400 and "s3://" in r.json()["error"]


def test_a_full_queue_is_429_not_a_failure(settings, pdf, tmp_path):
    app = create_app(settings)  # lifespan 을 돌리지 않는다 → 워커가 안 비운다
    client = TestClient(app)
    codes = [client.post("/main/execute", json=body(pdf, tmp_path)).status_code for _ in range(3)]
    assert codes == [202, 202, 429]
    assert client.get("/health").status_code == 503


def test_worker_turns_an_exception_into_a_failed_callback(settings, tmp_path):
    app = create_app(settings)
    result = app.state.worker.run(Job("main", str(tmp_path / "없다.pdf"), f"{tmp_path}/o/", "", {}))
    assert result["status"] == "FAILED" and result["output_uri"] is None
    msg = json.loads(result["status_msg"])
    assert msg["error_code"] == "input_not_found"
    assert msg["document_management"]["design_doc_id"] == "IF-EX-SPEC-001"


def test_callback_stops_on_4xx_and_retries_on_5xx(monkeypatch):
    calls: list[int] = []

    def fake(code):
        def urlopen(request, timeout):
            calls.append(code)
            raise urllib.error.HTTPError(request.full_url, code, "x", {}, None)

        return urlopen

    monkeypatch.setattr("urllib.request.urlopen", fake(422))
    assert notify("http://cb/callback/r", {"status": "COMPLETED"}, sleep=lambda _: None) is False
    assert calls == [422]

    calls.clear()
    monkeypatch.setattr("urllib.request.urlopen", fake(503))
    assert notify("http://cb/callback/r", {"status": "COMPLETED"}, sleep=lambda _: None) is False
    assert calls == [503, 503, 503, 503]


def test_openapi_json_is_the_design_spec_and_matches_the_routes(settings):
    """Swagger 탭(EX-IF-003)은 정의서 명세를 낸다 — 그리고 그 명세의 경로가 실제 라우트와 같다."""
    from pathlib import Path

    app = create_app(settings)
    with TestClient(app) as client:
        spec = client.get("/openapi.json").json()
    assert spec["openapi"] == "3.0.2"
    assert spec["paths"]["/{module}/execute"]["post"]["operationId"] == "executeModule"
    assert "callbacks" in spec["paths"]["/{module}/execute"]["post"]
    assert "DocumentManagement" in spec["components"]["schemas"]

    routes = {
        (route.path, method.lower())
        for route in app.routes
        if getattr(route, "include_in_schema", False)
        for method in route.methods
    }
    documented = {(p, m) for p, item in spec["paths"].items() for m in item if p != "/openapi.json"}
    assert documented == routes

    contracts = Path(__file__).resolve().parents[4] / "contracts" / "extractor-openapi.yaml"
    if contracts.is_file():  # 리포 안에서 돌 때만 — 두 벌이 같은가 (scripts/build_spec.py --check)
        import subprocess
        import sys

        script = Path(__file__).resolve().parents[2] / "scripts" / "build_spec.py"
        try:
            import yaml  # noqa: F401
        except ImportError:
            return
        assert subprocess.run([sys.executable, str(script), "--check"]).returncode == 0
