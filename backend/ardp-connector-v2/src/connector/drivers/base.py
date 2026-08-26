"""드라이버가 바깥과 맺는 계약.

**유형별 분기는 드라이버 «안»에서 끝난다.** 서비스 층에 if connection_type == ...
가 생기면 레지스트리를 둔 값이 사라진다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import NamedTuple, Protocol, runtime_checkable

from pydantic import BaseModel

from connector.enums import ProbeCode


class Column(NamedTuple):
    """스캔 목록의 열 하나. field 는 scan_items 의 컬럼 이름이다.

    type 은 화면이 포맷을 정하는 근거다 — bytes 면 248 MB, datetime 이면
    2026-07-20 10:15. 포맷 규칙이 프론트에 유형별로 박히지 않는다.
    """

    field: str
    label: str
    type: str  # text | bytes | datetime | number


class ConnectionInfo(NamedTuple):
    """커넥션 목록의 CONNECTION INFO 두 줄."""

    primary: str
    secondary: str


@dataclass(frozen=True)
class ProbeResult:
    """붙었는가. **못 붙은 것은 «에러»가 아니라 결과다** (spec 10장).

    `connected` 는 「이 설정으로 접속해서 그 경로까지 쓸 수 있는가」다.
    네트워크 도달성만 뜻하지 않는다 — 인증 실패도 경로 없음도 False 다.
    """

    connected: bool
    detail: str
    path_checked: bool = False
    #: 기본값을 UNKNOWN 으로 두는 이유 — 「아직 분류를 안 붙인 드라이버」가
    #: 조용히 «성공»으로 보이지 않게. 안 채우면 화면이 detail 을 보게 된다.
    code: ProbeCode = ProbeCode.UNKNOWN


@dataclass(frozen=True)
class ScannedItem:
    """원천에서 «본» 것 하나. 파일일 수도 테이블일 수도 있다.

    size_bytes 와 modified_at 은 **모르면 None** 이다. 0 이나 오늘로 채우면
    「0 바이트」와 「모른다」가 같아지고 합계가 조용히 틀려진다.
    """

    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool = False


@runtime_checkable
class Driver(Protocol):
    """유형 하나 = 파일 하나. 새 유형은 이 프로토콜을 구현하고 레지스트리에 한 줄.

    @runtime_checkable 은 이름이 «있는지»만 본다 — 메서드든 속성이든. 시그니처와 타입은 안 본다.
    그건 mypy 의 몫이다.
    """

    connection_type: str
    label: str
    config_model: type[BaseModel]

    def list_columns(self) -> list[Column]:
        """스캔 목록을 어떤 표로 그릴 것인가."""
        ...

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        """커넥션 목록의 두 줄."""
        ...

    def default_path(self, config: BaseModel) -> str:
        """경로를 «안 줬을 때» 어디부터 보나.

        커넥션은 경로를 소유하지 않는다 (spec 2장). 이것은 「기본값」이지
        「그 커넥션의 경로」가 아니다 — Job 의 Source 추가는 경로를 따로 고른다.

        **유형마다 이름이 다르므로 드라이버가 «말한다».** 서비스가
        `getattr(config, "base_path")` 를 아는 순간 유형별 분기가 거기 생긴다.
        """
        ...

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """붙는가. path 가 있으면 그 경로까지 확인한다.

        **타임아웃을 드라이버가 «정하지» 않는다.** 자기 상수를 가지면
        `.env` 의 `CONNECTOR_SOURCE_TIMEOUT_SECONDS` 가 거짓말이 된다 —
        선언돼 있는데 바꿔도 아무 일이 안 일어나는 설정.
        """
        ...

    def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """거기 무엇이 있는가. **목록만** 만든다 — 바이트를 읽지 않는다.

        `probe` 와 같은 이유로 타임아웃을 «받는다» — 드라이버가 자기 상수를 가지면
        `.env` 가 거짓말이 된다.
        """
        ...
