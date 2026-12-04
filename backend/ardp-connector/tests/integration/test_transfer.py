"""전송 한 건. 원천이 임시 파일로 밀어낸 것을 스토리지에 올립니다."""

import asyncio
import errno
import hashlib
import os
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

from src.config import Settings
from src.domain import CollectRun
from src.drivers.ftp import FtpConfig, FtpDriver
from src.enums import RETRYABLE_ERROR_CODES, CollectErrorCode
from src.errors import CollectFailure
from src.services.collect.transfer import Output, _Hashing, transfer_one
from src.storage import ObjectStore

#: moto 는 기본적으로 실제 AWS 엔드포인트 패턴만 가로챈다. 임의의 호스트를
#: endpoint_url 로 주면 미리 등록해 두어야 한다. mock_aws 가 초기화되기
#: 그 전에 설정돼 있어야 한다 (tests/unit/test_storage.py 참고).
os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = "http://127.0.0.1:5000"

pytestmark = pytest.mark.asyncio


def _store() -> ObjectStore:
    return ObjectStore(
        Settings(
            pg_dsn="postgresql://x:y@127.0.0.1:5432/z",
            s3_endpoint="http://127.0.0.1:5000",
            s3_access_key="k",
            s3_secret_key="v",  # noqa: S106 (moto 가 검증하는 실제 값이 아니라 자리 채움용이다)
        )
    )


def _item(
    output_uri: str = "s3://ardp/jobs/8/",
    *,
    source_path: str = "/a.csv",
    ticket_id: int = 1,
) -> CollectRun:
    """run 하나. 파일 이름은 드라이버가 정하므로 프리픽스 자리에는 슬래시로 끝나는 값을 둔다."""
    return CollectRun(
        run_id=str(ticket_id),
        job_connection_id=1,
        source_path=source_path,
        output_prefix=output_uri,
        retry_count=0,
    )


def _work_dir(tmp_path: Path) -> Path:
    """`transfer_one` 의 임시 파일 전용 디렉터리.

    `ftp_server` 가 같은 `tmp_path` 아래 `ftp/` 를 만들어 두므로, `tmp_path`
    자체를 `temp_dir` 로 쓰면 그 폴더가 섞여서 임시 파일이 지워졌는지를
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
    알아보지 못한다. mock_aws 가 감싸면서 만든 래퍼가 동기 함수로 보이기 때문이다. 컨텍스트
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
            outputs, source_hash, extra = await transfer_one(
                session, store, item, output_prefix=item.output_prefix, temp_dir=work
            )

        assert extra == {}
        assert outputs[0].bytes == 14
        assert source_hash == "sha256:" + hashlib.sha256(b"id,name\n1,kim\n").hexdigest()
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
            await transfer_one(
                session, store, item, output_prefix=item.output_prefix, temp_dir=work
            )

        assert list(work.iterdir()) == []


async def test_the_temp_file_is_gone_after_a_failure(ftp_server, tmp_path: Path):
    """실패했을 때도 지웁니다. 실패가 반복되면 그만큼 쌓입니다."""
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        # a.csv 를 만들지 않는다. 없는 파일을 가리켜서 CollectFailure 를 내게 한다.

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await transfer_one(
                    session, store, item, output_prefix=item.output_prefix, temp_dir=work
                )

        # 세션이 낸 CollectFailure 가 그대로 올라온다. 여기서 되살리거나
        # 다른 코드로 감싸지 않는다.
        assert caught.value.code is CollectErrorCode.SOURCE_NOT_FOUND
        assert list(work.iterdir()) == []


async def test_the_temp_file_is_gone_after_an_upload_failure(ftp_server, tmp_path: Path):
    """업로드가 실패해도 임시 파일을 지웁니다. 버킷을 안 만들어 업로드가 실패하게 한다."""
    with mock_aws():
        # 버킷을 만들지 않는다. upload 가 NoSuchBucket 으로 실패한다.
        (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await transfer_one(
                    session, store, item, output_prefix=item.output_prefix, temp_dir=work
                )

        # 버킷이 없는 것은 연결은 됐는데 거절당한 경우다. 다시 보내도 결과가 같다.
        assert caught.value.code is CollectErrorCode.STORAGE_FAILED
        assert CollectErrorCode.STORAGE_FAILED not in RETRYABLE_ERROR_CODES
        assert list(work.iterdir()) == []


async def test_a_transfer_that_fails_partway_does_not_upload(
    ftp_server, tmp_path: Path, monkeypatch
):
    """원천에서 일부만 받은 뒤 실패하면 그 조각을 스토리지에 올리지 않습니다.

    청크(1MB) 하나보다 큰 파일을 두고, 두 번째 write 부터 던지는 sink 로
    만든다. `_Hashing.write` 를 몽키패치해서 두 번째 호출부터 실패하게 한다.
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
                await transfer_one(
                    session, store, item, output_prefix=item.output_prefix, temp_dir=work
                )

        listing = boto3.client("s3", region_name="us-east-1").list_objects_v2(
            Bucket="ardp", Prefix="jobs/8/a.csv"
        )
        assert listing["KeyCount"] == 0


