"""코드 로케이션 진입점. `workspace.yaml` 이 이 모듈을 가리킨다.

**`dagster` 를 import 하는 곳은 여기뿐이다** — 그것이 규칙 3(오케스트레이터를
지워도 파이프라인이 선다)의 실체다. 전이 로직은 `stages/` 의 평범한 함수에 있고,
이 파일은 그것을 «언제 부를지»만 정한다.

── 지금 비어 있다 ──────────────────────────────────────────────────
`run_id × partition` 모델의 자산·잡·센서를 **전부 지웠다** (2026-08-20, ADR 0012).
새 배선(`stages/external.py` · `discover.py` → `dagster/jobs` · `dagster/sensors`)은
아직 없다.

**비어 있는 것을 «비어 있게» 둔다.** 지운 것을 남겨 두면 「돌지 않는데 있는 것」이
되고, 그것은 「아직 없다」와 「깨졌다」를 구분할 수 없게 만든다 (ADR 0009 §6 과
같은 이유).

    make ui  → Dagster 는 뜨고, 잡 목록이 비어 있다.

진행 상황은 `docs/components/ardp-app-orchestrator/drift.md` O-1.
"""

from __future__ import annotations

import dagster as dg

#: executor — op 를 «어디서» 돌릴지. run_launcher 는 「런 하나에 파드 하나」,
#: executor 는 「op 하나에 파드 하나」다. 로컬은 멀티프로세스로 충분하고,
#: 어느 쪽인지는 config 가 정한다 — 여기서 분기하지 않는다.
_executor = dg.multi_or_in_process_executor

defs = dg.Definitions(executor=_executor)
