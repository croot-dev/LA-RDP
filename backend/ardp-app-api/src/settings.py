"""`ardp-app-api` 자체 설정. 소스는 루트 `.env` 하나.

중계 대상 주소는 `gateway.config.GatewaySettings`, 관측은
`observability.ObservabilitySettings` 가 보유. 여기는 app-api 자신에 대한 값만 둠.

응답 모델(`main.Health`)과 파일을 분리한 이유는 필드가 `.env` 키인지 응답 필드인지
한눈에 구분하기 위함.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """브라우저의 app-api 호출 허용(CORS) 설정.

    화면과 app-api 는 출처가 달라 본문 있는 요청 앞에 브라우저가 OPTIONS 를 보냄. 그 응답에
    CORS 헤더가 없으면 실제 요청은 전송되지 않고 개발자 도구에 `ERR_FAILED` 만 남음.
    서버 로그에는 기록이 없어 API 장애로 오인하기 쉬움.

    GET 실패는 화면이 빈 목록으로 처리하므로 증상은 등록·확정 같은 쓰기 요청에서 먼저 나타남.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: 허용 출처의 스킴과 호스트. `,` 로 여러 개 지정 가능(로컬과 개발서버 동시 허용).
    #: 포트 없는 항목에는 `portal_port` 를 붙이고, 포트가 있는 항목은 그대로 사용.
    #:
    #: 기본값 없음. 코드에 주소를 박지 않고, 키 누락 시 기동 단계에서 실패시키기 위함
    #: (CLAUDE.md 5장).
    web_origin: str

    #: 화면 포트. `origins()` 가 포트 없는 `web_origin` 항목에 붙임.
    portal_port: int

    log_level: str = "INFO"

    def origins(self) -> list[str]:
        """CORS 허용 출처 목록. 포트 없는 `web_origin` 항목에 `portal_port` 를 붙인 값."""
        hosts = [part.strip().rstrip("/") for part in self.web_origin.split(",")]
        return [host if _has_port(host) else f"{host}:{self.portal_port}" for host in hosts if host]


def _has_port(origin: str) -> bool:
    """출처에 포트가 있는지 여부. 스킴의 `:` 와 구분하려고 URL 로 파싱해 판단.

    포트 자리가 숫자가 아니면 파싱 실패. 이때는 사용자가 직접 적은 값으로 보고 그대로 둠.
    """
    try:
        return urlsplit(origin).port is not None
    except ValueError:
        return True


__all__ = ["ApiSettings"]
