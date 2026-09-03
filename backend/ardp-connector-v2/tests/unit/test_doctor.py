"""`doctor` 의 항목 하나하나가 서로 다른 내용을 말하는지 확인한다.

출력에 항목 이름이 있는지만 보면 아무것도 검증되지 않는다. 이름은 다섯 줄을
찍기만 해도 거기 있다. 이 파일이 확인하는 것은 **미설정 · 연결 실패 · 정상이
서로 다른 출력을 낸다**는 것이다. 셋이 같은 말을 하면 운영자는 무엇을 고쳐야
하는지 모른 채 설정을 세 번 고친다 (설계문서 0002 4장).
"""

import os
from pathlib import Path

import boto3
from botocore.exceptions import ClientError, ReadTimeoutError
from moto import mock_aws

from connector.__main__ import (
    _FAILED,
    _MISSING,
    _OK,
    _check_job_connection_table,
    _check_storage,
    _check_temp_dir,
)
from connector.config import Settings

#: `test_storage.py` 와 같은 이유다. moto 는 실제 AWS 엔드포인트 패턴만 가로채므로
#: SeaweedFS 흉내를 내는 임의의 호스트를 미리 등록해 둬야 한다.
os.environ["MOTO_S3_CUSTOM_ENDPOINTS"] = "http://127.0.0.1:5000"

#: 아무도 듣고 있지 않은 포트다. 연결이 즉시 거절되므로 테스트가 느려지지 않는다.
_NOBODY_LISTENS = "127.0.0.1:1"

_FILER = "http://127.0.0.1:8888/buckets"


def _settings(**overrides: object) -> Settings:
    """`.env` 에 무엇이 있든 이 테스트가 정한 값으로 돈다.

    s3 값을 비워서 넘기지 않으면 실제 `.env` 에 엔드포인트가 있는 사람의
    기계에서만 미설정 테스트가 조용히 다른 경로를 지나간다.
    """
    base: dict[str, object] = {
        "pg_dsn": f"postgresql://x:y@{_NOBODY_LISTENS}/z",
        "s3_endpoint": "",
        "s3_access_key": "",
        "s3_secret_key": "",
        "s3_filer_url": "",
    }
    base.update(overrides)
    return Settings(**base)  # type: ignore[arg-type]


# ── 오브젝트 스토리지 ────────────────────────────────────────────────
async def test_storage_that_is_not_configured_is_not_a_failure():
    """미설정은 실패가 아니다. 형제가 없어도 혼자 뜬다는 것이 대전제다."""
    check = await _check_storage(_settings())

    assert check.state == _MISSING
    assert "503" in check.detail


async def test_storage_we_cannot_reach_says_so():
    """**미설정과는 다른 내용을 말해야 한다.** 고칠 곳이 다르기 때문이다.
    앞엣것은 `.env` 에 값을 넣는 일이고 이것은 주소가 틀렸거나 서버가 죽은 것이다.
    """
    check = await _check_storage(
        _settings(s3_endpoint=f"http://{_NOBODY_LISTENS}", s3_filer_url=_FILER)
    )

    assert check.state == _FAILED
    assert "연결하지 못했다" in check.detail


async def test_storage_that_rejects_us_is_told_apart_from_storage_we_cannot_reach(monkeypatch):
    """연결은 됐는데 거절당한 것은 자격증명을 고쳐야 하는 상황이다.

    둘을 한 줄로 합치면 엔드포인트와 키를 번갈아 고치게 된다. botocore 예외를
    직접 만들어 그 갈래만 지나간다. 자격증명을 거절하는 서버를 띄우는 것은
    이 갈래가 확인하려는 것과 무관한 비용이다.
    """
    denied = ClientError({"Error": {"Code": "AccessDenied"}}, "ListBuckets")

    async def _raise(self: object) -> list[str]:
        raise denied

    monkeypatch.setattr("connector.storage.ObjectStore.list_buckets", _raise)
    check = await _check_storage(
        _settings(s3_endpoint="http://127.0.0.1:5000", s3_filer_url=_FILER)
    )

    assert check.state == _FAILED
    assert "거절했다" in check.detail
    assert "연결하지 못했다" not in check.detail


async def test_a_slow_storage_is_not_reported_as_a_credential_problem(monkeypatch):
    """**`ReadTimeoutError` 는 `ConnectionError` 하위가 아니다.**

    botocore 에서 그것은 `HTTPClientError` 쪽이다. 이름만 보고 앞엣것에 들어
    있다고 믿으면 스토리지가 느릴 때 doctor 가 자격증명을 보라고 찍고, 운영자는
    멀쩡한 키를 몇 번 고친다. 전송 코드(`_of_upload_exception`)는 이것을 재시도
    대상인 UNREACHABLE 로 다루므로 doctor 도 같은 쪽이어야 한다.
    """

    async def _raise(self: object) -> list[str]:
        raise ReadTimeoutError(endpoint_url="http://127.0.0.1:5000")

    monkeypatch.setattr("connector.storage.ObjectStore.list_buckets", _raise)
    check = await _check_storage(
        _settings(s3_endpoint="http://127.0.0.1:5000", s3_filer_url=_FILER)
    )

    assert check.state == _FAILED
    assert "연결하지 못했다" in check.detail
    assert "거절했다" not in check.detail


