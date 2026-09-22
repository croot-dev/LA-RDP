"""유즈케이스. HTTP 도 SQL 문자열도 모른다.

**유형별 분기가 여기 생기면 안 된다.** 레지스트리에 묻고 드라이버가 처리한다.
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
        # 모르는 유형이면 UnknownConnectionType 이 여기서 난다 (422).
        driver = get_driver(connection_type)
        # 설정 검증보다 먼저 본다. 방향이 애초에 불가능한데 config 가 틀렸다고
        # 알려주면 사용자가 config 를 고치고 다시 막힌다.
        self._check_direction(driver, connection_type, direction_type)
        validated = self._validate(driver, config)

        # **등록 시점에 실제로 붙어 본다.** 방향을 적어 두기만 하면 그 방향으로
        # 쓸 수 있는지는 아무도 확인하지 않고, 그 사실이 수집이나 적재가 돌 때
        # 드러난다.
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
        # `UnknownConnectionType` 이 아니라 `InvalidQuery` 다. 등록은 특정 유형으로
        # 만들어 달라는 요청이라 유형 자체가 잘못이지만, 목록은 특정 조건으로
        # 걸러 달라는 요청이라 잘못된 것은 쿼리 파라미터이기 때문이다.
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
        """목록에 보여줄 두 줄을 만듭니다.

        `config` 가 현재 드라이버 모델과 맞지 않아도 여기서 예외를 올리지 않습니다.
        이 값은 목록의 각 행마다 계산되므로, 한 행이 예외를 올리면 목록 전체가
        500이 되고 사용자는 그 행을 찾을 수도 고칠 수도 없게 됩니다.

        `config` 는 jsonb 라 마이그레이션을 따라가지 않습니다. 드라이버 모델에서
        필드를 바꾸면 이미 저장된 행이 그 순간 모델과 어긋납니다. 그런 행도
        목록에서 숨기지 않고, 사용자가 무엇이 문제인지 알 수 있는 문구를 대신
        넣습니다. 삭제는 여전히 가능해야 하므로 행 자체는 그대로 둡니다.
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

        # **원천을 향하는 값이 바뀔 때만 붙어 본다.** 등록만 검사하고 수정을 열어 두면
        # 못 붙는 커넥션이 수정으로 들어오고, 등록 검사는 한 단계 늘린 것으로 끝난다.
        # 반대로 이름이나 설명까지 붙어 보면, 원천이 죽어 있는 동안 고장 난 커넥션의
        # 이름조차 고치지 못해 정리할 방법이 없어진다.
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
            # 비밀번호가 오지 않으면 기존 값을 유지한다. 그러지 않으면 이름만
            # 고치려다 비밀번호까지 지워진다.
            keep_secret=not secret_given,
        )
        if updated is None:
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")
        return updated

    async def delete(self, connection_id: int) -> None:
        if not await self._repository.delete(connection_id):
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")

    async def secret_of(self, connection_id: int) -> str | None:
        """평문 값은 **드라이버를 부르는 그 순간에만** 조회한다."""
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
        """등록하기 전에 하는 연결 시험이다. **아무것도 저장하지 않는다.**

        등록과 **같은 검사**를 부른다. 둘이 갈리면 테스트를 통과한 값이
        등록에서 거절되고, 사용자는 어느 쪽을 믿어야 할지 모르게 된다.
        설정 모델만 `probe_config_model` 을 쓴다. Jira 는 프로젝트 없이 로그인만 확인할 수 있다.
        """
        driver = get_driver(connection_type)
        self._check_direction(driver, connection_type, direction_type)
        validated = self._validate(driver, config, driver.probe_config_model)
        return await self._timed(driver, validated, secret, direction_type, path)

    async def probe_saved(
        self, connection_id: int, *, path: str | None
    ) -> tuple[ProbeResult, int, Connection]:
        """등록된 커넥션의 연결 시험이다. **결과를 상태로 기록하며**, 목록 화면의
        배지가 이 값을 보여준다."""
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
        """접속정보의 모양은 **드라이버가** 정한다."""
        try:
            return (model or driver.config_model).model_validate(config)
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors() if error["loc"])
            raise InvalidConfig(f"접속 정보가 올바르지 않다: {fields}") from exc
