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


class InvalidCollectRequest(ConnectorError):
    """수집 접수·조회의 «목록»이 규격을 벗어났다 — 개수 상한, 빈 목록, output_uri 형식.

    422 가 아니라 400 인 이유 — 이 셋은 pydantic 스키마로는 통과하는 요청이다.
    스키마가 잡는 것(`invalid_request`)과 «우리 규칙»이 잡는 것을 같은 코드로
    두면 부르는 쪽이 「본문 모양을 고쳐라」와 「나눠 보내라」를 구분하지 못한다.
    """

    code = "invalid_collect_request"
    status = 400


class UnknownConnectionRef(ConnectorError):
    """`job_connection_ref` 로 커넥션을 찾지 못했다.

    위 `InvalidCollectRequest` 와 «다른 코드»인 이유는 고칠 것이 다르기 때문이다.
    앞엣것은 요청을 나눠 보내면 되고, 이것은 그 커넥션이 사라졌다는 뜻이라
    부르는 쪽이 job 자체를 다시 봐야 한다.

    404 가 아니라 400 인 이유 — 없는 것은 «경로»가 아니라 본문 안의 값이다
    (설계문서 0002 8장).
    """

    code = "unknown_connection_ref"
    status = 400


class StorageNotConfigured(ConnectorError):
    """오브젝트 스토리지 설정이 없다 — 옮길 곳이 없으므로 «수집만» 못 한다.

    503 인 이유 — 요청은 옳고 우리가 못 받는 상태다. 서비스는 떠 있고 커넥션
    관리와 스캔은 정상 동작한다 (설계문서 0002 4장).
    """

    code = "storage_not_configured"
    status = 503


class ScanAlreadyRunning(ConnectorError):
    code = "scan_already_running"
    status = 409


class ScanNotCancellable(ConnectorError):
    """**이미 끝난 스캔이라 취소할 것이 없다** — done · failed · interrupted.

    200 으로 「끝난 상태 그대로」를 돌려주면 화면이 「취소됐다」와 「너무 늦어서
    취소 못 했다」를 구분하지 못한다. 항목이 적은 원천은 스캔이 0.3초에 끝나므로
    이 경우는 «드문 경합»이 아니라 «흔한 결과»다 — 사용자가 버튼을 누르는 시간보다
    스캔이 짧다. 그때 화면이 아무 말 없이 「Done」을 그리면 사용자는 취소가
    반영된 줄 안다.

    **이미 `cancelled` 인 것은 여기로 오지 않는다.** 그쪽은 부탁한 상태가 이미
    된 것이라 200 이고, 두 번 눌러도 같은 답이 나온다 (spec §12). 여기는 부탁한
    것을 «못 한다»는 뜻이라 사용자에게 할 말 자체가 다르다.

    409 인 이유 — 요청도 경로도 옳고, 대상의 «상태»가 그 동작을 받지 못한다.
    같은 이유로 `ScanAlreadyRunning` 도 409 다.
    """

    code = "scan_not_cancellable"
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
