"""컴포넌트 호출 계약의 호출 측 표현.

컨테이너가 아는 것은 다음 둘뿐임.

    보내기  POST [/v1]/{module_nm}/execute  ExecuteRequest -> ExecuteAccepted (202)
    알리기  POST {callback_url}             <- CallbackResult (컨테이너가 호출)

- 본문에 `job_id` · `run_id` · `component_id` · Dagster 어휘 없음. 신원은 `callback_url` 이 전달
- 정본은 `contracts/interface.md` §2.2. 어긋나면 명세가 옳음
- 받는 쪽 컴포넌트는 이 모듈 import 불가. 형제 import 금지 규칙 때문
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: 콜백 `status` 의 허용 값. 계약이 정한 둘뿐임 (`contracts/interface.md` §2.2).
CALLBACK_COMPLETED = "COMPLETED"
CALLBACK_FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class ExecuteRequest:
    """`POST [/v1]/{module_nm}/execute` 요청 본문.

    - `output_uri` 는 호출 측이 결정. 재실행해도 같은 위치에 같은 결과가 쌓이므로
      멱등키 불필요. 타임아웃 스윕의 재제출이 안전한 근거
    - 컴포넌트는 `input_uri` 에 적힌 것만 읽어야 함. 저장소를 탐색해 이전 결과를
      찾으면 계보가 사후 추정이 되기 때문
    - 스킴은 `s3`. 컴포넌트가 다른 서버에 있을 수 있어 자격증명 없는 HTTP 읽기
      전제 불가. 각 컴포넌트가 `ARDP_S3_*` 로 S3 게이트웨이에 직접 접근 (2026-09-03).
      예외는 커넥터 1단계의 `input_uri` 로, 원천 경로를 그대로 전달
    """

    input_uri: str
    #: 프리픽스. 산출물이 여러 개인 컴포넌트가 있어 슬래시로 끝나야 함.
    output_uri: str
    callback_url: str
    #: run 실행 옵션. 해석은 모듈 담당이고 호출 측은 Job 의 값을 그대로 전달.
    parameters: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.input_uri:
            raise ValueError("input_uri 없음 — 앞 단계가 안 채웠다")
        if not self.output_uri:
            raise ValueError("output_uri 없음 — 산출물 위치는 우리가 정한다")
        if not self.output_uri.endswith("/"):
            raise ValueError(f"output_uri 는 프리픽스 — 슬래시로 끝나야 함: {self.output_uri!r}")
        if not self.callback_url:
            raise ValueError("callback_url 없음 — 없으면 끝을 알 길이 없다")

    def as_payload(self) -> dict:
        """HTTP 요청 본문. 키 이름이 곧 계약 필드명."""
        return {
            "input_uri": self.input_uri,
            "output_uri": self.output_uri,
            "callback_url": self.callback_url,
            "parameters": self.parameters,
        }


@dataclass(frozen=True, slots=True)
class ExecuteAccepted:
    """`POST [/v1]/{module_nm}/execute` 응답. 접수 확인일 뿐 처리 완료가 아님.

    - 202 확인은 `ComponentClient` 담당. 200 응답은 처리를 기다렸다는 뜻이라 계약 위반
    - 202 와 `accepted: false` 를 함께 보내는 것도 계약 위반
    """

    accepted: bool = True
    component_version: str | None = None

    @classmethod
    def from_payload(cls, payload: dict) -> ExecuteAccepted:
        # `accepted` 키가 없으면 202 자체를 수락으로 간주. 구 버전 컴포넌트 호환용.
        return cls(
            accepted=bool(payload.get("accepted", True)),
            component_version=payload.get("component_version"),
        )


@dataclass(frozen=True, slots=True)
class CallbackResult:
    """컨테이너가 `callback_url` 로 보내는 콜백 본문 (`contracts/interface.md` §2.2).

        { "status": COMPLETED | FAILED,
          "status_msg": LINEAGE_INFO | FAILED_MSG,
          "output_uri": ..., "component_version": ... }

    - `component_version` 필수. 없으면 어떤 코드가 이 결과를 냈는지 답할 수 없기 때문
    - 데이터 자체는 미포함. 산출물은 스토리지에 쓰고 주소만 반환.
      대용량이 오케스트레이터 메모리를 거치면 제출과 콜백을 분리한 의미가 없어짐
    """

    #: `COMPLETED` 또는 `FAILED`. 그 밖의 값은 콜백 수신 라우트가 422 로 거절.
    status: str
    #: 현재 status 의 사유. 성공이면 계보 정보, 실패면 실패 사유.
    #: `orc_run.status_msg` 에 그대로 저장.
    status_msg: str | None = None
    #: 대표 산출물 1개의 주소. 나머지는 호출 측이 정한 프리픽스 아래에 있어
    #: 목록 수신 불필요.
    output_uri: str | None = None
    component_version: str | None = None

    @property
    def completed(self) -> bool:
        return self.status == CALLBACK_COMPLETED

    @classmethod
    def from_payload(cls, payload: dict) -> CallbackResult:
        """콜백 JSON 해석. 모르는 필드는 무시.

        컨테이너가 필드를 추가해도 수신이 실패하지 않게 하기 위함.
        """
        return cls(
            status=str(payload.get("status") or ""),
            status_msg=_as_text(payload.get("status_msg")),
            output_uri=payload.get("output_uri"),
            component_version=payload.get("component_version"),
        )


def _as_text(value: object) -> str | None:
    """문자열이 아닌 `status_msg` 를 `repr` 로 변환.

    계약이 `{LINEAGE_INFO, FAILED_MSG}` 로만 정의해 객체가 올 수 있음.
    타입 불일치로 422 를 내면 부가 정보 하나 때문에 콜백 전체가 거절되기 때문.
    """
    if value is None:
        return None
    return value if isinstance(value, str) else repr(value)


__all__ = [
    "CALLBACK_COMPLETED",
    "CALLBACK_FAILED",
    "CallbackResult",
    "ExecuteAccepted",
    "ExecuteRequest",
]
