"""커넥션 등록, 수정, 삭제, 연결 테스트를 처리한다. HTTP 와 SQL 에 의존하지 않는다.

커넥션 유형별 분기는 두지 않는다. 레지스트리에서 드라이버를 찾아 드라이버가 처리한다.
"""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, ValidationError

from src.domain import Connection, Page
from src.drivers.base import ConnectionInfo, Driver, ProbeResult
from src.drivers.registry import REGISTRY, get_driver
from src.enums import ConnectionStatus, status_from_probe
from src.errors import (
    DirectionUnverified,
    InvalidConfig,
    InvalidQuery,
    NotFound,
    UnknownConnectionType,
    UnsupportedDirection,
)
from src.repositories.connections import ConnectionRepository


class ConnectionService:
    def __init__(
        self,
        repository: ConnectionRepository,
        *,
        warn_latency_ms: int = 1000,
        probe_timeout_seconds: int = 10,
    ) -> None:
        self._repository = repository
        self._warn_latency_ms = warn_latency_ms
        self._probe_timeout_seconds = probe_timeout_seconds

    async def create(
        self,
        *,
        name: str,
        connection_type: str,
        direction_type: str,
        config: dict[str, Any],
        secret: str | None,
        description: str,
    ) -> Connection:
        # 모르는 유형이면 `get_driver` 가 UnknownConnectionType(422)을 낸다.
        driver = get_driver(connection_type)
        # 방향 지원 여부를 설정 검증보다 먼저 확인한다. 지원하지 않는 방향인데 config 오류를 먼저
        # 알리면 사용자가 config 를 고친 뒤 다시 거절되기 때문이다.
        self._check_direction(driver, connection_type, direction_type)
        validated = self._validate(driver, config)

        # 등록할 때 원천에 실제로 접속해 확인한다. 확인하지 않으면 그 방향으로 쓸 수 없다는
        # 사실을 수집이나 적재를 실행할 때야 알게 되기 때문이다.
        verified = await driver.verify_direction(
            validated,
            secret,
            direction_type=direction_type,
            timeout_seconds=self._probe_timeout_seconds,
        )
        if not verified.connected:
            raise DirectionUnverified(verified.detail)

        return await self._repository.insert(
            name=name,
            connection_type=connection_type,
            direction_type=direction_type,
            config=validated.model_dump(mode="json"),
            secret=secret,
            description=description,
        )

    async def list_page(
        self,
        *,
        q: str = "",
        connection_type: str = "",
        direction_type: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> Page:
        # 모르는 유형이면 `UnknownConnectionType` 이 아니라 `InvalidQuery` 를 낸다. 목록 조회에서
        # 잘못된 것은 등록할 유형이 아니라 쿼리 파라미터이기 때문이다.
        if connection_type and connection_type not in REGISTRY:
            known = ", ".join(sorted(REGISTRY))
            raise InvalidQuery(f"모르는 connection_type 이다: {connection_type} (아는 것: {known})")
        if status and status not in {s.value for s in ConnectionStatus}:
            known = ", ".join(sorted(s.value for s in ConnectionStatus))
            raise InvalidQuery(f"모르는 status 다: {status} (아는 것: {known})")

        items, total = await self._repository.list_page(
            q=q,
            connection_type=connection_type,
            direction_type=direction_type,
            status=status,
            page=page,
            size=size,
        )
        return Page(items=items, page=page, size=size, total=total)

    async def get(self, connection_id: int) -> Connection:
        connection = await self._repository.get(connection_id)
        if connection is None:
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")
        return connection

    def info_of(self, connection: Connection) -> ConnectionInfo:
        """커넥션 목록의 접속 정보 두 줄을 만든다. `config` 를 해석할 수 없어도 예외를 내지 않는다.

        jsonb `config` 는 드라이버 모델이 바뀌어도 마이그레이션되지 않는다. 한 행의 예외로 목록
        전체가 500 이 되면 그 행을 찾아 삭제할 수도 없으므로, 대신 해석 실패 문구를 반환한다.
        """
        try:
            driver = get_driver(connection.connection_type)
            return driver.summarize(driver.config_model.model_validate(connection.config))
        except (ValidationError, UnknownConnectionType):
            return ConnectionInfo(
                primary=f"{connection.connection_type} #{connection.connection_id}",
                secondary="접속 정보를 읽지 못했다 (config 가 현재 드라이버와 맞지 않는다)",
            )

    async def update(
        self,
        connection_id: int,
        *,
        name: str | None,
        config: dict[str, Any] | None,
        secret: str | None,
        description: str | None,
        secret_given: bool,
    ) -> Connection:
        current = await self.get(connection_id)
        driver = get_driver(current.connection_type)

        merged = config if config is not None else current.config
        validated = self._validate(driver, merged)

        # 접속 정보(config, secret)가 바뀔 때만 원천에 접속해 확인한다. 수정을 확인하지 않으면
        # 접속할 수 없는 커넥션이 수정으로 저장되고, 이름이나 설명 수정까지 확인하면 원천이
        # 중단된 동안 커넥션 이름조차 고칠 수 없기 때문이다.
        if config is not None or secret_given:
            verified = await driver.verify_direction(
                validated,
                secret if secret_given else await self.secret_of(connection_id),
                # 방향은 수정 대상이 아니다. 지금 저장된 값으로 확인한다.
                direction_type=current.direction_type,
                timeout_seconds=self._probe_timeout_seconds,
            )
            if not verified.connected:
                raise DirectionUnverified(verified.detail)

        updated = await self._repository.update(
            connection_id,
            name=name if name is not None else current.name,
            config=validated.model_dump(mode="json"),
            secret=secret,
            description=description if description is not None else current.description,
            # 요청에 secret 이 없으면 기존 값을 유지한다. 그러지 않으면 이름만 고치는 요청이
            # 비밀번호까지 지운다.
            keep_secret=not secret_given,
        )
        if updated is None:
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")
        return updated

    async def delete(self, connection_id: int) -> None:
        if not await self._repository.delete(connection_id):
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")

    async def secret_of(self, connection_id: int) -> str | None:
        """커넥션의 자격증명을 조회한다. 평문 값은 드라이버를 호출할 때만 조회한다."""
        return await self._repository.get_secret(connection_id)

    async def probe_config(
        self,
        *,
        connection_type: str,
        direction_type: str,
        config: dict[str, Any],
        secret: str | None,
        path: str | None,
    ) -> tuple[ProbeResult, int]:
        """등록 전 연결 테스트를 실행하고 결과는 저장하지 않는다.

        통과한 값이 등록에서 거절되지 않도록 등록과 같은 검사를 호출한다. Jira 프로젝트를 아직
        고르지 않았을 수 있어 설정은 `probe_config_model` 로 검증한다.
        """
        driver = get_driver(connection_type)
        self._check_direction(driver, connection_type, direction_type)
        validated = self._validate(driver, config, driver.probe_config_model)
        return await self._timed(driver, validated, secret, direction_type, path)

    async def probe_saved(
        self, connection_id: int, *, path: str | None
    ) -> tuple[ProbeResult, int, Connection]:
        """등록된 커넥션의 연결 테스트를 실행하고 결과를 커넥션 상태로 기록한다.

        응답 시간이 `warn_latency_ms` 를 넘으면 연결은 성공했지만 응답이 느린 상태(warning)로
        기록한다.
        """
        connection = await self.get(connection_id)
        driver = get_driver(connection.connection_type)
        validated = self._validate(driver, connection.config)
        secret = await self._repository.get_secret(connection_id)

        result, latency_ms = await self._timed(
            driver, validated, secret, connection.direction_type, path
        )

        updated = await self._repository.record_probe(
            connection_id,
            status=str(status_from_probe(result.connected, latency_ms, self._warn_latency_ms)),
            latency_ms=latency_ms,
            error=None if result.connected else result.detail,
        )
        assert updated is not None
        return result, latency_ms, updated

    async def _timed(
        self,
        driver: Driver,
        config: BaseModel,
        secret: str | None,
        direction_type: str,
        path: str | None,
    ) -> tuple[ProbeResult, int]:
        started = time.perf_counter()
        result = await driver.verify_direction(
            config,
            secret,
            direction_type=direction_type,
            path=path,
            timeout_seconds=self._probe_timeout_seconds,
        )
        return result, int((time.perf_counter() - started) * 1000)

    @staticmethod
    def _check_direction(driver: Driver, connection_type: str, direction_type: str) -> None:
        if direction_type not in driver.supported_directions:
            allowed = ", ".join(sorted(driver.supported_directions))
            raise UnsupportedDirection(
                f"{connection_type} 은 {direction_type} 으로 쓸 수 없다 (지원: {allowed})"
            )

    @staticmethod
    def _validate(
        driver: Driver, config: dict[str, Any], model: type[BaseModel] | None = None
    ) -> BaseModel:
        """접속 정보를 드라이버의 설정 모델로 검증한다. 접속 정보 형식은 드라이버가 정한다."""
        try:
            return (model or driver.config_model).model_validate(config)
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors() if error["loc"])
            raise InvalidConfig(f"접속 정보가 올바르지 않다: {fields}") from exc
