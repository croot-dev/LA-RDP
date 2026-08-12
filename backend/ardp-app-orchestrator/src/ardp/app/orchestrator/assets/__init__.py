"""자산 — **«상태»의 선언.** 도메인이 늘면 파일이 는다, 자산 하나가 굵어지지 않는다.

`definitions.py` 가 이 패키지를 통째로 로드한다(`load_assets_from_package_module`).
새 도메인이 생기면 여기 파일을 하나 더 두면 되고, 기존 파일은 손대지 않는다.
"""

from ardp.app.orchestrator.assets import document

__all__ = ["document"]
