"""거버넌스가 «직접» 읽는 설정. 소스는 루트 `.env` 하나 (규칙 2).

키 이름 = `env_prefix="ARDP_"` + 필드명. `.env.example` 이 목차이고,
`test_02_config` 가 「코드가 읽는데 예시에 없는 키」를 잡는다.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class GovernanceSettings(BaseSettings):
    """표준용어 · 기준 · 제안이 사는 곳과, 우리가 듣는 자리."""

    model_config = _ENV

    #: **기본값 없음** — 접속 정보가 코드에 박히면 「교체 = `.env` 한 줄」이
    #: 거짓이 되고, 키를 빠뜨려도 조용히 뜬다 (오케스트레이터와 같은 취급).
    pg_dsn: str

    #: 우리가 **듣는** 포트. 넷이 여기로 판정을 물으러 온다.
    governance_port: int = 8103

    # ── S3 — 판 스냅샷(gov.json)을 run 의 output_uri 밑에 쓴다 ──────────
    #
    # 다른 컴포넌트와 같은 루트 키(ARDP_S3_*)를 읽는다. 값이 없어도 기동하고,
    # 스냅샷 요청이 올 때 실패로 콜백한다 — 판정 API 까지 같이 못 뜨게 하지 않는다.
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"
    #: `doctor` 가 닿아 볼 버킷이자 GD 업로드 버킷.
    #: 스냅샷은 요청의 output_uri 에 쓰므로 이 값을 쓰지 않는다.
    s3_bucket: str = "ardp"
    dce_governance_path: str = ""
    gd_url: str = ""

    # ── GD 업로드 · 상태 확인 ────────────────────────────────────────
    #: 업로드 원본 위치(버킷 안 키 접두사).
    #: 그룹마다 `{yyyyMMddHHmmss}_{id}/` 폴더 하나가 `input_uri`.
    gd_upload_root: str = "component/governance-builder/upload"
    #: 허용 확장자(쉼표 구분). GDB 가 확장자로 형식을 판단하므로 GDB 가 읽는 형식이어야 함.
    gd_upload_suffixes: str = ".md,.txt,.docx,.pptx,.pdf"
    #: 파일당 최대 크기(MB).
    gd_upload_max_mb: int = 100
    #: GDB 상태 확인 주기(초). GDB 권장값이 없어 설계의 1~5분 중 하한.
    gd_poll_seconds: int = 30
    #: `gdb_job_id` 없이 `CREATING` 으로 남아도 되는 시간(분). 업로드마다 `updated_at` 을
    #: 갱신하므로 마지막 업로드 · 빌드 요청 이후의 시간. 파일 하나(`gd_upload_max_mb`)
    #: 업로드보다 길어야 함.
    gd_orphan_minutes: int = 10

    dce_llm_embedding_model: str = ""
    handler_callback_url: str = ""

    #: 로그 레벨. 여기서 읽어 이 컴포넌트의 로거에 넘긴다 —
    #: core 는 `.env` 를 안 읽으므로(규칙 2) 넘겨 주는 쪽이 컴포넌트다.
    log_level: str = "INFO"


__all__ = ["GovernanceSettings"]
