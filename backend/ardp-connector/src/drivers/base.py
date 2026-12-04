"""원천 유형별 드라이버가 구현할 프로토콜과 주고받는 값 타입을 정의한다.

유형별 분기는 드라이버 안에서 끝낸다. 드라이버가 `Sink` 에 직접 쓰는 이유는
`docs/design/0002-collection.md` 의 `왜 끌어오지 않고 밀어내는가` 절에 있다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, NamedTuple, Protocol, runtime_checkable

from pydantic import BaseModel

from src.enums import ProbeCode


class Column(NamedTuple):
    """스캔 목록 화면의 열 하나다. `field` 는 scan_items 의 컬럼 이름이다.

    화면은 `type` 으로 표시 형식을 정한다. `bytes` 는 `248 MB`, `datetime` 은 `2026-07-20 10:15`
    형식이다. 그래서 프론트엔드에 원천 유형별 표시 규칙을 둘 필요가 없다.
    """

    field: str
    label: str
    type: str  # text | bytes | datetime | number


class ConnectionInfo(NamedTuple):
    """커넥션 목록 화면의 CONNECTION INFO 열에 표시하는 두 줄이다."""

    primary: str
    secondary: str


class Option(NamedTuple):
    """등록 폼의 드롭다운 항목 하나다.

    `value` 는 `config` 에 저장할 값이고 `label` 은 화면에 표시할 문자열이다.
    """

    value: str
    label: str


@dataclass(frozen=True)
class ProbeResult:
    """연결 테스트 결과다. 접속하지 못한 경우도 예외가 아니라 이 결과로 반환한다.

    `connected` 는 네트워크 도달 여부가 아니라, 이 설정으로 접속해 해당 경로까지 사용할 수
    있는지를 뜻한다. 인증 실패와 경로 없음도 `False` 다.
    """

    connected: bool
    detail: str
    path_checked: bool = False
    #: 기본값은 UNKNOWN 이다. 결과 코드를 분류하지 않은 드라이버가 성공처럼 보이지 않게
    #: 하기 위해서다. 코드가 UNKNOWN 이면 화면은 `detail` 을 표시한다.
    code: ProbeCode = ProbeCode.UNKNOWN


@dataclass(frozen=True)
class ScannedItem:
    """스캔에서 찾은 원천 항목 하나다. 파일이거나 테이블이다.

    `size_bytes` 와 `modified_at` 은 알 수 없으면 `None` 이다. 0 이나 오늘 날짜로 채우면
    크기가 0인 항목과 크기를 모르는 항목을 구분할 수 없고, 합계도 틀려지기 때문이다.
    """

    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool = False


@runtime_checkable
class Sink(Protocol):
    """드라이버가 산출물 바이트를 쓰는 출력 대상이다. 파일 객체도 이 프로토콜을 만족한다."""

    def write(self, data: bytes) -> object: ...


@runtime_checkable
class SinkFactory(Protocol):
    """산출물 이름을 받아 그 산출물을 쓸 `Sink` 를 연다. 드라이버는 실제 저장 위치를 모른다.

    `role` 은 `primary` 또는 `artifact` 다. 콜백 `output_uri` 로 보낼 대표 산출물 1개가 `primary`
    이고 나머지는 `artifact` 다.
    """

    def __call__(
        self, name: str, *, role: str = "artifact"
    ) -> AbstractAsyncContextManager[Sink]: ...


@runtime_checkable
class Session(Protocol):
    """원천 접속 하나다. 열려 있는 동안 여러 항목을 전송한다.

    파일마다 접속을 새로 열지 않기 위해 둔다. 10만 개를 옮길 때 파일마다 로그인하면 왕복이
    10만 번 생기고, 작은 파일이 많은 원천에서는 로그인 시간이 전송 시간보다 길어진다.
    """

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """원천 항목 하나를 산출물로 `open_sink` 에 쓰고 원천 유형별 부가 정보를 반환한다.

        대표 산출물 1개만 `role="primary"` 로 연다. 부가 정보는 콜백 LINEAGE_INFO 최상위에
        병합된다(루트 `contracts/component-surface.md` 의 `status_msg = LINEAGE_INFO` 절).
        """
        ...


@runtime_checkable
class Driver(Protocol):
    """원천 유형 하나의 드라이버다. 새 유형은 이 프로토콜을 구현하고 레지스트리에 등록한다.

    `@runtime_checkable` 은 메서드와 속성의 이름이 있는지만 확인하고 시그니처와 타입은 확인하지
    않는다. 시그니처와 타입은 mypy 로 검사한다.
    """

    connection_type: str
    label: str
    config_model: type[BaseModel]
    #: 등록 전 연결 테스트가 쓰는 설정 모델이다. 대부분 `config_model` 과 같다. 등록에만
    #: 필요한 필드를 비워 둔 채 접속만 확인하게 하려면 다른 모델을 지정한다.
    probe_config_model: type[BaseModel]
    #: 이 유형을 쓸 수 있는 방향(source, destination)이다. 파일을 받을 수 없는 유형은
    #: destination 을 넣지 않는다. 방향 검사는 이 값만 보므로 서비스 계층에 유형별 분기가
    #: 생기지 않는다.
    supported_directions: frozenset[str]

    def list_columns(self) -> list[Column]:
        """스캔 목록 화면에 표시할 열 목록을 반환한다."""
        ...

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        """커넥션 목록 화면의 CONNECTION INFO 두 줄을 만든다."""
        ...

    def output_name(self, source_path: str) -> str:
        """`source_path` 를 수집했을 때 출력 프리픽스 뒤에 붙는 산출물 파일 이름을 반환한다.

        이름 규칙이 유형마다 달라 드라이버가 정한다. FTP 는 원본 이름을 그대로 쓰고
        PostgreSQL 은 확장자를 붙인다. extractor 는 파일 이름으로 입력 형식을 판단한다.
        """
        ...

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """계보 정보 `source.path` 에 기록할, 원천 안에서 항목을 가리키는 전체 경로를 반환한다."""
        ...

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        """요청 경로를 이 원천에서 실제로 탐색할 경로로 바꾼다.

        `path` 가 없으면 드라이버의 기본 경로를 쓴다. FTP 는 `base_path` 아래 경로로 합치고
        PostgreSQL 은 스키마 이름을 그대로 쓰는 것처럼 해석이 유형마다 달라 드라이버가 정한다.
        """
        ...

    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        field_name: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """등록 폼의 `field_name` 필드에 넣을 수 있는 값을 원천에서 조회한다. 없으면 빈 목록이다.

        저장 전 부분 설정으로 호출해 필수 필드가 비어 있을 수 있으므로 검증 모델이 아니라 `dict` 를
        받는다. 앞 단계에서 고른 값도 `config` 에 들어 있다.
        """
        ...

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """원천에 접속할 수 있는지 확인한다. `path` 가 있으면 그 경로까지 확인한다.

        제한 시간은 드라이버가 정하지 않고 인자로 받는다. 드라이버가 자체 상수를 쓰면
        `.env` 의 `ARDP_CONNECTOR_SOURCE_TIMEOUT_SECONDS` 를 바꿔도 동작이 바뀌지 않기 때문이다.
        """
        ...

    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """지정한 방향으로 원천을 쓸 수 있는지 확인한다.

        source 는 읽기, destination 은 쓰기 권한을 확인한다. 등록과 연결 테스트가 모두 호출하며,
        접속 실패와 권한 없음도 예외가 아니라 결과로 반환한다.
        """
        ...

    def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """원천의 항목 목록을 만든다. 파일 내용은 읽지 않는다.

        `probe` 와 같은 이유로 제한 시간을 인자로 받는다.
        """
        ...

    def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AbstractAsyncContextManager[Session]:
        """여러 run 에 재사용할 원천 세션을 여는 컨텍스트 매니저를 반환한다.

        호출자가 닫기를 빠뜨리지 않도록 컨텍스트 매니저로 둔다. 제한 시간은 FTP 는 소켓 연산마다,
        PostgreSQL 은 접속과 테이블 존재 확인에만 적용한다.
        """
        ...
