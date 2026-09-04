"""단위 테스트 공용 — 패키지를 소스에서 직접 가리킨다.

여기(tests/)는 **단위 테스트만** 산다. DB 가 필요한 검사는 `integration-tests/` 에
있고, 픽스처(`db` · `postgres_dsn`)도 그쪽 conftest 가 갖는다.

이 컴포넌트의 import 패키지명은 `src` 라서 루트 검사용 .venv 에는 설치되지 않는다
(ardp-app-api 의 `src` 와 충돌 — pyproject 참고). 그래서 모듈 루트를 sys.path 에
얹어 소스를 직접 찾는다 — insert(0) 이라 app-api 의 editable `src` 보다 먼저 잡힌다.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
