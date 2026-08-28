"""도메인 예외. HTTP 를 모른다 — 상태 코드로 옮기는 것은 api/problem.py 의 일이다.

code 는 화면이 분기하는 «안정적인 키»다. 사람이 읽을 문장(detail)을 파싱해
분기하면 문구를 고치는 순간 깨진다.
"""

from __future__ import annotations

from connector.enums import CollectErrorCode


class ConnectorError(Exception):
    """이 서비스가 «의도해서» 내는 실패.

    대개 4xx 다. 예외는 「원천이 사라졌다」처럼 잘못한 쪽이 우리도 고객도 아닌
    경우로, 그때는 5xx 다 (`ScanSourceLost`).
    """

    code = "connector_error"
    status = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class UnknownConnectionType(ConnectorError):
    code = "unknown_type"
    status = 422


class InvalidConfig(ConnectorError):
    code = "invalid_config"
    status = 422


class DuplicateName(ConnectorError):
    code = "duplicate_name"
    status = 409


class NotFound(ConnectorError):
    code = "not_found"
    status = 404


class InvalidQuery(ConnectorError):
    """쿼리 파라미터가 범위를 벗어났다 (예: `size` 가 상한 초과).

    **`RequestValidationError` 를 쓰지 않는다** — 그것은 FastAPI 기본 핸들러로 가서
    `{"detail": [...]}` 를 내고, 이 API 가 약속한 problem+json 과 «모양이 다르다».
    에러 모양이 두 벌이면 화면이 분기를 두 벌 갖는다.
    """

    code = "invalid_query"
    status = 422


class ScanAlreadyRunning(ConnectorError):
    code = "scan_already_running"
    status = 409


class ScanTargetUnreadable(ConnectorError):
    """**고객이 지목한 경로 자체를 못 읽었다.**

    아래 하위 폴더 하나를 못 읽는 것과 다른 사건이다. 지목한 곳을 못 읽고
    빈 목록을 「0개였다」로 돌려주면, 경로 오타나 권한 누락이 화면에
    「그 폴더는 비었습니다」로 보인다 — 가장 나쁜 종류의 조용한 실패다.
    """

    code = "scan_target_unreadable"
    status = 422


class ScanSourceLost(ConnectorError):
    """**훑는 도중에 원천과의 연결이 죽었다.**

    「하위 폴더 하나에 권한이 없다」와 다른 사건이다. 앞엣것은 건너뛰어도 되지만
    이것은 «남은 전부»를 못 읽었다는 뜻이고, 그대로 두면 잘린 목록이
    「완전한 목록」으로 나간다.

    502 인 이유 — 잘못한 것이 우리도 고객의 요청도 아니다. 원천이 사라졌다.
    """

    code = "scan_source_lost"
    status = 502


class CollectFailure(Exception):
    """전송이 실패했다. **왜 실패했는지가 코드로 붙어 있다.**

    스캔은 예외 클래스 이름이 붙은 문자열만 남겨서, 화면이 사유를 알려면
    그 문자열을 파싱해야 한다. 수집은 처음부터 코드를 갖는다.
    """

    def __init__(self, code: CollectErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
