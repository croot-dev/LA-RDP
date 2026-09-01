"""값의 모양. FastAPI 도 asyncpg 도 드라이버도 모른다.

**Connection 에 secret 필드가 없다.** 도메인이 자격증명을 들고 다니지 않으면
실수로 응답에 실을 수가 없다. 복호화한 값은 드라이버를 호출하는 그 순간에만
존재한다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from connector.enums import CollectionStatus, ConnectionStatus, ItemStatus, ScanStatus


@dataclass(frozen=True)
class Connection:
    connection_id: int
    name: str
    connection_type: str
    config: dict[str, Any]
    description: str
    status: ConnectionStatus
    last_tested_at: datetime | None
    last_latency_ms: int | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Scan:
    scan_id: int
    connection_id: int
    source_path: str
    status: ScanStatus
    item_count: int
    total_bytes: int
    unknown_size_count: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class ScanItem:
    item_id: int
    scan_id: int
    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool
    is_selected: bool


@dataclass(frozen=True)
class Page:
    """오프셋 페이지네이션이다. 화면이 페이지 번호 목록과 전체 개수를 그리려면
    총 개수와 페이지 이동이 필요한데, 커서 방식은 둘 다 제공하지 못한다 (spec 10장).
    """

    items: list[Any] = field(default_factory=list)
    page: int = 1
    size: int = 10
    total: int = 0

    @property
    def total_pages(self) -> int:
        """0 페이지짜리 화면은 없다. 빈 목록도 1페이지로 센다."""
        return max(1, math.ceil(self.total / self.size))


@dataclass(frozen=True, slots=True)
class NewItem:
    """접수할 때 받는 파일 하나. 아직 티켓이 없다."""

    file_ref: str
    source_path: str
    output_uri: str


@dataclass(frozen=True, slots=True)
class Collection:
    collection_id: int
    job_connection_ref: str
    source_path: str
    callback_url: str | None
    status: CollectionStatus
    item_count: int
    succeeded_count: int
    failed_count: int
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True, slots=True)
class CollectionItem:
    """워커가 집어 온 항목. 옮기는 데 필요한 것만 담는다."""

    ticket_id: int
    collection_id: int
    file_ref: str
    source_path: str
    output_uri: str
    retry_count: int


@dataclass(frozen=True, slots=True)
class ItemReport:
    """밖으로 나가는 결과 하나. 콜백과 폴링이 같은 것을 쓴다.

    size_bytes 와 source_hash 가 None 인 것은 아직 안 옮겼다는 뜻이다.
    0 으로 채우면 0 바이트 파일과 구분되지 않는다.
    """

    ticket_id: int
    file_ref: str
    state: ItemStatus
    output_uri: str | None
    size_bytes: int | None
    source_hash: str | None
    error_code: str | None
    error: str | None
