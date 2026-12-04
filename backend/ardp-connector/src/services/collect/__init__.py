"""수집 서비스의 공개 진입점이다. 앱, API, CLI 는 이 패키지에서 import 한다.

워커와 상태 기록은 `runner`, 수집 1건의 전송은 `transfer`, 콜백 보고는 `reporting` 에 있다.
"""

from src.services.collect.runner import CollectRunner, component_version
from src.services.collect.transfer import transfer_one

__all__ = ["CollectRunner", "component_version", "transfer_one"]
