"""job — 단계 하나 = job 하나. 파일 하나에 그 단계의 op + job.

op 본문은 전부 「세션을 열고 단계 함수를 부른다」한 줄이다. 파이프라인이
무엇을 하는지는 `stages/` 가 안다 — 엔진을 바꿀 때 `dagster/` 폴더만
버리면 된다.

태그가 동시성의 축이다. `ingest` 만 «커넥션 단위»인 이유는 런 병렬과
스레드 병렬을 같이 쓰면 동시 세션 수가 «곱»이 되기 때문이다.
상한값은 `dagster.yaml` 의 tag_concurrency_limits 에 있다.
"""

from __future__ import annotations

from .analyze_poll import analyze_poll_job, analyze_poll_op
from .analyze_submit import analyze_submit_job, analyze_submit_op
from .discover import discover_job, discover_op
from .extract_poll import extract_poll_job, extract_poll_op
from .extract_submit import extract_submit_job, extract_submit_op
from .finalize import finalize_job, finalize_op
from .ingest import ingest_job, ingest_op

__all__ = [
    "analyze_poll_job",
    "analyze_poll_op",
    "analyze_submit_job",
    "analyze_submit_op",
    "discover_job",
    "discover_op",
    "extract_poll_job",
    "extract_poll_op",
    "extract_submit_job",
    "extract_submit_op",
    "finalize_job",
    "finalize_op",
    "ingest_job",
    "ingest_op",
]
