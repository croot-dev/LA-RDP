"""센서 — 일감이 있을 때만 job을 띄운다. 파일 하나에 센서 하나.

`_common.py` 는 코드가 아니다 — extract·analyze 네 센서가 똑같은 모양이라
(`_queue_sensor` 팩토리) 반복을 피하려고 뺀 것뿐이다. `discover`·`ingest`·
`finalize` 는 판정 기준이 저마다 달라 직접 썼다.
"""

from __future__ import annotations

from .analyze_poll import analyze_poll_sensor
from .analyze_submit import analyze_submit_sensor
from .discover import discover_sensor
from .extract_poll import extract_poll_sensor
from .extract_submit import extract_submit_sensor
from .finalize import finalize_sensor
from .ingest import ingest_sensor

__all__ = [
    "analyze_poll_sensor",
    "analyze_submit_sensor",
    "discover_sensor",
    "extract_poll_sensor",
    "extract_submit_sensor",
    "finalize_sensor",
    "ingest_sensor",
]
