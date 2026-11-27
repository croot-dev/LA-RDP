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

from src.enums import ConnectionStatus, ItemStatus, ScanStatus


@dataclass(frozen=True)
class Connection:
    connection_id: int
    name: str
    connection_type: str
    direction_type: str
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
class CollectRun:
    """워커가 선점한 수집 run 하나. 옮기는 데 필요한 것만 담는다.

    `output_prefix` 는 오케스트레이터가 준 자리(`s3://…/{run_id}/`)다. 그 안의
    파일 이름은 드라이버가 정한다.
    """

    run_id: str
    job_connection_id: int
    source_path: str
    output_prefix: str
    retry_count: int


@dataclass(frozen=True, slots=True)
class RunReport:
    """밖으로 나가는 결과 하나. 보고 루프가 `callback_url` 로 보낸다.

    size_bytes 와 source_hash 가 None 인 것은 아직 안 옮겼다는 뜻이다.
    0 으로 채우면 0 바이트 파일과 구분되지 않는다.
    """

    run_id: str
    callback_url: str
    state: ItemStatus
    output_uri: str | None
    size_bytes: int | None
    source_hash: str | None
    error_code: str | None
    error: str | None
    #: 원천 안의 주소다. 계약 LINEAGE_INFO 의 `inputs[0].uri` 가 이 값이다.
    source_path: str | None = None
    #: 이 run 이 걸린 구간이다. `steps[0]` 의 두 시각이 된다.
    started_at: datetime | None = None
    finished_at: datetime | None = None
    #: run 이 놓은 파일 목록이다. `None` 은 008 이전에 끝난 run 이다 (schema/008).
    outputs: list[dict[str, object]] | None = None
    #: 드라이버 부가 정보와 공통 `source` 칸이다. 이 칸 이전에 끝난 run 은 `None` 일 수 있다
    #: (schema/009).
    extra: dict[str, object] | None = None
