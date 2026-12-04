"""스캔 시작, 취소, 재실행, 항목 조회와 선택 요청을 처리한다.

탐색 실행은 `ScanRunner` 가 한다. 응답 코드 규격은 `docs/contract/api.md` 에 있다.
"""

from __future__ import annotations

from src.domain import Page, Scan
from src.drivers.registry import get_driver
from src.enums import ScanStatus
from src.errors import InvalidQuery, NotFound, ScanAlreadyRunning, ScanNotCancellable
from src.repositories.scans import ScanRepository
from src.services.connections import ConnectionService
from src.services.scans.runner import ScanRunner


class ScanService:
    def __init__(
        self,
        repository: ScanRepository,
        connections: ConnectionService,
        runner: ScanRunner | None = None,
    ) -> None:
        self._repository = repository
        self._connections = connections
        self._runner = runner

    async def start(self, *, connection_id: int, source_path: str | None) -> Scan:
        """스캔 요청을 접수해 queued 행을 만들고, 러너가 있으면 백그라운드 탐색을 시작한다.

        커넥션 상태가 error 여도 거절하지 않는다. 커넥션 상태는 마지막 연결 테스트 결과를 보여 줄 뿐
        스캔을 막는 조건이 아니기 때문이다.
        """
        connection = await self._connections.get(connection_id)

        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)
        # 탐색을 시작할 경로는 드라이버가 정한다. 서비스가 `base_path` 같은 유형별 설정
        # 이름을 알게 되면 원천 유형별 분기가 서비스에 생기기 때문이다.
        resolved = driver.resolve_path(config, source_path)

        scan = await self._repository.insert(connection_id=connection_id, source_path=resolved)
        if self._runner is not None:
            secret = await self._connections.secret_of(connection_id)
            self._runner.launch(scan, connection, secret)
        return scan

    async def get(self, scan_id: int) -> Scan:
        scan = await self._repository.get(scan_id)
        if scan is None:
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")
        return scan

    async def cancel(self, scan_id: int) -> Scan:
        """스캔 상태를 cancelled 로 바꾸고 그때까지 저장된 항목을 지운다.

        실행 중인 탐색은 배치 경계에서 cancelled 를 확인하고 멈춘다. 조건부 UPDATE 가 행을 갱신하지
        못하면, 스캔이 없을 때 404, 이미 cancelled 이면 200, 다른 종료 상태이면 409 를 낸다.
        """
        cancelled = await self._repository.cancel(scan_id)
        if cancelled is not None:
            return cancelled

        # 조건부 UPDATE 가 행을 갱신하지 못했다. 스캔이 없거나 이미 끝난 경우다.
        current = await self.get(scan_id)  # 스캔이 없으면 여기서 404 를 낸다
        if current.status is ScanStatus.CANCELLED:
            # 이미 cancelled 이면 현재 스캔을 그대로 반환한다. 같은 취소 요청을 반복하거나 동시에
            # 보내도 같은 응답을 주기 위해서다.
            return current
        raise ScanNotCancellable(f"이미 끝난 스캔이라 취소할 수 없다 ({current.status}): {scan_id}")

    async def list_items(
        self,
        scan_id: int,
        *,
        q: str = "",
        include_archives: bool = False,
        page: int = 1,
        size: int = 10,
    ) -> tuple[Page, int]:
        await self.get(scan_id)  # 스캔이 없으면 404 를 낸다
        items, total = await self._repository.list_items(
            scan_id, q=q, include_archives=include_archives, page=page, size=size
        )
        selected = await self._repository.selected_count(scan_id)
        return Page(items=items, page=page, size=size, total=total), selected

    async def set_selection(
        self,
        scan_id: int,
        *,
        is_selected: bool,
        item_ids: list[int] | None,
        q: str,
        include_archives: bool,
    ) -> tuple[int, int]:
        await self.get(scan_id)
        changed = await self._repository.set_selection(
            scan_id,
            is_selected=is_selected,
            item_ids=item_ids,
            q=q,
            include_archives=include_archives,
        )
        return changed, await self._repository.selected_count(scan_id)

    async def rerun(self, scan_id: int) -> tuple[Scan, int]:
        """같은 커넥션과 경로로 새 스캔 행을 만들어 다시 탐색한다. 이전 스캔은 그대로 남는다.

        이전 스캔의 선택 상태는 옮기지 않는다. 같은 스캔의 재실행 요청 2건이 동시에 오면 둘 다 새
        스캔을 만들 수 있다. 이 경우를 막을지는 아직 정하지 않았다.
        """
        previous = await self.get(scan_id)
        if previous.status in (ScanStatus.QUEUED, ScanStatus.RUNNING):
            raise ScanAlreadyRunning(f"이미 실행 대기 중이거나 도는 스캔이다: {scan_id}")

        connection = await self._connections.get(previous.connection_id)
        fresh = await self._repository.insert(
            connection_id=previous.connection_id, source_path=previous.source_path
        )
        if self._runner is not None:
            secret = await self._connections.secret_of(previous.connection_id)
            self._runner.launch(fresh, connection, secret)
        return fresh, previous.scan_id

    async def list_scans(
        self,
        *,
        scan_ids: list[int] | None = None,
        connection_id: int | None = None,
        source_path: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> Page:
        if status and status not in {s.value for s in ScanStatus}:
            known = ", ".join(sorted(s.value for s in ScanStatus))
            raise InvalidQuery(f"모르는 status 다: {status} (아는 것: {known})")
        items, total = await self._repository.list_scans(
            scan_ids=scan_ids,
            connection_id=connection_id,
            source_path=source_path,
            status=status,
            page=page,
            size=size,
        )
        return Page(items=items, page=page, size=size, total=total)

    async def delete(self, scan_id: int) -> None:
        if not await self._repository.delete(scan_id):
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")
