"""값은 «소문자»로 고정한다 — 필터가 'TABLE' 인지 'table' 인지 매번 확인하지 않게."""

from __future__ import annotations

from enum import StrEnum


class ConnectionStatus(StrEnum):
    """화면의 「미확인 · 정상 · 확인 필요 · 오류」 넷 (spec 6장)."""

    UNVERIFIED = "unverified"  # 연결 테스트 전
    OK = "ok"
    WARNING = "warning"  # 붙긴 하는데 느리다
    ERROR = "error"


class ScanStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"  # 원천이 문제 — 접속 정보를 고쳐야 한다
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"  # 우리가 재시작했다 — 다시 누르면 된다


class ProbeCode(StrEnum):
    """연결 테스트가 «왜» 그렇게 끝났는가. 화면이 분기하는 안정적인 키다.

    **`problem.py` 의 `code` 와 다른 이름공간이다.** 그쪽은 4xx·5xx 응답의
    것이고 이것은 200 응답 «안»의 값이다. 섞으면 「이 코드가 오류인가 결과인가」를
    화면이 HTTP 상태로 다시 판단해야 한다.

    나누는 기준은 **「사용자가 무엇을 고쳐야 하나」**다. 그래서 「비밀번호 틀림」과
    「계정 없음」이 둘 다 AUTH_FAILED 다 — 고칠 곳이 같고, 애초에 원천이 그 둘을
    구분해 알려주지도 않는다.
    """

    OK = "ok"
    UNREACHABLE = "unreachable"  # 호스트·포트를 고쳐라
    TIMEOUT = "timeout"  # 안내는 UNREACHABLE 과 같지만 운영 진단이 다르다
    AUTH_FAILED = "auth_failed"  # 아이디·비밀번호를 고쳐라
    DATABASE_NOT_FOUND = "database_not_found"  # database 칸을 고쳐라
    PATH_NOT_FOUND = "path_not_found"  # 경로·스키마를 고쳐라
    UNKNOWN = "unknown"  # 우리가 분류 못 했다 — 화면은 detail 을 그대로 보여준다


def status_from_probe(connected: bool, latency_ms: int, warn_latency_ms: int) -> ConnectionStatus:
    """서버가 아는 것은 «마지막 테스트 결과 하나»뿐이다. 거기서 넷을 만든다.

    목업의 「Credential 만료 예정」은 만들지 않는다 — 만료일을 어디서도 받지
    않으므로 서버가 알 방법이 없다. 모르는 것을 화면에 채우면 그 초록은 거짓이다.
    """
    if not connected:
        return ConnectionStatus.ERROR
    if latency_ms > warn_latency_ms:
        return ConnectionStatus.WARNING
    return ConnectionStatus.OK
