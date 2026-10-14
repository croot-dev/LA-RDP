"""이 서비스가 읽는 설정 전부다.

환경변수 직접 조회 금지. 설정 조회가 흩어지면 어느 값이 실제로 쓰이는지
코드를 다 읽어야 알 수 있기 때문.

키는 두 갈래다. 커넥터 고유 키는 `ARDP_CONNECTOR_` 접두사이고, DB 와 오브젝트
스토리지처럼 컴포넌트가 공용으로 쓰는 인프라는 루트 `.env` 와 같은 `ARDP_` 이름을
그대로 쓴다. 같은 값을 두 이름으로 적으면 한쪽만 고쳐진다.

파일은 루트 `.env` 를 먼저 읽고 이 폴더의 `.env` 가 있으면 그것이 덮어쓴다.
컨테이너에서는 환경변수로 들어오므로 파일 위치와 무관하다. `.env.example` 이 목차다.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env_files(here: Path = Path(__file__)) -> tuple[Path | str, ...]:
    """읽을 `.env` 파일들. 뒤엣것이 앞엣것을 덮어쓴다.

    저장소 루트의 `.env` 는 소스 체크아웃에서만 존재한다. 컨테이너에서는 이 파일이
    `/app/src/config.py` 라 위로 올라갈 곳이 없고, 그때는 환경변수와
    작업 디렉터리의 `.env` 만 읽는다. 없는 파일은 pydantic-settings 가 건너뛴다.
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
    #: 기본값을 두지 않는다. 코드에 박힌 접속 정보가 되고, 키를 빠뜨려도 조용히 기동한다.
    pg_dsn: str = Field(validation_alias="ARDP_PG_DSN")

    #: 비우면 수집 API 가 503 을 낸다. 서비스는 뜨고 스캔은 동작한다.
    s3_endpoint: str = Field(default="", validation_alias="ARDP_S3_ENDPOINT")
    s3_access_key: str = Field(default="", validation_alias="ARDP_S3_ACCESS_KEY")
    s3_secret_key: str = Field(default="", validation_alias="ARDP_S3_SECRET_KEY")
    s3_region: str = Field(default="us-east-1", validation_alias="ARDP_S3_REGION")
    #: 전송 위치는 `output_uri` 가 정하므로 전송에는 안 쓴다. `doctor` 가 이 버킷이
    #: 실제로 있는지 확인하고 `demo` 가 여기에 쓴다.
    s3_bucket: str = Field(default="ardp", validation_alias="ARDP_S3_BUCKET")

    # ── 이 서비스 고유 ───────────────────────────────────────────────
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
    #: 하한이 1 인 이유는 0 이 1 과 같은 뜻이 되어 버리기 때문이다.
    scan_max_depth: int = Field(default=20, ge=1)
    #: 종료 신호를 받은 뒤 진행 중인 스캔이 스스로 멈추기를 기다리는 시간이다.
    #: 넘겨도 강제로 끊지 않는다. 남은 행은 다음 기동 때 interrupted 로 회수한다.
    scan_shutdown_grace_seconds: int = Field(default=10, ge=1)

    # ── 수집 ────────────────────────────────────────────────────────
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

    #: 진행 중인 run 의 claimed_at 을 갱신하는 주기.
    collect_claim_refresh_seconds: int = Field(default=60, ge=1)

    #: 갱신이 이 시간 동안 없으면 대기로 되돌린다. 워커가 죽었다는 뜻이다.
    collect_requeue_after_minutes: int = Field(default=5, ge=1)

    #: 전송 중인 파일이 잠시 놓이는 곳. 비우면 시스템 임시 디렉터리를 쓴다.
    collect_temp_dir: str = ""

    #: 콜백 보고 주기.
    collect_report_interval_seconds: int = Field(default=5, ge=1)

    #: 보고 한 주기에 보내는 콜백 수의 상한. run 마다 주소가 달라 묶을 수 없으므로
    #: 이 값은 한 주기가 얼마나 오래 도는지를 정한다.
    collect_report_batch_size: int = Field(default=200, ge=1)

    #: 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간.
    collect_shutdown_grace_seconds: int = Field(default=30, ge=1)

    # ── JIRA 수집 ───────────────────────────────────────────────────
    #: 이 확장자의 첨부만 받는다. 나머지는 issue.md 에 원본 주소로만 남긴다. 쉼표로 구분한다.
    #: 크기는 따지지 않는다. 본문·댓글에 삽입된 파일에도 똑같이 적용한다.
    jira_download_attachment_ext: str = _JIRA_DOWNLOAD_EXT

    #: 켜면 raw/issue.json 을 낸다. 끄면 커스텀 필드 값과 위키 마크업 원문은
    #: issue.md 에 없으므로 어디에도 남지 않는다.
    jira_save_raw: bool = False

    #: 0 이면 `math.ceil(total / 0)` 이 되어 모든 목록 요청이 500 이 된다.
    page_size_default: int = Field(default=10, ge=1)
    page_size_max: int = Field(default=200, ge=1)

    @field_validator("jira_download_attachment_ext")
    @classmethod
    def _blank_ext_means_default(cls, value: str) -> str:
        """`KEY=` 처럼 비워 두면 기본값을 쓴다. 빈 목록이면 아무 첨부도 받지 않게 된다."""
        return value.strip() or _JIRA_DOWNLOAD_EXT

    @model_validator(mode="after")
    def _bounds_make_sense_together(self) -> Settings:
        """개별 필드가 모두 유효해도 값 사이의 관계가 틀리면 기동 직후 고장난다.

        설정이 틀리면 서비스가 뜨지 않아야 한다. 조용히 이상한 상태로 실행되는
        것보다 낫다.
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
