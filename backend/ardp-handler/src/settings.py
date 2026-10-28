"""오케스트레이터가 «직접» 읽는 설정. 소스는 루트 `.env` 하나 (규칙 2).

- `adapters/transitions.py` 의 `ConnectionSettings` 는 **DB 접속만** 보는 좁은 창.
  그 파일만으로 서게 하려고 거기 둠
- 단계·콜백 표면이 쓰는 값은 여기 모음. 설정 조회가 파일마다 흩어지면
  「어느 값이 실제로 쓰이는지」를 코드를 다 읽어야 알게 됨

키 이름 = `env_prefix="ARDP_"` + 필드명. `.env.example` 이 목차이고,
`test_02_config` 가 「코드가 읽는데 예시에 없는 키」를 잡음.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class OrchestratorSettings(BaseSettings):
    """단계 · 콜백 표면이 쓰는 값."""

    model_config = _ENV

    #: **기본값 없음** — 접속 정보가 코드에 박히면 「교체 = `.env` 한 줄」이 거짓이 되고,
    #: 키를 빠뜨려도 조용히 뜸.
    pg_dsn: str

    #: 컨테이너가 **부를** 주소. 우리가 「듣는」 자리가 아니라 「남이 보는」 자리라
    #: compose 안에서는 `http://orchestrator:3071`, 로컬에서는 `localhost`.
    #: 조립하지 않고 통째로 받음 — 조립하면 컨테이너가 못 닿는 주소를 넘기고도
    #: 우리는 그 사실을 모름.
    #:
    #: 실제 콜백 주소 = `{이 값}/callback/{run_id}?t={token}` (`OR-105`).
    handler_callback_url: str

    #: 콜백 토큰의 재료. **기본값 없음** — `run_id` 는 `uuid5` 로 계산 가능하고
    #: 네임스페이스가 소스에 있으므로, 이 값이 비면 누구나 남의 run 을 옮길 수 있음.
    #: 빈 값으로 조용히 뜨는 것을 막으려고 필수로 둠 (`pg_dsn` 과 같은 취급).
    callback_secret: str

    #: 우리가 **듣는** 포트. Dagster UI(:3070)와 «다른 프로세스» —
    #: 콜백 수신은 상시, 배선은 런마다.
    handler_callback_port: int = 3071

    #: 이 시간이 지나도 콜백이 안 오면 그 run 을 접음.
    #: **넉넉해야 함** — 짧으면 정상적으로 오래 걸리는 작업을 죽임.
    execute_timeout_minutes: int = 120

    #: 담당 컴포넌트에 «닿지 않는 채로» 이 시간 동안 한 번도 못 나간 run 을 접음.
    #: **넉넉해야 함** — 짧으면 컨테이너 교체 한 번에 대기열이 통째로 격리됨 (규칙 8).
    #: 닿기만 하면 아무리 오래 기다려도 안 접는다 — 그것은 고장이 아니라 적체다.
    dispatch_timeout_minutes: int = 120

    #: 이 단계에서 «연속으로» 몇 번 실패하면 격리하나.
    max_attempt_count: int = 3

    #: 런 1회가 집어가는 건수. `start_jobs` 가 한 번에 훑는 Job 수이기도 함.
    chunk_size: int = 200

    #: 한 컴포넌트에 동시에 맡겨 둘 수 있는 최대 건수 — **전역 기본값**.
    #: `pipeline_run` 의 살아 있는 행 수가 곧 in-flight 이므로 컴포넌트에 안 물어봄.
    in_flight_limit: int = 500

    # ── 컴포넌트별 한도 (`OR-208`) ─────────────────────────────────────
    #
    # 필드 이름이 `stages/table.py` 의 `Stage.component` 와 «같아야» 함 —
    # `limit_for()` 가 그 이름으로 찾음. 값이 없으면 전역 기본으로 떨어짐.
    #
    # 컴포넌트마다 처리 비용이 다름 — OCR 은 CPU 를 포화시키고 LLM 은 토큰을 씀.
    # 하나로 묶으면 가장 느린 컴포넌트가 나머지를 굶김.
    in_flight_limit_connector: int | None = None
    in_flight_limit_extractor: int | None = None
    in_flight_limit_dce: int | None = None
    in_flight_limit_packager: int | None = None
    in_flight_limit_governance: int | None = None

    # ── 모듈별 실행 타임아웃 (설계 0008 R4) ─────────────────────────────
    #
    # `timeout_for()` 가 «모듈 키 → 컴포넌트 키 → 전역(`execute_timeout_minutes`)» 순으로 찾는다.
    # 컴포넌트 키는 `limit_for()` 와 같은 어간(`Stage.component`)이고, 모듈 키는 컨테이너 하나가
    # 모듈 둘을 맡는 곳(dce · packager)에만 둔다 — 문서 1건(의미 분석)과 Job 전체(관계 분석)는
    # 처리 시간이 자릿수가 다르다. 하나로 재면 짧은 쪽은 죽어도 늦게 알고, 긴 쪽은 정상이 잘린다.
    execute_timeout_minutes_connector: int | None = None
    execute_timeout_minutes_extractor: int | None = None
    execute_timeout_minutes_dce: int | None = None
    execute_timeout_minutes_dce_semantic_analysis: int | None = None
    execute_timeout_minutes_dce_relation_analysis: int | None = None
    execute_timeout_minutes_governance: int | None = None
    execute_timeout_minutes_packager: int | None = None
    execute_timeout_minutes_packager_bundling: int | None = None
    execute_timeout_minutes_packager_publishing: int | None = None

    # ── 전송 회복력 — 백오프 (ddl/020, 설계 0008 R2) ───────────────────────
    #
    # **코드 기본값은 «꺼짐»(지금까지의 동작)이다.** 켜는 것은 `.env` 다 — 값이 어디서 왔는지
    # 한 곳에서 보이고, 테스트 · 도구가 설정 없이 만든 객체가 몰래 바뀐 동작으로 돌지 않는다.
    #
    #: 재시도 백오프의 기본(초). 다음 시도는 `min(최대, 기본 × 2^(시도−1)) × 지터(0.5~1.5)` 뒤.
    #: 429 에 `Retry-After` 가 없을 때 미루는 시간이기도 하다. 0 이면 끔.
    retry_backoff_base_seconds: float = 0
    #: 재시도 백오프의 상한(초).
    retry_backoff_max_seconds: float = 0

    #: 죽은 런이 쥐고 있던 선점을 회수하는 기준.
    stale_claim_minutes: int = 30

    #: 산출물이 사는 버킷. URI 의 authority (`s3://{bucket}/…`).
    s3_bucket: str = "ardp"

    # ── S3 ───────────────────────────────────────────────────────────
    #
    # 다운로드용 Presigned URL 발급에만 사용. 값이 없어도 기동하고 요청 시 503.
    #: 파일 존재 확인용 내부 주소.
    s3_endpoint: str = ""
    #: Presigned URL 의 호스트. 브라우저가 접속 가능한 주소.
    s3_presigned_url_host: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"
    #: Presigned URL 유효 시간(초).
    s3_presigned_url_expires_seconds: int = 300

    # ── 담당 컴포넌트 주소 — **이 줄들이 교체 지점** (규칙 2) ───────────
    #
    # 필드 이름이 `stages/table.py` 의 `Stage.component` 와 «같아야» 함 —
    # `external._component_url()` 이 그 이름으로 찾음. 배선에서 `if` 로 갈리면
    # 담당이 표와 코드 두 곳에 생김.
    #
    # `Stage.component_id`(컴포넌트 이름, `ardp-extractor`)와는 다른 값이다.
    # 경로·계보에 남는 건 이름, 설정 키는 아래 필드명.
    #
    # **기본값이 빈 문자열인 이유** — 필수로 두면 주소 하나가 안 채워졌을 때
    # `doctor` 도 콜백 표면도 **뜨지 못함.** 「extractor 주소가 없다」가
    # 「오케스트레이터가 안 뜬다」로 나타나면 원인을 못 찾음.
    # 대신 «쓰는 순간» 시끄럽게 멈춤 — 담당이 없으면 조용히 안 넘어감.
    connector_url: str = ""
    extractor_url: str = ""
    dce_url: str = ""
    packager_url: str = ""
    #: 판 스냅샷(`policy_snapshot`)을 보낼 곳. app-api 와 같은 키(ARDP_GOVERNANCE_URL)다.
    governance_url: str = ""

    #: 로그 레벨. **여기서 읽어 이 컴포넌트의 로거에 넘김** —
    #: core 는 `.env` 를 안 읽으므로(규칙 2) 넘겨 주는 쪽이 컴포넌트.
    log_level: str = "INFO"

    def component_url(self, component: str) -> str:
        """담당 컴포넌트 주소. **이 한 줄이 교체 지점** (규칙 2).

        표(`stages/table.py`)에서 이름을 받아 `.env` 를 찾음. 배선에서
        `if component == …` 로 갈리면 담당이 표와 코드 두 곳에 생김.
        """
        return getattr(self, f"{component}_url", "") or ""

    def limit_for(self, component: str) -> int:
        """그 컴포넌트의 in-flight 한도. 값이 없으면 전역 기본 (`OR-208`)."""
        value = getattr(self, f"in_flight_limit_{component}", None)
        return self.in_flight_limit if value is None else int(value)

    def timeout_for(self, component: str, module_nm: str) -> int:
        """그 모듈의 실행 타임아웃(분). 모듈 키 → 컴포넌트 키 → 전역 순 (설계 0008 R4)."""
        for name in (
            f"execute_timeout_minutes_{component}_{module_nm}",
            f"execute_timeout_minutes_{component}",
        ):
            value = getattr(self, name, None)
            if value is not None:
                return int(value)
        return self.execute_timeout_minutes


__all__ = ["OrchestratorSettings"]
