"""Upload contract with S3 isolated: byte preservation and rejected inputs."""

from unittest.mock import Mock

import pytest
from ardp_governance.api import knowledge_lance
from fastapi import FastAPI
from fastapi.testclient import TestClient


@pytest.fixture
def upload_client(monkeypatch):
    client = Mock()
    monkeypatch.setattr(knowledge_lance, "GovernanceSettings", Mock())
    monkeypatch.setattr(knowledge_lance, "create_s3_client", Mock(return_value=client))
    app = FastAPI()
    app.include_router(knowledge_lance.router)
    return TestClient(app), client


def test_upload_preserves_bytes_and_batch_folder(upload_client):
    http, s3 = upload_client
    written = []
    s3.upload_fileobj.side_effect = lambda file, bucket, key: written.append(
        (file.read(), bucket, key)
    )
    batch = "20261124120000_aabbccdd"
    for name in ("small.md", "second.txt"):
        response = http.post(
            "/v1/knowledge_lance/upload",
            params={"batch": batch, "filename": name},
            content=b"content",
        )
        assert response.status_code == 200
        assert (
            response.json()["input_uri"] == f"s3://ardp/component/governance-builder/upload/{batch}"
        )
    assert len(written) == 2
    assert written[0] == (
        b"content",
        "ardp",
        f"component/governance-builder/upload/{batch}/small.md",
    )


@pytest.mark.parametrize(
    "name,body", [("archive.zip", b"zip"), ("../file.md", b"x"), ("empty.md", b"")]
)
def test_invalid_upload_does_not_write_s3(upload_client, name, body):
    http, s3 = upload_client
    response = http.post(
        "/v1/knowledge_lance/upload",
        params={"batch": "20261124120000_aabbccdd", "filename": name},
        content=body,
    )
    assert response.status_code == 400
    s3.upload_fileobj.assert_not_called()
