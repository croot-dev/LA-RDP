from __future__ import annotations

import pytest
from src.sample import sample_pdf
from src.settings import ExtractorSettings


@pytest.fixture
def settings() -> ExtractorSettings:
    """S3 · ollama 없이 — 로컬 경로만. 루트 .env 를 읽지 않게 값을 전부 준다."""
    return ExtractorSettings(
        _env_file=None,
        extractor_allow_local_paths=True,
        s3_endpoint="",
        ollama_url="",
        extractor_queue_max=2,
    )


@pytest.fixture
def pdf(tmp_path):
    path = tmp_path / "report.pdf"
    path.write_bytes(sample_pdf())
    return path
