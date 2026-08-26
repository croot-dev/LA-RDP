"""값의 모양. FastAPI 도 asyncpg 도 드라이버도 모른다.

**Connection 에 secret 필드가 «없다».** 도메인이 자격증명을 들고 다니지 않으면
실수로 응답에 실을 수가 없다 — 복호화한 값은 드라이버를 부르는 그 순간에만 산다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from connector.enums import ConnectionStatus, ScanStatus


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
    """오프셋 페이지네이션. 화면이 「1 2 3 4 5」와 「총 42개」를 그리려면
    총 개수와 페이지 점프가 필요하고, 커서는 둘 다 못 준다 (spec 10장).
    """

    items: list[Any] = field(default_factory=list)
    page: int = 1
    size: int = 10
    total: int = 0

    @property
    def total_pages(self) -> int:
        """0 페이지짜리 화면은 없다 — 빈 목록도 1페이지다."""
        return max(1, math.ceil(self.total / self.size))
