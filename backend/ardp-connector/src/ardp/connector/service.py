"""DataConnector 의 유즈케이스 — **헥사곤 안쪽. 프레임워크를 모른다.**

FastAPI 도, Postgres 도, 파일시스템도 여기서는 보이지 않는다. 포트 둘
(`SourceScannerPort` · `SpecStorePort`)만 안다. 그래서 이 파일은 컴포넌트 API 가
부르든 파이프라인이 부르든 «같은 로직»이다 — 로직이 두 벌이 되는 순간 둘은 갈린다.

── 화면의 3단계가 여기 그대로 있다 ─────────────────────────────────
    연결   register_connection · check_connection
    선택   start_scan → run_scan → list_files → set_selected/set_excluded
    확정   apply
"""

from __future__ import annotations

import hashlib
import uuid

from ardp.connector.domain import (
    CollectState,
    Connection,
    ConnectionCheck,
    ConnectionKind,
    ConnectionState,
    Scan,
    ScanState,
    ScanSummary,
    Spec,
    SpecFile,
    SpecOptions,
    SpecState,
    utc_now,
)
from ardp.connector.ports import ObjectWriterPort, SourceScannerPort, SpecStorePort


class ConnectorError(RuntimeError):
    """제어면의 요청이 성립하지 않는다. `ardp-app-api` 가 4xx 로 옮긴다."""


class NotFound(ConnectorError):
    """가리키는 것이 없다."""


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:12]}"


def file_id_for(spec_id: str, path: str) -> str:
    """**경로에서 결정적으로 만든다.** 다시 스캔해도 같은 파일은 같은 id 다.

    매번 새로 만들면 화면이 들고 있던 체크 상태가 재스캔 한 번에 전부 무효가 된다.
    「스캔했더니 선택이 풀렸다」는 고객이 가장 먼저 신고하는 종류의 버그다.
    """
    seed = f"{spec_id}\0{path}".encode()
    return f"f-{hashlib.sha256(seed).hexdigest()[:16]}"


def object_key_for(spec_id: str, path: str) -> str:
    """원본이 놓일 자리. **원천의 구조를 그대로 비춘다.**

    해시 기반 배치보다 낫다 — 사고가 났을 때 filer UI 에서 눈으로 따라갈 수 있다.
    불변성은 `source_hash` 가 이미 보장하므로 키가 그것을 또 할 필요가 없다.
    """
    return f"sources/{spec_id}/{path.lstrip('/')}"


class _Hashing:
    """읽으면서 «동시에» 해싱한다.

    올린 뒤 다시 읽어서 해싱하면 원본을 두 번 읽게 되고, 그 사이에 원천이
    바뀌면 해시가 «올린 것»이 아니라 «그다음 것»을 가리킨다.
    """

    def __init__(self, inner) -> None:
        self._inner = inner
        self._digest = hashlib.sha256()

    def read(self, size: int = -1) -> bytes:
        chunk = self._inner.read(size)
        self._digest.update(chunk)
        return chunk

    @property
    def source_hash(self) -> str:
        return f"sha256:{self._digest.hexdigest()}"


