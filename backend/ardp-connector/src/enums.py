"""커넥션·스캔·수집 상태와 결과 코드 열거형을 정의한다.

값은 소문자로 고정한다. 필터 값의 대소문자를 매번 확인하지 않기 위해서다.
"""

from __future__ import annotations

from enum import StrEnum


class ConnectionStatus(StrEnum):
    """커넥션 목록 화면에 표시하는 미확인, 정상, 확인 필요, 오류 4가지 상태다."""

    UNVERIFIED = "unverified"  # 연결 테스트 전
    OK = "ok"
    WARNING = "warning"  # 연결은 성공했지만 응답이 느리다
    ERROR = "error"


class ScanStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"  # 탐색이 오류로 끝났다. 원인은 `error` 에 기록한다
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"  # 서비스 종료나 재시작으로 중단됐다. 다시 실행하면 된다


class ProbeCode(StrEnum):
    """연결 테스트 결과의 원인 코드다. 화면이 안내 문구를 고르는 안정적인 키다.

    200 응답 안에 쓰므로 4xx·5xx 응답의 `problem.py` `code` 와 값을 나눈다. 사용자가 고칠 대상으로
    나누며, 비밀번호 오류와 계정 없음은 모두 AUTH_FAILED 다.
    """

    OK = "ok"
    UNREACHABLE = "unreachable"  # 호스트나 포트를 고쳐야 한다
    TIMEOUT = "timeout"  # 안내는 UNREACHABLE 과 같지만 운영 진단에서는 구분한다
    AUTH_FAILED = "auth_failed"  # 아이디나 비밀번호를 고쳐야 한다
    DATABASE_NOT_FOUND = "database_not_found"  # database 값을 고쳐야 한다
    PATH_NOT_FOUND = "path_not_found"  # 경로나 스키마를 고치거나 권한을 받아야 한다
    UNKNOWN = "unknown"  # 분류하지 못했다. 화면은 detail 을 그대로 표시한다


def status_from_probe(connected: bool, latency_ms: int, warn_latency_ms: int) -> ConnectionStatus:
    """마지막 연결 테스트 결과로 커넥션 상태를 정한다.

    실패면 error, 응답 시간이 `warn_latency_ms` 를 넘으면 warning, 그 밖에는 ok 다. 목업의
    Credential 만료 예정 상태는 만료일을 받지 않아 판단할 수 없으므로 만들지 않는다.
    """
    if not connected:
        return ConnectionStatus.ERROR
    if latency_ms > warn_latency_ms:
        return ConnectionStatus.WARNING
    return ConnectionStatus.OK


class ItemStatus(StrEnum):
    """수집 run 하나의 상태다.

    콜백 `status` 는 succeeded 를 COMPLETED, failed 를 FAILED 로 보낸다.
    """

    QUEUED = "queued"  # 재시도를 기다리는 run 도 queued 다
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


#: 워커가 더 이상 바꾸지 않는 종료 상태다. 콜백 보고 대상이다.
TERMINAL_ITEM_STATUS = frozenset({ItemStatus.SUCCEEDED, ItemStatus.FAILED})


class CollectErrorCode(StrEnum):
    """수집 run 의 실패 원인 코드다. 화면과 오케스트레이터가 분기하는 안정적인 키다.

    `ProbeCode` 처럼 사용자가 고칠 대상으로 나누지만, `ProbeCode` 는 연결 테스트에, 이 코드는 전송에
    쓴다.
    """

    SOURCE_BUSY = "source_busy"  # 원천 과부하다(접속 수 초과, FTP 421, HTTP 429·5xx)
    UNREACHABLE = "unreachable"
    TIMEOUT = "timeout"
    DISK_FULL = "disk_full"  # 임시 파일을 쓸 공간이 없다
    AUTH_FAILED = "auth_failed"
    SOURCE_NOT_FOUND = "source_not_found"
    SOURCE_UNREADABLE = "source_unreadable"
    STORAGE_FAILED = "storage_failed"
    CONNECTION_NOT_FOUND = "connection_not_found"
    UNKNOWN = "unknown"


#: 재시도 대상 오류 코드다. 나머지는 다시 시도해도 결과가 같다. 이 집합이 틀리면 영구 오류를
#: 반복해 시도하거나 일시적 오류를 한 번에 실패로 끝낸다.
RETRYABLE_ERROR_CODES = frozenset(
    {
        CollectErrorCode.SOURCE_BUSY,
        CollectErrorCode.UNREACHABLE,
        CollectErrorCode.TIMEOUT,
        CollectErrorCode.DISK_FULL,
    }
)
