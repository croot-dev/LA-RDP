"""서비스와 저장소가 주고받는 도메인 값 객체를 정의한다.

`Connection` 에는 `secret` 필드를 두지 않는다. 자격증명이 실수로 응답에 들어가지 않게 하기 위해서다.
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
    """오프셋 방식의 목록 페이지다.

    화면이 전체 개수와 페이지 번호 목록을 표시해야 하는데, 커서 방식은 둘 다 제공하지 못한다.
    """

    items: list[Any] = field(default_factory=list)
    page: int = 1
    size: int = 10
    total: int = 0

    @property
    def total_pages(self) -> int:
        """전체 페이지 수를 반환한다. 빈 목록도 화면에는 1페이지로 표시하므로 최솟값은 1이다."""
        return max(1, math.ceil(self.total / self.size))


@dataclass(frozen=True, slots=True)
class CollectRun:
    """워커가 선점한 수집 run 하나의 전송 정보다.

    `output_prefix` 는 오케스트레이터가 지정한 산출물 위치(`s3://…/{run_id}/`)이고, 그 아래 파일
    이름은 드라이버가 정한다.
    """

    run_id: str
    job_connection_id: int
    source_path: str
    output_prefix: str
    retry_count: int


@dataclass(frozen=True, slots=True)
class RunReport:
    """보고 루프가 `callback_url` 로 보낼 수집 run 1건의 결과다.

    `size_bytes` 와 `source_hash` 가 `None` 이면 전송하지 못한 run 이다. 0 으로 채우면 0바이트
    파일과 구분되지 않는다.
    """

    run_id: str
    callback_url: str
    state: ItemStatus
    output_uri: str | None
    size_bytes: int | None
    source_hash: str | None
    error_code: str | None
    error: str | None
    #: 원천 안의 항목 경로다. 콜백 LINEAGE_INFO 의 `inputs[0].uri` 에 들어간다.
    source_path: str | None = None
    #: run 의 시작·종료 시각이다. 콜백 LINEAGE_INFO 의 `steps[0]` 에 들어간다.
    started_at: datetime | None = None
    finished_at: datetime | None = None
    #: run 이 쓴 산출물 목록이다. `schema/008` 적용 전에 끝난 run 은 `None` 이고, 보고할 때
    #: `output_uri` 로 산출물 1개를 채운다.
    outputs: list[dict[str, object]] | None = None
    #: 드라이버 부가 정보와 공통 `source` 항목이다. `schema/009` 적용 전에 끝난 run 은 `None` 일 수
    #: 있다.
    extra: dict[str, object] | None = None
