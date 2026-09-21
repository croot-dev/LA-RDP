"""도메인 예외. HTTP 를 알지 못하며, 상태 코드로 옮기는 것은 api/problem.py 의 일이다.

code 는 화면이 분기하는 안정적인 키다. 사람이 읽을 문장(detail)을 파싱해
분기하면 문구를 고치는 순간 깨진다.
"""

from __future__ import annotations

from src.enums import CollectErrorCode


class ConnectorError(Exception):
    """이 서비스가 의도해서 내는 실패다.

    대개 4xx 다. 원천이 사라진 경우처럼 잘못한 쪽이 우리도 고객도 아닌 상황은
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


class UnsupportedDirection(ConnectorError):
    """이 유형은 그 방향으로 쓸 수 없다.

    PostgreSQL 이 destination 이 될 수 없는 것이 그 예다. 팩은 파일이고,
    목적지가 될 수 있는 것은 파일을 받는 유형뿐이다.
    """

    code = "unsupported_direction"
    status = 400


class DirectionUnverified(ConnectorError):
    """등록하려는 방향으로 실제 접속·권한을 확인하지 못했다.

    422 인 이유는 같은 값을 다시 보내도 원천 쪽 상태가 그대로면 같은 결과이기
    때문이다. 고칠 것은 요청이 아니라 원천이거나 요청의 값이다.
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
    """쿼리 파라미터가 범위를 벗어났다 (예: `size` 가 상한 초과).

    **`RequestValidationError` 를 쓰지 않는다.** 그것은 FastAPI 기본 핸들러로 가서
    `{"detail": [...]}` 를 반환하는데, 이 API 가 약속한 problem+json 과 형식이 다르다.
    에러 모양이 두 벌이면 화면이 분기를 두 벌 갖는다.
    """

    code = "invalid_query"
    status = 422


class UnknownFieldName(ConnectorError):
    """이 유형에 없는 필드 이름으로 선택 목록을 요청했다.

    빈 목록으로 돌려주면 오타가 선택지 없음으로 보인다.
    """

    code = "unknown_field_name"
    status = 422


class OptionLookupFailed(ConnectorError):
    """원천에서 선택 목록을 받지 못했다.

    연결 시험과 달리 200 으로 끝나지 않는다. 여기는 목록을 달라는 요청이고,
    받지 못한 것은 결과가 아니라 실패다.
    """

    code = "option_lookup_failed"
    status = 422


class InvalidExecuteRequest(ConnectorError):
    """수집 요청의 값이 계약을 벗어났다. `callback_url` 에 run_id 가 없거나
    `output_uri` 가 프리픽스가 아닌 경우다.

    422 인 이유는 다시 보내도 같기 때문이다. 오케스트레이터는 4xx 를 영구 실패로
    해석해 그 run 을 1회에 닫는다 (루트 설계문서 0001 의 어긋나는 흐름 C).
    """

    code = "invalid_execute_request"
    status = 422


class UnknownJobConnection(ConnectorError):
    """`job_connection_id` 로 접속 정보 사본을 찾지 못했다. 조회는 됐는데 행이 없다.

    400 인 이유는 없는 것이 경로가 아니라 본문 안의 값이기 때문이다. Job 이 삭제됐거나
    번호가 틀린 것이라 다시 보내도 같다.
    """

    code = "unknown_job_connection"
    status = 400


class JobConnectionUnavailable(ConnectorError):
    """접속 정보 사본을 조회하는 것 자체가 실패했다. DB 에 못 닿거나 표가 없다.

    400 이 아니라 503 인 이유가 있다. 400 은 다시 보내도 같다는 뜻이라 오케스트레이터가
    그 배치를 통째로 영구 실패로 닫는다. 설정 문제 하나가 데이터 손실이 되면 안 된다
    (루트 설계문서 0001 의 설계에서 막아야 하는 것 1번).
    """

    code = "job_connection_unavailable"
    status = 503


class StorageNotConfigured(ConnectorError):
    """오브젝트 스토리지 설정이 없다. 옮길 곳이 없으므로 수집만 하지 못한다.

    503 인 이유는 요청은 옳은데 우리가 받을 수 없는 상태이기 때문이다. 서비스는 떠 있고 커넥션
    관리와 스캔은 정상 동작한다 (설계문서 0002 4장).
    """

    code = "storage_not_configured"
    status = 503


class ScanAlreadyRunning(ConnectorError):
    code = "scan_already_running"
    status = 409


class ScanNotCancellable(ConnectorError):
    """**이미 끝난 스캔이라 취소할 것이 없다.** done · failed · interrupted 가 해당한다.

    200 으로 답하면 화면이 취소에 성공한 것과 너무 늦어서 못 한 것을 구분하지
    못한다. 항목이 적은 원천은 스캔이 0.3초에 끝나 이 경우가 흔하다.

    이미 `cancelled` 인 것은 여기로 오지 않고 200 이다. 부탁한 상태가 이미 된
    것이라 안내할 내용이 다르다 (docs/contract/api.md).
    """

    code = "scan_not_cancellable"
    status = 409


class ScanTargetUnreadable(ConnectorError):
    """**고객이 지목한 경로 자체를 못 읽었다.**

    아래 하위 폴더 하나를 못 읽는 것과 다른 사건이다. 지목한 곳을 못 읽고
    빈 목록을 0개였다는 뜻으로 반환하면, 경로 오타나 권한 누락이 화면에는
    그 폴더가 비었다는 안내로 보인다. 가장 나쁜 종류의 조용한 실패다.
    """

    code = "scan_target_unreadable"
    status = 422


class ScanSourceLost(ConnectorError):
    """**훑는 도중에 원천과의 연결이 죽었다.**

    하위 폴더 하나에 권한이 없는 것과는 다른 사건이다. 앞의 경우는 건너뛰어도 되지만
    이것은 남은 전부를 읽지 못했다는 뜻이고, 그대로 두면 잘린 목록이 완전한 목록으로
    나간다.

    502 인 이유는 잘못한 것이 우리도 고객의 요청도 아니기 때문이다. 원천이 사라졌다.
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
