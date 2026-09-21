"""요청과 응답 모델. **필드 이름은 DB 컬럼 이름과 같다.** 다르면 매핑 표가 하나 더 생긴다."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain import Connection, Scan, ScanItem
from src.drivers.base import ConnectionInfo


class ConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    connection_type: str
    #: 이 커넥션을 수집 원천으로 쓰는지 적재 목적지로 쓰는지 나타낸다. 기본값을 두지
    #: 않는다. 기본값이 있으면 목적지로 쓸 커넥션이 조용히 원천으로 등록된다.
    direction_type: str
    #: 유형별 접속정보. 모양은 드라이버의 config_model 이 정한다.
    config: dict[str, Any] = Field(default_factory=dict)
    #: 비밀번호. **응답 모델에는 이 필드가 없다.**
    secret: str | None = None
    description: str = ""


# **보내지 않은 것과 빈 값으로 보낸 것을 구분한다.** `model_fields_set` 이 그 구분을
# 들고 있다. 이 구분이 없으면 이름만 고치려던 요청이 비밀번호를 지운다.
class ConnectionUpdate(BaseModel):
    """커넥션 수정 요청입니다. 보낸 필드만 반영되고 나머지는 그대로 남습니다.

    **`null` 은 보내지 마세요.** 바꾸지 않을 필드는 아예 빼는 것으로 표현합니다.
    값을 비우려면 빈 문자열을 보냅니다.
    """

    name: str | None = Field(default=None, min_length=1, max_length=100)
    config: dict[str, Any] | None = None
    secret: str | None = None
    description: str | None = None

    @model_validator(mode="after")
    def _null_is_not_a_way_to_say_nothing(self) -> ConnectionUpdate:
        """**명시적 `null` 은 거절한다. 조용히 무시하지 않는다.**

        모든 필드가 선택이라서 바꾸지 않겠다는 표현이 이미 있다. 필드를 빼는 것이다.
        그래서 `null` 을 보낸 것은 보내지 않은 것과 같은 뜻일 수 없고, 실제로는
        값을 비우고 싶다는 뜻으로 온다.

        전에는 둘을 똑같이 취급해 아무 일도 하지 않고 200 을 반환했다. 호출자는
        비웠다고 믿는데 값은 그대로 남는다. **오류도 변화도 없는 응답이 가장 나쁘다.**
        잘못됐다는 사실을 알 방법이 없기 때문이다.

        **`secret` 만 예외다.** 거기서는 `null` 이 자격증명을 지운다는 뜻이고,
        그것이 지우는 유일한 방법이다. 빈 문자열은 비밀번호가 빈 문자열이라는 뜻이지
        비밀번호가 없다는 뜻이 아니다. 서비스가 `secret_given` 으로 보내지 않은 것과
        이미 구분하고 있다.

        나머지 셋에는 그런 뜻이 없다. `description` 은 `""` 로 비우고, `name` 은
        애초에 비울 수 없으며(`min_length=1`), `config` 는 빈 객체로 보낸다.

        `model_fields_set` 이 값을 보냈는지 여부를 갖고 있다. 기본값 `None` 과 명시적
        `None` 을 가르는 것이 이 속성뿐이다.
        """
        nulled = sorted(
            name
            for name in self.model_fields_set
            if name != "secret" and getattr(self, name) is None
        )
        if nulled:
            raise ValueError(
                f"null 로는 값을 바꿀 수 없다: {nulled}. "
                "안 바꾸려면 필드를 빼고, 비우려면 빈 문자열을 보낸다"
            )
        return self


# **`secret` 은 마스킹하는 것이 아니라 아예 없다** (spec 8장). 응답 모델에 필드 자체가
# 없으므로, 어느 라우트에서 이 모델을 쓰든 자격증명이 샐 자리가 없다.
class ConnectionOut(BaseModel):
    """커넥션 한 건입니다. 비밀번호는 어떤 응답에도 실리지 않습니다."""

    connection_id: int
    name: str
    connection_type: str
    direction_type: str
    config: dict[str, Any]
    description: str
    status: str
    #: 목록의 CONNECTION INFO 두 줄. 유형을 아는 곳이 서버뿐이라 서버가 만든다.
    info_primary: str
    info_secondary: str
    last_tested_at: datetime | None
    last_latency_ms: int | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, connection: Connection, info: ConnectionInfo) -> ConnectionOut:
        return cls(
            connection_id=connection.connection_id,
            name=connection.name,
            connection_type=connection.connection_type,
            direction_type=connection.direction_type,
            config=connection.config,
            description=connection.description,
            status=str(connection.status),
            info_primary=info.primary,
            info_secondary=info.secondary,
            last_tested_at=connection.last_tested_at,
            last_latency_ms=connection.last_latency_ms,
            last_error=connection.last_error,
            created_at=connection.created_at,
            updated_at=connection.updated_at,
        )


class ConnectionPage(BaseModel):
    items: list[ConnectionOut]
    page: int
    size: int
    total: int
    total_pages: int


class ProbeRequest(BaseModel):
    connection_type: str
    #: 어느 방향으로 쓸지. 기본값을 두지 않는다 — 목적지로 쓸 값을 원천으로
    #: 시험하면 읽기만 확인하고 통과하고, 쓰기는 등록을 눌러야 알게 된다.
    direction_type: str
    config: dict[str, Any] = Field(default_factory=dict)
    secret: str | None = None
    #: 없으면 접속만, 있으면 그 경로까지 확인한다 (spec 9장).
    path: str | None = None


class SavedProbeRequest(BaseModel):
    path: str | None = None


# **`reachable` 이 아니라 `connected` 인 이유가 있다.** 이 필드가 답하는 것은
# 네트워크가 연결되는지가 아니라, 이 설정으로 접속해서 그 경로까지 사용할 수
# 있는지다. 비밀번호가 틀리거나 경로가 없으면 서버에는 연결됐는데도 이 값은
# false 다. `reachable` 로 두면 화면이 그 경우에 네트워크 문제라고 안내하게 된다.
class ProbeOut(BaseModel):
    """연결 테스트 결과입니다.

    **연결에 실패해도 HTTP 상태는 200 입니다.** 성공 여부는 `connected` 로 판단하세요.
    """

    connected: bool = Field(
        description=(
            "이 설정으로 접속해서 요청한 경로까지 쓸 수 있으면 true 입니다. "
            "네트워크 도달 여부만 뜻하지 않습니다. 인증 실패나 경로 없음도 false 입니다. "
            "실패한 이유는 detail 에 있습니다."
        )
    )
    code: str = Field(
        description=(
            "왜 그렇게 끝났는지를 나타내는 안정적인 키입니다. 화면은 이 값으로 분기하세요. "
            "ok · unreachable · timeout · auth_failed · database_not_found · "
            "path_not_found · unknown 중 하나입니다. "
            "모르는 값을 받으면 unknown 과 같이 다루세요. 값은 앞으로 늘어날 수 있습니다."
        )
    )
    latency_ms: int = Field(description="원천에 접속하는 데 걸린 시간입니다.")
    checked_at: datetime
    detail: str = Field(
        description=(
            "사람이 읽는 결과 설명입니다. "
            "문구는 예고 없이 바뀔 수 있으니 분기 조건으로 쓰지 마세요."
        )
    )
    path_checked: bool = Field(description="요청에 path 를 넣어서 경로까지 확인했으면 true 입니다.")


# RFC 9457 형식이다. `code` 는 화면이 분기하는 안정적인 키다. `detail` 문구는 바뀔 수
# 있지만 `code` 는 안 바뀐다. 화면이 문구를 파싱하지 않게 하는 것이 이 필드의 값이다.
class ProblemDetail(BaseModel):
    """오류 응답입니다. RFC 9457 형식을 따릅니다.

    화면은 `code` 로 분기하세요. `detail` 문구는 예고 없이 바뀔 수 있습니다.
    """

    type: str
    title: str
    status: int
    detail: str
    code: str


class ColumnOut(BaseModel):
    field: str
    label: str
    #: text · bytes · datetime · number 중 하나로, 화면이 표시 형식을 정하는 근거다
    type: str


class ConnectionTypeOut(BaseModel):
    connection_type: str
    label: str
    #: 등록 폼을 그린다 (JSON Schema)
    config_schema: dict[str, Any]
    #: 스캔 목록 표를 그린다
    list_columns: list[ColumnOut]


class ConnectionTypeList(BaseModel):
    types: list[ConnectionTypeOut]


class OptionsIn(BaseModel):
    """선택 목록 요청입니다. 아직 저장하지 않은 접속 정보를 그대로 보냅니다.

    앞 단계에서 고른 값을 `config` 에 담아 보내면 그 값에 맞춘 목록이 돌아옵니다.
    """

    config: dict[str, Any] = Field(default_factory=dict)
    secret: str | None = None


class OptionOut(BaseModel):
    """선택 목록의 한 칸입니다."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"value": "XM", "label": "XCAL Mobile"}]}
    )

    value: str = Field(description="커넥션의 config 에 저장할 값입니다")
    label: str = Field(description="화면에 표시할 이름입니다")


