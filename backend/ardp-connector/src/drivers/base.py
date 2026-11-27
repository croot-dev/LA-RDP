"""드라이버가 바깥과 맺는 계약.

**유형별 분기는 드라이버 안에서 끝난다.** 서비스 계층에 if connection_type == ...
가 생기면 레지스트리를 둔 값이 사라진다.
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
    """스캔 목록의 열 하나. field 는 scan_items 의 컬럼 이름이다.

    type 은 화면이 표시 형식을 정하는 근거다. bytes 면 248 MB 로, datetime 이면
    2026-07-20 10:15. 포맷 규칙이 프론트에 유형별로 박히지 않는다.
    """

    field: str
    label: str
    type: str  # text | bytes | datetime | number


class ConnectionInfo(NamedTuple):
    """커넥션 목록의 CONNECTION INFO 두 줄."""

    primary: str
    secondary: str


class Option(NamedTuple):
    """선택 목록의 한 칸이다. 등록 폼이 드롭다운을 그릴 때 쓴다.

    `value` 는 `config` 에 저장될 값이고 `label` 은 화면에 표시할 글자다.
    """

    value: str
    label: str


@dataclass(frozen=True)
class ProbeResult:
    """접속 결과를 담는다. **접속하지 못한 것은 오류가 아니라 결과다** (spec 10장).

    `connected` 는 이 설정으로 접속해서 그 경로까지 사용할 수 있는지를 뜻한다.
    네트워크 도달 여부만 뜻하지 않는다. 인증 실패도 경로 없음도 False 다.
    """

    connected: bool
    detail: str
    path_checked: bool = False
    #: 기본값을 UNKNOWN 으로 두는 이유는, 아직 분류를 붙이지 않은 드라이버가
    #: 조용히 성공으로 보이지 않게 하기 위해서다. 채우지 않으면 화면이 detail 을 보게 된다.
    code: ProbeCode = ProbeCode.UNKNOWN


@dataclass(frozen=True)
class ScannedItem:
    """원천에서 찾아낸 항목 하나다. 파일일 수도 테이블일 수도 있다.

    size_bytes 와 modified_at 은 **알 수 없으면 None** 이다. 0 이나 오늘 날짜로
    채우면 0 바이트인 것과 모르는 것이 같아지고 합계가 조용히 틀어진다.
    """

    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool = False


@runtime_checkable
class Sink(Protocol):
    """바이트를 받는 곳. 파일 객체가 그대로 맞는다."""

    def write(self, data: bytes) -> object: ...


@runtime_checkable
class SinkFactory(Protocol):
    """이름을 주면 그 이름으로 쓸 자리를 연다. 드라이버는 그 자리가 어디인지 모른다.

    `role` 은 `primary` 아니면 `artifact` 다. 계약이 정한 대표 산출물 하나가
    `primary` 이고 나머지가 `artifact` 다 (설계서 3절).
    """

    def __call__(
        self, name: str, *, role: str = "artifact"
    ) -> AbstractAsyncContextManager[Sink]: ...


@runtime_checkable
class Session(Protocol):
    """접속 하나. 열려 있는 동안 항목 여러 개를 옮긴다.

    **파일마다 접속을 새로 열지 않기 위해 있다.** 10만 개를 옮길 때
    파일마다 로그인하면 왕복이 10만 번이고, 작은 파일이 많은 원천에서는
    그 시간이 전송 시간보다 커진다.
    """

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """항목 하나를 파일 여럿으로 내보낸다. **스토리지를 모른다.**

        `name` 은 `output_uri` 프리픽스 밑의 상대 경로이고 슬래시를 포함할 수 있다.
        대표 산출물 하나를 `role="primary"` 로 연다. 나머지는 기본값이다.

        반환값은 컴포넌트 고유 부가 정보다. `status_msg` 최상위에 그대로 병합된다
        (계약이 모르는 키를 보존한다, component-surface.md §4.1). 값이 없으면 빈 dict.

        **끌어오지 않고 밀어내는 이유는 설계문서 0002 7장에 있다.**
        `asyncpg` 의 COPY 가 밀어내는 API 라서, 반복자로 뒤집으면 큐와
        생산자 태스크와 예외 전달 배관이 붙는다.
        """
        ...


@runtime_checkable
class Driver(Protocol):
    """유형 하나 = 파일 하나. 새 유형은 이 프로토콜을 구현하고 레지스트리에 한 줄.

    @runtime_checkable 은 메서드든 속성이든 이름이 있는지만 확인한다. 시그니처와 타입은 보지 않는다.
    그건 mypy 의 몫이다.
    """

    connection_type: str
    label: str
    config_model: type[BaseModel]
    #: 등록 전 연결 테스트가 쓰는 설정 모델이다. 대부분 `config_model` 과 같다.
    #: 등록에만 필요한 필드를 비워 두고 접속만 확인하게 할 때 다르게 둔다.
    probe_config_model: type[BaseModel]
    #: 이 유형을 어느 방향으로 쓸 수 있는가. 파일을 받을 수 없는 유형은
    #: destination 을 뺀다. 방향 검사가 이 값 하나만 보므로 서비스 계층에
    #: 유형별 분기가 생기지 않는다.
    supported_directions: frozenset[str]

    def list_columns(self) -> list[Column]:
        """스캔 목록을 어떤 표로 그릴 것인가."""
        ...

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        """커넥션 목록의 두 줄."""
        ...

    def output_name(self, source_path: str) -> str:
        """`source_path` 를 옮겼을 때 산출물의 파일 이름이다. 프리픽스 뒤에 붙는다.

        이름을 드라이버가 정하는 이유는 유형마다 다르기 때문이다. FTP 는 원본 이름
        그대로이고 PostgreSQL 은 확장자가 붙는다. extractor 는 이름으로 무엇을 받았는지 판단한다.
        """
        ...

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """계보 `source.path` 에 적을 이름이다. 원천 안에서 그 항목을 가리키는 전체 이름이다."""
        ...

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        """요청 경로를 실제로 어디로 볼지 답한다.

        커넥션은 경로를 소유하지 않는다 (spec 2장). `path` 가 없으면 드라이버의
        기본값을 쓴다. Job 의 Source 추가는 경로를 따로 지정한다.

        **경로를 어떻게 해석할지는 유형마다 다르므로 드라이버가 정한다.**
        FTP 는 커넥션의 `base_path` 아래로 합성하고, PostgreSQL 은 스키마
        이름을 그대로 쓴다. 서비스가 이 차이를 알면 유형별 분기가 거기 생긴다.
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
        """`field_name` 칸에 넣을 수 있는 값을 원천에 물어본다. 없으면 빈 목록이다.

        검증된 모델이 아니라 원본 `dict` 를 받는다. 아직 저장하지 않은 부분 설정으로
        호출하므로 `config_model` 의 필수 필드가 채워져 있지 않다.

        앞 단계에서 고른 값이 `config` 에 들어 있어 단계 선택이 이어진다.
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
        """붙는가. path 가 있으면 그 경로까지 확인한다.

        **타임아웃을 드라이버가 정하지 않는다.** 드라이버가 자기 상수를 가지면
        `.env` 의 `ARDP_CONNECTOR_SOURCE_TIMEOUT_SECONDS` 가 실제와 달라진다. 선언은
        되어 있는데 바꿔도 아무 일이 일어나지 않는 설정이 되는 것이다.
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
        """그 방향으로 실제로 쓸 수 있는가. source 면 읽기 권한, destination 이면 쓰기 권한.

        **등록과 연결 테스트가 같이 부른다.** 둘이 다른 판정을 하면 테스트를 통과한
        값이 등록에서 거절되고, 사용자는 어느 쪽을 믿어야 할지 모르게 된다.
        접속하지 못한 것도 권한이 없는 것도 예외가 아니라 결과다.

        `path` 를 주면 그 경로를 본다. 없으면 커넥션이 정한 자리를 본다.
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
        """원천에 무엇이 있는지 **목록만** 만든다. 파일 내용은 읽지 않는다.

        `probe` 와 같은 이유로 타임아웃을 인자로 받는다. 드라이버가 자기 상수를
        가지면 `.env` 의 설정이 실제와 달라지기 때문이다.
        """
        ...

    def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AbstractAsyncContextManager[Session]:
        """접속 하나를 열어 둔다. **파일마다 접속을 새로 열지 않기 위해 있다.**

        `probe` 와 같은 이유로 타임아웃을 인자로 받는다. 드라이버가 자기 상수를
        가지면 `.env` 의 설정이 실제와 달라지기 때문이다. 다만 그 값이 어디까지
        적용되는지는 유형마다 다르다. FTP 는 소켓 연산 하나마다 적용하고,
        PostgreSQL 은 접속을 세우는 데까지만 적용한다 (`drivers/postgres.py` 의
        `copy_all` 참고).

        `async` 함수가 아니라 컨텍스트 매니저를 반환하는 이유는, 접속에 열고 닫는
        짝이 있고 그 짝을 호출하는 쪽이 직접 맞추면 언젠가 닫지 않게 되기 때문이다.
        """
        ...
