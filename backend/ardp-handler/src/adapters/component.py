"""컴포넌트 호출 — 보내고 기다리지 않음

계약 정본은 `contracts/interface.md` §2.1 · §2.2. 넷이 같은 표면을 열므로
클라이언트도 하나 — 나누면 타임아웃·재시도·백프레셔 처리가 넷으로 갈림.

- 끝을 묻지 않음. 폴링 없음. 끝은 컨테이너가 `callback_url` 로 알림
- 실패는 셋 — `Transient`(지금 안 됨) · `Permanent`(다시 보내도 같음) · 5xx(있는데 깨짐)
- 202 아니면 계약 위반. 200 은 「기다렸다」이고 그러면 실행 슬롯이 묶임
- 모듈은 경로가 정함. `run` 은 `stages/table.py` 가 지정
- `httpx` 만 씀. 형제 컴포넌트 import 없음 (`test_09`)

── 실행 경로는 두 형태 (2026-10-06, `contracts/interface.md` §2.2) ─────
- `/v1/{run}/execute` (외주 extractor) · `/{run}/execute` (connector 등). 컴포넌트는 하나만 엶
- `/v1` 을 먼저, 404 면 다른 형태로 한 번 더. 상대가 어느 형태인지 우리는 모름
"""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from .protocol import ExecuteAccepted, ExecuteRequest

#: 「요청이 틀렸다」 — 다시 보내도 같음. 404 는 위에서 따로 잡아 사유를 붙임.
PERMANENT_CODES: frozenset[int] = frozenset({400, 401, 403, 404, 409, 422})

#: 계약이 허용하는 실행 경로 두 형태. `{run}` 은 모듈 이름. 앞의 것을 먼저 부름.
EXECUTE = "/v1/{run}/execute"
UNVERSIONED_EXECUTE = "/{run}/execute"


class Transient(RuntimeError):
    """지금은 안 되지만 «고장»은 아님. 재시도 횟수를 올리지 않는다.

    ── 별도 타입인 이유 ────────────────────────────────────────────
    - 「연결이 안 된다」와 「연결됐는데 500」은 다른 사건
    - 앞은 「지금 없다」, 뒤는 「있는데 깨졌다」
    - 무중단 교체는 앞에만 걸림

    실패로 세면: 컴포넌트가 90초만 안 떠도 (센서 30초 × 재시도 한계 3회)
    그 배치의 파일이 영구 `FAILED` 로 격리됨. 파일에는 아무 잘못 없는데도.
    """

    #: 다시 집기까지 미룰 초 (설계 0008 R2). `None` 이면 다음 주기에 바로 — 지금까지와 같다.
    #: 선점을 풀 때 `orc_run.not_before` 가 된다.
    delay_seconds: float | None = None


class Overloaded(Transient):
    """429 — 지금 «바쁘다». 정상적인 백프레셔.

    - 안전망 역할. 주 장치는 우리가 세는 in-flight 예산
    - 이건 그 계산이 틀렸을 때를 위한 것
    - `Retry-After` 가 있으면 그만큼 미룬다 (`delay_seconds`). 없으면 보내는 쪽이 기본값을 채운다
    """

    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__("컴포넌트 과부하 — 다음 주기에 재제출")
        self.retry_after = retry_after
        self.delay_seconds = retry_after


class ComponentUnreachable(Transient):
    """연결 거부·타임아웃·비정상 health — 지금 «없다».

    - 주소는 있는데 안 닿음. 교체 중이 여기 해당
    - 「제출됐다」로 넘어가지 않음
    """


class Permanent(RuntimeError):
    """다시 보내도 같음. `attempt` 와 무관하게 **1회에 `FAILED`**.

    ── 별도 타입인 이유 ────────────────────────────────────────────
    - 400·404·409·422 는 「요청이 틀렸다」. 30초마다 다시 보내도 같은 답
    - 일반 실패(5xx)로 두면 `max_attempt` 회를 헛되이 두드림
    - `Transient` 로 두면 **영원히** 두드림 — `attempt` 가 안 오르므로
    """


class ContractViolation(Permanent):
    """컴포넌트가 계약 위반. 표가 틀렸거나 응답이 약속과 다름 — 재시도해도 같음."""


@dataclass(frozen=True, slots=True)
class HealthReport:
    """`GET /health` 응답 (`contracts/interface.md` §2.1).

    - 200 = 「떠 있고 작업 요청을 받을 수 있음」
    - `runs` 는 계약에 없는 «선택» 필드. 있으면 표와 대조 가능, 없으면 검사 생략
    """

    component: str = ""
    component_version: str = ""
    #: 그 컴포넌트가 여는 모듈 이름 목록. 없으면 빈 튜플 = 「모른다」.
    runs: tuple[str, ...] = ()
    #: 계약 밖 필드까지 그대로 보관 (`queue_depth` 등). `doctor` 가 참고.
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_payload(cls, payload: dict) -> HealthReport:
        runs = payload.get("runs")
        known = {"status", "component", "component_version", "runs"}
        return cls(
            component=str(payload.get("component", "")),
            component_version=str(payload.get("component_version", "")),
            runs=tuple(str(r) for r in runs) if isinstance(runs, list) else (),
            extra={k: v for k, v in payload.items() if k not in known},
        )

    def opens(self, run: str) -> bool | None:
        """그 모듈을 여는가. `runs` 를 안 실어 보내면 `None` = 「모른다」."""
        if not self.runs:
            return None
        return run in self.runs