class OptionList(BaseModel):
    options: list[OptionOut]


class ScanCreate(BaseModel):
    connection_id: int
    #: 생략하면 드라이버의 기본 경로를 쓴다. FTP 는 커넥션의 base_path,
    #: PostgreSQL 은 public 스키마다. FTP 는 값을 줘도 base_path 를 대체하지
    #: 않고 그 아래에 이어 붙인다. PostgreSQL 의 스키마 지정과는 다른 의미다.
    source_path: str | None = Field(
        default=None,
        description=(
            "어디부터 수집할지. FTP 는 커넥션의 base_path 아래로 합성되는 디렉터리 경로이고, "
            "PostgreSQL 은 그대로 쓰이는 스키마 이름입니다."
        ),
    )


# 필드 이름은 DB 컬럼 이름과 같다. 컬럼도 `scan_id` 다. 다르면 매핑 표가 하나 더 생긴다.
class ScanOut(BaseModel):
    """스캔 한 건의 진행 상태와 집계입니다."""

    scan_id: int
    connection_id: int
    source_path: str
    status: str
    item_count: int
    total_bytes: int
    #: total_bytes 는 이 개수만큼을 0 으로 계산해서 더한 합계다. 화면이 1.2 GB 이며
    #: 그중 3개는 크기를 모른다는 안내를 그릴 수 있도록 함께 내보낸다.
    unknown_size_count: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, scan: Scan) -> ScanOut:
        return cls(
            scan_id=scan.scan_id,
            connection_id=scan.connection_id,
            source_path=scan.source_path,
            status=str(scan.status),
            item_count=scan.item_count,
            total_bytes=scan.total_bytes,
            unknown_size_count=scan.unknown_size_count,
            error=scan.error,
            started_at=scan.started_at,
            finished_at=scan.finished_at,
            created_at=scan.created_at,
        )


