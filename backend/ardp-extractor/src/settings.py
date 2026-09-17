"""이 컨테이너가 읽는 설정 — 루트 `.env` 하나 (규칙 1). 키는 `ARDP_` + 필드명."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class ExtractorSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    extractor_port: int = 8101
    #: 대기열 길이. 차면 execute 는 429, health 는 503 — 백프레셔는 실패가 아니다.
    #: 처리는 워커 하나가 순서대로 한다 (PDF 파싱 · CPU LLM 이 CPU 를 포화시킨다).
    extractor_queue_max: int = 8
    #: **샘플 전용 시험 손잡이.** true 면 input_uri · output_uri 에 컨테이너 안 절대경로를 받는다.
    #: 계약은 s3:// 뿐이다 — 오케스트레이터는 로컬 경로를 주지 않는다.
    extractor_allow_local_paths: bool = False

    #: S3 게이트웨이 — 주소는 요청이 주고(s3://버킷/키), 접속 정보는 여기서 온다.
    s3_endpoint: str = ""
    s3_access_key: str = ""
    s3_secret_key: str = ""
    s3_region: str = "us-east-1"

    #: LLM 서빙(ollama, 프로파일 llm). 비어 있으면 캡션을 만들지 않는다 — 없어도 선다.
    ollama_url: str = ""
    ollama_model_caption: str = "hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M"

    log_level: str = "INFO"


__all__ = ["ExtractorSettings"]
