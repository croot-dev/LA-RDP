"""작업 1건을 처리하는 자리 — 받아오기 → 처리 → 올리기 → 알리기

- 파이프라인 본체(`pipeline.pipeline.DocumentPipeline`)를 **그대로** 호출
- `src/pipeline/**` 는 받은 것이라 한 줄도 안 고침
- 어느 모듈을 돌릴지는 `MODULES` 가 정함 (`POST /{run}/execute` 의 `{run}`)

── 큐가 있는 이유 ──────────────────────────────────────────────────
- `POST /{run}/execute` 는 **즉시** 202 를 줘야 함
- 그러려면 실제 처리는 다른 자리에서 돌아야 하고, 그 자리가 무한히 늘면 안 됨
- 100건을 한꺼번에 받으면 100개가 동시에 CPU 를 다투고 전부 느려짐

**큐가 차면 429.** 「받았다」고 답해 놓고 몇 시간 뒤 시작하는 것보다
「지금은 보내지 마라」가 정직하고, 부르는 쪽도 그걸 실패로 안 셈.
"""

from __future__ import annotations

import logging
import queue
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

from ..config import PipelineConfig
from ..pipeline import DocumentPipeline
from . import callback, storage
from .version import MODEL_VERSION

log = logging.getLogger("pipeline.service.runner")

#: 콜백이 돌려주는 «대표 산출물». 나머지 장은 같은 프리픽스 밑에 있고
#: 그 위치는 부르는 쪽이 정해 줬으므로 목록을 실어 보낼 이유 없음.
REPRESENTATIVE = "document.json"

#: **이 컴포넌트가 외부 호출용으로 «여는» 모듈** — `POST /{run}/execute` 의 경로.
#:
#: 지금은 `main` 하나. 본체(`src/pipeline/**`)에 모듈별 진입점이 없고,
#: 본체는 받은 것이라 한 줄도 안 고치기 때문 —
#: 그 사실은 `docs/components/ardp-extractor/result.md` 「어긋남」에 적어 뒀다.
#:
#: 값은 `/health` 의 `runs` 로도 나감. 부르는 쪽이 「내 표가 가리키는 모듈을
#: 이 컴포넌트가 실제로 여는가」를 배포 «전»에 확인할 수 있게 하는 자리다.
MODULES: dict[str, str] = {
    "main": "원본 → 구조 → 청크 → export 전체 (DocumentPipeline.parse)",
}


@dataclass(frozen=True, slots=True)
class Job:
    """`POST /{run}/execute` 1건.

    - **`job_id` 도 `run_id` 도 없음.** 부르는 쪽 사정이고, 우리 신원은 `callback_url` 이 담당
    - `run` 은 «어느 모듈을 돌릴지». 부르는 쪽의 실행 어휘가 아니라 우리 모듈 이름
    """

    run: str
    input_uri: str
    output_uri: str
    callback_url: str
    parameters: dict


class Full(RuntimeError):
    """큐가 참 — **429. 실패 아님.**"""


