"""거버넌스가 «직접» 읽는 설정. 소스는 루트 `.env` 하나 (규칙 2).

키 이름 = `env_prefix="ARDP_"` + 필드명. `.env.example` 이 목차이고,
`test_02_config` 가 「코드가 읽는데 예시에 없는 키」를 잡는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class GovernanceSettings(BaseSettings):
    """표준용어 · 기준 · 제안이 사는 곳과, 우리가 듣는 자리."""

    model_config = _ENV

    #: **기본값 없음** — 접속 정보가 코드에 박히면 「교체 = `.env` 한 줄」이
    #: 거짓이 되고, 키를 빠뜨려도 조용히 뜬다 (오케스트레이터와 같은 취급).
    pg_dsn: str

    #: 우리가 **듣는** 포트. 넷이 여기로 판정을 물으러 온다.
    governance_port: int = 8103

    #: 로그 레벨. 여기서 읽어 `ardp.core.log` 에 넘긴다 —
    #: core 는 `.env` 를 안 읽으므로(규칙 2) 넘겨 주는 쪽이 컴포넌트다.
    log_level: str = "INFO"


__all__ = ["GovernanceSettings"]
