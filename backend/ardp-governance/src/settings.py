"""Governance 설정. 출처는 루트 `.env` 하나(규칙 1).

키 이름은 `ARDP_` + 필드명(대문자). 새 키는 `.env.example` 에도 추가 필요.
`test_02_config` 가 코드가 읽는데 예시에 없는 키를 검출.
"""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")


class GovernanceSettings(BaseSettings):
    """Postgres · S3 · GDB 접속 정보와 수신 포트."""

    model_config = _ENV

    #: 기본값 없음. 접속 정보를 코드에 두면 `.env` 한 줄로 교체할 수 없고, 키 누락이
    #: 기동 시점에 드러나지 않기 때문.
    pg_dsn: str

    #: HTTP 수신 포트.
    governance_port: int = 8103

    # ── S3: 판 스냅샷 · 제안 묶음 · GD 업로드 ──────────────────────────
    # 다른 컴포넌트와 같은 루트 키(`ARDP_S3_*`). 비어 있어도 기동하고 S3 를 쓰는 요청만
    # 실패. S3 설정 누락으로 다른 API 까지 기동 불가가 되지 않게 하기 위함.
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"
    #: `doctor` 점검 버킷이자 GD 업로드 버킷. 스냅샷은 요청의 `output_uri` 에 쓰므로 미사용.
    s3_bucket: str = "ardp"
    #: GDB 가 쓰고 domain-context 가 읽는 GD LanceDB 경로. GDB 빌드의 `output_uri` 로도 전달.
    dce_governance_path: str = ""
    #: governance-builder(GDB) 주소. 비어 있으면 GDB 호출이 503.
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

    #: GDB 빌드에 넘길 임베딩 모델. domain-context 와 같은 모델이어야 검색 가능.
    dce_llm_embedding_model: str = ""
    #: handler API 주소. GD 그룹 삭제 전 참조 작업 조회(`GET /gd_groups/{id}/jobs`)에 사용.
    handler_callback_url: str = ""

    #: uvicorn 로그 레벨.
    log_level: str = "INFO"


__all__ = ["GovernanceSettings"]
