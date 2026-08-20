"""DataConnector 가 «직접» 읽는 설정. 소스는 루트 `.env` 하나다 (ADR 0004).

조건부 조립이 사라졌으므로 값을 주입받지 않고 여기서 읽는다. 대신 «읽는 자리»를
이 파일 하나로 모은다 — 설정 조회가 어댑터마다 흩어지면 어느 값이 실제로 쓰이는지
코드를 다 읽어야 알게 되고, 그것이 ADR 0004 가 지우려던 비용이다.

키 이름은 `env_prefix="ARDP_"` + 필드명이다. `.env.example` 이 그 목차이고,
`test_02_config` 가 「코드가 읽는데 예시에 없는 키」를 잡는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

#: 모든 설정이 같은 파일을 본다. 두 곳이 되는 순간 «어느 쪽이 이겼는지»를
#: 실행해 봐야 알게 된다.
_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class S3Settings(BaseSettings):
    """오브젝트 스토리지 접속. 개발은 SeaweedFS, 운영은 고객 인스턴스다.

    우리가 쓰는 것은 «S3 API» 이지 특정 제품이 아니다. 그래서 바뀌는 것은
    이 다섯 값뿐이고 코드는 그대로다.
    """

    model_config = _ENV

    #: **기본값을 두지 않는다** — 코드에 박힌 접속 정보가 되고, 키를 빠뜨려도
    #: 조용히 뜬다. 그것은 로컬에서만 도는 상태다 (규칙 2).
    s3_endpoint: str
    s3_bucket: str = "ardp"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"


class ConnectorSettings(BaseSettings):
    """수집 대상과 그 «상한».

    `connector_allowed_roots` 가 없으면 고객이 지정한 root_path 를 그대로 훑게 된다.
    root_path 를 고객이 정하는 구조에서 화이트리스트가 없다는 것은 임의 경로
    열람과 같은 말이다. 비어 있으면 **아무 경로도 허용하지 않는다** — 기본값이
    «전부 허용»이면 설정을 빠뜨린 환경에서 조용히 열린다.
    """

    model_config = _ENV

    #: `os.pathsep` 이 아니라 `,` 로 나눈다. Windows 경로에 `:` 가 들어가기 때문이다.
    connector_allowed_roots: str = ""
    connector_port: int = 8100

    def allowed_roots(self) -> list[str]:
        return [part.strip() for part in self.connector_allowed_roots.split(",") if part.strip()]

    #: 로그 레벨. **여기서 읽어 `ardp.core.log.configure()` 에 넘긴다** —
    #: core 는 `.env` 를 읽지 않으므로(규칙 2) 넘겨 주는 쪽이 컴포넌트다.
    log_level: str = "INFO"


class DatabaseSettings(BaseSettings):
    """제어면의 영속. **`ardp` DB 다** — 워크플로우 엔진의 `dagster` DB 와 다르다.

    둘을 섞지 않는 이유: 엔진을 바꾸기로 하면 그쪽 DB 를 통째로 버릴 수 있어야 한다.
    같은 DB 에 있으면 남길 것을 골라내야 하고, 그 작업은 언제나 마이그레이션 중에 한다.
    """

    model_config = _ENV

    #: **기본값을 두지 않는다** — 코드에 박힌 주소가 되고, 「교체 = `.env` 한 줄」이
    #: 거짓이 된다. 더 나쁜 것은 키를 빠뜨려도 조용히 뜨는 것이다 (규칙 2).
    #: 계정·호스트·DB 이름이 전부 여기 실린다 — 코드에 있으면 안 되는 것의 표본이다.
    pg_dsn: str


__all__ = ["ConnectorSettings", "DatabaseSettings", "S3Settings"]
