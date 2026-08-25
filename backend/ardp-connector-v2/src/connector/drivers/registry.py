"""유형 -> 드라이버. **새 유형을 더할 때 고치는 곳은 여기 한 줄뿐이다.**"""

from __future__ import annotations

from connector.drivers.base import Driver
from connector.drivers.ftp import FtpDriver
from connector.drivers.postgres import PostgresDriver
from connector.errors import UnknownConnectionType

REGISTRY: dict[str, Driver] = {
    driver.connection_type: driver for driver in (FtpDriver(), PostgresDriver())
}


def get_driver(connection_type: str) -> Driver:
    """모르는 유형은 조용히 넘기지 않는다 — 422 로 나간다."""
    try:
        return REGISTRY[connection_type]
    except KeyError:
        known = ", ".join(sorted(REGISTRY))
        raise UnknownConnectionType(
            f"모르는 커넥션 유형이다: {connection_type} (아는 것: {known})"
        ) from None
