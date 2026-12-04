"""커넥션 유형 이름으로 드라이버를 찾는 레지스트리다.

새 커넥션 유형을 추가할 때는 `REGISTRY` 의 드라이버 목록에 한 줄만 추가한다.
"""

from __future__ import annotations

from src.drivers.base import Driver
from src.drivers.ftp import FtpDriver
from src.drivers.jira import JiraDriver
from src.drivers.postgres import PostgresDriver
from src.errors import UnknownConnectionType

REGISTRY: dict[str, Driver] = {
    driver.connection_type: driver for driver in (FtpDriver(), JiraDriver(), PostgresDriver())
}


def get_driver(connection_type: str) -> Driver:
    """커넥션 유형에 맞는 드라이버를 반환한다. 등록되지 않은 유형이면 422 가 되는 예외를 낸다."""
    try:
        return REGISTRY[connection_type]
    except KeyError:
        known = ", ".join(sorted(REGISTRY))
        raise UnknownConnectionType(
            f"모르는 커넥션 유형이다: {connection_type} (아는 것: {known})"
        ) from None
