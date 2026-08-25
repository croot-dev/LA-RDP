"""이 서비스가 읽는 설정 전부. 소스는 «이 폴더의» .env 하나다.

os.getenv 를 쓰지 않는다 — 설정 조회가 흩어지면 어느 값이 실제로 쓰이는지
코드를 다 읽어야 알게 된다. 키 이름은 env_prefix + 필드명이고,
.env.example 이 그 목차다.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CONNECTOR_", env_file=".env", extra="ignore")

    #: 기본값을 두지 않는다 — 코드에 박힌 접속 정보가 되고, 키를 빠뜨려도 조용히 뜬다.
    pg_dsn: str

    #: asyncpg 는 0 을 허용한다 — 필요할 때만 연결을 여는 설정이다.
    pg_pool_min: int = Field(default=1, ge=0)
    pg_pool_max: int = Field(default=10, ge=1)

    port: int = Field(default=8110, ge=1, le=65535)
    log_level: str = "INFO"

    source_timeout_seconds: int = Field(default=10, ge=1)
    #: 이 값을 넘으면 status = warning (spec §6)
    probe_warn_latency_ms: int = Field(default=1000, ge=1)

    #: 0 이면 `asyncio.Semaphore(0)` 이 되어 모든 스캔이 `queued` 에서 영원히
    #: 멈춘다 — 오류도 로그도 없이.
    max_concurrent_scans: int = Field(default=4, ge=1)
    scan_batch_size: int = Field(default=500, ge=1)
    #: 취소 버튼의 «최대 반응 시간» 이기도 하다 (spec §12)
    scan_flush_seconds: int = Field(default=5, ge=1)
    scan_max_items: int = Field(default=200_000, ge=1)
    #: 「나열할 디렉터리 «층»의 수」다 — 1 이면 뿌리만, 2 면 뿌리와 그 아래 한 칸.
    #: 하한이 1 인 이유: 0 은 1 과 «같은 뜻»이 되어 버린다. 무의미한 값을 조용히
    #: 받으면 운영자는 자기가 아무것도 안 바꿨다는 것을 모른다.
    scan_max_depth: int = Field(default=20, ge=1)
    #: 종료 신호를 받은 뒤 진행 중인 스캔이 스스로 멈추기를 기다리는 시간이다.
    #: 이 시간을 넘겨도 못 끝나면 강제로 끊지 않고 그냥 둔다 — 남은 행은
    #: 다음 기동 때 mark_orphans_interrupted 가 interrupted 로 회수한다.
    scan_shutdown_grace_seconds: int = Field(default=10, ge=1)

    #: 0 이면 `math.ceil(total / 0)` 이 되어 모든 목록 요청이 500 이 된다.
    page_size_default: int = Field(default=10, ge=1)
    page_size_max: int = Field(default=200, ge=1)

    @model_validator(mode="after")
    def _bounds_make_sense_together(self) -> Settings:
        """개별 필드가 다 유효해도 «관계»가 틀리면 뜨자마자 고장난다.

        `pg_pool_max` 가 `pg_pool_min` 보다 작으면 asyncpg 가 풀을 못 만들고,
        `page_size_max` 가 `page_size_default` 보다 작으면 아무 값도 안 준
        요청(기본값)이 상한을 넘겨 `InvalidQuery` 가 된다. **설정이 틀리면
        서비스가 뜨지 않아야 한다** — 조용히 이상한 상태로 도는 것보다 낫다.
        """
        if self.pg_pool_max < self.pg_pool_min:
            raise ValueError(
                f"pg_pool_max({self.pg_pool_max}) 는 pg_pool_min({self.pg_pool_min}) "
                "보다 작을 수 없다"
            )
        if self.page_size_max < self.page_size_default:
            raise ValueError(
                f"page_size_max({self.page_size_max}) 는 page_size_default"
                f"({self.page_size_default}) 보다 작을 수 없다"
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # pydantic-settings 가 .env 에서 채운다
