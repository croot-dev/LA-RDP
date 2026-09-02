"""이 서비스가 읽는 설정 전부다. 출처는 이 폴더의 .env 하나다.

os.getenv 를 쓰지 않는다. 설정 조회가 흩어지면 어느 값이 실제로 쓰이는지
코드를 다 읽어야 알게 된다. 키 이름은 env_prefix + 필드명이고,
.env.example 이 그 목차다.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CONNECTOR_", env_file=".env", extra="ignore")

    #: 기본값을 두지 않는다. 코드에 박힌 접속 정보가 되고, 키를 빠뜨려도 조용히 기동한다.
    pg_dsn: str

    #: asyncpg 는 0 을 허용한다. 필요할 때만 연결을 여는 설정이다.
    pg_pool_min: int = Field(default=1, ge=0)
    pg_pool_max: int = Field(default=10, ge=1)

    port: int = Field(default=8110, ge=1, le=65535)
    log_level: str = "INFO"

    source_timeout_seconds: int = Field(default=10, ge=1)
    #: 이 값을 넘으면 status = warning (spec §6)
    probe_warn_latency_ms: int = Field(default=1000, ge=1)

    #: 0 이면 `asyncio.Semaphore(0)` 이 되어 모든 스캔이 `queued` 에서 영원히
    #: 멈춘다. 오류도 로그도 남지 않는다.
    max_concurrent_scans: int = Field(default=4, ge=1)
    scan_batch_size: int = Field(default=500, ge=1)
    #: 취소 버튼의 최대 반응 시간이기도 하다 (spec §12)
    scan_flush_seconds: int = Field(default=5, ge=1)
    scan_max_items: int = Field(default=200_000, ge=1)
    #: 나열할 디렉터리 계층의 수다. 1 이면 최상위만, 2 면 최상위와 그 아래 한 단계다.
    #: 하한이 1 인 이유는 0 이 1 과 같은 뜻이 되어 버리기 때문이다. 무의미한 값을 조용히
    #: 받으면 운영자는 자기가 아무것도 안 바꿨다는 것을 모른다.
    scan_max_depth: int = Field(default=20, ge=1)
    #: 종료 신호를 받은 뒤 진행 중인 스캔이 스스로 멈추기를 기다리는 시간이다.
    #: 이 시간을 넘겨도 끝나지 않으면 강제로 끊지 않고 그대로 둔다. 남은 행은
    #: 다음 기동 때 mark_orphans_interrupted 가 interrupted 로 회수한다.
    scan_shutdown_grace_seconds: int = Field(default=10, ge=1)

    # ── 수집 ────────────────────────────────────────────────────────
    #: 한 요청에 받는 파일 수 상한. 넘으면 400 이고 조용히 자르지 않는다.
    #: 1000 인 근거는 본문이 300KB 내외가 되어 일반 요청과 다르지 않은 크기다.
    collect_max_items_per_request: int = Field(default=1000, ge=1)

    #: 프로세스 전체의 동시 전송 수. 우리 프로세스를 보호하는 값이다.
    collect_max_concurrent_transfers: int = Field(default=8, ge=1)

    #: 원천 하나에 대한 동시 전송 수. 고객 원천을 보호하는 값이다.
    #: 전역만 있으면 10만 건이 한 FTP 로 몰린다.
    collect_max_transfers_per_connection: int = Field(default=2, ge=1)

    #: 일시적 오류를 몇 번 더 시도할지 정한다. 2 면 최초 시도를 포함해 총 3회다.
    collect_max_retries: int = Field(default=2, ge=0)

    #: 첫 재시도까지의 대기. 이후 3배씩 늘어난다.
    collect_retry_delay_seconds: int = Field(default=5, ge=1)

    #: 디스패처가 큐를 확인하는 주기.
    collect_queue_poll_seconds: int = Field(default=1, ge=1)

    #: 진행 중인 항목의 claimed_at 을 갱신하는 주기.
    collect_claim_refresh_seconds: int = Field(default=60, ge=1)

    #: 갱신이 이 시간 동안 없으면 대기로 되돌린다. 워커가 죽었다는 뜻이다.
    collect_requeue_after_minutes: int = Field(default=5, ge=1)

    #: 전송 중인 파일이 잠시 놓이는 곳. 비우면 시스템 임시 디렉터리를 쓴다.
    collect_temp_dir: str = ""

    #: 콜백 보고 주기.
    collect_report_interval_seconds: int = Field(default=5, ge=1)

    #: 한 번에 보고하는 항목 수. 파일마다 보내면 10만 건에 10만 요청이다.
    collect_report_batch_size: int = Field(default=200, ge=1)

    #: 상태 조회 한 번에 물을 수 있는 티켓 수.
    collect_max_tickets_per_query: int = Field(default=500, ge=1)

    #: 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간.
    collect_shutdown_grace_seconds: int = Field(default=30, ge=1)

    # ── 오브젝트 스토리지 ───────────────────────────────────────────
    #: 비우면 수집 API 가 503 을 낸다. 서비스는 뜨고 스캔은 동작한다.
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    # ── 오케스트레이터 DB ───────────────────────────────────────────
    #: 커넥션 정보를 조회할 곳. 이번 마일스톤에서는 비워 두고 우리 테이블을
    #: 읽는다 (설계문서 0002 13장). 비어 있어도 서비스는 뜬다.
    orchestrator_pg_dsn: str | None = None

    #: 0 이면 `math.ceil(total / 0)` 이 되어 모든 목록 요청이 500 이 된다.
    page_size_default: int = Field(default=10, ge=1)
    page_size_max: int = Field(default=200, ge=1)

    @model_validator(mode="after")
    def _bounds_make_sense_together(self) -> Settings:
        """개별 필드가 모두 유효해도 값 사이의 관계가 틀리면 기동 직후 고장난다.

        `pg_pool_max` 가 `pg_pool_min` 보다 작으면 asyncpg 가 풀을 못 만들고,
        `page_size_max` 가 `page_size_default` 보다 작으면 아무 값도 안 준
        요청(기본값)이 상한을 넘겨 `InvalidQuery` 가 된다. **설정이 틀리면
        서비스가 뜨지 않아야 한다.** 조용히 이상한 상태로 실행되는 것보다 낫다.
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
        if self.collect_max_transfers_per_connection > self.collect_max_concurrent_transfers:
            raise ValueError(
                f"MAX_TRANSFERS_PER_CONNECTION({self.collect_max_transfers_per_connection}) 은 "
                f"MAX_CONCURRENT_TRANSFERS({self.collect_max_concurrent_transfers}) 보다 "
                "클 수 없다. 크면 그 값이 아무 일도 하지 않는다"
            )
        if self.collect_claim_refresh_seconds >= self.collect_requeue_after_minutes * 60:
            raise ValueError(
                f"CLAIM_REFRESH_SECONDS({self.collect_claim_refresh_seconds}) 는 "
                f"REQUEUE_AFTER_MINUTES({self.collect_requeue_after_minutes}분) 보다 "
                "짧아야 한다. 그러지 않으면 살아 있는 워커가 회수된다"
            )
        if self.collect_report_batch_size > self.collect_max_tickets_per_query:
            raise ValueError(
                f"REPORT_BATCH_SIZE({self.collect_report_batch_size}) 는 "
                f"MAX_TICKETS_PER_QUERY({self.collect_max_tickets_per_query}) 보다 "
                "클 수 없다. 보낸 것을 다시 조회할 수 없게 된다"
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # pydantic-settings 가 .env 에서 채운다