async def test_two_transfers_of_the_same_ticket_do_not_share_a_temp_file(
    ftp_server, tmp_path: Path
):
    """같은 티켓을 동시에 두 번 전송해도 서로의 임시 파일을 건드리지 않습니다.

    ── 이 상황이 왜 있는가 ────────────────────────────────────────
    설계문서 0002 6장이 중복 전송을 허용한다. 같은 `output_uri` 에 다시 써도
    안전하다는 논증이 그것이다. 그 논증은 S3 객체에서만 참이다. 객체는 원자적이라
    마지막 writer 가 이기지만 임시 파일은 아니다. 이름이 티켓 번호뿐이면 두
    워커가 같은 경로를 `open("wb")` 로 열고, 각자 자기 오프셋에 쓰면서 한
    파일을 덮어쓴다. 그러고도 각자는 자기가 쓴 바이트로 크기와 해시를 세므로,
    계보의 뿌리로 쓰는 두 값이 실제 객체와 조용히 어긋난다.

    ── 무엇이 이 테스트를 빨갛게 만드는가 ────────────────────────
    임시 파일 이름에서 시도별 난수를 빼면 빨개진다. 두 전송이 같은 경로를 쓰면
    (a) 먼저 끝난 쪽의 `finally: tmp.unlink()` 가 다른 쪽이 올리기 전에 그
    파일을 지워 업로드가 터지거나, (b) 둘 다 살아남아도 한 파일에 두 스트림이
    섞여 올라간 객체가 크기 및 해시와 다르다. 그래서 반환값만 보지 않고 올라간
    객체의 바이트를 직접 비교한다.

    ── 두 전송을 실제로 겹치게 만드는 방법 ───────────────────────
    `FtpSession.copy_all` 은 `asyncio.to_thread` 안에서 돌고 청크는 1MB 다.
    수 MB 짜리 두 파일을 접속 둘로 동시에 받으면 청크가 실제로 번갈아 들어온다.
    내용을 서로 다르게 두는 것이 핵심이다. 같은 바이트면 섞여도 결과가
    같아서 아무것도 증명하지 못한다.
    """
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        left = b"L" * (4 * 1024 * 1024)
        right = b"R" * (3 * 1024 * 1024 + 7)
        (ftp_server.root / "left.csv").write_bytes(left)
        (ftp_server.root / "right.csv").write_bytes(right)

        store = _store()
        driver = FtpDriver()
        work = _work_dir(tmp_path)
        seen: set[str] = set()

        async def run(source: str) -> tuple[list[Output], str, dict[str, object]]:
            # 두 전송의 티켓 번호가 같다. 그것이 이 테스트의 전제다.
            item = _item(source_path=source, ticket_id=1)
            async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:

                def note() -> None:
                    # 청크마다 그 순간 존재하는 임시 파일 이름을 모은다.
                    # 두 전송이 정말 겹쳤다면 여기서 두 이름이 같이 보인다.
                    seen.update(path.name for path in work.iterdir())

                return await transfer_one(
                    session,
                    store,
                    item,
                    output_prefix=item.output_prefix,
                    temp_dir=work,
                    on_progress=note,
                )

        (left_outputs, left_hash, _), (right_outputs, right_hash, _) = await asyncio.gather(
            run("/left.csv"), run("/right.csv")
        )

        assert len(seen) == 2, f"두 전송이 같은 임시 파일을 썼다: {seen}"
        assert all(name.startswith("collect-1-") for name in seen), seen

        assert (left_outputs[0].bytes, left_hash) == (
            len(left),
            "sha256:" + hashlib.sha256(left).hexdigest(),
        )
        assert (right_outputs[0].bytes, right_hash) == (
            len(right),
            "sha256:" + hashlib.sha256(right).hexdigest(),
        )

        s3 = boto3.client("s3", region_name="us-east-1")
        assert s3.get_object(Bucket="ardp", Key="jobs/8/left.csv")["Body"].read() == left
        assert s3.get_object(Bucket="ardp", Key="jobs/8/right.csv")["Body"].read() == right
        assert list(work.iterdir()) == []


