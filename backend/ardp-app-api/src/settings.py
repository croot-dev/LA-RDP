"""`ardp-app-api` 가 «직접» 읽는 설정. 소스는 루트 `.env` 하나다 (ADR 0004).

중계 대상의 주소는 `gateway.config.GatewaySettings`, 관측은
`observability.ObservabilitySettings` 가 갖는다. 여기 있는 것은 **`ardp-app-api`
자신에 대한 값** — 누가 그것을 부를 수 있는가다.

`main` 이 아니라 이 파일에 두는 이유: `main` 에는 응답 모델(`Health`)이 산다.
설정 클래스와 응답 모델이 한 파일에 있으면 「이 필드가 `.env` 키인가 응답 필드인가」가
읽는 사람에게도, `test_02_config` 에게도 구분되지 않는다.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """브라우저가 `ardp-app-api` 를 «부를 수 있는가».

    ── 이 값이 틀리면 무엇이 보이는가 ──────────────────────────────
    화면과 `ardp-app-api` 는 출처가 다르므로 본문 있는 요청은 브라우저가 먼저 OPTIONS 를
    보낸다. 그 응답에 CORS 헤더가 없으면 실제 요청은 **나가지도 않는다.** 개발자 도구에는
    `ERR_FAILED` 만 남는다 — 서버 로그에는 아무것도 찍히지 않으므로 「API 가 죽었나」로
    읽히지만 API 는 멀쩡하다.

    조회(GET)는 화면이 실패를 삼켜 «목록이 비어 있는» 모습이 되므로,
    증상은 언제나 등록·확정 같은 «쓰기»에서 먼저 나온다.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: 허용 출처의 스킴과 호스트. `,` 로 여럿 적을 수 있다 (로컬과 개발서버를 같이 열 때).
    #:
    #: **기본값을 두지 않는다** — 코드에 박힌 주소가 되고, 「교체 = `.env` 한 줄」이
    #: 거짓이 된다. 더 나쁜 것은 키를 빠뜨려도 조용히 뜨는 것이다 (규칙 2).
    #:
    #: **포트는 적지 않는다** — 화면이 서는 포트는 `portal_port` 하나가 정한다.
    #: 여기에도 적으면 포트를 옮길 때 두 곳을 고쳐야 하고, 한 곳을 빠뜨리면
    #: CORS 만 조용히 막힌다.
    web_origin: str

    #: 화면이 서는 포트. `origins()` 가 `web_origin` 의 각 항목 뒤에 붙인다.
    portal_port: int

    log_level: str = "INFO"

    def origins(self) -> list[str]:
        """CORS 허용 출처. `web_origin` 의 각 항목에 `portal_port` 를 붙인 것.

        포트가 이미 붙은 항목은 그대로 둔다 — 화면을 다른 포트로 띄우는 환경도
        같은 줄에 적을 수 있어야 한다.
        """
        hosts = [part.strip().rstrip("/") for part in self.web_origin.split(",")]
        return [host if _has_port(host) else f"{host}:{self.portal_port}" for host in hosts if host]


def _has_port(origin: str) -> bool:
    """출처에 포트가 붙어 있는가. 스킴의 `:` 와 헷갈리지 않으려고 파싱해서 본다.

    포트 자리가 숫자가 아니면 파싱이 죽는다 — 그때는 손으로 적은 값으로 보고 그대로 둔다.
    """
    try:
        return urlsplit(origin).port is not None
    except ValueError:
        return True


__all__ = ["ApiSettings"]
