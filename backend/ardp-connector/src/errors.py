"""커넥터가 의도해서 내는 예외와 각 예외의 `code`·HTTP 상태를 정의한다.

화면은 바뀔 수 있는 `detail` 이 아니라 `code` 로 분기한다. 오케스트레이터의 응답 코드 해석은 루트
`docs/design/0001-job-registration-and-collection.md` 의 `어긋나는 흐름` 절에 있다.
"""

from __future__ import annotations

from src.enums import CollectErrorCode


class ConnectorError(Exception):
    """커넥터가 의도해서 내는 예외의 기반 클래스다.

    대부분 4xx 다. 원천 연결이 끊긴 경우처럼 커넥터나 요청이 아니라 원천의 문제면 5xx
    다(`ScanSourceLost`).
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


class UnsupportedDirection(ConnectorError):
    """커넥션 유형이 요청한 방향을 지원하지 않는다.

    예를 들어 PostgreSQL 은 destination 이 될 수 없다. 목적지는 파일인 팩을 받으므로 파일을 받을 수
    있는 유형만 destination 이 된다.
    """

    code = "unsupported_direction"
    status = 400


class DirectionUnverified(ConnectorError):
    """등록하려는 방향으로 접속이나 권한을 확인하지 못했다.

    422 인 이유는 원천 상태나 요청 값을 고치지 않고 다시 보내면 결과가 같기 때문이다.
    """

    code = "direction_unverified"
    status = 422


class DuplicateName(ConnectorError):
    code = "duplicate_name"
    status = 409


class NotFound(ConnectorError):
    code = "not_found"
    status = 404


class InvalidQuery(ConnectorError):
    """쿼리 파라미터가 범위를 벗어났다. 예를 들어 `size` 가 상한을 넘었다.

    `RequestValidationError` 를 쓰지 않는다. FastAPI 기본 처리기가 `{"detail": [...]}` 로 응답해
    이 API 의 problem+json 형식과 다르기 때문이다.
    """

    code = "invalid_query"
    status = 422


class UnknownFieldName(ConnectorError):
    """커넥션 유형에 없는 필드 이름으로 선택 목록을 요청했다.

    빈 목록을 반환하면 필드 이름 오타가 선택지 없음과 구분되지 않기 때문에 예외로 알린다.
    """

    code = "unknown_field_name"
    status = 422


class OptionLookupFailed(ConnectorError):
    """원천에서 선택 목록을 받지 못했다.

    연결 테스트는 실패도 200 결과로 반환하지만, 선택 목록 요청은 목록을 받지 못하면 요청 자체가
    실패한 것이므로 오류로 응답한다.
    """

    code = "option_lookup_failed"
    status = 422


class InvalidExecuteRequest(ConnectorError):
    """수집 요청 값이 계약을 벗어났다.

    `callback_url` 에 run_id 가 없거나 `output_uri` 가 프리픽스가 아닌 경우다. 다시 보내도 결과가
    같아 422 이고, 오케스트레이터는 재시도 없이 run 을 실패로 확정한다.
    """

    code = "invalid_execute_request"
    status = 422


class UnknownJobConnection(ConnectorError):
    """`job_connection_id` 에 해당하는 접속 정보 사본이 없다. 조회는 성공했지만 행이 없다.

    404 가 아니라 400 인 이유는 없는 것이 경로가 아니라 요청 본문의 값이기 때문이다. Job 이
    삭제됐거나 번호가 틀린 경우라 다시 보내도 결과가 같다.
    """

    code = "unknown_job_connection"
    status = 400


class JobConnectionUnavailable(ConnectorError):
    """접속 정보 사본 조회 자체가 실패했다. DB 에 연결하지 못했거나 테이블이 없다.

    400 이 아니라 503 을 반환한다. 400 이면 오케스트레이터가 요청한 run 을 모두 실패로 확정해,
    설정 문제 하나 때문에 수집 요청이 사라지기 때문이다.
    """

    code = "job_connection_unavailable"
    status = 503


class StorageNotConfigured(ConnectorError):
    """오브젝트 스토리지 설정이 없어 수집 요청을 받을 수 없다.

    503 인 이유는 요청은 올바르지만 커넥터가 받을 수 없는 상태이기 때문이다. 커넥션 관리와 스캔은
    정상 동작한다.
    """

    code = "storage_not_configured"
    status = 503


class ScanAlreadyRunning(ConnectorError):
    code = "scan_already_running"
    status = 409


class ScanNotCancellable(ConnectorError):
    """이미 끝난 스캔(done, failed, interrupted)을 취소하려 했다.

    200 으로 응답하면 화면이 취소 성공과 취소할 수 없는 경우를 구분하지 못한다. 항목이 적은 원천은
    스캔이 0.3초 만에 끝나 이 경우가 흔하다. 이미 `cancelled` 인 스캔은 이 예외 없이 200 이다.
    """

    code = "scan_not_cancellable"
    status = 409


class ScanTargetUnreadable(ConnectorError):
    """스캔 요청에 지정한 경로 자체를 읽지 못했다.

    하위 폴더 하나를 읽지 못한 경우와 다르다. 빈 목록으로 끝내면 경로 오타나 권한 누락이 화면에
    빈 폴더로 보이므로 스캔을 실패로 끝낸다.
    """

    code = "scan_target_unreadable"
    status = 422


class ScanSourceLost(ConnectorError):
    """스캔 탐색 도중 원천과의 연결이 끊겼다.

    하위 폴더 하나의 권한 오류와 달리 남은 경로를 모두 읽지 못한 것이므로, 완료로 끝내면 잘린 목록이
    완전한 목록처럼 보인다. 커넥터나 요청이 아니라 원천의 문제라 502 다.
    """

    code = "scan_source_lost"
    status = 502


class CollectFailure(Exception):
    """수집 run 1건의 전송이 실패했다. 실패 원인을 수집 오류 코드로 함께 전달한다.

    스캔 실패는 예외 클래스 이름이 붙은 문자열만 기록하지만, 수집 실패는 화면과 오케스트레이터가
    분기할 수 있도록 오류 코드를 함께 기록한다.
    """

    def __init__(self, code: CollectErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
