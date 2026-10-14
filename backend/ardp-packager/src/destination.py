"""목적지 접속 정보 해석. `orc_job_connection` 복사본을 FTP 설정으로 바꾼다 (발행 설계서 §3)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

_REQUIRED = ("host", "base_path", "username")


class UnsupportedDestination(ValueError):
    """FTP 가 아니거나 필수 설정이 없다."""


@dataclass(frozen=True)
class FtpTarget:
    """목적지 FTP 하나. 설정 모양은 커넥터 `FtpConfig` 와 같다."""

    host: str
    port: int
    base_path: str
    username: str
    password: str = field(repr=False)
    is_passive: bool = True

    @property
    def display(self) -> str:
        """로그와 기록에 쓰는 주소. 비밀번호는 넣지 않는다."""
        path = "/" + self.base_path.strip("/") if self.base_path.strip("/") else ""
        return f"ftp://{self.host}:{self.port}{path}"


def ftp_target(
    connection_type: str, config: dict[str, Any] | None, secret: str | None
) -> FtpTarget:
    if connection_type != "ftp":
        raise UnsupportedDestination(f"목적지 유형 {connection_type!r} 는 지원하지 않는다")
    values = config or {}
    missing = [key for key in _REQUIRED if not values.get(key)]
    if missing:
        raise UnsupportedDestination(f"목적지 설정 누락: {', '.join(missing)}")
    return FtpTarget(
        host=str(values["host"]),
        port=int(values.get("port") or 21),
        base_path=str(values["base_path"]),
        username=str(values["username"]),
        password=secret or "",
        is_passive=bool(values.get("is_passive", True)),
    )


__all__ = ["FtpTarget", "UnsupportedDestination", "ftp_target"]