class ComponentClient:
    """컴포넌트 1개로 가는 통로. 내부 구현은 우리가 모름.

    우리가 정하는 것은 입출력 스키마와 «버전 값을 응답에 실을 의무»뿐.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        #: `transport` 는 테스트가 «네트워크 없이» 규약을 확인하는 자리.
        #: 컴포넌트 이미지 없이도 429 처리와 응답 해석은 검사 가능해야 함.
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ComponentClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ── 받을 수 있는가 ───────────────────────────────────────────────

    def health(self) -> HealthReport:
        """`GET /health` → 200 이면 리포트, 아니면 `ComponentUnreachable`.

        ADR 0003: 「작업 요청 «전» 컴포넌트 health 체크를 하고 요청함」.

        - 200 아님 = `Transient`. 그 배치는 선점만 놓고 다음 주기로
        - **예외로 던지는 이유**: `bool` 로 돌려주면 호출부가 `if not ok: pass` 로
          조용히 넘길 여지가 생김. 담당이 없으면 시끄럽게 멈춰야 함
        """
        try:
            response = self._client.get("/health")
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"health 에 안 닿음: {exc}") from exc

        if response.status_code != 200:
            raise ComponentUnreachable(f"health 가 {response.status_code} — 지금은 받을 수 없다")
        return HealthReport.from_payload(response.json() if response.content else {})

    # ── 보내기 ───────────────────────────────────────────────────────

    def execute(self, request: ExecuteRequest, *, run: str = "main") -> ExecuteAccepted:
        """`POST /v1/{run}/execute` → 202 Accepted.

        - **이 HTTP 요청 자체는 기다림** — 응답이 빠름(받았다는 말뿐)
        - **안 기다리는 것은 «실제 처리가 끝나는 것»** — 1분~1시간, 예측 불가.
          붙잡고 있으면 런이 실행 슬롯을 그만큼 점유
        - 끝은 컨테이너가 `callback_url` 로 알림
        - **부르기 «전»에 run 행이 커밋돼 있어야 함.** 3초 만에 끝나는 파일은
          콜백이 이 함수의 반환보다 먼저 도착
        - `/v1/…` 이 404 면 버전 없는 형태로 한 번 더. 둘 다 404 여야 「모듈이 없다」
        """
        payload = request.as_payload()
        path, response = self._post(EXECUTE.format(run=run.strip("/")), payload)
        if response.status_code == 404:
            path, response = self._post(UNVERSIONED_EXECUTE.format(run=run.strip("/")), payload)

        if response.status_code == 429:
            raise Overloaded(_retry_after(response))
        if response.status_code == 503:
            #: 「떠 있으나 지금은 못 받는다」 — 429 와 같은 종류의 «아직».
            raise ComponentUnreachable("503 — 떠 있으나 지금은 받을 수 없다")
        if response.status_code == 404:
            #: 모듈이 없음. 표(`stages/table.py`)가 컴포넌트가 안 여는 모듈을 가리키는 중.
            raise ContractViolation(
                f"{path} 가 404 — 컴포넌트가 «{run}» 모듈을 열지 않는다. "
                "stages/table.py 의 Stage.run 을 확인한다"
            )
        if response.status_code in PERMANENT_CODES:
            #: **요청이 틀렸다.** 다시 보내도 같은 답이므로 `attempt` 와 무관하게 확정.
            #: 일반 실패로 두면 같은 요청을 `max_attempt` 회 헛되이 보냄.
            raise Permanent(
                f"{path} 가 {response.status_code} — 요청이 틀렸다. "
                f"재시도해도 같다: {response.text[:200]}"
            )
        #: 남는 것은 5xx. 「있는데 깨졌다」이므로 `attempt` 를 올리며 재시도.
        response.raise_for_status()

        #: **202 를 «확인»한다.** 200 은 「기다렸다」 = 계약 오해.
        #: 조용히 받아 주면 그 컴포넌트만 런 슬롯을 붙잡음.
        if response.status_code != 202:
            raise ContractViolation(
                f"202 가 아니라 {response.status_code} — "
                f"{path} 는 «받았다»만 답한다 (contracts/interface.md §2.2)"
            )

        accepted = ExecuteAccepted.from_payload(response.json() if response.content else {})
        if not accepted.accepted:
            #: 202 를 주면서 `accepted: false` — 받았다는 건가 아닌가.
            #: 조용히 RUNNING 으로 올리면 그 run 은 타임아웃까지 매달림.
            raise ContractViolation(
                f"202 인데 accepted=false — 받았다는 건지 아닌지 알 수 없다 ({path})"
            )
        return accepted

    def _post(self, path: str, payload: dict) -> tuple[str, httpx.Response]:
        try:
            return path, self._client.post(path, json=payload)
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"{path} 에 안 닿음: {exc}") from exc


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


# ── in-flight 예산 ───────────────────────────────────────────────────


def budget(*, limit: int, in_flight: int, chunk_size: int) -> int:
    """이번 런이 보내도 되는 건수.

    - `pipeline_run` 의 살아 있는 행 수 = 「컴포넌트가 처리 중인 작업 수」
    - 컴포넌트에 물어볼 필요 없음
    - 단, **그 컴포넌트가 우리 전용일 때만** 맞는 계산.
      다른 기관도 같은 이미지를 쓰면 용량 조회가 필요한데 아직 미정
    - 그때까지의 안전망 = 컴포넌트의 429
    """
    return max(0, min(chunk_size, limit - in_flight))


__all__ = [
    "PERMANENT_CODES",
    "ComponentClient",
    "ComponentUnreachable",
    "ContractViolation",
    "HealthReport",
    "Overloaded",
    "Permanent",
    "Transient",
    "budget",
]
