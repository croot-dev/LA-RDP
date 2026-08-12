"""저장소 — 다이어그램의 Storage Layer."""

from __future__ import annotations

from typing import Any, Protocol


class RelationalStorePort(Protocol):
    name: str

    def init(self) -> None: ...
    def put(self, table: str, rows: list[Any]) -> int: ...
    def query(self, statement: str, params: dict[str, Any]) -> list[Any]: ...


class VectorStorePort(Protocol):
    name: str
    dimension: int

    def upsert(self, records: list[Any]) -> int: ...
    def search(self, embedding: list[float], limit: int) -> list[Any]: ...
    def build_indexes(self) -> None: ...


class GraphStorePort(Protocol):
    name: str

    def put_edges(self, edges: list[Any]) -> int: ...
    def neighbors(self, node_id: str, depth: int) -> list[Any]: ...


class ObjectStorePort(Protocol):
    """산출물이 «실제로» 놓이는 곳. 계약의 `ArtifactRef.uri` 가 여기를 가리킨다.

    `put_bytes` / `get_bytes` 는 기본 버킷에 키로만 접근한다. 오케스트레이터의
    핸드오프 봉투와 엔진의 산출물이 같은 문을 쓰게 해서, 저장소 추상화가
    두 벌이 되는 것을 막는다. 봉투는 «포인터»이지 데이터가 아니다 —
    상한은 io_manager.py 가 강제한다.
    """

    name: str

    def put(self, bucket: str, key: str, data: bytes) -> str: ...
    def get(self, uri: str) -> bytes: ...

    def put_bytes(self, key: str, data: bytes) -> str: ...
    def get_bytes(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def uri_for(self, key: str) -> str: ...
    def key_for(self, uri: str) -> str: ...
