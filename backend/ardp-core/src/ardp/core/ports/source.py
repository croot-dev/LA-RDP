"""수집 — 다이어그램의 Connector."""

from __future__ import annotations

from typing import Any, Protocol


class ConnectorPort(Protocol):
    """원천에서 «받아 온다». 여기서 만들어지는 사실은 provenance 뿐이다.

    `ingest` 가 `SourceDocument` 를 돌려주고, 그 안의 `source_hash` 가
    DataPack provenance 구획의 뿌리가 된다. 커넥터가 해시를 남기지 않으면
    「원본까지 돌아갈 수 있어?」에 영원히 답할 수 없다.
    """

    name: str

    def discover(self) -> list[Any]: ...
    def ingest(self, specs: list[Any] | None = None) -> list[Any]: ...
    def list_sources(self) -> list[str]: ...
