"""단위 테스트 공용 — 패키지를 «별칭»으로 연다.

여기(tests/)는 **단위 테스트만** 산다. DB 가 필요한 검사는 `integration-tests/` 에
있고, 픽스처(`db` · `postgres_dsn`)도 그쪽 conftest 가 갖는다.

규칙 9 로 소스 루트는 전원 `src` 라 그 이름으로는 import 하지 않는다 (test_06 이
집행). 루트 아키텍처 검사의 `load()` 와 같은 방식으로, 배포 이름에서 딴 별칭
`ardp_app_orchestrator` 로 패키지를 등록해 두면 테스트가 이름으로 부를 수 있다.
"""

from __future__ import annotations

import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_SRC = Path(__file__).resolve().parent.parent / "src"
ALIAS = "ardp_app_orchestrator"

if ALIAS not in sys.modules:
    _spec = spec_from_file_location(
        ALIAS, _SRC / "__init__.py", submodule_search_locations=[str(_SRC)]
    )
    assert _spec and _spec.loader, f"패키지를 열 수 없다: {_SRC}"
    _package = module_from_spec(_spec)
    sys.modules[ALIAS] = _package
    _spec.loader.exec_module(_package)
