"""패키저가 «직접» 읽는 설정. 소스는 루트 `.env` 하나 (규칙 2).

키 이름 = `env_prefix="ARDP_"` + 필드명. `.env.example` 이 목차이고,
`test_02_config` 가 「코드가 읽는데 예시에 없는 키」를 잡는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class PackagerSettings(BaseSettings):
    """어디서 계보를 읽고(오케스트레이터), 어디에 팩을 놓고(S3), 어디서 듣나(포트)."""

    model_config = _ENV

    #: 우리가 **듣는** 포트. 오케스트레이터가 `POST /bundling/execute` 를 여기로 보낸다.
    packager_port: int = 8104

    #: 오케스트레이터 REST(:3071). 콜백을 «받는» 그 프로세스가 계보도 «답한다» —
    #: 키를 하나 더 만들지 않고 같은 주소를 읽는다 (OR-IF-014).
    orchestrator_callback_url: str

    #: 산출물이 사는 곳. 컴포넌트는 S3 게이트웨이에 직접 읽고 쓴다 (interface.md §2.2).
    s3_endpoint: str
    s3_bucket: str = "ardp"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    log_level: str = "INFO"


__all__ = ["PackagerSettings"]
