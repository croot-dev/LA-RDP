"""파일 단위 컨베이어 여섯 + Job 단위 마무리 하나.

파일 단위 여섯(discover~analyze_poll)은 **자기 상태의 파일을 선점해 한 칸
전진시키고 종료한다.** 다음 단계를 호출하지 않는다 — 연결은 코드가 아니라
`ardp.pipeline_file.status` 안에 있다. 그래서 단계 하나가 밀려도 나머지는
계속 돌고, 배리어가 없다.

`finalize` 만 다르다 — Job 의 모든 파일이 `ANALYZED`/`FAILED` 에 도달해야
움직인다. 왜 하나만 예외인지는 `state.py` 모듈 docstring 참고.
"""

from __future__ import annotations

from ..state import JobFinalizeResult, StageResult
from .context import Context
from .discover import discover
from .external import poll, submit
from .finalize import finalize
from .ingest import ingest
from .runner import Outcome, in_threads, run_stage

__all__ = [
    "Context",
    "JobFinalizeResult",
    "Outcome",
    "StageResult",
    "discover",
    "finalize",
    "in_threads",
    "ingest",
    "poll",
    "run_stage",
    "submit",
]
