"""전송 한 건과, 그것을 실제로 돌리는 워커·디스패처.

**전송 한 건**(`transfer_one`)은 세션을 여기서 만들지 않고 «받는다» — 세션이
죽었을 때 새로 여는 것은 워커의 일이다. 그 함수가 할 일은 `Session.copy_to` 가
낸 `CollectFailure` 를 그대로 올려 보내는 것이지 되살리는 것이 아니다.

**워커와 디스패처**(`CollectRunner`)가 그 위에 앉는다. 디스패처는 큐를 보고
커넥션마다 워커 수를 맞추고, 워커는 접속 하나를 유지한 채 자기 커넥션의 항목을
계속 옮긴다.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import hashlib
import logging
import time
from collections.abc import Callable
from functools import partial
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from tempfile import gettempdir
from typing import IO
from uuid import uuid4

import asyncpg
import httpx
from botocore.exceptions import ConnectionError as BotoConnectionError
from botocore.exceptions import ReadTimeoutError
from pydantic import ValidationError

from connector.config import Settings
from connector.domain import CollectionItem, ItemReport
from connector.drivers.base import Session
from connector.drivers.registry import get_driver
from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode
from connector.errors import CollectFailure, ConnectorError
from connector.repositories.collections import CollectionRepository
from connector.storage import ObjectStore

#: 함수 안에서 만들지 않는다 — 호출마다 조회가 돈다.
_log = logging.getLogger("connector.collect")


class _Hashing:
    """파일에 쓰면서 같은 바이트로 해시와 크기를 센다.

    드라이버가 요구하는 것은 `write` 하나뿐이라 여기 끼워 넣을 수 있다.
    기존 `ardp-connector` 의 `service.py` 에 같은 것이 있고 근거도 같다.
    """

    def __init__(self, fh: IO[bytes], on_progress: Callable[[], None] | None = None) -> None:
        self._fh = fh
        self._digest = hashlib.sha256()
        self._on_progress = on_progress
        self.size = 0

    def write(self, data: bytes) -> int:
        self._fh.write(data)
        self._digest.update(data)
        self.size += len(data)
        # **「살아 있는가」의 근거는 바이트가 움직였는가다.** 소켓이 열려 있다는
        # 것은 근거가 못 된다 — 열린 채로 아무것도 안 오는 경우가 정확히 우리가
        # 회수하려는 상황이다. 드라이버가 이 write 를 «다른 스레드»에서 부르므로
        # (`ftp.py` 의 to_thread) 콜백이 하는 일은 dict 대입 하나여야 한다.
        if self._on_progress is not None:
            self._on_progress()
        return len(data)

    def hexdigest(self) -> str:
        return self._digest.hexdigest()


def _of_upload_exception(exc: Exception) -> CollectErrorCode:
    """스토리지 예외를 우리 분류로 옮긴다. 유형별 판별은 여기서 끝난다.

    **연결 자체가 안 되는 것만 재시도 대상이다.** `EndpointConnectionError`·
    `ConnectTimeoutError`·`ProxyConnectionError`(모두 botocore 의
    `ConnectionError` 하위)와 `ReadTimeoutError` 는 클라이언트가 서버로부터
    응답을 «아예 받지 못한» 경우다 — `ftp.py` 의 `ConnectionRefusedError` 가
    `UNREACHABLE` 인 것과 같은 자리다. 그 밖(`ClientError` 의 `NoSuchBucket`·
    `AccessDenied`, `output_uri` 형식 오류의 `ValueError` 등)은 «닿았는데
    거절당했다» 또는 «우리가 잘못 보냈다»이고, 다시 보내도 같은 결과라
    재시도 대상이 아니다.
    """
    if isinstance(exc, BotoConnectionError | ReadTimeoutError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.STORAGE_FAILED


def _of_temp_file_exception(exc: OSError) -> CollectErrorCode:
    """임시 파일 I/O 예외를 우리 분류로 옮긴다. 여기는 «우리» 로컬 디스크다.

    드라이버(`drivers/ftp.py`·`drivers/postgres.py`)의 `collect_error_of` 가
    잡는 것은 `copy_to` 가 «도는 동안» 나는 것뿐이다. 버퍼드 파일은 마지막
    플러시를 `with` 블록을 나갈 때 하므로, 디스크가 그때 차면 그 `OSError` 는
    드라이버 밖에서 난다 — 잡지 않으면 `_drain` 의 catch-all 로 가서
    `UNKNOWN`(재시도 대상 아님)이 되고, 디스크가 찬 동안 그 커넥션의 대기
    항목 전부가 차례로 영구 실패한다. `tmp.open("wb")` 자체가 내는 것도 같다.

    원천 유형과 무관한 «우리» 디스크 오류라 드라이버가 아니라 여기가 자리다 —
    `_of_upload_exception` 이 스토리지 예외를 맡는 것과 같은 종류의 자리다.

    **errno 를 안 채운 맨 OSError 는 UNKNOWN 으로 남긴다** — 무엇인지 모르는
    것을 재시도 대상으로 올리면 원인 모를 실패가 재시도 예산만 태운다.
    """
    if exc.errno in (errno.ENOSPC, errno.EDQUOT):
        return CollectErrorCode.DISK_FULL
    return CollectErrorCode.UNKNOWN


def _new_http_client() -> httpx.AsyncClient:
    """콜백을 보낼 클라이언트. 실제 네트워크로 연다.

    함수 하나로 갈라 둔 이유는 `get_driver` 와 같다 — 테스트가 이 이름을
    `httpx.MockTransport` 를 문 클라이언트로 바꿔 끼울 수 있어야 한다.
    """
    return httpx.AsyncClient(timeout=10.0)


def component_version() -> str:
    """이 코드가 만든 결과라는 표시. 배포명이 실제와 다르면 조용히 "unknown" 이 된다."""
    try:
        return version("ardp-connector-v2")
    except PackageNotFoundError:
        return "unknown"


def _report_payload(report: ItemReport, component_version: str) -> dict[str, object]:
    return {
        "ticket_id": report.ticket_id,
        "file_ref": report.file_ref,
        "state": str(report.state),
        "output_uri": report.output_uri,
        "size_bytes": report.size_bytes,
        "source_hash": report.source_hash,
        "error_code": report.error_code,
        "error": report.error,
        "component_version": component_version,
    }


async def transfer_one(
    session: Session,
    store: ObjectStore,
    item: CollectionItem,
    *,
    temp_dir: Path,
    on_progress: Callable[[], None] | None = None,
) -> tuple[int, str]:
    """항목 하나를 원천에서 스토리지로 옮긴다. 크기와 해시를 돌려준다.

    ── 해시를 «여기서» 계산하는 이유 ──────────────────────────────
    올린 뒤에 다시 읽어서 계산하면, 그 사이에 원천이 바뀐 경우 해시가
    «올린 것»이 아니라 «그다음 것»을 가리킨다. 계보의 뿌리가 되는 값이라
    원본을 손에 쥔 이 순간에만 정직하게 계산할 수 있다.

    ── 임시 파일을 거치는 이유 ────────────────────────────────────
    스트리밍으로 바로 올리는 것보다 디스크를 쓰지만, 어느 단계에서
    실패했는지가 명확하고 큰 파일의 멀티파트 업로드를 라이브러리가 처리한다.

    ── `on_progress` ──────────────────────────────────────────────
    청크 하나를 받을 때마다 불린다. 디스패처가 「이 항목이 아직 살아
    있는가」를 여기서만 알 수 있다 (`CollectRunner._refresh_progressing_claims`).
    안 넘기면 그 판단이 「집었는가」로 내려앉아, 멈춘 전송이 살아 있는 것으로 보인다.
    """
    tmp = temp_dir / f"collect-{item.ticket_id}-{uuid4().hex[:8]}.tmp"
    try:
        try:
            with tmp.open("wb") as fh:
                sink = _Hashing(fh, on_progress)
                await session.copy_to(item.source_path, sink)
        except OSError as exc:
            # 드라이버가 낸 것은 이미 `CollectFailure` 라 여기 안 걸린다
            # (`CollectFailure` 는 `OSError` 가 아니다). 여기 오는 것은
            # `tmp.open` 과 블록을 나갈 때의 플러시·close 뿐이다.
            raise CollectFailure(_of_temp_file_exception(exc), str(exc)) from exc
        try:
            await store.upload(tmp, item.output_uri)
        except Exception as exc:  # noqa: BLE001 — boto3 예외를 우리 분류로 감싼다
            raise CollectFailure(_of_upload_exception(exc), str(exc)) from exc
    finally:
        tmp.unlink(missing_ok=True)
    return sink.size, f"sha256:{sink.hexdigest()}"


class CollectRunner:
    """디스패처 하나와, 커넥션마다 붙는 전송 워커들.

    ── 상한을 «집는 조건»으로 거는 이유 ───────────────────────────
    집은 뒤에 세마포어에서 기다리게 하면, 같은 커넥션의 항목을 집은 워커들이
    슬롯을 점유한 채 아무 일도 안 한다. 그러면 다른 커넥션의 파일이 들어와도
    처리할 슬롯이 없다 (설계문서 0002 6장).

    ── 전역 상한은 「동시 전송 수」다 ─────────────────────────────
    워커 하나가 한 번에 파일 하나를 옮기므로 이번 구조에서는 워커 수와 같다.
    워커가 한 번에 여러 개를 옮기게 되면 그때 둘이 갈라진다.
    """

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._settings = settings
        self._repository = CollectionRepository(pool)
        self._store = ObjectStore(settings)
        # 비우면 시스템 임시 디렉터리다 (Task 2 결정). 빈 문자열을 그대로 Path 에
        # 넣으면 «현재 디렉터리»가 되어, 설정을 안 준 사람이 작업 디렉터리에
        # 파일을 흘리게 된다.
        self._temp_dir = (
            Path(settings.collect_temp_dir) if settings.collect_temp_dir else Path(gettempdir())
        )
        self._workers: dict[str, set[asyncio.Task[None]]] = {}
        #: ticket_id -> 마지막으로 바이트가 움직인 시각(monotonic).
        #: **끝난 항목은 지운다** — 안 지우면 10만 건짜리 요청에서 이 dict 가 곧 큐다.
        self._progress: dict[int, float] = {}
        self._last_refresh = time.monotonic()
        #: 새 요청이 들어왔다는 신호. 폴링 주기를 기다리지 않고 바로 한 주기 돈다.
        self._wake = asyncio.Event()
        #: 서비스가 내려간다는 신호. 워커는 «다음 항목을 집기 전»에 이것을 본다.
        self._stopping = asyncio.Event()
        self._loop_task: asyncio.Task[None] | None = None
        self._report_task: asyncio.Task[None] | None = None

    # ── 바깥이 부르는 것 ────────────────────────────────────────────
    async def start(self) -> None:
        """디스패처 루프와 보고 루프를 띄운다. 두 번 불러도 하나씩만 돈다.

        보고는 전송과 «다른 주기»(`collect_report_interval_seconds`)로
        따로 돈다 — 같은 루프에 얹으면 전송이 밀릴 때 보고까지 같이 밀린다.

        **띄우기 전에 남은 임시 파일부터 지운다** — 아래 참고.
        """
        self._purge_stale_temp_files()
        if self._loop_task is None:
            self._loop_task = asyncio.create_task(self._loop())
        if self._report_task is None:
            self._report_task = asyncio.create_task(self._report_loop())

    def _purge_stale_temp_files(self) -> None:
        """죽은 프로세스가 남긴 `collect-*.tmp` 를 지운다 (설계문서 0002 7장).

        `transfer_one` 의 `finally` 는 프로세스가 «살아 있을 때»만 돈다.
        SIGKILL·OOM·컨테이너 강제 종료에는 안 돌아서, 그때마다 최대
        `collect_max_concurrent_transfers × 파일 크기` 만큼 남는다. 아무도 안
        지우면 그것이 그대로 쌓여 결국 디스크 부족이 된다.

        **지금 돌고 있는 전송의 파일을 지우면 안 된다.** 기준을
        `collect_requeue_after_minutes` 로 두는 이유가 그것이다 — 그만큼 손이
        안 간 파일은 그 항목 자체가 `requeue_stale` 로 회수되는 시점이라,
        지워서 잃을 진행이 없다. 전송 중인 파일은 청크마다 mtime 이 움직인다.

        **지우다 실패해도 기동을 막지 않는다.** 권한이나 다른 프로세스와의
        경합으로 한 건이 안 지워지는 것은 기동을 못 할 이유가 아니다.
        """
        cutoff = time.time() - self._settings.collect_requeue_after_minutes * 60
        removed = 0
        try:
            candidates = list(self._temp_dir.glob("collect-*.tmp"))
        except OSError:
            _log.warning("임시 디렉터리를 훑지 못했다: %s", self._temp_dir, exc_info=True)
            return
        for path in candidates:
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink(missing_ok=True)
                    removed += 1
            except OSError:  # noqa: PERF203 — 한 건의 실패가 나머지 정리를 막으면 안 된다
                _log.warning("남은 임시 파일을 지우지 못했다: %s", path, exc_info=True)
        if removed:
            _log.info("기동 전에 남은 임시 파일 %d개를 지웠다: %s", removed, self._temp_dir)

    def wake(self) -> None:
        """새 요청을 접수했다 — 폴링 주기를 기다리지 말고 바로 한 주기 돈다."""
        self._wake.set()

    async def stop(self) -> None:
        """새 항목을 집지 않고, 진행 중인 전송이 끝나기를 기다린다.

        상한을 넘겨도 «강제로 끊지 않는다». 끊으면 스토리지에 잘린 파일이
        남는다. 남은 행은 갱신이 멈추므로 다음 기동에서 `requeue_stale` 이
        회수한다 — 두 장치가 겹치는 것은 문제가 아니다.
        """
        self._stopping.set()
        self._wake.set()  # 폴링 대기 중이면 깨워서 바로 끝내게 한다
        if self._loop_task is not None:
            await self._loop_task
            self._loop_task = None
        if self._report_task is not None:
            await self._report_task
            self._report_task = None

        pending = [task for tasks in self._workers.values() for task in tasks if not task.done()]
        if not pending:
            return
        _, still_running = await asyncio.wait(
            pending, timeout=self._settings.collect_shutdown_grace_seconds
        )
        if still_running:
            _log.warning(
                "종료 유예 시간 안에 못 끝낸 전송이 %d개 있다 — 다음 기동 때 회수된다",
                len(still_running),
            )

    async def wait_idle(self) -> None:
        """워커가 다 끝나기를 기다린다. **테스트가 쓰는 자리다** — 운영 코드는 안 부른다.

        `ScanRunner.wait_idle` 과 같은 이유로 둔다. 이것이 없으면 테스트가
        「이제 끝났나」를 sleep 으로 재게 되고, 그 테스트는 느린 기계에서 흔들린다.
        """
        while True:
            pending = [t for tasks in self._workers.values() for t in tasks if not t.done()]
            if not pending:
                return
            await asyncio.gather(*pending, return_exceptions=True)

    async def tick_once(self) -> None:
        """한 주기. 죽은 워커의 항목을 회수하고, 살아 있는 것을 갱신하고, 워커를 보충한다.

        루프를 띄우고 sleep 으로 기다리는 테스트는 느리고 간헐적으로 실패한다.
        그래서 「한 주기」를 밖에서 부를 수 있게 갈라 둔다.
        """
        requeued = await self._repository.requeue_stale(
            older_than_minutes=self._settings.collect_requeue_after_minutes
        )
        if requeued:
            _log.warning("갱신이 멈춘 항목 %d개를 대기로 되돌렸다", requeued)
        await self._refresh_progressing_claims()
        await self._top_up_workers()

    async def report_once(self) -> int:
        """아직 알리지 않은 종료 항목을 모아서 보낸다.

        2xx 를 받은 것만 reported_at 을 채운다. 실패하면 안 채우므로 다음
        주기에 그대로 다시 잡힌다. **콜백이 유실돼도 영구히 묻히지 않는다.**

        같은 항목을 두 번 보내도 안전하다. 받는 쪽이 조건부 UPDATE 로 상태를
        바꾸므로 이미 반영된 보고는 아무 행도 안 바꾼다.

        전송(`tick_once`)과는 다른 주기다 — 한쪽이 밀린다고 다른 쪽이 밀리면
        안 된다. 그래서 여기서만 부르고 `tick_once` 는 이것을 모른다.

        **컬렉션 하나의 실패가 나머지를 막지 않는다.** 잘못된 `callback_url`
        형식은 `httpx.HTTPError` 가 아니라 `InvalidURL`(Exception 바로 아래)이나
        `ValueError` 를 낸다 — 좁게 잡으면 그 컬렉션이 매 주기 같은 자리에서
        죽으면서 뒤 컬렉션의 보고까지 조용히 막는다. 그래서 컬렉션 하나의 처리
        전체를 감싼다. `mark_reported` 가 DB 순단으로 실패하는 경우도 같다 —
        2xx 는 받았는데 그 UPDATE 만 실패해도 나머지 컬렉션은 계속 돈다.
        """
        pending = await self._repository.collections_pending_report()
        if not pending:
            return 0

        current_version = component_version()
        sent = 0
        async with _new_http_client() as client:
            for collection_id, callback_url in pending:
                if self._stopping.is_set():
                    # 이미 보낸 배치는 mark_reported 로 남았다. 나머지는 다음
                    # 기동에서 다시 잡힌다 — 종료 시간을 컬렉션 수만큼 늘리지 않는다.
                    break
                if callback_url is None:
                    # 보낼 곳이 없다 — 폴링으로만 알린다. 수집 자체는 정상이므로
                    # reported_at 은 그대로 비워 둔다 (조회 쪽이 그것을 본다).
                    continue

                try:
                    reports = await self._repository.unreported(
                        collection_id, limit=self._settings.collect_report_batch_size
                    )
                    if not reports:
                        continue

                    payload = {
                        "collection_id": collection_id,
                        "reports": [_report_payload(report, current_version) for report in reports],
                    }
                    response = await client.post(callback_url, json=payload)
                    if not response.is_success:
                        _log.warning(
                            "콜백이 실패 응답을 냈다 — 다음 주기에 다시 보낸다: "
                            "collection_id=%d status=%d",
                            collection_id,
                            response.status_code,
                        )
                        continue

                    await self._repository.mark_reported([report.ticket_id for report in reports])
                    sent += len(reports)
                except Exception:  # noqa: BLE001 — 컬렉션 하나의 실패로 나머지가 막히면 안 된다
                    _log.exception(
                        "컬렉션 %d 의 보고가 실패했다 — 다음 주기에 다시 시도한다", collection_id
                    )
        return sent

    async def _report_loop(self) -> None:
        """`collect_report_interval_seconds` 마다 `report_once` 를 한 번 돈다.

        `_loop` 와 갈라 둔 이유는 `start` 의 docstring 과 같다 — 전송이 밀려도
        보고까지 밀리면 안 된다. 그래서 `_wake` 도 같이 쓰지 않는다.
        """
        while not self._stopping.is_set():
            try:
                await self.report_once()
            except Exception:  # noqa: BLE001 — 한 주기의 실패로 보고 루프가 죽지 않는다
                _log.exception("보고 주기가 예외로 끝났다 — 다음 주기에 다시 돈다")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._stopping.wait(), timeout=self._settings.collect_report_interval_seconds
                )

    # ── 디스패처 ────────────────────────────────────────────────────
    async def _loop(self) -> None:
        """`collect_queue_poll_seconds` 마다, 또는 `wake()` 가 오면 바로 한 주기."""
        while not self._stopping.is_set():
            self._wake.clear()  # 주기 «전»에 지운다 — 도는 동안 온 신호를 잃지 않게
            try:
                await self.tick_once()
            except Exception:  # noqa: BLE001 — 한 주기의 실패로 디스패처가 죽지 않는다
                _log.exception("디스패처 주기가 예외로 끝났다 — 다음 주기에 다시 돈다")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(
                    self._wake.wait(), timeout=self._settings.collect_queue_poll_seconds
                )

    async def _refresh_progressing_claims(self) -> None:
        """**진행이 있었던 항목만** `claimed_at` 을 민다.

        무조건 갱신하면 워커가 멈춰 있어도 살아 있는 것으로 보인다 — 소켓은
        열려 있는데 바이트가 안 오는 경우가 그렇다 (설계문서 0002 6장).
        갱신 주기보다 오래 조용한 항목은 대상에서 빠지고, 그대로 조용하면
        `requeue_stale` 이 회수한다.
        """
        now = time.monotonic()
        if now - self._last_refresh < self._settings.collect_claim_refresh_seconds:
            return
        self._last_refresh = now
        window = self._settings.collect_claim_refresh_seconds
        progressing = [ticket for ticket, at in self._progress.items() if now - at <= window]
        await self._repository.refresh_claims(progressing)

    async def _top_up_workers(self) -> None:
        """커넥션마다 부족한 만큼 워커를 띄운다. 상한 둘을 «띄우기 전»에 건다."""
        if self._stopping.is_set():
            return
        waiting = await self._repository.waiting_by_connection()
        if not waiting:
            return

        budget = self._settings.collect_max_concurrent_transfers - self._busy()
        for job_connection_ref, count in sorted(waiting.items()):
            if budget <= 0:
                return
            running = len(self._live(job_connection_ref))
            # 대기 항목보다 많이 띄우지 않는다 — 접속만 열고 빈손으로 끝나는
            # 워커는 고객 원천에 로그인 한 번을 그냥 쓰는 것이다.
            room = min(self._settings.collect_max_transfers_per_connection, count) - running
            for _ in range(min(room, budget)):
                self._spawn(job_connection_ref)
                budget -= 1

    def _live(self, job_connection_ref: str) -> set[asyncio.Task[None]]:
        """아직 도는 워커. 끝난 태스크는 콜백이 지우지만 그 사이가 있다."""
        return {task for task in self._workers.get(job_connection_ref, set()) if not task.done()}

    def _busy(self) -> int:
        return sum(len(self._live(ref)) for ref in self._workers)

    def _spawn(self, job_connection_ref: str) -> None:
        task = asyncio.create_task(self._worker(job_connection_ref))
        self._workers.setdefault(job_connection_ref, set()).add(task)
        task.add_done_callback(partial(self._on_worker_done, job_connection_ref))

    def _on_worker_done(self, job_connection_ref: str, task: asyncio.Task[None]) -> None:
        """`_worker` 를 벗어난 예외는 여기서만 잡힌다 — 안 잡으면 asyncio 가
        조용히 삼킨다 (`Task exception was never retrieved`).
        """
        self._workers.get(job_connection_ref, set()).discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            _log.error("전송 워커가 처리되지 않은 예외로 끝났다", exc_info=exc)

    # ── 워커 ────────────────────────────────────────────────────────
    async def _worker(self, job_connection_ref: str) -> None:
        """커넥션 하나에 붙어서 자기 몫을 다 옮기고 끝난다.

        **접속을 유지한 채 반복한다.** 파일마다 접속을 새로 열면 10만 개를
        옮길 때 로그인이 10만 번이고, 작은 파일이 많은 원천에서는 그 시간이
        전송 시간보다 커진다.

        **일이 없으면 종료한다.** FTP 접속을 놀려 두면 서버가 시간 초과로
        끊는다. 끊긴 접속을 들고 있다가 새 파일이 오면 그때 실패한다.
        """
        worker_id = f"{job_connection_ref}:{uuid4().hex[:8]}"

        found = await self._repository.fetch_connection(job_connection_ref)
        if found is None:
            # 조용히 넘어가면 그 항목들이 «영원히» 대기한다. 오케스트레이터는
            # 기다리고, 아무도 그 사실을 모른다.
            await self._settle_all_waiting(
                job_connection_ref,
                worker_id,
                CollectErrorCode.CONNECTION_NOT_FOUND,
                f"커넥션을 찾지 못했다: {job_connection_ref}",
            )
            return

        connection_type, config, secret = found
        try:
            driver = get_driver(connection_type)
            parsed = driver.config_model.model_validate(config)
        except (ConnectorError, ValidationError) as exc:
            # 커넥션 «행»은 있는데 그것으로 원천에 붙을 수가 없다. 다시 해도
            # 같으므로 재시도 대상이 아니다 — UNKNOWN 이 그 자리다.
            await self._settle_all_waiting(
                job_connection_ref, worker_id, CollectErrorCode.UNKNOWN, str(exc)
            )
            return

        try:
            async with driver.open_session(
                parsed, secret, timeout_seconds=self._settings.source_timeout_seconds
            ) as session:
                await self._drain(session, job_connection_ref, worker_id)
        except CollectFailure as failure:
            # **접속을 못 열었다.** `_drain` 은 항목마다 다 잡으므로 여기로
            # 올라오는 것은 `open_session` 뿐이다. 이 커넥션의 대기 항목 전부가
            # 같은 이유로 못 간다.
            await self._settle_all_waiting(
                job_connection_ref, worker_id, failure.code, failure.message
            )

    async def _drain(self, session: Session, job_connection_ref: str, worker_id: str) -> None:
        """접속 하나로 계속 집어서 옮긴다. 집을 것이 없으면 끝낸다."""
        while not self._stopping.is_set():
            item = await self._repository.claim_one(
                job_connection_ref=job_connection_ref, worker_id=worker_id
            )
            if item is None:
                return
            # 첫 청크가 오기 «전»에도 살아 있는 것으로 봐야 한다 — 큰 파일은
            # 첫 바이트까지 시간이 걸리고, 그 사이에 회수되면 두 번 옮긴다.
            self._progress[item.ticket_id] = time.monotonic()
            try:
                size_bytes, source_hash = await transfer_one(
                    session,
                    self._store,
                    item,
                    temp_dir=self._temp_dir,
                    on_progress=partial(self._note_progress, item.ticket_id),
                )
            except CollectFailure as failure:
                if await self._settle(item, failure.code, failure.message):
                    # 재시도 대상 코드는 «원천에 닿는 데» 문제가 있었다는 뜻이고,
                    # 그러면 이 세션이 아직 쓸 수 있는지 알 수 없다. PostgreSQL 은
                    # sink 가 죽으면 접속을 끊고 다음 copy_to 를 UNREACHABLE 로
                    # 거절하며(`drivers/postgres.py`), FTP 는 계속 쓸 수 있다 —
                    # **어느 쪽인지 워커는 모른다.** 그래서 묻지 않고 버린다.
                    # 다음 주기에 디스패처가 새 세션으로 워커를 다시 띄운다.
                    return
            except Exception as exc:  # noqa: BLE001 — 분류 안 된 예외 하나로 워커가 죽지 않는다
                # 여기 오는 것은 우리가 아직 «유형을 못 붙인» 실패다 —
                # 임시 파일 I/O(`_of_temp_file_exception`)도 스토리지도
                # 드라이버도 아닌 것. 잡지 않으면 그 한 번에 워커가 끝나고,
                # 디스패처는 다음 주기에 같은 자리에서 같은 워커를 다시 죽인다.
                _log.exception("분류하지 못한 실패다: ticket_id=%s", item.ticket_id)
                await self._settle(item, CollectErrorCode.UNKNOWN, f"{type(exc).__name__}: {exc}")
            else:
                await self._repository.mark_succeeded(
                    item.ticket_id,
                    output_uri=item.output_uri,
                    size_bytes=size_bytes,
                    source_hash=source_hash,
                )
            finally:
                self._progress.pop(item.ticket_id, None)

    def _note_progress(self, ticket_id: int) -> None:
        """`_Hashing.write` 가 «드라이버 스레드»에서 부른다. dict 대입 하나로 끝낸다."""
        self._progress[ticket_id] = time.monotonic()

    async def _settle(self, item: CollectionItem, code: CollectErrorCode, message: str) -> bool:
        """실패 하나를 정리하고, **이 세션을 버려야 하는가**를 돌려준다.

        재시도 대상이면 실패가 아니라 「나중에 다시」다. 대기 시간은
        `collect_retry_delay_seconds` 에서 시작해 재시도마다 3배가 된다 —
        지수 백오프의 정본은 저장소가 아니라 여기다.
        """
        retryable = code in RETRYABLE_ERROR_CODES
        if retryable and item.retry_count < self._settings.collect_max_retries:
            delay = self._settings.collect_retry_delay_seconds * 3**item.retry_count
            await self._repository.defer(item.ticket_id, delay_seconds=delay)
        else:
            await self._repository.mark_failed(item.ticket_id, code=code, message=message)
        return retryable

    async def _settle_all_waiting(
        self,
        job_connection_ref: str,
        worker_id: str,
        code: CollectErrorCode,
        message: str,
    ) -> None:
        """커넥션 자체가 안 되는 경우다 — 지금 집을 수 있는 항목 전부에 같은 결과를 준다.

        항목 하나만 정리하고 물러나면 나머지는 계속 대기로 남고, 디스패처가
        폴링 주기마다 워커를 띄워 죽은 원천을 매초 두드린다. 전부 미뤄 두면
        다음 주기에 그 커넥션은 아예 대기 목록에 안 나오고, 그것이 곧 원천에
        대한 백오프다.

        **다만 재시도 예산은 «안» 쓴다** (`count_retry=False`). 접속이 안 섰다는
        것은 이 항목들이 시도된 적이 없다는 뜻이고, 시도되지 않았다는 바로 그
        이유로 재시도 대상이 된 항목의 예산을 시도 없이 깎으면 원천이 20초
        (5초 + 15초 백오프) 안 뜨는 것만으로 그 커넥션의 대기 항목 전체가
        failed 가 된다. **항목 하나가 실제로 전송되다 끊긴 것**(`_drain` 의
        `_settle`)과는 다른 사건이다.

        비재시도 코드(커넥션 없음·드라이버 해석 실패)는 다시 해도 같으므로
        그대로 실패로 적는다. 조용히 넘어가면 그 항목들이 영원히 대기한다.

        **끝나는 이유** — 지연은 `next_attempt_at` 을 미래로 밀고(최소 1초)
        실패는 상태를 바꾸므로, 방금 정리한 항목은 다시 집히지 않는다.
        """
        retryable = code in RETRYABLE_ERROR_CODES
        settled = 0
        while not self._stopping.is_set():
            item = await self._repository.claim_one(
                job_connection_ref=job_connection_ref, worker_id=worker_id
            )
            if item is None:
                break
            if retryable:
                await self._repository.defer(
                    item.ticket_id,
                    delay_seconds=self._settings.collect_retry_delay_seconds,
                    count_retry=False,
                )
            else:
                await self._repository.mark_failed(item.ticket_id, code=code, message=message)
            settled += 1
        if settled:
            _log.warning(
                "커넥션 %s 의 대기 항목 %d개를 %s 로 정리했다: %s",
                job_connection_ref,
                settled,
                code,
                message,
            )
