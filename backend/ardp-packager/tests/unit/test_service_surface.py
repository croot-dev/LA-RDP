"""서비스 API. interface.md §2.2 의 모양과, 요청 수락부터 결과 콜백까지를 확인한다.

콜백 «전송»의 재시도 규칙은 `test_callbacks.py` 에 있다.
"""

from __future__ import annotations

import io
import json
import tarfile

import httpx
from ardp_packager import service
from ardp_packager.settings import PackagerSettings
from fastapi.testclient import TestClient
from packager_rows import FakeFtp, FakeSource, chain, store_for

OUTPUT = "s3://ardp/job/81/7/7c1e9a02-0000-4000-8000-000000000000/"


def _client(store, source=None) -> TestClient:
    settings = PackagerSettings(
        pg_dsn="postgresql://u@db.test:5432/ardp", s3_endpoint="http://s3.test", _env_file=None
    )
    return TestClient(service.create_app(settings, storage=store, source=source or FakeSource([])))


def _execute(client: TestClient, path: str, **extra) -> httpx.Response:
    body = {
        "input_uri": "s3://ardp/job/81/",
        "output_uri": OUTPUT,
        "callback_url": "http://cb",
        **extra,
    }
    return client.post(path, json=body)


def _capture(monkeypatch) -> list[tuple[str, dict]]:
    sent: list[tuple[str, dict]] = []
    monkeypatch.setattr(service, "send_callback", lambda url, body: sent.append((url, body)))
    return sent


def test_health_names_the_runs_it_opens() -> None:
    body = _client(store_for([])).get("/health").json()

    assert body == {
        "status": "ok",
        "component": "ardp-packager",
        "component_version": "0.2.0",
        "runs": ["bundling", "publishing"],
    }


def test_bundling_refuses_an_output_uri_that_is_not_a_run_prefix() -> None:
    r = _execute(_client(store_for([])), "/bundling/execute", output_uri="s3://ardp/job/81/")

    assert r.status_code == 422 and r.json()["accepted"] is False


def test_bundling_seals_and_calls_back(monkeypatch) -> None:
    rows = chain(1)
    sent = _capture(monkeypatch)

    r = _execute(_client(store_for(rows), FakeSource(rows)), "/bundling/execute")

    assert r.status_code == 202 and r.json() == {"accepted": True, "component_version": "0.2.0"}
    ((url, body),) = sent
    assert url == "http://cb" and body["status"] == "COMPLETED"
    assert body["output_uri"] == OUTPUT + "81_20261013100000.tar.gz"
    assert body["component_version"] == "0.2.0"
    assert json.loads(body["status_msg"])["outputs"][0]["role"] == "primary"


def test_bundling_includes_raw_only_when_the_job_asks(monkeypatch) -> None:
    rows = chain(1)
    sent = _capture(monkeypatch)

    def raw_component(**extra):
        store = store_for(rows)
        _execute(_client(store, FakeSource(rows)), "/bundling/execute", **extra)
        assert sent.pop()[1]["status"] == "COMPLETED"
        pack = io.BytesIO(store.objects[OUTPUT + "81_20261013100000.tar.gz"])
        with tarfile.open(fileobj=pack, mode="r:gz") as tar:
            member = next(m for m in tar.getmembers() if m.name.endswith("/manifest.json"))
            return json.load(tar.extractfile(member))["components"]["raw"]

    assert raw_component() == "not_included"
    assert raw_component(parameters={"include_raw": "true"}) == "not_included"  # 불리언만 켠다
    assert raw_component(parameters={"include_raw": True}) == {"runs": 1, "files": 1}


def test_bundling_failure_is_reported(monkeypatch) -> None:
    rows = chain(1, semantic_status="FAILED")
    sent = _capture(monkeypatch)

    _execute(_client(store_for(rows), FakeSource(rows)), "/bundling/execute")

    ((_, body),) = sent
    assert body["status"] == "FAILED" and body["output_uri"] is None
    failure = json.loads(body["status_msg"])
    assert failure["error_code"] == "nothing_to_pack"
    assert "봉인 대상 문서 없음" in failure["error"]


def test_a_new_request_supersedes_the_running_seal(monkeypatch) -> None:
    rows = chain(1)
    sent = _capture(monkeypatch)
    run_id = OUTPUT.rstrip("/").rsplit("/", 1)[1]

    class LateSource(FakeSource):
        def runs(self, job_id):
            service._running[run_id].set()  # 봉인 도중 같은 run 의 새 시도가 들어왔다
            yield from self.rows

    _execute(_client(store_for(rows), LateSource(rows)), "/bundling/execute")

    assert sent == [], "대체된 봉인이 콜백을 보냈다"
    assert run_id not in service._running


def test_a_new_request_signals_the_previous_seal(monkeypatch) -> None:
    import threading

    rows = chain(1)
    _capture(monkeypatch)
    run_id = OUTPUT.rstrip("/").rsplit("/", 1)[1]
    previous = threading.Event()
    monkeypatch.setitem(service._running, run_id, previous)

    _execute(_client(store_for(rows), FakeSource(rows)), "/bundling/execute")

    assert previous.is_set()


def test_an_error_after_being_superseded_sends_no_callback(monkeypatch) -> None:
    rows = chain(1)
    sent = _capture(monkeypatch)
    run_id = OUTPUT.rstrip("/").rsplit("/", 1)[1]

    class LateSource(FakeSource):
        def runs(self, job_id):
            service._running[run_id].set()
            raise OSError("새 시도가 업로드를 정리했다")
            yield  # pragma: no cover

    _execute(_client(store_for(rows), LateSource(rows)), "/bundling/execute")

    assert sent == []


