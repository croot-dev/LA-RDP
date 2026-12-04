"""커넥터가 읽는 설정 전체를 정의한다. 다른 모듈은 환경변수를 직접 읽지 않고 `get_settings` 를 쓴다.

커넥터 고유 키는 `ARDP_CONNECTOR_` 접두사를 쓰고, DB 와 오브젝트 스토리지처럼 공용 인프라 키는 루트
`.env` 의 `ARDP_` 이름을 그대로 쓴다. 같은 값을 두 이름으로 두면 한쪽만 고쳐지기 때문이다.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env_files(here: Path = Path(__file__)) -> tuple[Path | str, ...]:
    """읽을 `.env` 파일 목록을 반환한다. 루트 `.env` 다음에 이 폴더의 `.env` 가 덮어쓴다.

    컨테이너에서는 루트 `.env` 가 없어 환경변수와 작업 디렉터리의 `.env` 만 읽는다. 없는 파일은
    pydantic-settings 가 건너뛴다.
    """
    parents = here.resolve().parents
    if len(parents) > 3:
        return (parents[3] / ".env", ".env")
    return (".env",)


#: 받을 첨부 확장자의 기본값이다. 키를 비워 두어도 이 값을 쓴다.
_JIRA_DOWNLOAD_EXT = "png,jpg,jpeg"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ARDP_CONNECTOR_",
        env_file=_env_files(),
        extra="ignore",
        #: 테스트가 `Settings(pg_dsn=…)` 처럼 필드 이름으로 넣을 수 있게 한다.
        populate_by_name=True,
    )

    # ── 공용 인프라. 루트 .env 의 ARDP_ 키를 그대로 쓴다 ───────────────
    #: 기본값을 두지 않는다. 기본값이 있으면 코드에 접속 정보가 들어가고, 키를 빠뜨려도 오류 없이
    #: 기동한다.
    pg_dsn: str = Field(validation_alias="ARDP_PG_DSN")

    #: 비우면 수집 API 가 503 을 반환하고 수집 워커를 시작하지 않는다. 커넥션 관리와 스캔은
    #: 동작한다.
    s3_endpoint: str = Field(default="", validation_alias="ARDP_S3_ENDPOINT")
    s3_access_key: str = Field(default="", validation_alias="ARDP_S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", validation_alias="ARDP_S3_SECRET_KEY")
    s3_region: str = Field(default="us-east-1", validation_alias="ARDP_S3_REGION")
    #: 수집 전송은 `output_uri` 의 버킷을 쓰므로 이 값을 쓰지 않는다. `doctor` 가 이 버킷이 있는지
    #: 확인하고 `demo` 가 이 버킷에 쓴다.
    s3_bucket: str = Field(default="ardp", validation_alias="ARDP_S3_BUCKET")

    # ── 이 서비스 고유 ───────────────────────────────────────────────
    #: 0 이면 미리 연결을 열지 않고 필요할 때만 연다. asyncpg 가 0 을 허용해 하한을 0 으로 둔다.
    pg_pool_min: int = Field(default=1, ge=0)
    pg_pool_max: int = Field(default=10, ge=1)

    port: int = Field(default=8110, ge=1, le=65535)
    log_level: str = "INFO"

    source_timeout_seconds: int = Field(default=10, ge=1)
    #: 연결 테스트 응답 시간이 이 값을 넘으면 커넥션 상태를 warning 으로 기록한다.
    probe_warn_latency_ms: int = Field(default=1000, ge=1)

    #: 동시 스캔 수다. 0 이면 `asyncio.Semaphore(0)` 이 되어 모든 스캔이 오류나 로그 없이 `queued`
    #: 에 머무르므로 하한을 1 로 둔다.
    max_concurrent_scans: int = Field(default=4, ge=1)
    scan_batch_size: int = Field(default=500, ge=1)
    #: 스캔 항목을 저장하는 최대 간격이다. 러너가 저장할 때 취소를 확인하므로 취소가 반영되는 최대
    #: 시간이기도 하다.
    scan_flush_seconds: int = Field(default=5, ge=1)
    scan_max_items: int = Field(default=200_000, ge=1)
    #: 나열할 디렉터리 계층의 수다. 1 이면 최상위만, 2 면 최상위와 그 아래 한 단계다.
    #: 하한이 1 인 이유는 0 을 넣어도 최상위는 읽으므로 1 과 같게 동작하기 때문이다.
    scan_max_depth: int = Field(default=20, ge=1)
    #: 종료 신호를 받은 뒤 진행 중인 스캔이 스스로 멈추기를 기다리는 시간이다.
    #: 이 시간이 지나도 스캔을 취소하지 않는다. 남은 스캔은 다음 기동 때 interrupted 로 바뀐다.
    scan_shutdown_grace_seconds: int = Field(default=10, ge=1)

    # ── 수집 ────────────────────────────────────────────────────────
    #: 커넥터 프로세스 전체의 동시 전송 수다. 커넥터의 부하를 제한한다.
    collect_max_concurrent_transfers: int = Field(default=8, ge=1)

    #: 커넥션 하나의 동시 전송 수다. 전체 상한만 있으면 한 원천에 전송이 몰려 고객 원천에 부하가
    #: 집중되기 때문이다.
    collect_max_transfers_per_connection: int = Field(default=2, ge=1)

    #: 일시적 오류를 몇 번 더 시도할지 정한다. 2 면 최초 시도를 포함해 총 3회다.
    collect_max_retries: int = Field(default=2, ge=0)

    #: 첫 재시도까지의 대기 시간이다. 재시도마다 3배씩 늘어난다.
    collect_retry_delay_seconds: int = Field(default=5, ge=1)

    #: 디스패처가 대기 run 을 확인하는 주기다. 접수가 들어오면 기다리지 않고 바로 확인한다.
    collect_queue_poll_seconds: int = Field(default=1, ge=1)

    #: 바이트를 기록 중인 run 의 claimed_at 을 갱신하는 주기다.
    collect_claim_refresh_seconds: int = Field(default=60, ge=1)

    #: claimed_at 이 이 시간 동안 갱신되지 않은 running run 을 워커가 멈춘 것으로 보고 대기로
    #: 되돌린다.
    collect_requeue_after_minutes: int = Field(default=5, ge=1)

    #: 전송 중 임시 파일을 쓰는 디렉터리다. 비우면 시스템 임시 디렉터리를 쓴다.
    collect_temp_dir: str = ""

    #: 콜백 보고 루프의 실행 주기다.
    collect_report_interval_seconds: int = Field(default=5, ge=1)

    #: 보고 한 주기에 보내는 콜백 수의 상한이다. run 마다 주소가 달라 묶어 보낼 수 없으므로 이 값이
    #: 한 주기의 실행 시간을 정한다.
    collect_report_batch_size: int = Field(default=200, ge=1)

    #: 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간이다.
    collect_shutdown_grace_seconds: int = Field(default=30, ge=1)

    # ── JIRA 수집 ───────────────────────────────────────────────────
    #: 내려받을 첨부 확장자 목록이다(쉼표 구분). 나머지는 issue.md 에 원본 주소로만 남긴다. 크기는
    #: 보지 않고, 본문과 댓글에 삽입된 파일에도 같이 적용한다.
    jira_download_attachment_ext: str = _JIRA_DOWNLOAD_EXT

    #: 켜면 API 응답 원문을 raw/issue.json 산출물로 쓴다. 끄면 issue.md 에 없는 커스텀 필드 값과
    #: 위키 마크업 원문은 어디에도 남지 않는다.
    jira_save_raw: bool = False

    #: 목록의 기본 페이지 크기다. 0 이면 `math.ceil(total / 0)` 으로 모든 목록 요청이 500 이 된다.
    page_size_default: int = Field(default=10, ge=1)
    page_size_max: int = Field(default=200, ge=1)

    @field_validator("jira_download_attachment_ext")
    @classmethod
    def _blank_ext_means_default(cls, value: str) -> str:
        """`KEY=` 처럼 비워 두면 기본값을 쓴다.

        빈 목록을 그대로 쓰면 첨부를 하나도 받지 않기 때문이다.
        """
        return value.strip() or _JIRA_DOWNLOAD_EXT

    @model_validator(mode="after")
    def _bounds_make_sense_together(self) -> Settings:
        """설정 값 사이의 관계를 검증하고, 틀리면 예외를 내 기동을 멈춘다.

        개별 값이 모두 유효해도 관계가 틀리면 기동 후 오류 없이 잘못 동작하기 때문이다.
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
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]  # pydantic-settings 가 .env 에서 채운다
