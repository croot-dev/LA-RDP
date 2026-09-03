"""오브젝트 스토리지 어댑터. moto 로 인프로세스 S3 를 씁니다.

pyftpdlib 를 쓴 이유와 같습니다. 순수 파이썬이라 컨테이너보다 가볍고
이 폴더 안에서 테스트가 완결됩니다.
"""

import os
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from connector.config import Settings
from connector.storage import ObjectStore, from_http, parse_s3_uri, to_http

#: moto 는 기본적으로 실제 AWS 엔드포인트 패턴만 가로챈다. SeaweedFS 흉내를 내려고
#: 임의의 호스트(http://127.0.0.1:5000)를 endpoint_url 로 주면, 그 호스트를 미리
#: 등록해 두지 않으면 moto 가 실제 네트워크로 내보내려 하다가 연결에 실패한다.
#: mock_aws 가 초기화되기 전에 설정돼 있어야 한다.
os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = "http://127.0.0.1:5000"


def test_parsing_an_s3_uri():
    assert parse_s3_uri("s3://ardp/jobs/8/a.csv") == ("ardp", "jobs/8/a.csv")


@pytest.mark.parametrize("bad", ["", "http://x/y", "s3://", "s3://bucket", "/jobs/a.csv"])
def test_a_uri_we_cannot_write_to_is_rejected(bad: str):
    """조용히 엉뚱한 곳에 쓰지 않습니다. 버킷이나 키가 없으면 거절합니다."""
    with pytest.raises(ValueError):
        parse_s3_uri(bad)


_FILER = "http://filer.test:8888/buckets"


def test_folding_an_http_prefix_into_an_s3_uri():
    """오케스트레이터가 준 HTTP 자리를 우리가 쓰는 `s3://` 로 접는다."""
    assert from_http(f"{_FILER}/ardp/job/42/3/run/", _FILER) == "s3://ardp/job/42/3/run/"


@pytest.mark.parametrize(
    "bad",
    [
        "http://elsewhere/buckets/ardp/job/42/",
        "http://filer.test:8888/buckets",
        "http://filer.test:8888/buckets/ardp",
    ],
)
def test_an_address_outside_the_filer_is_rejected(bad: str):
    """뿌리가 다르면 어느 스토리지인지 모른다. 조용히 엉뚱한 곳에 쓰지 않는다."""
    with pytest.raises(ValueError):
        from_http(bad, _FILER)


def test_to_http_is_the_inverse_of_from_http():
    uri = "s3://ardp/job/42/3/run/a.csv"
    assert from_http(to_http(uri, _FILER), _FILER) == uri


def test_an_unconfigured_store_says_so():
    """설정이 없으면 수집 API 가 503 을 내야 합니다. 그 판단의 근거입니다."""
    s = Settings(pg_dsn="postgresql://x:y@127.0.0.1:5432/z", _env_file=None)
    assert ObjectStore(s).is_configured() is False


@pytest.mark.asyncio
async def test_uploading_a_file(tmp_path: Path):
    """`@mock_aws` 를 데코레이터로 얹으면 pytest-asyncio 가 이 함수를 코루틴으로
    알아보지 못한다. mock_aws 가 감싸면서 만든 래퍼가 동기 함수로 보이기 때문이다. 컨텍스트
    매니저로 쓰면 함수 자체는 그대로 async 로 남는다.
    """
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        src = tmp_path / "a.csv"
        src.write_bytes(b"id,name\n1,kim\n")

        s = Settings(
            pg_dsn="postgresql://x:y@127.0.0.1:5432/z",
            s3_endpoint="http://127.0.0.1:5000",
            s3_access_key="k",
            s3_secret_key="v",  # noqa: S106 (moto 가 검증하는 실제 값이 아니라 자리 채움용이다)
        )
        await ObjectStore(s).upload(src, "s3://ardp/jobs/8/a.csv")

        body = (
            boto3.client("s3", region_name="us-east-1")
            .get_object(Bucket="ardp", Key="jobs/8/a.csv")["Body"]
            .read()
        )
        assert body == b"id,name\n1,kim\n"
