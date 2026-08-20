"""DataConnector 의 포트 — **헥사곤이 바깥과 만나는 계약.**

`ardp.core.ports` 는 «파이프라인이 부르는 것»이다. 여기 있는 것은 DataConnector
자신의 도메인이 부르는 것이므로 이 모듈에 산다. 컴포넌트마다 포트가 다른 이유가
그것이다 — 포트는 «누가 필요로 하는가»의 자리이지 «무엇을 구현하는가»의 자리가 아니다.

`service` 는 이 둘만 안다. 파일시스템도 Postgres 도 모른다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from typing import BinaryIO, Protocol

from ardp.connector.domain import (
    Connection,
    ConnectionCheck,
    Scan,
    ScannedFile,
    Spec,
    SpecFile,
)


class SourceScannerPort(Protocol):
    """원천을 «훑는다». 아무것도 가져오지 않는다 — 목록만 만든다.

    수집(바이트를 옮기는 일)과 나누는 이유는 사람이 사이에 끼기 때문이다.
    고객은 목록을 보고 «고른 뒤에» 확정한다. 훑기와 가져오기가 한 동작이면
    237개 중 4개를 원하는 사람이 237개를 받고 나서 지워야 한다.
    """

    kind: str

    def check(self, connection: Connection) -> ConnectionCheck:
        """닿는가. **싸야 한다** — 등록 모달의 버튼 하나가 이것을 부른다."""
        ...

    def scan(
        self,
        connection: Connection,
        *,
        include_archives: bool = False,
        unreadable: list[str] | None = None,
    ) -> Iterator[ScannedFile]:
        """하위 전부를 재귀로 훑는다.

        ── `unreadable` 을 «받아서 채우는» 이유 ──────────────────────
        제너레이터는 결과를 하나만 돌려준다. 읽지 못한 디렉터리를 예외로 던지면
        스캔 전체가 멈추고, 조용히 넘기면 권한 문제가 「폴더가 비었네」로 보인다.
        둘 다 틀렸으므로 «옆으로» 돌려준다. 호출자가 소유하는 리스트여서
        어댑터에 상태가 남지 않는다.
        """
        ...

    def open(self, connection: Connection, path: str) -> AbstractContextManager[BinaryIO]:
        """파일 하나를 **스트림으로** 연다.

        바이트를 통째로 돌려주지 않는 이유는 크기다. 화면의 목록에 512MB 짜리
        압축 파일이 있다 — 그것을 메모리에 올리면 컴포넌트가 파일 하나 때문에 죽고,
        그 실패는 «가장 큰 파일에서만» 나타나 재현이 어렵다.
        """
        ...


class ObjectWriterPort(Protocol):
    """수집의 «목적지». 쓰기만 한다 — 읽는 쪽은 파이프라인의 일이다.

    `ardp.core.ports.ObjectStorePort` 를 그대로 쓰지 않는 이유는 스트림이다.
    그쪽은 아티팩트(작고 많은 JSONL)를 위한 계약이라 바이트를 통째로 다룬다.
    원본 파일은 크기가 다르므로 계약도 달라야 한다.
    """

    def put_stream(self, key: str, stream: BinaryIO) -> str:
        """스트림을 그대로 흘려 넣고 **URI 를 돌려준다.**"""
        ...

    def uri_for(self, key: str) -> str: ...


class SpecStorePort(Protocol):
    """제어면의 영속. **화면이 다시 열렸을 때 같은 것이 보여야 한다.**

    목록 조회에 페이지·검색이 들어 있는 이유는 화면이 그렇게 생겼기 때문이다
    (237개 · 12페이지 · 파일 검색). 전부 읽어 와서 파이썬에서 자르면 원천이
    커질수록 `ardp-app-api` 의 메모리가 목록 크기를 따라간다.
    """

    # ── 연결 ───────────────────────────────────────────────────────
    def put_connection(self, connection: Connection) -> Connection: ...
    def get_connection(self, connection_id: str) -> Connection | None: ...
    def list_connections(self) -> list[Connection]: ...
    def delete_connection(self, connection_id: str) -> int:
        """연결을 지우면 그 아래 정의·파일도 같이 사라진다.

        남겨 두면 「어느 원천의 것인지 모르는 정의」가 목록에 쌓인다. 그것은
        고객에게 «지울 수도 없는 잔해»로 보인다.
        """
        ...

    # ── 정의 ───────────────────────────────────────────────────────
    def put_spec(self, spec: Spec) -> Spec: ...
    def get_spec(self, spec_id: str) -> Spec | None: ...
    def list_specs(self, *, state: str = "") -> list[Spec]:
        """`state` 가 비면 전부. 확정된 것만 묻는 곳이 여럿이라 필터를 여기 둔다."""
        ...

    # ── 스캔 ───────────────────────────────────────────────────────
    def put_scan(self, scan: Scan) -> Scan: ...
    def get_scan(self, scan_id: str) -> Scan | None: ...

    # ── 정의에 담긴 파일 ───────────────────────────────────────────
    def replace_spec_files(self, spec_id: str, files: list[SpecFile]) -> int:
        """스캔 결과로 **통째로 갈아끼운다.**

        합치지 않는 이유: 원천에서 사라진 파일이 목록에 남으면 확정 목록이
        «있지도 않은 것»을 가리키고, 그 사실은 수집 단계에서야 드러난다.
        고객의 선택은 서비스가 스캔 «전»에 읽어 두었다가 다시 얹는다.
        """
        ...

    def list_spec_files(
        self,
        spec_id: str,
        *,
        query: str = "",
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[SpecFile], int]:
        """(페이지, 전체 개수). 화면이 «총 237개» 를 그리려면 둘 다 필요하다."""
        ...

    def set_selection(self, spec_id: str, file_ids: list[str], *, selected: bool) -> int: ...
    def set_excluded(self, spec_id: str, file_ids: list[str], *, excluded: bool) -> int: ...
    def mark_collected(
        self, file_id: str, *, object_key: str, source_hash: str, collected_at: str
    ) -> None: ...


__all__ = ["ObjectWriterPort", "SourceScannerPort", "SpecStorePort"]
