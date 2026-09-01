"""`ardp-app-api` 가 «직접» 읽는 설정. 소스는 루트 `.env` 하나다 (ADR 0004).

중계 대상의 주소는 `gateway.router.GatewaySettings`, 관측은
`observability.ObservabilitySettings`가 갖는다. 여기 있는 것은 **`ardp-app-api` 자신에 대한 값** —
누가 그것을 부를 수 있는가다.

`main` 이 아니라 이 파일에 두는 이유: `main` 에는 응답 모델(`Health`)이 산다.
설정 클래스와 응답 모델이 한 파일에 있으면 「이 필드가 `.env` 키인가 응답 필드인가」가
읽는 사람에게도, `test_02_config` 에게도 구분되지 않는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """브라우저가 `ardp-app-api` 를 «부를 수 있는가».

    ── 이 값이 없으면 무엇이 보이는가 ──────────────────────────────
    화면은 3000, `ardp-app-api` 는 8000 이다. 출처가 다르므로 본문 있는 요청은 브라우저가
    먼저 OPTIONS 를 보내고, `ardp-app-api` 가 CORS 헤더 없이 405 를 돌려주면 실제 POST 는
    **나가지도 않는다.** 개발자 도구에는 `ERR_FAILED` 만 남는다 — 서버 로그에는
    아무것도 찍히지 않으므로 「API 가 죽었나」로 읽히지만 API 는 멀쩡하다.

    조회(GET)는 `apiOr` 가 실패를 삼켜 «목록이 비어 있는» 모습이 되므로,
    증상은 언제나 등록·확정 같은 «쓰기»에서 먼저 나온다.

    허용 출처는 `,` 로 여럿 적을 수 있다 (로컬과 개발서버를 같이 열 때).
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: **기본값을 두지 않는다** — 코드에 박힌 주소가 되고, 「교체 = `.env` 한 줄」이
    #: 거짓이 된다. 더 나쁜 것은 키를 빠뜨려도 조용히 뜨는 것이다 (규칙 2).
    web_origin: str

    #: 로그 레벨. **여기서 읽어 `ardp.core.log.configure()` 에 넘긴다** —
    #: core 는 `.env` 를 읽지 않으므로(규칙 2) 넘겨 주는 쪽이 컴포넌트다.
    log_level: str = "INFO"

    def origins(self) -> list[str]:
        return [part.strip() for part in self.web_origin.split(",") if part.strip()]


__all__ = ["ApiSettings"]
