"""값은 소문자로 고정한다. 필터가 'TABLE' 인지 'table' 인지 매번 확인하지 않기 위해서다."""

from __future__ import annotations

from enum import StrEnum


class ConnectionStatus(StrEnum):
    """화면에 표시하는 미확인 · 정상 · 확인 필요 · 오류 4가지다 (spec 6장)."""

    UNVERIFIED = "unverified"  # 연결 테스트 전
    OK = "ok"
    WARNING = "warning"  # 붙긴 하는데 느리다
    ERROR = "error"


class ScanStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"  # 원천에 문제가 있다. 접속 정보를 고쳐야 한다
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"  # 서비스가 재시작됐다. 다시 실행하면 된다


class ProbeCode(StrEnum):
    """연결 테스트가 그렇게 끝난 이유를 나타낸다. 화면이 분기하는 안정적인 키다.

    **`problem.py` 의 `code` 와 다른 이름공간이다.** 그쪽은 4xx·5xx 응답의
    것이고 이것은 200 응답 안의 값이다. 섞으면 이 코드가 오류인지 결과인지를
    화면이 HTTP 상태로 다시 판단해야 한다.

    나누는 기준은 **사용자가 무엇을 고쳐야 하는가**다. 그래서 비밀번호가 틀린 경우와
    계정이 없는 경우가 둘 다 AUTH_FAILED 다. 고칠 곳이 같고, 애초에 원천이 그 둘을
    구분해 알려주지도 않는다.
    """

    OK = "ok"
    UNREACHABLE = "unreachable"  # 호스트·포트를 고쳐라
    TIMEOUT = "timeout"  # 안내는 UNREACHABLE 과 같지만 운영 진단이 다르다
    AUTH_FAILED = "auth_failed"  # 아이디·비밀번호를 고쳐라
    DATABASE_NOT_FOUND = "database_not_found"  # database 칸을 고쳐라
    PATH_NOT_FOUND = "path_not_found"  # 경로·스키마를 고쳐라
    UNKNOWN = "unknown"  # 분류하지 못했다. 화면은 detail 을 그대로 보여준다


def status_from_probe(connected: bool, latency_ms: int, warn_latency_ms: int) -> ConnectionStatus:
    """서버가 아는 것은 마지막 테스트 결과 하나뿐이다. 거기서 4가지 상태를 만든다.

    목업에 있는 Credential 만료 예정 상태는 만들지 않는다. 만료일을 어디서도 받지
    않으므로 서버가 알 방법이 없다. 모르는 것을 화면에 채우면 그 초록은 거짓이다.
    """
    if not connected:
        return ConnectionStatus.ERROR
    if latency_ms > warn_latency_ms:
        return ConnectionStatus.WARNING
    return ConnectionStatus.OK


class CollectionStatus(StrEnum):
    """수집 요청 하나의 상태입니다. 실패한 항목이 있어도 done 입니다."""

    RUNNING = "running"
    DONE = "done"
    CANCELLED = "cancelled"


class ItemStatus(StrEnum):
    """파일 하나의 상태입니다. 오케스트레이터에 보고하는 값과 같습니다."""

    QUEUED = "queued"  # 재시도 대기도 여기다
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


#: 더 이상 바뀌지 않는 상태. 보고 대상이자 요청 완료 판정의 근거다.
TERMINAL_ITEM_STATUS = frozenset({ItemStatus.SUCCEEDED, ItemStatus.FAILED, ItemStatus.CANCELLED})


class CollectErrorCode(StrEnum):
    """수집이 왜 실패했는가. 화면과 오케스트레이터가 분기하는 안정적인 키다.

    ProbeCode 와 나누는 기준이 같다. 무엇을 고쳐야 하는가로 나눈다. 다만 이름공간이
    다르다. ProbeCode 는 연결 테스트의 것이고 이것은 전송의 것이다.
    """

    SOURCE_BUSY = "source_busy"  # 원천이 접속 수를 초과했다
    UNREACHABLE = "unreachable"
    TIMEOUT = "timeout"
    DISK_FULL = "disk_full"  # 임시 파일을 쓸 공간이 없다
    AUTH_FAILED = "auth_failed"
    SOURCE_NOT_FOUND = "source_not_found"
    SOURCE_UNREADABLE = "source_unreadable"
    STORAGE_FAILED = "storage_failed"
    CONNECTION_NOT_FOUND = "connection_not_found"
    UNKNOWN = "unknown"


#: 다시 시도해 볼 만한 것. 나머지는 다시 해도 같은 결과다.
#: 이 집합이 틀리면 영구 오류를 세 번 반복하거나 일시적 오류를 한 번에 포기한다.
RETRYABLE_ERROR_CODES = frozenset(
    {
        CollectErrorCode.SOURCE_BUSY,
        CollectErrorCode.UNREACHABLE,
        CollectErrorCode.TIMEOUT,
        CollectErrorCode.DISK_FULL,
    }
)
