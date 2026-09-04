"""컴포넌트 호출 계약 — 컨테이너가 아는 것은 둘뿐

    보내기  POST /{module_nm}/execute   ExecuteRequest → ExecuteAccepted (202)
    알리기  POST {callback_url}         ← CallbackResult (컨테이너가 «부른다»)

- `job_id` · `run_id` · `component_id` · Dagster 어휘가 **없음**.
  그것은 부르는 쪽 사정이고, 신원은 `callback_url` 이 짐
- 정본은 `contracts/interface.md` §2.2. 이 파일은 «부르는 쪽»의 파이썬 표현
- 받는 쪽은 우리 파이썬 import 불가 → core 가 아니라 여기 위치. 어긋나면 명세가 옳음
"""

from __future__ import annotations

from dataclasses import dataclass, field

#: 콜백의 `status` 어휘 — 계약이 정한 둘 (interface.md §2.2).
CALLBACK_COMPLETED = "COMPLETED"
CALLBACK_FAILED = "FAILED"


@dataclass(frozen=True, slots=True)
class ExecuteRequest:
    """`POST /{module_nm}/execute` 본문.

    - **`output_uri` 를 부르는 쪽이 정해서 넘김.** 재실행해도 같은 위치에 같은 결과
      → 멱등키 요구 불필요. **타임아웃 스윕이 재제출해도 안전한 근거**
    - **`input_uri` 에 적힌 것만 읽게 함.** 저장소를 뒤져 「그럴듯한 이전 결과」를
      찾으면 계보가 사후 추정이 됨
    - **스킴은 `s3`.** 컴포넌트는 다른 서버에 있을 수 있어 자격증명 없는 HTTP
      읽기를 전제할 수 없다. 각 컴포넌트가 `ARDP_S3_*` 로 S3 게이트웨이에 직접
      읽고 쓴다 (2026-09-03). 커넥터 1단계의 `input_uri` 만 원천 경로다
    """

    input_uri: str
    #: 프리픽스. 슬래시로 끝남 — 산출물이 여러 장인 컴포넌트가 있으므로.
    output_uri: str
    callback_url: str
    #: run 실행 시 필요한 옵션. 모듈이 해석. 우리는 job 의 값을 그대로 전달.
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
        """HTTP 로 나가는 모양. 필드 이름이 곧 계약."""
        return {
            "input_uri": self.input_uri,
            "output_uri": self.output_uri,
            "callback_url": self.callback_url,
            "parameters": self.parameters,
        }


@dataclass(frozen=True, slots=True)
class ExecuteAccepted:
    """`POST /{module_nm}/execute` 응답. 「받았다」이지 「됐다」 아님.

    - 202 확인은 `ComponentClient` 담당. 200 을 주는 컴포넌트는 「기다렸다」는 뜻
    - `accepted: false` 를 실어 보내면서 202 를 주는 것도 계약 위반
    """

    accepted: bool = True
    component_version: str | None = None

    @classmethod
    def from_payload(cls, payload: dict) -> ExecuteAccepted:
        #: `accepted` 가 아예 없으면 202 자체를 수락 신호로 본다 — 구 버전 호환.
        return cls(
            accepted=bool(payload.get("accepted", True)),
            component_version=payload.get("component_version"),
        )


@dataclass(frozen=True, slots=True)
class CallbackResult:
    """컨테이너가 `callback_url` 로 보내오는 것 (interface.md §2.2).

        { "status": COMPLETED | FAILED,
          "status_msg": LINEAGE_INFO | FAILED_MSG,
          "output_uri": …, "component_version": … }

    - `component_version` 은 **협상 조건**. 없으면 「어떤 코드가 이 결과를 냈나」에
      답할 수 없고, 그 답이 이 제품이 파는 것
    - **데이터를 싣지 않음.** 산출물은 스토리지에 쓰고 주소만 반환.
      대용량이 오케스트레이터 메모리를 지나가면 제출/콜백을 나눈 이유가 사라짐
    """

    #: `COMPLETED` | `FAILED`. 그 밖의 값은 요청이 틀린 것 — 받는 쪽이 422 로 거절.
    status: str
    #: 지금 status 의 사유 — 성공이면 계보 단서, 실패면 실패 사유.
    #: `run.status_msg` 에 그대로 남는다.
    status_msg: str | None = None
    #: 대표 산출물 «1개»의 주소. 나머지는 우리가 준 프리픽스 밑에 있고
    #: 그 위치는 우리가 정했으므로 목록을 받을 이유 없음.
    output_uri: str | None = None
    component_version: str | None = None

    @property
    def completed(self) -> bool:
        return self.status == CALLBACK_COMPLETED

    @classmethod
    def from_payload(cls, payload: dict) -> CallbackResult:
        """받은 JSON 해석. 모르는 필드는 무시.

        컨테이너가 필드를 늘렸다고 우리가 죽을 이유 없음.
        """
        return cls(
            status=str(payload.get("status") or ""),
            status_msg=_as_text(payload.get("status_msg")),
            output_uri=payload.get("output_uri"),
            component_version=payload.get("component_version"),
        )


def _as_text(value: object) -> str | None:
    """`status_msg` 가 문자열이 아니어도 받는다.

    계약이 `{LINEAGE_INFO, FAILED_MSG}` 라고만 적어 둠 → 객체가 올 수도 있음.
    타입이 다르다고 422 를 내면 「메모 한 줄」이 곧 다운타임이 됨.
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