# 재실행은 **새 scan_id** 를 반환하며 이전 스캔을 덮지 않는다. 화면은 그 값으로
# Source 행을 갱신하고, `previous_scan_id` 로 무엇을 대체했는지 알 수 있다.
class RerunOut(ScanOut):
    """재실행으로 새로 만들어진 스캔입니다. 이전 스캔은 그대로 남습니다."""

    previous_scan_id: int


class ScanPage(BaseModel):
    items: list[ScanOut]
    page: int
    size: int
    total: int
    total_pages: int


# **응답 형식이 커넥션 유형과 무관하게 같다.** 컬럼이 6개로 공통이기 때문이다.
# 유형마다 다른 것은 어느 컬럼을 어떤 이름으로 보여줄지뿐이고, 그것은
# GET /connection-types 의 list_columns 가 정한다.
class ScanItemOut(BaseModel):
    """스캔이 찾아낸 항목 하나입니다. 파일일 수도 테이블일 수도 있습니다.

    커넥션 유형과 관계없이 필드 구성이 같습니다. 어느 필드를 어떤 이름으로
    보여줄지는 `GET /connection-types` 의 `list_columns` 를 따르세요.
    """

    item_id: int
    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool
    is_selected: bool

    @classmethod
    def of(cls, item: ScanItem) -> ScanItemOut:
        return cls(
            item_id=item.item_id,
            source_path=item.source_path,
            name=item.name,
            item_type=item.item_type,
            size_bytes=item.size_bytes,
            modified_at=item.modified_at,
            is_archive=item.is_archive,
            is_selected=item.is_selected,
        )


