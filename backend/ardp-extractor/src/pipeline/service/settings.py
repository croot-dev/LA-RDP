"""이 컨테이너가 읽는 설정 — **셋뿐이다.**

우리 compose 가 띄우는 컨테이너이므로 루트 `.env` 를 `pydantic-settings` 로 읽는다
(규칙 2). 키 이름은 `env_prefix="ARDP_"` + 필드명이다.

── 여기에 «스토리지 설정이 없는» 것이 이 컨테이너의 계약이다 ──────
`input_uri` · `output_uri` 가 완전한 HTTP URL 로 온다 (interface.md §2.2). 그래서
엔드포인트도, 액세스키도, 리전도, SDK 도 필요 없다 — GET 한 번과 PUT 몇 번이 전부다.

엔드포인트를 설정에서 «조립»하기 시작하면 「우리가 준 자리」와 「컨테이너가
계산한 자리」가 갈릴 수 있고, 그때 산출물은 아무도 안 보는 곳에 쌓인다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    extractor_port: int = 8101

    #: 동시에 처리하는 건수. **기본이 1 인 이유** — OCR 은 CPU 를 포화시킨다.
    #: 한 컨테이너 안에서 늘리는 것보다 레플리카를 늘리는 것이 맞다.
    extractor_concurrency: int = 1

    #: 대기열 길이. 차면 429 + `Retry-After` 다 — 백프레셔는 실패가 아니다.
    #: 무한 큐를 두면 「받았다」고 답해 놓고 몇 시간 뒤에 시작하게 되고,
    #: 그동안 부르는 쪽은 그것을 «처리 중»으로 센다.
    extractor_queue_max: int = 32

    log_level: str = "INFO"


__all__ = ["ServiceSettings"]
