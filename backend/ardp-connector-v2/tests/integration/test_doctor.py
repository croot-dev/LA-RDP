"""`doctor` 를 명령으로 한 번 실행한다. 실제 Postgres 위에서 실행된다.

단위 테스트는 항목 하나하나를 본다. 여기서 보는 것은 그 다섯 줄이 **한 번의
실행에서 각각 나오는가**와, **수집 설정이 없어도 초록인가**다. 뒤엣것이
이 저장소의 대전제다. 형제 컴포넌트가 하나도 없어도 혼자 기동한다.
"""

from __future__ import annotations

import asyncio

import asyncpg
import pytest

from connector.__main__ import _FAILED, _MISSING, _OK, main
from connector.config import Settings

_ITEMS = (
    "설정",
    "데이터베이스",
    "오브젝트 스토리지",
    "오케스트레이터 job_connection",
    "임시 디렉터리",
)

#: 아무도 듣고 있지 않은 포트.
_NOBODY_LISTENS = "127.0.0.1:1"


def _collection_is_unconfigured(postgres_dsn: str) -> Settings:
    """DB 만 있고 수집 쪽은 하나도 없는 상태. 이번 마일스톤의 기본값이다."""
    return Settings(
        pg_dsn=postgres_dsn,
        s3_endpoint="",
        s3_access_key="",
        s3_secret_key="",
        s3_filer_url="",
    )


@pytest.fixture()
def _no_collection_settings(monkeypatch, postgres_dsn: str) -> None:
    monkeypatch.setattr(
        "connector.__main__.get_settings", lambda: _collection_is_unconfigured(postgres_dsn)
    )


def test_doctor_reports_each_new_dependency_separately(
    _no_collection_settings, pool, capsys
) -> None:
    """연결 실패 한 줄로 끝내면 셋 중 무엇이 문제인지 알 수 없다.

    그러면 설정을 세 번 고치게 된다. `pool` 은 `job_connection` 표를 만들어 둔다.
    """
    code = main(["doctor"])
    out = capsys.readouterr().out

    assert code == 0
    for item in _ITEMS:
        assert item in out, f"{item} 줄이 없다: {out}"
    # **이름이 다섯 개 있는 것만으로는 부족하다.** 같은 말을 다섯 번 하면
    # 항목을 나눈 값이 없다. 상태가 실제로 나뉘어 있어야 한다.
    assert f"[{_OK}] 데이터베이스" in out
    assert f"[{_MISSING}] 오브젝트 스토리지" in out
    assert f"[{_OK}] 오케스트레이터 job_connection" in out
    assert f"[{_OK}] 임시 디렉터리" in out


def test_a_missing_job_connection_table_is_reported_but_not_a_failure(
    _no_collection_settings, pool, postgres_dsn, capsys
) -> None:
    """오케스트레이터 migrate 가 안 돌았으면 미설정으로 표시한다. 혼자 뜨는 것은 맞다.

    `main` 이 `asyncio.run` 을 부르므로 이 테스트는 동기여야 하고, 표는 별도 루프에서 지운다.
    """

    async def _drop() -> None:
        conn = await asyncpg.connect(postgres_dsn)
        try:
            await conn.execute("DROP TABLE ardp.job_connection")
        finally:
            await conn.close()

    asyncio.run(_drop())

    code = main(["doctor"])
    out = capsys.readouterr().out

    assert code == 0
    assert f"[{_MISSING}] 오케스트레이터 job_connection" in out
    assert "migrate" in out


def test_doctor_does_not_fail_when_collection_is_not_configured(
    _no_collection_settings, pool, capsys
) -> None:
    """수집 설정이 없어도 doctor 가 빨개지지 않습니다.

    형제 컴포넌트가 없어도 혼자 뜬다는 것이 이 저장소의 대전제입니다.
    커넥션 관리와 스캔은 그대로 동작합니다.
    """
    code = main(["doctor"])
    out = capsys.readouterr().out

    assert code == 0
    # 상태 표식으로 확인한다. 마지막 안내 문장에도 실패라는 낱말이 들어 있기 때문이다.
    assert f"[{_FAILED}]" not in out


def test_a_database_we_cannot_reach_makes_doctor_red(monkeypatch, capsys) -> None:
    """**미설정과 못 닿는 것은 다른 사건이다.** 앞엣것은 초록이고 이것은 빨갛다.

    이 검사가 없으면 doctor 는 무엇을 넣어도 0 을 내는 명령이 되고, 그때
    전부 통과했다는 결과가 아무 뜻이 없어진다.
    """
    dead = Settings(
        pg_dsn=f"postgresql://x:y@{_NOBODY_LISTENS}/z",
        s3_endpoint="",
        s3_access_key="",
        s3_secret_key="",
        s3_filer_url="",
    )
    monkeypatch.setattr("connector.__main__.get_settings", lambda: dead)

    code = main(["doctor"])
    out = capsys.readouterr().out

    assert code == 1
    assert f"[{_FAILED}] 데이터베이스" in out
    # job_connection 항목도 같은 DB 라 같이 실패한다. 둘이 각자 표시된다.
    assert f"[{_FAILED}] 오케스트레이터 job_connection" in out
    assert "2개 항목이 실패했다" in out
    # 미설정 항목은 여전히 미설정이다. 하나가 실패했다고 나머지까지 실패가 되지 않는다.
    assert f"[{_MISSING}] 오브젝트 스토리지" in out
