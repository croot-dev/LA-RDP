"""루트 테스트가 공유하는 것 — **지금은 거의 없다.**

── 왜 비었나 ───────────────────────────────────────────────────────
예전에는 여기에 «조립된 컨텍스트»(오브젝트 스토리지 픽스처)가 있었다. 그것을
만들던 `ardp.connector.adapters.seaweed` 는 `ardp-connector` 와 함께 지워졌고,
그 자리는 `backend/ardp-connector-v2` 가 자기 테스트로 이어받았다
(`tests/unit/test_storage.py` · `tests/integration/test_transfer.py`).

**컴포넌트의 계약은 그 컴포넌트 안에서 검증한다.** 루트가 형제의 어댑터를
import 해서 검사하면 그 순간 루트가 형제에 묶이고, 형제를 교체할 때 루트가
같이 깨진다 (CLAUDE.md 0장 · ADR 0011).

루트에 남는 검사는 «가로지르는 것»뿐이다 — 구조 규칙(`tests/architecture/`),
컴포넌트 간 계약(`tests/contract/`), 표면(`tests/e2e/`).
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
