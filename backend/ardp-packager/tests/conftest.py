"""단위 테스트 공용 — 패키지를 «별칭»으로 연다 (오케스트레이터의 conftest 와 같은 방식).

규칙 9 로 소스 루트는 전원 `src` 라 그 이름으로는 import 하지 않는다 (test_06 이 집행).
배포 이름에서 딴 별칭 `ardp_packager` 로 패키지를 등록해 두면 테스트가 이름으로 부른다.
"""

from __future__ import annotations

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"
ALIAS = "ardp_packager"

if ALIAS not in sys.modules:
    _spec = spec_from_file_location(
        ALIAS, _SRC / "__init__.py", submodule_search_locations=[str(_SRC)]
    )
    assert _spec and _spec.loader, f"패키지를 열 수 없다: {_SRC}"
    _package = module_from_spec(_spec)
    sys.modules[ALIAS] = _package
    _spec.loader.exec_module(_package)