class _FailingOnClose:
    """`with` 블록을 나갈 때 실패하는 파일이다. 버퍼드 쓰기의 마지막 플러시 자리다."""

    def __init__(self, fh, exc: OSError) -> None:
        self._fh = fh
        self._exc = exc

    def write(self, data: bytes) -> int:
        size: int = self._fh.write(data)
        return size

    def __enter__(self) -> "_FailingOnClose":
        return self

    def __exit__(self, *_: object) -> None:
        self._fh.close()
        raise self._exc


def _break_the_close(monkeypatch, exc: OSError) -> None:
    """`collect-*.tmp` 만 닫을 때 터지게 만든다. 다른 파일 열기는 안 건드린다."""
    real_open = Path.open

    def fake_open(self: Path, *args, **kwargs):
        fh = real_open(self, *args, **kwargs)
        if self.name.startswith("collect-"):
            return _FailingOnClose(fh, exc)
        return fh

    monkeypatch.setattr(Path, "open", fake_open)


async def test_no_space_at_the_final_flush_is_a_retryable_disk_full(
    ftp_server, tmp_path: Path, monkeypatch
):
    """파일을 닫을 때 나는 ENOSPC 도 일시적 오류입니다.

    ── 왜 이 자리인가 ────────────────────────────────────────────
    드라이버의 `collect_error_of` 가 잡는 것은 `copy_to` 가 실행되는 동안 나는
    것뿐이다. 파이썬 버퍼드 파일은 마지막 플러시를 `with` 를 나갈 때 하므로,
    디스크가 그때 차면 그 `OSError` 는 드라이버 밖에서 난다.

    ── 무엇이 이 테스트를 빨갛게 만드는가 ────────────────────────
    `transfer_one` 의 `except OSError` 를 지우면 맨 `OSError` 가 그대로 올라와
    `pytest.raises(CollectFailure)` 가 실패한다. 분류만 지우고 `UNKNOWN` 을
    돌려주면 `code is DISK_FULL` 이 실패한다. `UNKNOWN` 은 재시도 대상이
    아니라서 워커가 곧바로 `mark_failed` 로 가고, 그것이 이 결함을 디스크가
    찬 동안 그 커넥션의 대기 항목 전부가 영구 실패하는 문제로 키우는 경로라
    `RETRYABLE_ERROR_CODES` 도 같이 단언한다.
    """
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")
        _break_the_close(monkeypatch, OSError(errno.ENOSPC, "No space left on device"))

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await transfer_one(
                    session, store, item, output_prefix=item.output_prefix, temp_dir=work
                )

        assert caught.value.code is CollectErrorCode.DISK_FULL
        assert CollectErrorCode.DISK_FULL in RETRYABLE_ERROR_CODES
        # 올리기 전에 실패했다. 잘린 조각이 스토리지에 남으면 안 된다.
        listing = boto3.client("s3", region_name="us-east-1").list_objects_v2(
            Bucket="ardp", Prefix="jobs/8/a.csv"
        )
        assert listing["KeyCount"] == 0
        assert list(work.iterdir()) == []


