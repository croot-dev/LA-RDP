"""설정 — 루트 `.env` 하나에서 pydantic-settings 로만 읽는다 (ADR 0004).

키를 «두 접두사»로 나눈다.

  `ARDP_`          이미 있는 인프라 접속 정보를 그대로 재사용한다
  `ARDP_PIPELINE_` 이 모듈이 새로 들여오는 값

새 값에 별도 접두사를 준 이유는 승격할 때 `.env.example` 에서 «이 설계가 가져온 것»이
한눈에 보여야 하기 때문이다. 채택되지 않으면 그 블록만 지우면 된다.
"""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

#: `.env` 를 상대경로("`.env`")로 찾으면 «호출한 프로세스의 작업 디렉터리»에
#: 따라 결과가 갈린다. `python -m ardp.app.pipeline doctor` 처럼 이 폴더에서
#: 직접 부르면 맞게 찾지만, Dagster 가 op 을 별도 프로세스로 띄우면 그 작업
#: 디렉터리가 다를 수 있다 — 그러면 `.env` 를 못 찾고 «조용히» 기본값으로
#: 떨어진다(예: 외주 URL·MAX_IN_FLIGHT 가 전부 비어 보인다). 그래서 이 파일
#: 자신의 위치를 기준으로 절대경로를 고정한다 — 어디서 부르든 같은 파일을 본다.
_MODULE_ROOT = Path(__file__).resolve().parents[4]
_ENV_FILE = _MODULE_ROOT / ".env"

_SHARED = SettingsConfigDict(env_prefix="ARDP_", env_file=_ENV_FILE, extra="ignore")
_PIPELINE = SettingsConfigDict(env_prefix="ARDP_PIPELINE_", env_file=_ENV_FILE, extra="ignore")


#: 컴포넌트 이름 → `.env` 키의 몸통. 오류 메시지가 «칠 수 있는 키»를 알려줘야 한다.
_ENV_KEY = {
    "extract": "ARDP_PIPELINE_EXTRACTOR",
    "analyze": "ARDP_PIPELINE_ANALYZER",
}


class BudgetUnset(RuntimeError):
    """외주 동시 처리 한도를 아직 모른다.

    아무 숫자나 기본값으로 넣어 두면 협의가 끝난 것처럼 보인다. 0 이면
    제출 단계가 여기서 멈추고 「아직 정하지 않았다」가 화면에 드러난다.
    """


class DatabaseSettings(BaseSettings):
    """상태의 단일 진실. **`ardp` DB** 다 — 엔진의 `dagster` DB 와 다르다."""

    model_config = _SHARED

    pg_dsn: str = "postgresql://ardp:ardp@localhost:5432/ardp"


class S3Settings(BaseSettings):
    """오브젝트 스토리지. 개발은 SeaweedFS, 운영은 고객 인스턴스다."""

    model_config = _SHARED

    s3_endpoint: str = "http://localhost:8333"
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"


class PipelineSettings(BaseSettings):
    """값을 바꾸면 처리량이 바뀌니 규모 테스트로 다시 확인해야 한다."""

    model_config = _PIPELINE

    # ── 처리량 ──
    chunk_size: int = 500
    worker_threads: int = 8

    # ── 선점 ──
    #: 가장 느린 단계의 chunk 소요보다 넉넉히. 짧으면 «살아 있는 런»의 작업을 뺏는다.
    stale_claim_minutes: int = 30

    # ── 외주 ──
    external_timeout_minutes: int = 180
    poll_min_interval_minutes: int = 10
    max_attempt_count: int = 3

    extractor_url: str = ""
    extractor_max_in_flight: int = 0
    analyzer_url: str = ""
    analyzer_max_in_flight: int = 0

    # ── 버킷 — 버킷 하나, job_id/file_id 로 폴더링 ──
    bucket: str = "ardp"

    def budget_for(self, component: str) -> int:
        """제출 단계가 쓸 in-flight 상한. 0 이면 «모른다» 이므로 멈춘다."""
        limit = {
            "extract": self.extractor_max_in_flight,
            "analyze": self.analyzer_max_in_flight,
        }[component]
        if limit <= 0:
            raise BudgetUnset(
                f"{component} 의 동시 처리 한도가 정해지지 않았다 — "
                f"{_ENV_KEY[component]}_MAX_IN_FLIGHT 를 외주와 합의해 채운다"
            )
        return limit

    def url_for(self, component: str) -> str:
        url = {"extract": self.extractor_url, "analyze": self.analyzer_url}[component]
        if not url:
            raise BudgetUnset(f"{_ENV_KEY[component]}_URL 이 비어 있다 — .env 를 확인한다")
        return url


__all__ = [
    "BudgetUnset",
    "DatabaseSettings",
    "PipelineSettings",
    "S3Settings",
]