class ScanItemPage(BaseModel):
    items: list[ScanItemOut]
    page: int
    size: int
    total: int
    total_pages: int
    #: 목업에 있는 선택 236개에 해당하는 값이다. 페이지 안에서는 셀 수 없다.
    selected_count: int


class SelectionUpdate(BaseModel):
    is_selected: bool
    #: 지정한 것만. all 이 true 면 무시한다.
    item_ids: list[int] | None = None
    #: 현재 필터에 맞는 항목 전체를 뜻한다. 237개의 id 를 본문에 싣지 않게 하는 장치다
    all: bool = False
    q: str = ""
    include_archives: bool = False

    @model_validator(mode="after")
    def _needs_exactly_one_target(self) -> SelectionUpdate:
        """**전체 선택과 개별 지정 중 하나는 반드시 있어야 한다.**

        없으면 `item_ids=None` 이 저장소에서 필터에 맞는 항목 전체로 해석된다.
        즉 `{"is_selected": true}` 한 줄이 **237개를 통째로 바꾼다.**
        본문이 잘려서 도착했거나 클라이언트가 필드 이름을 틀렸을 때 그렇게 된다.
        **가장 큰 동작이 가장 적게 적은 요청의 기본값이면 안 된다.**

        둘 다 지정한 것도 거절한다. 무엇을 의도했는지 우리가 정할 일이 아니다.
        """
        if self.all == bool(self.item_ids):
            raise ValueError(
                "all 이 true 이거나 item_ids 가 비어 있지 않아야 한다. 둘 중 하나만 지정한다"
            )
        return self


class SelectionResult(BaseModel):
    changed: int
    selected_count: int


# ── 수집 ──────────────────────────────────────────────────────────────
# **입력 모델은 `extra="forbid"` 다.** 오케스트레이터가 `callbackUrl` 처럼 이름을
# 틀리면 그 값은 조용히 버려지고, 콜백이 오지 않는데 아무도 그 이유를 모르게 된다.
# 거절하면 그 자리에서 드러난다.
class MainParameters(BaseModel):
    """`POST /main/execute` 의 `parameters` 입니다. 커넥터가 읽는 것은 하나뿐이고
    나머지 키는 그대로 통과합니다.
    """

    model_config = ConfigDict(extra="allow")

    job_connection_id: int = Field(
        description=(
            "어느 접속 정보로 원천에 접속할지입니다. "
            "오케스트레이터 ardp.orc_job_connection 의 PK 입니다"
        )
    )


class ExecuteIn(BaseModel):
    """수집 요청 본문입니다. 모양은 모든 컴포넌트가 같습니다.

    정본은 루트 `contracts/interface.md` 2.2절입니다.
    """

    model_config = ConfigDict(extra="forbid")

    input_uri: str = Field(
        min_length=1,
        description="원천 안의 주소입니다. FTP 는 경로, PostgreSQL 은 schema.table 입니다",
    )
    output_uri: str = Field(
        min_length=1,
        description=(
            "산출물을 놓을 자리입니다. 슬래시로 끝나는 HTTP 프리픽스이고 "
            "파일 이름은 커넥터가 정합니다"
        ),
    )
    callback_url: str = Field(
        min_length=1,
        description="끝났을 때 결과를 보낼 주소입니다. 경로의 마지막 세그먼트가 run_id 입니다",
    )
    parameters: MainParameters


class ExecuteAcceptedOut(BaseModel):
    """접수 결과입니다. 받았다는 뜻이지 끝났다는 뜻이 아닙니다."""

    accepted: bool = Field(default=True, description="접수했습니다. 202 와 함께 항상 true 입니다")
    component_version: str = Field(description="이 요청을 접수한 커넥터의 버전입니다")


class HealthOut(BaseModel):
    """헬스 체크 응답입니다. 모든 컴포넌트가 같은 모양입니다 (contracts/interface.md 2.1절)."""

    status: str
    component: str
    component_version: str
    runs: list[str] = Field(
        description="이 컴포넌트가 여는 모듈 이름입니다. POST /{이름}/execute 로 부릅니다"
    )
