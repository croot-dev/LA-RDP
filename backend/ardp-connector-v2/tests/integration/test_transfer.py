"""전송 한 건. 원천이 임시 파일로 밀어낸 것을 스토리지에 올립니다."""

import hashlib
import os
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from connector.config import Settings
from connector.domain import CollectionItem
from connector.drivers.ftp import FtpConfig, FtpDriver
from connector.enums import RETRYABLE_ERROR_CODES, CollectErrorCode
from connector.errors import CollectFailure
from connector.services.collections import _Hashing, transfer_one
from connector.storage import ObjectStore

#: moto 는 기본적으로 실제 AWS 엔드포인트 패턴만 가로챈다. 임의의 호스트를
#: endpoint_url 로 주면 미리 등록해 두어야 한다. mock_aws 가 초기화되기
#: «전»에 설정돼 있어야 한다 (tests/unit/test_storage.py 참고).
os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = "http://127.0.0.1:5000"

pytestmark = pytest.mark.asyncio


def _store() -> ObjectStore:
    return ObjectStore(
        Settings(
            pg_dsn="postgresql://x:y@127.0.0.1:5432/z",
            s3_endpoint="http://127.0.0.1:5000",
            s3_access_key="k",
            s3_secret_key="v",  # noqa: S106 — moto 가 검증하는 진짜 값이 아니라 자리 채움용이다
        )
    )


def _item(output_uri: str = "s3://ardp/jobs/8/a.csv") -> CollectionItem:
    return CollectionItem(
        ticket_id=1,
        collection_id=1,
        file_ref="f-1",
        source_path="/a.csv",
        output_uri=output_uri,
        retry_count=0,
    )


def _work_dir(tmp_path: Path) -> Path:
    """`transfer_one` 의 임시 파일 전용 디렉터리.

    `ftp_server` 가 같은 `tmp_path` 아래 `ftp/` 를 만들어 두므로, `tmp_path`
    자체를 `temp_dir` 로 쓰면 그 폴더가 섞여 「임시 파일이 지워졌는가」를
    못 본다.
    """
    d = tmp_path / "work"
    d.mkdir()
    return d


def _ftp_config(ftp_server) -> FtpConfig:
    return FtpConfig(
        host="127.0.0.1", port=ftp_server.port, base_path="/", username=ftp_server.user
    )


async def test_a_transferred_file_lands_in_storage_with_its_hash(ftp_server, tmp_path: Path):
    """`@mock_aws` 를 데코레이터로 얹으면 pytest-asyncio 가 이 함수를 코루틴으로
    못 알아본다 — mock_aws 가 감싸며 만든 래퍼가 동기 함수로 보인다. 컨텍스트
    매니저로 쓰면 함수 자체는 그대로 async 로 남는다 (tests/unit/test_storage.py 참고).
    """
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            size, digest = await transfer_one(session, store, item, temp_dir=work)

        assert size == 14
        assert digest == "sha256:" + hashlib.sha256(b"id,name\n1,kim\n").hexdigest()
        body = (
            boto3.client("s3", region_name="us-east-1")
            .get_object(Bucket="ardp", Key="jobs/8/a.csv")["Body"]
            .read()
        )
        assert body == b"id,name\n1,kim\n"


async def test_the_temp_file_is_gone_afterwards(ftp_server, tmp_path: Path):
    """임시 파일이 남으면 디스크가 조용히 찹니다."""
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        (ftp_server.root / "a.csv").write_bytes(b"x")

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            await transfer_one(session, store, item, temp_dir=work)

        assert list(work.iterdir()) == []


async def test_the_temp_file_is_gone_after_a_failure(ftp_server, tmp_path: Path):
    """실패했을 때도 지웁니다. 실패가 반복되면 그만큼 쌓입니다."""
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        # a.csv 를 만들지 않는다 — 없는 파일을 가리켜 CollectFailure 를 낸다.

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await transfer_one(session, store, item, temp_dir=work)

        # 세션이 낸 CollectFailure 가 «그대로» 올라온다 — 여기서 되살리거나
        # 다른 코드로 감싸지 않는다.
        assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND
        assert list(work.iterdir()) == []


async def test_the_temp_file_is_gone_after_an_upload_failure(ftp_server, tmp_path: Path):
    """업로드가 실패해도 임시 파일을 지웁니다. 버킷을 안 만들어 업로드가 실패하게 한다."""
    with mock_aws():
        # 버킷을 만들지 않는다 — upload 가 NoSuchBucket 으로 실패한다.
        (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await transfer_one(session, store, item, temp_dir=work)

        # 버킷이 없는 것은 «닿았는데 거절당했다» — 다시 보내도 같다.
        assert caught.value.code is CollectErrorCode.STORAGE_FAILED
        assert CollectErrorCode.STORAGE_FAILED not in RETRYABLE_ERROR_CODES
        assert list(work.iterdir()) == []


async def test_a_transfer_that_fails_partway_does_not_upload(
    ftp_server, tmp_path: Path, monkeypatch
):
    """원천에서 일부만 받은 뒤 실패하면 그 조각을 스토리지에 올리지 않습니다.

    청크(1MB) 하나보다 큰 파일을 두고, 두 번째 write 부터 던지는 sink 로
    만든다 — `_Hashing.write` 를 몽키패치해 두 번째 호출부터 실패하게 한다.
    """
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        (ftp_server.root / "a.csv").write_bytes(b"x" * (2 * 1024 * 1024))

        calls = {"n": 0}
        original_write = _Hashing.write

        def flaky_write(self, data: bytes) -> int:
            calls["n"] += 1
            if calls["n"] >= 2:
                raise OSError(28, "No space left on device")
            return original_write(self, data)

        monkeypatch.setattr(_Hashing, "write", flaky_write)

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure):
                await transfer_one(session, store, item, temp_dir=work)

        listing = boto3.client("s3", region_name="us-east-1").list_objects_v2(
            Bucket="ardp", Prefix="jobs/8/a.csv"
        )
        assert listing["KeyCount"] == 0
