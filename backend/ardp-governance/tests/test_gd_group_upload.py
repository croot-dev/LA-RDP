"""GD 그룹 업로드: 그룹 폴더(`{yyyyMMddHHmmss}_{id}`)에 원본 그대로 저장하고 잘못된 입력은 거절."""

from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from ardp_governance.api import gd_groups
from ardp_governance.settings import GovernanceSettings
from fastapi import FastAPI
from fastapi.testclient import TestClient

INPUT_URI = "s3://ardp/component/governance-builder/upload/20261127010203_7"


@pytest.fixture
def upload(monkeypatch):
    s3 = Mock()
    s3.list_objects_v2.return_value = {"Contents": []}
    row = {"id": 7, "status": "CREATING", "gdb_job_id": None, "input_uri": INPUT_URI}

    @contextmanager
    def writing(_pool):
        yield Mock()

    # `.env` 를 읽지 않고 기본값만 쓴다.
    settings = GovernanceSettings.model_construct(pg_dsn="")
    monkeypatch.setattr(gd_groups, "GovernanceSettings", lambda: settings)
    monkeypatch.setattr(gd_groups, "create_s3_client", Mock(return_value=s3))
    monkeypatch.setattr(gd_groups, "_row", lambda request, group_id: row)
    monkeypatch.setattr(gd_groups, "writing", writing)
    app = FastAPI()
    app.state.pool = None
    app.include_router(gd_groups.router)
    return TestClient(app), s3, row


def test_upload_stores_bytes_under_group_folder(upload):
    http, s3, _ = upload
    written = []
    s3.upload_fileobj.side_effect = lambda file, bucket, key: written.append(
        (file.read(), bucket, key)
    )
    response = http.post("/gd_groups/7/files", params={"filename": "a.md"}, content=b"content")
    assert response.status_code == 200
    assert written == [
        (b"content", "ardp", "component/governance-builder/upload/20261127010203_7/a.md")
    ]


@pytest.mark.parametrize(
    "name,body,code",
    [("archive.zip", b"zip", 400), ("../file.md", b"x", 400), ("empty.md", b"", 400)],
)
def test_invalid_upload_does_not_write_s3(upload, name, body, code):
    http, s3, _ = upload
    response = http.post("/gd_groups/7/files", params={"filename": name}, content=body)
    assert response.status_code == code
    s3.upload_fileobj.assert_not_called()


def test_files_are_listed_relative_to_the_group_folder(upload):
    http, s3, _ = upload
    prefix = "component/governance-builder/upload/20261127010203_7/"
    s3.get_paginator.return_value.paginate.return_value = [
        {"Contents": [{"Key": prefix + "b.md", "Size": 2, "LastModified": "2026-11-27T01:02:03Z"}]},
        {"Contents": [{"Key": prefix + "a.md", "Size": 1, "LastModified": "2026-11-27T01:02:03Z"}]},
    ]
    response = http.get("/gd_groups/7/files")
    assert response.status_code == 200
    assert [file["name"] for file in response.json()["files"]] == ["a.md", "b.md"]
    s3.get_paginator.return_value.paginate.assert_called_with(Bucket="ardp", Prefix=prefix)


def test_upload_refused_after_build_started(upload):
    http, s3, row = upload
    row["gdb_job_id"] = "started"
    response = http.post("/gd_groups/7/files", params={"filename": "a.md"}, content=b"x")
    assert response.status_code == 409
    s3.upload_fileobj.assert_not_called()