async def test_an_errno_less_oserror_at_the_final_flush_stays_unknown(
    ftp_server, tmp_path: Path, monkeypatch
):
    """errno 를 안 채운 맨 `OSError` 는 여전히 `UNKNOWN` 입니다.

    ── 무엇이 이 테스트를 빨갛게 만드는가 ────────────────────────
    `_of_temp_file_exception` 이 errno 를 안 보고 전부 `DISK_FULL` 로 돌리면
    빨개진다. 무엇인지 모르는 실패를 재시도 대상으로 올리면 원인 모를 실패가
    재시도 예산만 소모하고, 디스크가 부족하다는 사유가 사실과 달라진다.
    """
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")
        (ftp_server.root / "a.csv").write_bytes(b"id,name\n1,kim\n")
        _break_the_close(monkeypatch, OSError("무엇인지 모르는 실패"))

        store = _store()
        item = _item()
        driver = FtpDriver()
        work = _work_dir(tmp_path)

        async with driver.open_session(_ftp_config(ftp_server), ftp_server.password) as session:
            with pytest.raises(CollectFailure) as caught:
                await transfer_one(
                    session, store, item, output_prefix=item.output_prefix, temp_dir=work
                )

        assert caught.value.code is CollectErrorCode.UNKNOWN
        assert CollectErrorCode.UNKNOWN not in RETRYABLE_ERROR_CODES


async def test_transfer_reports_one_primary_output(tmp_path: Path) -> None:
    """파일 하나짜리 원천도 목록으로 답한다. 목록의 유일한 항목이 primary 다."""

    class _OneFile:
        async def copy_all(self, source_path, open_sink):
            async with open_sink("a.pdf", role="primary") as sink:
                sink.write(b"hello")

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")

        outputs, source_hash, _ = await transfer_one(
            _OneFile(),
            _store(),
            _item("s3://ardp/jobs/8/"),
            output_prefix="s3://ardp/jobs/8/",
            temp_dir=_work_dir(tmp_path),
        )

    assert [(o.name, o.role, o.bytes) for o in outputs] == [("a.pdf", "primary", 5)]
    assert outputs[0].uri == "s3://ardp/jobs/8/a.pdf"
    assert source_hash == "sha256:" + hashlib.sha256(b"hello").hexdigest()


async def test_multiple_outputs_all_reach_storage_in_order(tmp_path: Path) -> None:
    """산출물 여럿을 내는 원천은 각각 실제 S3 키가 되고, 순서와 role 이 보존된다.

    지금까지의 검사는 sink 팩토리가 가짜이거나(`test_jira_collect.py`) 산출물이
    하나뿐이었다(`test_transfer_reports_one_primary_output`). `outputs` 가 둘
    이상인 경로가 진짜 S3 를 지나는 곳이 없어, `services/collect/` 의 primary
    선택과 `size_bytes` 합산이 N>1 에서 실행된 적이 없었다.
    """
    raw = b'{"key": "value"}'
    png = b"\x89PNG fake bytes"
    issue = b"# issue title\n\nissue body"

    class _ThreeFiles:
        async def copy_all(self, source_path, open_sink):
            async with open_sink("raw/x.json", role="artifact") as sink:
                sink.write(raw)
            async with open_sink("files/a.png", role="artifact") as sink:
                sink.write(png)
            async with open_sink("issue.md", role="primary") as sink:
                sink.write(issue)

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")

        outputs, source_hash, _ = await transfer_one(
            _ThreeFiles(),
            _store(),
            _item("s3://ardp/jobs/8/"),
            output_prefix="s3://ardp/jobs/8/",
            temp_dir=_work_dir(tmp_path),
        )

        assert [(o.name, o.role, o.bytes) for o in outputs] == [
            ("raw/x.json", "artifact", len(raw)),
            ("files/a.png", "artifact", len(png)),
            ("issue.md", "primary", len(issue)),
        ]

        s3 = boto3.client("s3", region_name="us-east-1")
        listing = s3.list_objects_v2(Bucket="ardp", Prefix="jobs/8/")
        keys = sorted(entry["Key"] for entry in listing.get("Contents", []))
        assert keys == ["jobs/8/files/a.png", "jobs/8/issue.md", "jobs/8/raw/x.json"]

        assert s3.get_object(Bucket="ardp", Key="jobs/8/raw/x.json")["Body"].read() == raw
        assert s3.get_object(Bucket="ardp", Key="jobs/8/files/a.png")["Body"].read() == png
        assert s3.get_object(Bucket="ardp", Key="jobs/8/issue.md")["Body"].read() == issue

    primary = next(o for o in outputs if o.role == "primary")
    assert primary.name == "issue.md"
    assert source_hash == primary.sha256 == "sha256:" + hashlib.sha256(issue).hexdigest()
