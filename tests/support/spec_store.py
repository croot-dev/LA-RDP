"""`SpecStorePort` 의 인메모리 구현 — **서비스 로직만 보기 위한 대역.**

Postgres 어댑터가 붙어도 이것은 남는다. 서비스의 규칙(선택 보존 · 통째 교체 ·
빈 확정 거절)은 저장소와 무관하고, 그 규칙을 검사하는 데 DB 를 띄우는 것은
검사를 «가끔 도는 것»으로 만든다.

같은 포트의 두 구현이 같은 계약을 지키는지는 `tests/contract` 가 본다.
"""

from __future__ import annotations

from ardp.connector.domain import CollectState, Connection, Scan, Spec, SpecFile


class InMemorySpecStore:
    """`SpecStorePort`. **목록은 언제나 경로 순이다.**

    저장 순서를 그대로 돌려주면 Postgres 어댑터(`ORDER BY path`)와 다르게 행동하고,
    그 차이는 페이지네이션에서 드러난다 — 「2페이지에 1페이지의 행이 다시 나온다」.
    `tests/contract/test_spec_store.py` 가 두 구현에 같은 검사를 돌려 이것을 잡았다.
    """

    def __init__(self) -> None:
        self.connections: dict[str, Connection] = {}
        self.specs: dict[str, Spec] = {}
        self.scans: dict[str, Scan] = {}
        self.files: dict[str, list[SpecFile]] = {}

    # ── 연결 ───────────────────────────────────────────────────────
    def put_connection(self, connection: Connection) -> Connection:
        self.connections[connection.id] = connection
        return connection

    def get_connection(self, connection_id: str) -> Connection | None:
        return self.connections.get(connection_id)

    def list_connections(self) -> list[Connection]:
        return list(self.connections.values())

    def delete_connection(self, connection_id: str) -> int:
        """Postgres 의 `ON DELETE CASCADE` 와 «같은 결과»여야 한다."""
        if connection_id not in self.connections:
            return 0
        del self.connections[connection_id]
        gone = [s.id for s in self.specs.values() if s.connection_id == connection_id]
        for spec_id in gone:
            self.specs.pop(spec_id, None)
            self.files.pop(spec_id, None)
        return 1

    # ── 정의 ───────────────────────────────────────────────────────
    def put_spec(self, spec: Spec) -> Spec:
        self.specs[spec.id] = spec
        return spec

    def get_spec(self, spec_id: str) -> Spec | None:
        return self.specs.get(spec_id)

    def list_specs(self, *, state: str = "") -> list[Spec]:
        rows = sorted(self.specs.values(), key=lambda s: s.name)
        return [s for s in rows if not state or str(s.state) == state]

    # ── 스캔 ───────────────────────────────────────────────────────
    def put_scan(self, scan: Scan) -> Scan:
        self.scans[scan.id] = scan
        return scan

    def get_scan(self, scan_id: str) -> Scan | None:
        return self.scans.get(scan_id)

    # ── 파일 ───────────────────────────────────────────────────────
    def replace_spec_files(self, spec_id: str, files: list[SpecFile]) -> int:
        self.files[spec_id] = sorted(files, key=lambda f: f.file.path)
        return len(files)

    def list_spec_files(
        self, spec_id: str, *, query: str = "", offset: int = 0, limit: int = 50
    ) -> tuple[list[SpecFile], int]:
        rows = self.files.get(spec_id, [])
        if query:
            needle = query.lower()
            rows = [
                f
                for f in rows
                if needle in f.file.name.lower() or needle in f.file.path.lower()
            ]
        return rows[offset : offset + limit], len(rows)

    def set_selection(self, spec_id: str, file_ids: list[str], *, selected: bool) -> int:
        return self._update(spec_id, file_ids, selected=selected)

    def set_excluded(self, spec_id: str, file_ids: list[str], *, excluded: bool) -> int:
        return self._update(spec_id, file_ids, excluded=excluded)

    def mark_collected(
        self, file_id: str, *, object_key: str, source_hash: str, collected_at: str
    ) -> None:
        for spec_id, rows in self.files.items():
            for index, row in enumerate(rows):
                if row.id == file_id:
                    self.files[spec_id][index] = _replace(
                        row,
                        collect_state=CollectState.COLLECTED,
                        object_key=object_key,
                        source_hash=source_hash,
                        collected_at=collected_at,
                    )
                    return

    def _update(self, spec_id: str, file_ids: list[str], **changes: object) -> int:
        wanted, changed = set(file_ids), 0
        rows = self.files.get(spec_id, [])
        for index, row in enumerate(rows):
            if row.id in wanted:
                rows[index] = _replace(row, **changes)
                changed += 1
        return changed


def _replace(row: SpecFile, **changes: object) -> SpecFile:
    fields = {
        "id": row.id,
        "spec_id": row.spec_id,
        "file": row.file,
        "selected": row.selected,
        "excluded": row.excluded,
        "collect_state": row.collect_state,
        "object_key": row.object_key,
        "source_hash": row.source_hash,
        "collected_at": row.collected_at,
    }
    fields.update(changes)
    return SpecFile(**fields)  # type: ignore[arg-type]


__all__ = ["InMemorySpecStore"]