async def test_storage_without_a_filer_url_is_not_configured():
    """엔드포인트만 있고 filer 주소가 없으면 오케스트레이터가 준 주소를 해석하지 못한다."""
    check = await _check_storage(_settings(s3_endpoint="http://127.0.0.1:5000"))

    assert check.state == _MISSING
    assert "FILER_URL" in check.detail


async def test_storage_that_answers_reports_the_bucket():
    """정상이라는 사실만 알리고 끝내지 않는다. 버킷이 보이면 자격증명까지 맞았다는 뜻이다."""
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="ardp")

        check = await _check_storage(
            _settings(
                s3_endpoint="http://127.0.0.1:5000",
                s3_filer_url=_FILER,
                s3_access_key="k",
                s3_secret_key="v",  # noqa: S106 (moto 가 검증하는 실제 값이 아니라 자리 채움용이다)
            )
        )

    assert check.state == _OK
    assert "버킷 ardp" in check.detail
    assert "1개" in check.detail


async def test_a_missing_bucket_is_a_failure():
    """버킷이 없으면 전송이 전부 storage_failed 로 끝나고 그것은 되돌릴 수 없다."""
    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="other")

        check = await _check_storage(
            _settings(
                s3_endpoint="http://127.0.0.1:5000",
                s3_filer_url=_FILER,
                s3_bucket="ardp",
                s3_access_key="k",
                s3_secret_key="v",  # noqa: S106 (moto 가 검증하는 실제 값이 아니라 자리 채움용이다)
            )
        )

    assert check.state == _FAILED
    assert "'ardp'" in check.detail


# ── 오케스트레이터 job_connection ───────────────────────────────────
async def test_a_job_connection_check_on_a_dead_database_is_a_failure():
    """표가 있는지 묻기 전에 DB 부터 못 닿으면 실패다. 미설정과 같은 말을 하면 안 된다."""
    check = await _check_job_connection_table(_settings())

    assert check.state == _FAILED
    assert "연결하지 못했다" in check.detail
    # 비밀번호가 출력에 남으면 doctor 결과를 붙여넣는 순간 새어 나간다.
    assert "y@" not in check.detail


# ── 임시 디렉터리 ────────────────────────────────────────────────────
def test_a_temp_dir_we_cannot_write_to_is_caught_before_it_costs_us(monkeypatch, tmp_path: Path):
    """여기가 틀리면 `tmp.open("wb")` 가 맨 OSError 를 내고 그것은 UNKNOWN 이 된다.

    **UNKNOWN 은 재시도 대상이 아니다.** 설정 실수 하나로 항목 10만 건이 회복
    불가로 죽는다. 미리 잡는 자리가 doctor 뿐이다.

    ── 실제로 존재하는 폴더를 주는 이유 ──────────────────────────
    없는 폴더를 주면 `path.exists()` 만 보는 구현도 통과한다. 그러면 이 테스트가
    주장하는 실제로 써 봐야 잡힌다는 사실이 검증되지 않는다. 그래서 **존재하는 폴더**를
    주고 쓰기만 막는다. 권한만 있고 쓸 수 없는 자리(읽기 전용 마운트 · 쿼터
    초과)가 실제로 이런 모양이다. `chmod` 는 Windows 에서 뜻이 달라 못 쓴다.
    """
    denied = PermissionError(13, "Permission denied")

    def _refuse(self: Path, data: bytes) -> int:
        raise denied

    monkeypatch.setattr(Path, "write_bytes", _refuse)
    check = _check_temp_dir(_settings(collect_temp_dir=str(tmp_path)))

    assert check.state == _FAILED
    assert "쓸 수 없다" in check.detail


def test_a_usable_temp_dir_reports_both_the_path_and_the_room_left(tmp_path: Path):
    """쓸 수 있는지와 남은 공간을 둘 다 보여준다.

    쓸 수 있다는 것만으로는 부족하다. 필요한 공간은 동시 전송 수 × 가장 큰 파일
    크기이고, 그 곱을 눈으로 확인할 수 있어야 한다.
    """
    check = _check_temp_dir(
        _settings(collect_temp_dir=str(tmp_path), collect_max_concurrent_transfers=8)
    )

    assert check.state == _OK
    assert str(tmp_path) in check.detail
    assert "GB" in check.detail
    assert "8개" in check.detail


def test_the_three_states_are_three_different_words():
    """셋 중 둘이 같은 문자열이면 위 검사들이 전부 무의미해진다."""
    assert len({_OK, _MISSING, _FAILED}) == 3
