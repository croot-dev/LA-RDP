"""extract_poll_sensor — EXTRACT_SUBMITTED 상태의 파일이 있으면 런을 하나.

백업으로 `schedules/extract_poll_backup.py` 의 10분 크론이 콜백 유실을 받친다.
"""

from __future__ import annotations

from ...state import Status
from ..jobs import extract_poll_job
from ._common import _queue_sensor

extract_poll_sensor = _queue_sensor(extract_poll_job, Status.EXTRACT_SUBMITTED, "extract_poll")

__all__ = ["extract_poll_sensor"]
