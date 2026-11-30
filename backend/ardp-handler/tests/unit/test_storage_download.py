"""S3 URI 다운로드 URL 발급 검증. DB 없이 판정만 확인."""

from __future__ import annotations

from contextlib import contextmanager

import pytest
from ardp_handler.api import create_app
from ardp_handler.settings import OrchestratorSettings
from fastapi.testclient import TestClient

PACK = "job/145/7/f6ff3170-ec6f-5aa6-9fb7-bd1ff9420ed6/145_f6ff3170.tar.gz"


def _settings(**overrides) -> OrchestratorSettings:
    values = {
        "pg_dsn": "postgresql://x:y@127.0.0.1:1/z",
        "handler_callback_url": "http://orchestrator.test:3071",
        "callback_secret": "s",
        "s3_endpoint": "http://s3.internal.test:8333",
        "s3_presigned_url_host": "http://s3.public.test:8333",
        "s3_access_key": "k",
        "s3_secret_key": "s",
        "_env_file": None,
    }
    values.update(overrides)
    return OrchestratorSettings(**values)


class _Store:
    def __init__(self, objects: set[tuple[str, str]]) -> None:
        self.objects = objects

    def exists(self, bucket: str, key: str) -> bool:
        return (bucket, key) in self.objects

    def download_url(self, bucket: str, key: str, expires_in: int) -> str:
        return f"http://s3.public.test:8333/{bucket}/{key}?X-Amz-Expires={expires_in}"


def _client(store, settings: OrchestratorSettings | None = None) -> TestClient:
    @contextmanager
    def open_repo():
        yield None

    return TestClient(
        create_app(settings or _settings(), repo_factory=open_repo, object_store=store)
    )


def _get(client: TestClient, value: str):
    return client.get("/storage/download", params={"uri": value})


def test_an_existing_object_gets_a_url() -> None:
    store = _Store({("ardp", PACK)})

    response = _get(_client(store), f"s3://ardp/{PACK}")

    assert response.status_code == 200
    assert response.json() == {
        "url": f"http://s3.public.test:8333/ardp/{PACK}?X-Amz-Expires=300",
        "expires_in": 300,
    }


def test_any_bucket_is_allowed() -> None:
    store = _Store({("ardp-packager-test", "a/b.tar.gz")})

    response = _get(_client(store), "s3://ardp-packager-test/a/b.tar.gz")

    assert response.status_code == 200
    assert response.json()["url"].startswith(
        "http://s3.public.test:8333/ardp-packager-test/a/b.tar.gz"
    )


@pytest.mark.parametrize("key", ["job/1/3/r/# 네트워크 연결 관리 가이드.md", "job/1/3/r/a?b#c.md"])
def test_hash_and_question_mark_in_a_key_are_kept(key: str) -> None:
    store = _Store({("ardp", key)})

    response = _get(_client(store), f"s3://ardp/{key}")

    assert response.status_code == 200


@pytest.mark.parametrize(
    "value",
    [
        f"ftp://ardp/{PACK}",
        PACK,
        "s3://ardp",
        "s3://ardp/",
        "s3:///job/1.tar.gz",
        "s3://ardp/job/../secret.txt",
        "s3://ardp/job/./a.txt",
        "s3://ardp/job//a.txt",
        "s3://ardp/job/",
    ],
)
def test_a_malformed_uri_is_400(value: str) -> None:
    response = _get(_client(_Store(set())), value)

    assert response.status_code == 400


def test_a_missing_object_is_404() -> None:
    response = _get(_client(_Store(set())), f"s3://ardp/{PACK}")

    assert response.status_code == 404


def test_without_a_presigned_host_it_is_503() -> None:
    store = _Store({("ardp", PACK)})

    response = _get(_client(store, _settings(s3_presigned_url_host="")), f"s3://ardp/{PACK}")

    assert response.status_code == 503
