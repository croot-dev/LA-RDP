"""analyze_submit_sensor — EXTRACTED 상태의 파일이 있으면 런을 하나."""

from __future__ import annotations

from ...state import Status
from ..jobs import analyze_submit_job
from ._common import _queue_sensor

analyze_submit_sensor = _queue_sensor(analyze_submit_job, Status.EXTRACTED, "analyze_submit")

__all__ = ["analyze_submit_sensor"]
