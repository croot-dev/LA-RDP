"""`GET /health` 응답 스키마. 필드 이름은 `contracts/interface.md` §2.1 정의."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthOut(BaseModel):
    """`GET /health` 의 응답입니다.

    세 필드는 모든 컴포넌트가 공통으로 응답합니다. 오케스트레이터가 이 셋만으로
    작업 전송 가능 여부를 판단하므로 이름 변경 불가.
    """

    status: str = Field(description="프로세스가 살아 있으면 `ok`")
    component: str = Field(description="계약이 사용하는 이름. 패키지 이름과 상이")
    component_version: str
    runs: list[str] = Field(
        default_factory=list,
        description="여는 실행 모듈(`POST /v1/{module}/execute`). 오케스트레이터가 보내기 전 본다",
    )
