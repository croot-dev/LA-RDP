"""extract_submit_sensor — INGESTED 상태의 파일이 있으면 런을 하나."""

from __future__ import annotations

from ...state import Status
from ..jobs import extract_submit_job
from ._common import _queue_sensor

extract_submit_sensor = _queue_sensor(extract_submit_job, Status.INGESTED, "extract_submit")

__all__ = ["extract_submit_sensor"]