class DataConnectorService:
    """제어면 전부. **상태는 저장소에 있고 여기에는 없다.**"""

    def __init__(
        self,
        store: SpecStorePort,
        scanner: SourceScannerPort,
        objects: ObjectWriterPort | None = None,
    ) -> None:
        self._store = store
        self._scanner = scanner
        self._objects = objects

    # ── 연결 ───────────────────────────────────────────────────────
    def register_connection(
        self, name: str, root_path: str, kind: ConnectionKind = ConnectionKind.FILESYSTEM
    ) -> Connection:
        """**허용 루트 검사를 여기서 통과시킨다.**

        저장한 뒤에 검사하면 화면에는 이미 등록된 것으로 보이고, 실패는 스캔에서야
        나타난다. 그때는 「연결은 됐는데 스캔이 안 된다」로 읽혀 원인이 흐려진다.
        """
        if kind is not ConnectionKind.FILESYSTEM:
            raise ConnectorError(f"{kind} 원천은 아직 구현되지 않았다 — 지금은 filesystem 뿐이다")

        check = self._scanner.check(
            Connection(id="_probe", name=name, kind=kind, root_path=root_path)
        )
        connection = Connection(
            id=_new_id("conn"),
            name=name,
            kind=kind,
            root_path=root_path,
            state=ConnectionState.OK if check.ok else ConnectionState.ERROR,
            message=check.message,
            checked_at=utc_now(),
        )
        if not check.ok:
            raise ConnectorError(f"원천에 닿지 못했다 — {check.message}")
        return self._store.put_connection(connection)

    def check_connection(self, connection_id: str) -> ConnectionCheck:
        """등록된 뒤에도 원천은 사라진다. 화면의 «연결 오류» 배지가 이것을 쓴다."""
        connection = self._require_connection(connection_id)
        check = self._scanner.check(connection)
        self._store.put_connection(
            Connection(
                id=connection.id,
                name=connection.name,
                kind=connection.kind,
                root_path=connection.root_path,
                state=ConnectionState.OK if check.ok else ConnectionState.ERROR,
                message=check.message,
                checked_at=utc_now(),
            )
        )
        return check

    def list_connections(self) -> list[Connection]:
        return self._store.list_connections()

    # ── 정의 ───────────────────────────────────────────────────────
    def create_spec(
        self, name: str, connection_id: str, options: SpecOptions | None = None
    ) -> Spec:
        self._require_connection(connection_id)
        spec = Spec(
            id=_new_id("spec"),
            name=name,
            connection_id=connection_id,
            options=options or SpecOptions(),
            state=SpecState.DRAFT,
            created_at=utc_now(),
        )
        return self._store.put_spec(spec)

    def list_specs(self, *, applied_only: bool = False) -> list[Spec]:
        """확정된 것만 묻는 곳이 여럿이다 — 파이프라인 · 센서 · 화면."""
        return self._store.list_specs(state=str(SpecState.APPLIED) if applied_only else "")

    # ── 스캔 ───────────────────────────────────────────────────────
    def start_scan(self, spec_id: str) -> Scan:
        """스캔을 «접수»만 한다. 실제 훑기는 `run_scan` 이 한다.

        나누는 이유는 화면이다. 스캔은 오래 걸릴 수 있고, 화면은 그동안
        「스캔하고 있습니다」를 보여주며 취소를 받는다. 접수와 실행이 한 호출이면
        그 사이가 없다.
        """
        spec = self._require_spec(spec_id)
        scan = Scan(
            id=_new_id("scan"),
            connection_id=spec.connection_id,
            spec_id=spec.id,
            state=ScanState.RUNNING,
            started_at=utc_now(),
        )
        return self._store.put_scan(scan)

    def run_scan(self, scan_id: str) -> Scan:
        """원천을 훑고 목록을 **통째로 갈아끼운다.**

        ── 합치지 않는 이유 ─────────────────────────────────────────
        원천에서 사라진 파일이 목록에 남으면 확정 목록이 «있지도 않은 것»을
        가리키고, 그 사실은 수집 단계에서야 드러난다.

        ── 그런데 «선택»은 지킨다 ───────────────────────────────────
        고객이 237개 중 4개를 고른 뒤 재스캔했다고 선택이 풀리면 안 된다.
        파일 id 가 경로에서 결정적으로 나오므로, 같은 파일은 같은 id 로 돌아온다.
        """
        scan = self._require_scan(scan_id)
        if scan.state is not ScanState.RUNNING:
            return scan

        spec = self._require_spec(str(scan.spec_id))
        connection = self._require_connection(spec.connection_id)

        previous = {f.id: f for f in self._all_files(spec.id)}
        unreadable: list[str] = []
        files: list[SpecFile] = []
        total = 0

        try:
            for scanned in self._scanner.scan(
                connection,
                include_archives=spec.options.include_archives,
                unreadable=unreadable,
            ):
                identifier = file_id_for(spec.id, scanned.path)
                kept = previous.get(identifier)
                total += scanned.size_bytes
                files.append(
                    SpecFile(
                        id=identifier,
                        spec_id=spec.id,
                        file=scanned,
                        selected=bool(kept and kept.selected),
                        excluded=bool(kept and kept.excluded),
                    )
                )
        except Exception as exc:  # noqa: BLE001 — 어떤 실패든 «스캔 실패»로 기록한다
            return self._store.put_scan(
                _finished(scan, ScanState.FAILED, error=f"{type(exc).__name__}: {exc}")
            )

        # 취소는 훑는 «동안»에도 들어온다. 결과를 쓰기 직전에 다시 확인한다.
        if self._require_scan(scan_id).state is ScanState.CANCELLED:
            return self._require_scan(scan_id)

        self._store.replace_spec_files(spec.id, files)
        summary = ScanSummary(files=len(files), total_bytes=total, unreadable=tuple(unreadable))
        return self._store.put_scan(_finished(scan, ScanState.DONE, summary=summary))

    def cancel_scan(self, scan_id: str) -> Scan:
        scan = self._require_scan(scan_id)
        if scan.state is not ScanState.RUNNING:
            return scan
        return self._store.put_scan(_finished(scan, ScanState.CANCELLED))

    def get_scan(self, scan_id: str) -> Scan:
        return self._require_scan(scan_id)

    # ── 선택 ───────────────────────────────────────────────────────
    def list_files(
        self, spec_id: str, *, query: str = "", offset: int = 0, limit: int = 50
    ) -> tuple[list[SpecFile], int]:
        self._require_spec(spec_id)
        return self._store.list_spec_files(spec_id, query=query, offset=offset, limit=limit)

    def set_selected(self, spec_id: str, file_ids: list[str], *, selected: bool) -> int:
        self._require_spec(spec_id)
        return self._store.set_selection(spec_id, file_ids, selected=selected)

    def set_excluded(self, spec_id: str, file_ids: list[str], *, excluded: bool) -> int:
        """제외는 선택과 «따로» 둔다.

        선택을 풀면 「고른 적 없다」가 되고, 제외하면 「골랐지만 이번엔 빼겠다」가
        된다. 둘을 한 플래그로 합치면 재스캔 뒤에 그 구분이 사라진다.
        """
        self._require_spec(spec_id)
        return self._store.set_excluded(spec_id, file_ids, excluded=excluded)

    # ── 확정 ───────────────────────────────────────────────────────
    def apply(self, spec_id: str) -> Spec:
        """이 목록이 수집 대상이다. **빈 확정은 거절한다.**

        0개를 확정하는 것은 거의 언제나 실수다. 통과시키면 파이프라인이 돌고
        「아무것도 안 나왔다」로 끝나며, 그 원인을 수집 단계에서 찾게 된다.
        """
        spec = self._require_spec(spec_id)
        targets = [f for f in self._all_files(spec_id) if f.is_target]
        if not targets:
            raise ConnectorError("확정할 파일이 없다 — 선택했고 제외하지 않은 파일이 하나도 없다")
        applied = Spec(
            id=spec.id,
            name=spec.name,
            connection_id=spec.connection_id,
            options=spec.options,
            state=SpecState.APPLIED,
            created_at=spec.created_at,
        )
        return self._store.put_spec(applied)

    # ── 수집 ───────────────────────────────────────────────────────
    def collect_file(self, spec_id: str, file_id: str) -> SpecFile:
        """**파일 하나**를 원천에서 오브젝트 스토리지로 옮긴다 (DC-F101).

        Data Handler 가 파일마다 이것을 부른다. 파일 단위인 이유는 재시도다 —
        237개를 한 요청으로 받으면 200번째에서 실패했을 때 무엇을 다시 해야 하는지
        아무도 모른다.

        ── `source_hash` 를 «여기서» 만드는 이유 ────────────────────
        원본을 손에 쥔 이 순간에만 정직하게 계산할 수 있다. 뒤에서 만들면
        그것은 파이프라인이 만든 사실이지 원천의 사실이 아니고, DataPack 의
        provenance 는 «원천의 사실»만 뿌리로 삼는다.
        """
        if self._objects is None:
            raise ConnectorError("목적지가 연결되지 않았다 — ObjectWriterPort 가 없다")

        spec = self._require_spec(spec_id)
        if spec.state is not SpecState.APPLIED:
            raise ConnectorError(f"{spec_id}: 확정되지 않은 정의는 수집하지 않는다")

        target = next((f for f in self._all_files(spec_id) if f.id == file_id), None)
        if target is None:
            raise NotFound(f"파일을 찾지 못했다: {file_id}")
        if not target.is_target:
            raise ConnectorError(f"{target.file.path}: 수집 대상이 아니다 (선택 해제 또는 제외)")

        connection = self._require_connection(spec.connection_id)
        key = object_key_for(spec_id, target.file.path)
        with self._scanner.open(connection, target.file.path) as raw:
            hashing = _Hashing(raw)
            self._objects.put_stream(key, hashing)

        collected_at = utc_now()
        self._store.mark_collected(
            target.id,
            object_key=key,
            source_hash=hashing.source_hash,
            collected_at=collected_at,
        )
        return SpecFile(
            id=target.id,
            spec_id=target.spec_id,
            file=target.file,
            selected=target.selected,
            excluded=target.excluded,
            collect_state=CollectState.COLLECTED,
            object_key=key,
            source_hash=hashing.source_hash,
            collected_at=collected_at,
        )

    def get_spec_or_fail(self, spec_id: str) -> Spec:
        """파이프라인 어댑터가 spec 을 «있는 그대로» 필요로 할 때."""
        return self._require_spec(spec_id)

    def targets_of(self, spec_id: str) -> list[SpecFile]:
        """확정된 수집 대상. 파이프라인과 Data Handler 가 이것을 읽는다."""
        spec = self._require_spec(spec_id)
        if spec.state is not SpecState.APPLIED:
            raise ConnectorError(f"{spec_id}: 아직 확정되지 않았다 (state={spec.state})")
        return [f for f in self._all_files(spec_id) if f.is_target]

    # ── 내부 ───────────────────────────────────────────────────────
    def _all_files(self, spec_id: str) -> list[SpecFile]:
        """페이지 없이 전부. 확정·선택 보존처럼 «전체»가 필요한 곳에서만 쓴다."""
        found, total = self._store.list_spec_files(spec_id, offset=0, limit=1)
        if total == 0:
            return []
        found, _ = self._store.list_spec_files(spec_id, offset=0, limit=total)
        return found

    def _require_connection(self, connection_id: str) -> Connection:
        connection = self._store.get_connection(connection_id)
        if connection is None:
            raise NotFound(f"연결을 찾지 못했다: {connection_id}")
        return connection

    def _require_spec(self, spec_id: str) -> Spec:
        spec = self._store.get_spec(spec_id)
        if spec is None:
            raise NotFound(f"수집 정의를 찾지 못했다: {spec_id}")
        return spec

    def _require_scan(self, scan_id: str) -> Scan:
        scan = self._store.get_scan(scan_id)
        if scan is None:
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")
        return scan


def _finished(
    scan: Scan,
    state: ScanState,
    *,
    summary: ScanSummary | None = None,
    error: str = "",
) -> Scan:
    return Scan(
        id=scan.id,
        connection_id=scan.connection_id,
        spec_id=scan.spec_id,
        state=state,
        summary=summary or scan.summary,
        error=error,
        started_at=scan.started_at,
        ended_at=utc_now(),
    )


__all__ = [
    "ConnectorError",
    "DataConnectorService",
    "NotFound",
    "file_id_for",
    "object_key_for",
]
