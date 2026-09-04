"""`run_id` 를 계산하는 곳이 둘이다 — 파이썬과 DB. 두 값이 같아야 한다.

대상 수만 건을 한 문장으로 넣으려고 DB 에도 같은 계산을 두었다
(`schema/ddl/002_run_identity.sql`). 그 대가로 **재료를 잇는 규칙이 두 곳에 있다.**

어긋나면 같은 파일이 다른 run 이 되고, 산출물이 놓인 자리와 우리가 계산한 자리가
갈린다. 그 사고는 조용하다 — 아무것도 실패하지 않고 계보만 틀린다.
"""

from __future__ import annotations

import pytest
from ardp_app_orchestrator import identity

#: 비ASCII 경로가 여기 있는 이유 — 두 구현이 갈릴 수 있는 자리가 인코딩뿐이다.
#: `convert_to(name, 'utf8')` 과 파이썬의 `str.encode("utf-8")` 이 같은가를 본다.
CASES = [
    (42, 3, 17, "/upload/SFTP-SFTP.jpg"),
    (42, 3, 18, "ardp.scan_items"),
    (7, 2, 1, "/보관함/약관 2026.pdf"),
    (1, 1, None, "s3://ardp/job/1/"),
    (999999, 12345, 0, ""),
]


@pytest.mark.parametrize(("job_id", "module_id", "connection_id", "input_uri"), CASES)
def test_the_database_and_python_make_the_same_run_id(
    db, job_id: int, module_id: int, connection_id: int | None, input_uri: str
) -> None:
    row = db.execute(
        "SELECT ardp.run_identity(%s::uuid, %s, %s, %s, %s) AS value",
        (str(identity.NAMESPACE), job_id, module_id, connection_id, input_uri),
    ).fetchone()
    assert str(row["value"]) == identity.run_id(job_id, module_id, connection_id, input_uri)


def test_no_connection_and_zero_are_the_same_identity(db) -> None:
    """커넥션이 없는 단계는 `NULL` 로 온다. 파이썬이 0 으로 접는 것과 같아야 한다.

    `STRICT` 를 붙였다면 여기서 통째로 `NULL` 이 나왔을 것이다.
    """
    made = db.execute(
        """
        SELECT ardp.run_identity(%(ns)s::uuid, 12, 4, NULL, %(uri)s) AS with_null,
               ardp.run_identity(%(ns)s::uuid, 12, 4, 0,    %(uri)s) AS with_zero
        """,
        {"ns": str(identity.NAMESPACE), "uri": "s3://ardp/job/12/"},
    ).fetchone()
    assert made["with_null"] is not None
    assert made["with_null"] == made["with_zero"]


def test_the_connection_changes_the_identity(db) -> None:
    """**이 검사가 지키는 것이 이번 설계의 핵심이다.**

    커넥터 단계의 `input_uri` 는 원천 «경로»라, 커넥션이 재료에 없으면 서로 다른
    서버의 같은 경로가 같은 `run_id` 가 된다. 그러면 `ON CONFLICT DO NOTHING` 이
    파일 하나를 실패도 로그도 없이 버린다.
    """
    made = db.execute(
        """
        SELECT ardp.run_identity(%(ns)s::uuid, 42, 3, 17, %(uri)s) AS from_a,
               ardp.run_identity(%(ns)s::uuid, 42, 3, 18, %(uri)s) AS from_b
        """,
        {"ns": str(identity.NAMESPACE), "uri": "/upload/report.pdf"},
    ).fetchone()
    assert made["from_a"] != made["from_b"]
