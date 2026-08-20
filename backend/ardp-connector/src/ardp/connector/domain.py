"""DataConnector 의 «말». 제어면이 주고받는 레코드의 모양이다.

파이프라인이 흐르는 레코드(`ardp.core.domain`)와 나누는 이유는 수명이다.
`SourceDocument` 는 한 번의 실행 안에서만 산다. 여기 있는 것들은 고객이
등록해 두고 **며칠 뒤에 다시 여는** 것이다.

── `spec` 이 «수집 정의»이지 «실행»이 아닌 이유 ────────────────────
화면의 Job 생성은 세 단계다 — 연결 · 선택 · 확정. 그 사이에 브라우저를 닫아도
남아 있어야 하고, 확정한 목록은 나중에 «무엇을 수집하기로 했는가»의 근거가 된다.
실행은 그 정의를 읽어 도는 것이고, 정의보다 훨씬 자주 일어난다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class ConnectionKind(StrEnum):
    """원천의 종류. 지금 구현된 것은 `filesystem` 하나다.

    나머지를 미리 적어 두는 이유는 «열려 있다»는 표시가 아니라, 등록 화면이
    이미 셋을 보여주기 때문이다. 값이 없으면 화면과 저장소가 다른 말을 하게 된다.
    """

    FILESYSTEM = "filesystem"
    POSTGRESQL = "postgresql"
    ORACLE = "oracle"
    MYSQL = "mysql"


class ConnectionState(StrEnum):
    """화면의 Connection 표에 그대로 나오는 상태."""

    UNCHECKED = "unchecked"  # 등록만 됐고 아직 확인하지 않았다
    OK = "ok"
    ERROR = "error"


class ScanState(StrEnum):
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CollectState(StrEnum):
    """확정된 파일 하나의 수집 진행."""

    PENDING = "pending"
    COLLECTED = "collected"
    FAILED = "failed"


class SpecState(StrEnum):
    DRAFT = "draft"  # 선택 중 — 아직 확정 전
    APPLIED = "applied"  # 확정됨. 이 목록이 수집 대상이다


@dataclass(frozen=True)
class Connection:
    """원천 하나에 대한 접속 정의.

    `root_path` 는 **파일시스템 원천의 시작점**이다. 고객이 여기를 높게 잡으면
    하위 전부가 대상이 된다 — 그래서 허용 루트 화이트리스트가 따로 있다
    (`ConnectorSettings.allowed_roots`).
    """

    id: str
    name: str
    kind: ConnectionKind = ConnectionKind.FILESYSTEM
    root_path: str = ""
    state: ConnectionState = ConnectionState.UNCHECKED
    message: str = ""
    checked_at: str = ""


@dataclass(frozen=True)
class ConnectionCheck:
    """연결 테스트의 결과. **싸야 한다** — 등록 모달에서 버튼 하나로 부른다.

    파일 개수·용량은 여기서 세지 않는다. 그것은 스캔의 일이고, 화면도 그렇게
    나뉘어 있다 (등록 → «연결 테스트», Job 생성 → «스캔»).
    """

    ok: bool
    message: str = ""


@dataclass(frozen=True)
class ScannedFile:
    """스캔이 «본» 파일 하나. 아직 아무것도 수집하지 않았다.

    `path` 는 **원천 기준 상대 경로**다. 절대 경로를 들고 다니면 원천을 옮겼을 때
    확정 목록이 통째로 무효가 되고, 화면에도 고객 서버의 내부 구조가 그대로 나간다.
    """

    path: str
    name: str
    ext: str
    size_bytes: int
    modified_at: str

    @property
    def is_empty(self) -> bool:
        return self.size_bytes == 0


@dataclass(frozen=True)
class ScanSummary:
    """스캔 한 번의 결과 요약. 화면의 «237개 파일 (1.2 GB)» 가 이것이다."""

    files: int = 0
    total_bytes: int = 0
    #: 읽지 못한 디렉터리. **비어 있는 것과 못 읽는 것은 다르다.**
    #: 이것을 삼키면 권한 문제가 «폴더가 비었네» 로 보인다.
    unreadable: tuple[str, ...] = ()


@dataclass(frozen=True)
class Scan:
    id: str
    connection_id: str
    spec_id: str | None = None
    state: ScanState = ScanState.RUNNING
    summary: ScanSummary = field(default_factory=ScanSummary)
    error: str = ""
    started_at: str = ""
    ended_at: str = ""


@dataclass(frozen=True)
class SpecOptions:
    """수집 옵션. 화면의 «수집 옵션» 묶음."""

    include_archives: bool = False


@dataclass(frozen=True)
class Spec:
    """수집 정의 = 화면의 Job 하나가 갖는 Source 설정."""

    id: str
    name: str
    connection_id: str
    options: SpecOptions = field(default_factory=SpecOptions)
    state: SpecState = SpecState.DRAFT
    created_at: str = ""


@dataclass(frozen=True)
class SpecFile:
    """정의에 담긴 파일 하나. 스캔 결과 + 고객의 선택 + 수집 진행이 한 줄에 있다.

    셋을 나누지 않는 이유: 화면이 그 셋을 «같은 행»에 보여준다. 나누면 목록
    한 번에 조인이 셋 붙고, 페이지네이션이 그 조인 위에서 돌게 된다.
    """

    id: str
    spec_id: str
    file: ScannedFile
    selected: bool = False
    excluded: bool = False
    collect_state: CollectState = CollectState.PENDING
    object_key: str = ""
    source_hash: str = ""
    collected_at: str = ""

    @property
    def is_target(self) -> bool:
        """**수집 대상인가.** 선택했고 제외하지 않은 것만이다."""
        return self.selected and not self.excluded


def utc_now() -> str:
    from datetime import UTC

    return datetime.now(UTC).isoformat(timespec="seconds")


# ── 수집 산출물 ──────────────────────────────────────────────────────
# `ardp.core.domain` 에 있던 것을 옮겼다 — 이 값을 «만드는» 것은 connector 하나이고,
# 남에게는 JSONL 한 줄로 나간다 (`contracts/interface.md`). 파이썬 객체를 공유할
# 이유가 없었다.


@dataclass(frozen=True)
class SourceDocument:
    """커넥터가 «받은» 것. 파이프라인이 만든 사실이 하나도 없는 유일한 레코드.

    ── `object_key` 와 `text` 중 무엇이 채워지는가 ─────────────────
    **원칙은 `object_key` 다.** 원본은 오브젝트 스토리지에 놓이고 여기에는 그 주소만
    남는다. 화면 목업의 512MB 압축 파일이 `text` 로 들어오면 커넥터가 파일 하나
    때문에 죽고, 그 실패는 «가장 큰 파일에서만» 나타나 재현이 어렵다.

    `text` 는 원문이 «작고 이미 텍스트일 때»의 지름길이다 (seed 의 마크다운 등).
    둘 다 비어 있으면 그것은 수집이 실패했는데 성공으로 기록된 것이다.
    """

    source_id: str
    source_uri: str
    source_hash: str
    collected_at: str
    producer: str
    media_type: str = "text/plain"
    byte_size: int = 0
    #: 오브젝트 스토리지 안의 자리. 원본 바이트는 여기 있다.
    object_key: str = ""
    text: str = ""
    labels: dict[str, str] = field(default_factory=dict)
