"""업로드 예외를 우리 분류로 옮기는 부분입니다.

**연결 자체가 안 되는 것만 재시도 대상이다.** `ftp.py` 의
`ConnectionRefusedError` → `UNREACHABLE`(재시도) 와 같은 자리이고, 판별은
여기서 끝나야 한다(드라이버가 유형별 분기를 서비스 층에 흘리지 않는 것과
같은 이유).
"""

from botocore.exceptions import (
    ClientError,
    ConnectTimeoutError,
    EndpointConnectionError,
    ReadTimeoutError,
)

from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode
from connector.services.collections import _of_upload_exception


def test_a_client_that_cannot_connect_is_temporary():
    """스토리지가 잠깐 죽어 있는 것과 고장난 것은 다른 사건입니다."""
    code = _of_upload_exception(EndpointConnectionError(endpoint_url="http://x/y"))
    assert code is CollectErrorCode.UNREACHABLE
    assert code in RETRYABLE_ERROR_CODES


def test_a_connect_timeout_is_temporary():
    code = _of_upload_exception(ConnectTimeoutError(endpoint_url="http://x/y"))
    assert code is CollectErrorCode.UNREACHABLE
    assert code in RETRYABLE_ERROR_CODES


def test_a_read_timeout_is_temporary():
    code = _of_upload_exception(ReadTimeoutError(endpoint_url="http://x/y"))
    assert code is CollectErrorCode.UNREACHABLE
    assert code in RETRYABLE_ERROR_CODES


def test_a_missing_bucket_is_permanent():
    """접속은 됐다. 버킷이 없는 것은 다시 보내도 없다."""
    exc = ClientError(
        {"Error": {"Code": "NoSuchBucket", "Message": "The specified bucket does not exist"}},
        "PutObject",
    )
    code = _of_upload_exception(exc)
    assert code is CollectErrorCode.STORAGE_FAILED
    assert code not in RETRYABLE_ERROR_CODES


def test_a_malformed_uri_is_permanent():
    """`output_uri` 형식이 틀린 것도 다시 보내도 똑같다."""
    code = _of_upload_exception(ValueError("s3://bucket: 버킷과 키가 모두 있어야 한다"))
    assert code is CollectErrorCode.STORAGE_FAILED
    assert code not in RETRYABLE_ERROR_CODES
