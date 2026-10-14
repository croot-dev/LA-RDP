"""패키저가 직접 읽는 설정. 소스는 루트 `.env` 하나다 (규칙 1).

키 이름은 `ARDP_` + 필드명이다. 코드가 읽는데 `.env.example` 에 없는 키는
`test_02_config` 가 잡는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class PackagerSettings(BaseSettings):
    """어느 DB 에서 대상을 읽고, 어느 S3 에 팩을 놓고, 어느 포트로 받는가."""

    model_config = _ENV

    #: 오케스트레이터가 `POST /bundling/execute` 를 보내는 포트다.
    packager_port: int = 8104

    #: 오케스트레이터 테이블을 읽기 전용으로 조회한다 (설계서 §3). 커넥터와 같은 키다.
    pg_dsn: str

    s3_endpoint: str
    #: `doctor` 가 멀티파트 업로드를 시험할 버킷이다. 봉인 자체는 `output_uri` 의 버킷을 쓴다.
    s3_bucket: str = "ardp"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    log_level: str = "INFO"


__all__ = ["PackagerSettings"]
