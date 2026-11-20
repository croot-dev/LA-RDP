"""조회 SQL 이 최신 시도와 그 시도의 엣지만 가져오는지 실제 Postgres 에서 확인한다."""

from __future__ import annotations

from uuid import uuid4

import pytest
from ardp_packager.db import ConnectionNotFound, Database, JobNotFound


def _id() -> str:
    return str(uuid4())


def test_only_the_latest_attempt_is_returned(postgres_dsn, make_job, make_run) -> None:
    job = make_job()
    rid = _id()
    make_run(job, "ardp-extractor", "main", rid, status="FAILED", status_msg="첫 시도 실패")
    make_run(
        job,
        "ardp-extractor",
        "main",
        rid,
        status="COMPLETED",
        attempt_seq=2,
        output_uri=f"s3://ardp/job/{job}/2/{rid}/document.json",
    )

    (run,) = list(Database(postgres_dsn).runs(job))

    assert (run.run_id, run.attempt_seq, run.status) == (rid, 2, "COMPLETED")
    assert (run.component_nm, run.module_nm) == ("ardp-extractor", "main")


def test_only_edges_of_the_latest_attempt_are_attached(
    postgres_dsn, make_job, make_run, link
) -> None:
    job = make_job()
    old_parent, new_parent, child = _id(), _id(), _id()
    for parent in (old_parent, new_parent):
        make_run(job, "ardp-connector", "main", parent, status="COMPLETED", output_uri="s3://x/a")
    make_run(job, "ardp-extractor", "main", child, status="FAILED")
    make_run(
        job,
        "ardp-extractor",
        "main",
        child,
        status="COMPLETED",
        attempt_seq=2,
        output_uri="s3://x/b",
    )
    link(job, old_parent, child, child_attempt_seq=1)
    link(job, new_parent, child, child_attempt_seq=2)

    runs = {r.run_id: r for r in Database(postgres_dsn).runs(job)}

    assert runs[child].parent_run_ids == (new_parent,)
    assert runs[old_parent].parent_run_ids == ()


def test_job_and_unknown_job(postgres_dsn, make_job) -> None:
    job = make_job("2026 분기 보고서")
    database = Database(postgres_dsn)

    found = database.job(job)
    assert (found.title, found.parameters) == ("2026 분기 보고서", {})
    assert found.created_at.tzinfo is not None
    with pytest.raises(JobNotFound):
        database.job(job + 1000)


def test_no_required_column_is_missing(postgres_dsn, db) -> None:
    assert Database(postgres_dsn).missing_columns() == []


def test_a_dropped_column_is_reported(postgres_dsn, db) -> None:
    db.execute("ALTER TABLE ardp.orc_run DROP COLUMN status_msg")

    assert Database(postgres_dsn).missing_columns() == ["orc_run.status_msg"]


def test_job_connection_returns_the_destination_copy(postgres_dsn, db, make_job) -> None:
    from psycopg.types.json import Json

    job = make_job()
    row = db.execute(
        "INSERT INTO ardp.orc_job_connection"
        " (job_id, direction_type, connection_nm, connection_type, config, secret)"
        " VALUES (%s, 'destination', 'ftp.example:21', 'ftp', %s, 'pw')"
        " RETURNING job_connection_id",
        (job, Json({"host": "ftp.example", "base_path": "/in", "username": "u"})),
    ).fetchone()
    database = Database(postgres_dsn)

    assert database.job_connection(int(row["job_connection_id"])) == (
        "ftp",
        {"host": "ftp.example", "base_path": "/in", "username": "u"},
        "pw",
    )
    with pytest.raises(ConnectionNotFound):
        database.job_connection(int(row["job_connection_id"]) + 1000)
