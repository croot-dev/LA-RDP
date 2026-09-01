"""`ardp-extractor` 계약 — `EX-IF-001` · `EX-IF-002`

`contracts/interface.md` §2.1 · §2.2 가 정본. 이 파일은 그것을 파이썬으로
옮긴 것. 어긋나면 문서가 옳다.

── 파싱 없이 검사하는 이유 ─────────────────────────────────────────
- 여기서 보는 것은 **표면의 약속** — 202 즉시 반환, 큐가 차면 429,
  모르는 모듈은 404, 콜백에 무엇을 싣나
- 모델을 로딩하면 검사 1회에 몇 초 → 아무도 안 돌림
- 실제 파싱은 `python -m pipeline.service demo` 담당

── 이 폴더에 있는 이유 ─────────────────────────────────────────────
루트 `tests/unit/` 에 두면 루트 `.venv` 가 onnxruntime · opencv 를 갖게 됨.
이 컨테이너는 워크스페이스 밖.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from fastapi.testclient import TestClient  # noqa: E402

from pipeline.service import callback  # noqa: E402
from pipeline.service.app import create_app  # noqa: E402
from pipeline.service.runner import Full, Job  # noqa: E402
from pipeline.service.settings import ServiceSettings  # noqa: E402

FILER = "http://seaweedfs:8888/buckets/ardp"
#: 경로가 곧 관리 ID 3개 — /{job_id}/{component_id}/{run_id}/ (interface.md §1).
BODY = {
    "input_uri": f"{FILER}/job/12/ardp-connector/018f-a/a.pdf",
    "output_uri": f"{FILER}/job/12/ardp-extractor/018f-b/",
    #: 토큰 세그먼트 없음 — 콜백은 POST /callback/{run_id} 하나 (§2.2).
    "callback_url": "http://orchestrator:3071/callback/018f-b",
}
#: 우리가 «여는» 모듈. 이 이름으로만 부를 수 있다.
MAIN = "/main/execute"


class SpyRunner:
    """`Runner` 의 «규약»만 흉내. 모델도 스레드도 없음."""

    def __init__(self, *, full: bool = False) -> None:
        self.jobs: list[Job] = []
        self._full = full

    def submit(self, job: Job) -> None:
        if self._full:
            raise Full("큐가 찼다")
        self.jobs.append(job)

    def start(self) -> None: ...

    def stop(self) -> None: ...

    @property
    def depth(self) -> int:
        return len(self.jobs)

    @property
    def accepting(self) -> bool:
        return True


@pytest.fixture
def client(monkeypatch):
    def make(runner: SpyRunner) -> TestClient:
        monkeypatch.setattr("pipeline.service.app.Runner", lambda **_: runner)
        return TestClient(create_app(ServiceSettings()))

    return make


# ── EX-IF-001 · GET /health ─────────────────────────────────────────


def test_ex_if_001_health_answers_whether_it_can_receive(client) -> None:
    """「받을 수 있는가」에 답함 — 「잘 지내는가」가 아님."""
    response = client(SpyRunner()).get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["component"] == "ardp-extractor"
    #: 계보의 협상 조건은 콜백에 실리지만, `/health` 도 같은 값을 말해야
    #: 「지금 떠 있는 것이 어느 판인가」를 배포 «전»에 확인 가능.
    assert body["component_version"]


def test_ex_if_001_health_lists_the_modules_it_opens(client) -> None:
    """`runs` — 이 컴포넌트가 여는 모듈 목록.

    계약에 없는 «선택» 필드지만, 부르는 쪽이 「내 표가 가리키는 모듈을
    이 컴포넌트가 실제로 여는가」를 배포 «전»에 확인하는 유일한 수단.
    없으면 그 사실이 배포 후 404 의 물결로만 드러난다.
    """
    body = client(SpyRunner()).get("/health").json()

    assert body["runs"], "여는 모듈이 하나도 없다 — 부를 수 있는 것이 없다는 뜻이다"
    assert "main" in body["runs"]


# ── EX-IF-002 · POST /{run}/execute ─────────────────────────────────


def test_ex_if_002_execute_accepts_without_waiting(client) -> None:
    """202 는 「받았다」이지 「됐다」가 아님.

    여기서 기다리면 부르는 쪽 실행 슬롯이 1분~1시간 묶임.
    """
    runner = SpyRunner()
    response = client(runner).post(MAIN, json=BODY)

    assert response.status_code == 202
    assert response.json()["accepted"] is True
    assert response.json()["component_version"]
    assert len(runner.jobs) == 1
    assert runner.jobs[0].callback_url == BODY["callback_url"]
    #: 어느 모듈로 온 요청인지 워커까지 전달돼야 한다.
    assert runner.jobs[0].run == "main"


def test_ex_if_002_an_unknown_module_is_a_404(client) -> None:
    """등록 안 된 모듈은 404.

    조용히 `main` 으로 돌려 주면 부르는 쪽은 「됐다」를 받고
    엉뚱한 산출물을 다음 단계 입력으로 쓴다 — 아무도 모르는 실패.
    """
    runner = SpyRunner()
    response = client(runner).post("/ocr/execute", json=BODY)

    assert response.status_code == 404
    assert response.json()["runs"] == ["main"], "여는 모듈을 안 알려 주면 고칠 수가 없다"
    assert not runner.jobs, "거절했는데 큐에 넣었다"


def test_ex_if_002_the_old_pathless_route_is_gone(client) -> None:
    """`POST /execute` 는 더 이상 라우트가 아니다 (§2.2).

    남겨 두면 두 주소가 다 돌고, 어느 쪽이 계약인지 실행해 봐야 알게 된다.
    """
    response = client(SpyRunner()).post("/execute", json=BODY)
    assert response.status_code == 404


def test_ex_if_002_a_full_queue_answers_429_not_500(client) -> None:
    """백프레셔는 실패가 아님.

    부르는 쪽은 429 를 재시도 횟수에 안 셈. 500 으로 답하면 그 배치가
    3번 만에 영구 격리 — 우리가 잠깐 바빴다는 이유로.
    """
    response = client(SpyRunner(full=True)).post(MAIN, json=BODY)

    assert response.status_code == 429
    assert response.headers["Retry-After"]


def test_ex_if_002_an_s3_uri_is_refused(client) -> None:
    """`s3://` 를 받지 않음.

    받기 시작하면 SDK 와 «버킷 전부를 여는» 자격증명이 필요해짐.
    계약이 조용히 넓어지는 것을 여기서 차단.
    """
    response = client(SpyRunner()).post(
        MAIN, json={**BODY, "input_uri": "s3://ardp/job/12/ardp-connector/018f-a/a.pdf"}
    )
    assert response.status_code == 400


def test_ex_if_002_an_output_that_is_not_a_prefix_is_refused(client) -> None:
    """산출물은 여러 장. 파일 1개로 오해하면 한 장만 남음."""
    response = client(SpyRunner()).post(
        MAIN, json={**BODY, "output_uri": f"{FILER}/job/12/ardp-extractor/018f-b"}
    )
    assert response.status_code == 400


def test_ex_if_002_unknown_fields_do_not_break_us(client) -> None:
    """부르는 쪽이 필드를 늘렸다고 422 를 내면 그쪽 배포가 우리에게 막힘."""
    response = client(SpyRunner()).post(MAIN, json={**BODY, "run_type": "1-file"})
    assert response.status_code == 202


# ── 콜백 — 우리가 «부르는» 쪽 ───────────────────────────────────────


class FakePost:
    def __init__(self, *codes: int) -> None:
        self.codes = list(codes)
        self.sent: list[dict] = []

    def __call__(self, url, json, timeout):  # noqa: A002
        self.sent.append(json)
        code = self.codes.pop(0) if self.codes else 200

        class Response:
            status_code = code
            text = ""
            is_success = 200 <= code < 300

        return Response()


def test_ex_if_002_the_callback_carries_the_versions(monkeypatch) -> None:
    """`component_version` 이 협상 조건 — 없으면 계보가 사후 추정이 됨."""
    post = FakePost(200)
    monkeypatch.setattr(callback.httpx, "post", post)

    assert callback.notify(
        "http://x/cb", status=callback.COMPLETED, output_uri="s3://a/b.json"
    )
    sent = post.sent[0]
    assert sent["status"] == "COMPLETED"
    assert sent["component_version"] and sent["model_version"]
    assert sent["output_uri"] == "s3://a/b.json"


def test_ex_if_002_a_4xx_callback_is_not_retried(monkeypatch) -> None:
    """4xx 면 멈춤. 부르는 쪽이 이미 그 run 을 닫았다는 뜻."""
    post = FakePost(409, 200)
    monkeypatch.setattr(callback.httpx, "post", post)

    assert (
        callback.notify("http://x/cb", status=callback.COMPLETED, output_uri="s3://a/b.json")
        is False
    )
    assert len(post.sent) == 1, "4xx 를 받고도 다시 보냈다"


def test_ex_if_002_a_5xx_callback_is_retried_then_given_up(monkeypatch) -> None:
    """5xx 는 「잠깐」 — 3번까지. 그 뒤는 저쪽 타임아웃 스윕의 몫."""
    post = FakePost(500, 500, 500, 500)
    monkeypatch.setattr(callback.httpx, "post", post)

    assert (
        callback.notify(
            "http://x/cb",
            status=callback.COMPLETED,
            output_uri="s3://a/b.json",
            sleep=lambda _: None,
        )
        is False
    )
    assert len(post.sent) == 1 + len(callback.BACKOFF)


def test_ex_if_002_a_failure_is_reported_not_swallowed(monkeypatch) -> None:
    """조용히 죽지 않음. 안 알리면 그 작업은 저쪽 타임아웃까지 매달림."""
    post = FakePost(200)
    monkeypatch.setattr(callback.httpx, "post", post)

    callback.notify("http://x/cb", status=callback.FAILED, status_msg="237장 중 200장")
    assert post.sent[0]["status"] == "FAILED"
    assert post.sent[0]["status_msg"] == "237장 중 200장"