PACK = OUTPUT + "81_20261028093000.tar.gz"
PUBLISH_OUT = "s3://ardp/job/81/7/bbbbbbbb-0000-4000-8000-000000000000/"


def _publishing(monkeypatch, ftp: FakeFtp) -> tuple[list[tuple[str, dict]], object]:
    store = store_for([])
    store.put(PACK, b"pack")
    source = FakeSource(
        [], connections={12: ("ftp", {"host": "h", "base_path": "/in", "username": "u"}, "pw")}
    )
    sent = _capture(monkeypatch)
    monkeypatch.setattr(service, "_connect", ftp)
    r = _execute(
        _client(store, source),
        "/publishing/execute",
        input_uri=PACK,
        output_uri=PUBLISH_OUT,
        parameters={"job_connection_id": 12},
    )
    assert r.status_code == 202
    return sent, store


def test_publishing_delivers_and_calls_back(monkeypatch) -> None:
    ftp = FakeFtp()
    sent, store = _publishing(monkeypatch, ftp)

    ((_, body),) = sent
    assert body["status"] == "COMPLETED"
    assert body["output_uri"] == PUBLISH_OUT + "published.json"
    assert json.loads(store.objects[body["output_uri"]])["destination"].startswith("ftp://h:21/in/")
    assert set(ftp.files) == {
        "81_20261028093000.tar.gz",
        "81_20261028093000.tar.gz.sha256",
    }


def test_publishing_failure_is_reported(monkeypatch) -> None:
    from ardp_packager.publishing.ftp import DeliveryError

    sent, _ = _publishing(
        monkeypatch, FakeFtp(fail=DeliveryError("목적지 접속 실패: ftp://h:21/in"))
    )

    ((_, body),) = sent
    assert body["status"] == "FAILED" and body["output_uri"] is None
    assert json.loads(body["status_msg"]) == {
        "error_code": "delivery_failed",
        "error": "목적지 접속 실패: ftp://h:21/in",
    }


def test_failure_callback_never_carries_the_secret(monkeypatch) -> None:
    from ardp_packager.publishing.ftp import DeliveryError

    sent, _ = _publishing(monkeypatch, FakeFtp(fail=OSError("unexpected")))
    sent2, _ = _publishing(
        monkeypatch, FakeFtp(fail=DeliveryError("목적지 인증 실패: ftp://h:21/in"))
    )

    for _, body in sent + sent2:
        assert "pw" not in json.dumps(body)


def test_bundling_refusal_body_is_unchanged() -> None:
    r = _execute(_client(store_for([])), "/bundling/execute", output_uri="s3://ardp/job/81/")

    assert r.status_code == 422
    assert r.json() == {
        "accepted": False,
        "error": "output_uri 가 run 프리픽스 모양(s3://…/job/{job}/{component}/{run}/)이 아니다: "
        "'s3://ardp/job/81/'",
    }


def test_publishing_accepts_with_202_and_the_version(monkeypatch) -> None:
    _capture(monkeypatch)
    monkeypatch.setattr(service, "_connect", FakeFtp())

    r = _execute(_client(store_for([])), "/publishing/execute")

    assert r.status_code == 202
    assert r.json() == {"accepted": True, "component_version": "0.2.0"}


def test_an_older_attempt_leaves_the_newer_signal_in_place(monkeypatch) -> None:
    """이전 시도가 정리하며 새 시도의 중단 신호를 지우면 그다음 시도가 새 시도를 못 멈춘다."""
    import threading

    rows = chain(1)
    sent = _capture(monkeypatch)
    run_id = OUTPUT.rstrip("/").rsplit("/", 1)[1]
    newer = threading.Event()

    class LateSource(FakeSource):
        def runs(self, job_id):
            service._running[run_id].set()
            service._running[run_id] = newer  # 봉인 도중 새 시도가 자기 신호를 등록했다
            yield from self.rows

    try:
        _execute(_client(store_for(rows), LateSource(rows)), "/bundling/execute")

        assert sent == []
        assert service._running.get(run_id) is newer
        assert not newer.is_set()
    finally:
        service._running.pop(run_id, None)


def test_unexpected_seal_errors_report_seal_failed(monkeypatch) -> None:
    rows = chain(1)
    sent = _capture(monkeypatch)

    class BrokenSource(FakeSource):
        def runs(self, job_id):
            raise OSError("DB 끊김")
            yield  # pragma: no cover

    _execute(_client(store_for(rows), BrokenSource(rows)), "/bundling/execute")

    ((_, body),) = sent
    assert body == {
        "status": "FAILED",
        "status_msg": json.dumps(
            {"error_code": "seal_failed", "error": "봉인 실패: OSError: DB 끊김"},
            ensure_ascii=False,
        ),
        "output_uri": None,
        "component_version": "0.2.0",
    }


def test_unexpected_publish_errors_report_publish_failed(monkeypatch) -> None:
    sent, _ = _publishing(monkeypatch, FakeFtp(fail=OSError("unexpected")))

    ((_, body),) = sent
    assert json.loads(body["status_msg"]) == {
        "error_code": "publish_failed",
        "error": "발행 실패: OSError: unexpected",
    }
