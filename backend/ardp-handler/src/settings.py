"""ardp-handler 설정. 소스는 루트 `.env` 하나(CLAUDE.md 5장).

단계 · 콜백 API 가 쓰는 값을 한곳에 모음. 설정 조회가 파일마다 흩어지면 실제로 쓰이는
값을 파악하려고 코드 전체를 읽어야 하기 때문. 예외는 `adapters/transitions.py` 의
`ConnectionSettings`(DB 접속만). 그 파일 단독으로 동작하게 하려고 분리.

키 이름은 `ARDP_` + 필드명(대문자). 새 키는 `.env.example` 에도 추가 필요.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class OrchestratorSettings(BaseSettings):
    """단계 · 콜백 API 가 쓰는 설정."""

    model_config = _ENV

    #: 기본값 없음. 접속 정보를 코드에 박지 않고, 키 누락 시 기동 단계에서 실패시키기 위함.
    pg_dsn: str

    #: 컴포넌트가 콜백을 보낼 주소. handler 가 바인딩하는 주소가 아니라 컴포넌트에서
    #: 접근 가능한 주소(compose 안에서는 서비스 이름, 로컬에서는 `localhost`).
    #: 호스트 · 포트로 조립하지 않고 통째로 받음. 조립하면 컴포넌트가 접근 못 하는 주소를
    #: 보내도 알아챌 방법이 없기 때문.
    #:
    #: 실제 콜백 주소는 `{이 값}/callback/{run_id}?a={attempt_seq}&t={token}` (`OR-IF-001`).
    handler_callback_url: str

    #: 콜백 토큰의 비밀 재료. 기본값 없음. `run_id` 와 네임스페이스는 공개 정보라
    #: 이 값이 비면 누구나 토큰을 계산해 남의 run 상태를 바꿀 수 있기 때문.
    callback_secret: str

    #: 콜백 · 작업 API 의 리슨 포트. Dagster UI(:3070)와 별도 프로세스.
    #: 콜백 수신은 상시 필요하고 Dagster 런은 단발이기 때문.
    handler_callback_port: int = 3071

    #: 전송(RUNNING) 후 이 시간(분) 안에 콜백이 없으면 스윕이 그 시도를 종료.
    #: 너무 짧으면 정상적으로 오래 걸리는 작업까지 실패 처리.
    execute_timeout_minutes: int = 120

    #: 담당 컴포넌트에 접속하지 못해 이 시간(분) 동안 한 번도 전송되지 않은 run 을 종료.
    #: 너무 짧으면 컨테이너 교체 한 번에 대기열 전체가 실패 처리(CLAUDE.md 규칙 8).
    #: 접속만 되면 대기가 길어도 종료하지 않음. 고장이 아니라 적체이기 때문.
    dispatch_timeout_minutes: int = 120

    #: run 당 최대 시도 횟수(재시도 한계). 도달하면 그 run 을 FAILED 로 확정.
    max_attempt_count: int = 3

    #: Dagster 런 1회가 선점하는 run 수. `start_jobs` 가 한 번에 처리하는 Job 수이기도 함.
    chunk_size: int = 200

    #: 컴포넌트 하나에 동시에 맡길 수 있는 최대 run 수의 전역 기본값.
    #: in-flight 는 `ardp.orc_run` 의 RUNNING 행 수로 계산하므로 컴포넌트에 묻지 않음.
    in_flight_limit: int = 500

    # ── 컴포넌트별 in-flight 한도 ─────────────────────────────────────
    #
    # 필드 이름 접미사는 `stages/table.py` 의 `Stage.component` 와 일치 필요.
    # `limit_for()` 가 그 이름으로 조회. 값이 없으면 전역 기본값.
    #
    # 컴포넌트마다 처리 비용이 다름(OCR 은 CPU, LLM 은 토큰). 한도를 하나로 두면
    # 가장 느린 컴포넌트가 다른 컴포넌트의 몫까지 차지.
    in_flight_limit_connector: int | None = None
    in_flight_limit_extractor: int | None = None
    in_flight_limit_dce: int | None = None
    in_flight_limit_packager: int | None = None
    in_flight_limit_governance: int | None = None

    # ── 모듈별 실행 타임아웃 (docs/design/0008 R4) ───────────────────────
    #
    # `timeout_for()` 가 모듈 키 → 컴포넌트 키 → 전역(`execute_timeout_minutes`) 순으로 조회.
    # 컴포넌트 키 어간은 `Stage.component`. 모듈 키는 처리 시간이 크게 다른 모듈을 가진
    # 컴포넌트(dce · packager)에만 둠. 문서 1건(의미 분석)과 Job 전체(관계 분석)는 시간 단위가
    # 다르기 때문. 하나로 두면 짧은 쪽은 장애를 늦게 알고, 긴 쪽은 정상 작업이 잘림.
    execute_timeout_minutes_connector: int | None = None
    execute_timeout_minutes_extractor: int | None = None
    execute_timeout_minutes_dce: int | None = None
    execute_timeout_minutes_dce_semantic_analysis: int | None = None
    execute_timeout_minutes_dce_relation_analysis: int | None = None
    execute_timeout_minutes_governance: int | None = None
    execute_timeout_minutes_packager: int | None = None
    execute_timeout_minutes_packager_bundling: int | None = None
    execute_timeout_minutes_packager_publishing: int | None = None

    # ── 전송 재시도 백오프 (ddl/020, docs/design/0008 R2) ──────────────────
    #
    # 코드 기본값은 꺼짐. 켜는 것은 `.env` 담당. 설정 없이 만든 객체(테스트 · 도구)가
    # 바뀐 동작으로 돌지 않게 하기 위함.
    #
    #: 재시도 백오프 기본값(초). 다음 시도는 `min(최대, 기본 × 2^(시도−1)) × 지터(0.5~1.5)` 뒤.
    #: 429 에 `Retry-After` 가 없을 때의 대기 시간으로도 사용. 0 이면 끔.
    retry_backoff_base_seconds: float = 0
    #: 재시도 백오프 상한(초).
    retry_backoff_max_seconds: float = 0

    #: 죽은 Dagster 런이 선점한 채 남긴 run 을 회수하는 기준(분).
    stale_claim_minutes: int = 30

    #: 산출물 버킷. URI 의 authority (`s3://{bucket}/…`).
    s3_bucket: str = "ardp"

    # ── S3 ───────────────────────────────────────────────────────────
    #
    # 다운로드 URL 발급 · 서버 쪽 복사 · 덮어쓰기 정리에 사용. 값이 없어도 기동하고,
    # 다운로드 URL API 는 요청 시 503.
    #: S3 API 내부 주소. 존재 확인 · 복사 · 삭제에 사용.
    s3_endpoint: str = ""
    #: Presigned URL 서명에 쓰는 호스트. 브라우저가 접속 가능한 주소여야 함.
    s3_presigned_url_host: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"
    #: Presigned URL 유효 시간(초).
    s3_presigned_url_expires_seconds: int = 300

    # ── 담당 컴포넌트 주소. 컴포넌트 교체 지점(CLAUDE.md 5장) ───────────
    #
    # 필드 이름 접두사는 `stages/table.py` 의 `Stage.component` 와 일치 필요.
    # `component_url()` 이 그 이름으로 조회. 코드에서 `if` 로 분기하면 담당 정보가
    # 표와 코드 두 곳에 생기기 때문.
    #
    # `Stage.component_nm`(`ardp-extractor`)과는 다른 값. 경로 · 계보에는 이름,
    # 설정 키에는 아래 필드명 사용.
    #
    # 기본값이 빈 문자열인 이유는 주소 하나 누락으로 `doctor` 와 콜백 API 까지 기동 실패하면
    # 원인 파악이 어렵기 때문. 대신 그 주소를 쓰는 시점에 오류로 중단.
    connector_url: str = ""
    extractor_url: str = ""
    dce_url: str = ""
    packager_url: str = ""
    #: 판 스냅샷 · 제안 가져오기를 보낼 곳. app-api 와 같은 키(`ARDP_GOVERNANCE_URL`).
    governance_url: str = ""

    #: `serve` 의 uvicorn 로그 레벨.
    log_level: str = "INFO"

    def component_url(self, component: str) -> str:
        """`Stage.component` 에 해당하는 담당 컴포넌트 주소. 없으면 빈 문자열.

        코드에서 `if component == …` 로 분기하지 않고 표(`stages/table.py`)의 이름으로
        조회. 분기하면 담당 정보가 표와 코드 두 곳에 생기기 때문.
        """
        return getattr(self, f"{component}_url", "") or ""

    def limit_for(self, component: str) -> int:
        """컴포넌트의 in-flight 한도. 값이 없으면 전역 기본값 `in_flight_limit`."""
        value = getattr(self, f"in_flight_limit_{component}", None)
        return self.in_flight_limit if value is None else int(value)

    def timeout_for(self, component: str, module_nm: str) -> int:
        """모듈의 실행 타임아웃(분). 모듈 키 → 컴포넌트 키 → 전역 순으로 조회."""
        for name in (
            f"execute_timeout_minutes_{component}_{module_nm}",
            f"execute_timeout_minutes_{component}",
        ):
            value = getattr(self, name, None)
            if value is not None:
                return int(value)
        return self.execute_timeout_minutes


__all__ = ["OrchestratorSettings"]