class Runner:
    """일감을 받아 워커에게 넘김.

    스레드를 쓰는 이유 — 파싱은 CPU 를 오래 쓰는 «동기» 작업.
    이벤트 루프에서 직접 돌리면 그동안 `/health` 조차 안 나가고,
    부르는 쪽에는 「죽은 것」으로 보임.
    """

    def __init__(self, *, concurrency: int, queue_max: int) -> None:
        self._queue: queue.Queue[Job | None] = queue.Queue(maxsize=queue_max)
        self._workers: list[threading.Thread] = []
        self._concurrency = concurrency
        #: 파이프라인은 «한 번만» 생성 — 모델 로딩이 비쌈.
        self._pipeline: DocumentPipeline | None = None
        self._lock = threading.Lock()

    # ── 표면이 부르는 것 ─────────────────────────────────────────────

    def submit(self, job: Job) -> None:
        try:
            self._queue.put_nowait(job)
        except queue.Full as exc:
            raise Full("큐가 찼다") from exc

    @property
    def depth(self) -> int:
        return self._queue.qsize()

    @property
    def accepting(self) -> bool:
        return bool(self._workers)

    def start(self) -> None:
        for i in range(self._concurrency):
            thread = threading.Thread(target=self._loop, name=f"extract-{i}", daemon=True)
            thread.start()
            self._workers.append(thread)

    def stop(self) -> None:
        """진행 중인 것은 끝냄. 끊으면 부르는 쪽에서 연결 거부와 구분 불가."""
        for _ in self._workers:
            self._queue.put(None)
        for thread in self._workers:
            thread.join(timeout=60)
        self._workers.clear()

    # ── 워커 ─────────────────────────────────────────────────────────

    def _loop(self) -> None:
        while True:
            job = self._queue.get()
            if job is None:
                return
            try:
                self._run(job)
            except Exception:  # noqa: BLE001 — 1건이 워커를 죽이지 않는다
                log.exception("작업 처리가 깨졌다")
            finally:
                self._queue.task_done()

    def _run(self, job: Job) -> None:
        workspace = Path(tempfile.mkdtemp(prefix="ardp-extract-"))
        try:
            source = storage.fetch(job.input_uri, workspace)
            out = self._module(job.run)(self, source, workspace / "out", job.parameters)
            storage.put_dir(job.output_uri, out)
            base = job.output_uri if job.output_uri.endswith("/") else job.output_uri + "/"
            callback.notify(
                job.callback_url,
                status=callback.COMPLETED,
                output_uri=base + REPRESENTATIVE,
                #: 성공의 `status_msg` 는 계보 단서 — 어느 모델 판이 이 결과를 냈나.
                status_msg=f"model={MODEL_VERSION}",
            )
        except Exception as exc:  # noqa: BLE001
            #: **조용히 죽지 않음.** 여기서 안 알리면 그 작업은 저쪽
            #: 타임아웃(기본 120분)까지 매달림.
            log.exception("작업 실패: %s", job.input_uri)
            callback.notify(
                job.callback_url,
                status=callback.FAILED,
                status_msg=f"{type(exc).__name__}: {exc}",
            )
        finally:
            storage.clear(workspace)

    @staticmethod
    def _module(run: str):
        """모듈 이름 → 실제로 부를 함수.

        `app.py` 가 이미 `MODULES` 로 거르지만 여기서 한 번 더 본다 —
        워커가 모르는 이름을 받아 조용히 `main` 을 돌리면 부르는 쪽은
        「됐다」를 받고 엉뚱한 산출물을 다음 단계 입력으로 쓴다.
        """
        table = {"main": Runner._parse}
        try:
            return table[run]
        except KeyError:  # pragma: no cover — app.py 가 먼저 404 를 낸다
            raise ValueError(f"모르는 모듈: {run} (여는 것: {sorted(MODULES)})") from None

    def _parse(self, source: Path, out_root: Path, parameters: dict) -> Path:
        """`main` — 본체를 그대로 호출. 결과 디렉터리를 반환.

        `parse()` 는 `out_root/<document_id>/` 에 씀. 우리는 그 «안»을 올림 —
        프리픽스가 이미 어느 파일인지 말하고 있어서 한 겹 더 둘 이유 없음.
        """
        result = self._ensure_pipeline(parameters).parse(
            source,
            out_root,
            chunk_size=int(parameters.get("chunk_size", 1200)),
            chunk_overlap=int(parameters.get("chunk_overlap", 150)),
        )
        #: **부분 성공을 성공이라 하지 않음.** `validator.py` 가 이미 그 판정을 함 —
        #: `valid` 는 「오류 없음」이고 `warnings`(bbox 없는 블록 등)는 실패 아님.
        #: 그 구분을 여기서 다시 만들지 않음.
        if not result.validation.get("valid", False):
            raise RuntimeError(f"부분 성공이다: {result.validation.get('errors')}")
        return Path(result.output_dir)

    def _ensure_pipeline(self, parameters: dict) -> DocumentPipeline:
        with self._lock:
            if self._pipeline is None:
                config = PipelineConfig()
                config.pdf_render_dpi = int(parameters.get("dpi", config.pdf_render_dpi))
                config.ocr_mode = str(parameters.get("ocr_mode", "auto"))
                self._pipeline = DocumentPipeline(config)
            return self._pipeline


__all__ = ["MODULES", "REPRESENTATIVE", "Full", "Job", "Runner"]
