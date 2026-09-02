"""`probe` 가 이벤트 루프를 막지 않는다는 것을 확실히 해 둔다.

`to_thread` 를 빼도 다른 테스트는 전부 통과한다. 단일 요청에서는 막힌 루프가
증상을 안 낸다. 그것이 드러나는 자리는 운영에서 요청이 겹칠 때다.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from connector.drivers.base import ProbeResult
from connector.drivers.ftp import FtpConfig, FtpDriver


@pytest.mark.asyncio
async def test_probe_keeps_the_event_loop_responsive(monkeypatch):
    """블로킹 구간을 가짜로 만들어 놓고, 그동안 루프가 계속 실행되는지 확인한다.

    네트워크를 쓰지 않는다. 확인하려는 것은 FTP 가 아니라 어디에서 실행되는가다.
    """

    def slow(*_args, **_kwargs) -> ProbeResult:
        time.sleep(0.4)
        return ProbeResult(connected=False, detail="느린 원천")

    monkeypatch.setattr(FtpDriver, "_probe_blocking", staticmethod(slow))

    ticks = 0

    async def heartbeat() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    beat = asyncio.create_task(heartbeat())
    try:
        await FtpDriver().probe(
            FtpConfig(host="h", base_path="/p", username="u"), None, timeout_seconds=5
        )
    finally:
        beat.cancel()

    # 0.4초 동안 10ms 하트비트면 수십 번 실행된다. 루프가 막혔다면 0 이다.
    assert ticks > 5, f"이벤트 루프가 막혔다. 틱 {ticks}회. to_thread 가 빠졌는지 확인한다"
