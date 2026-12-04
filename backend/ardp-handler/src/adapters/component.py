"""컴포넌트 HTTP 클라이언트. 작업을 보내고 처리 완료는 기다리지 않음.

계약 정본은 `contracts/interface.md` §2.1 · §2.2. 모든 컴포넌트가 같은 표면을 열어
클라이언트도 하나. 나누면 타임아웃 · 재시도 · 백프레셔 처리가 컴포넌트마다 갈리기 때문.

- 폴링 없음. 처리 완료는 컨테이너가 `callback_url` 로 통지
- 실패 유형은 셋. `Transient`(일시 불가) · `Permanent`(재전송해도 동일) · 5xx(서버 오류, 재시도)
- 202 외의 성공 응답은 계약 위반. 200 은 처리를 기다렸다는 뜻이라 실행 슬롯을 점유
- 모듈은 경로로 지정. 모듈 이름은 `stages/table.py` 의 `Stage.module_nm`
- `httpx` 만 사용. 형제 컴포넌트 import 금지 (`test_09`)

실행 경로는 두 형태 허용 (2026-10-06, `contracts/interface.md` §2.2).

- `/v1/{run}/execute`(외주 이미지) · `/{run}/execute`(connector 등). 컴포넌트는 하나만 엶
- `/v1` 을 먼저 호출하고 404 면 다른 형태로 1회 재호출. 상대의 형태는 미리 알 수 없기 때문
"""

from __future__ import annotations

from dataclasses import dataclass, field

import httpx

from .protocol import ExecuteAccepted, ExecuteRequest

#: 요청 오류 응답 코드. 재전송해도 결과가 같음. 404 는 `execute` 가 먼저 잡아 사유를 붙임.
PERMANENT_CODES: frozenset[int] = frozenset({400, 401, 403, 404, 409, 422})

#: 계약이 허용하는 실행 경로 두 형태. `{run}` 은 모듈 이름. `EXECUTE` 를 먼저 호출.
EXECUTE = "/v1/{run}/execute"
UNVERSIONED_EXECUTE = "/{run}/execute"


class Transient(RuntimeError):
    """일시적 전송 불가. 시도로 세지 않고 선점만 해제.

    연결 실패와 5xx 를 구분하기 위한 타입. 연결 실패는 컴포넌트 부재(교체 중 포함),
    5xx 는 컴포넌트 오류임. 연결 실패를 시도로 세면 컴포넌트가 90초만 내려가도
    (센서 30초 x 재시도 한계 3회) 문제없는 파일이 `FAILED` 로 확정되기 때문.
    """

    #: 다음 선점까지 미룰 초 (`docs/design/0008` R2). `None` 이면 다음 주기에 즉시 선점.
    #: 선점 해제 시 `orc_run.not_before` 로 기록.
    delay_seconds: float | None = None


class Overloaded(Transient):
    """429 응답. 컴포넌트 과부하에 따른 정상 백프레셔.

    - 주 장치는 호출 측의 in-flight 예산(`budget`). 이 예외는 그 계산이 틀렸을 때의 안전망
    - `Retry-After` 가 있으면 그 초만큼 지연(`delay_seconds`). 없으면 전송 측이 기본값 지정
    """

    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__("컴포넌트 과부하 — 다음 주기에 재제출")
        self.retry_after = retry_after
        self.delay_seconds = retry_after


class ComponentUnreachable(Transient):
    """연결 거부 · 타임아웃 · 비정상 health · 503. 컴포넌트에 현재 접근 불가.

    컴포넌트 교체 중이 여기 해당. 이 예외가 나면 run 은 `RUNNING` 으로 넘어가지 않음.
    """


class Permanent(RuntimeError):
    """재전송해도 결과가 같은 실패. 시도 횟수와 무관하게 즉시 `FAILED` 확정.

    `PERMANENT_CODES` 는 요청 오류라 재전송해도 같은 응답이 옴. 5xx 로 취급하면
    재시도 한계까지 같은 요청을 반복하고, `Transient` 로 취급하면 시도가 늘지 않아
    무한 반복하기 때문.
    """


class ContractViolation(Permanent):
    """계약 위반. 단계 표가 틀렸거나 응답이 계약과 다름. 재시도해도 결과 동일."""


@dataclass(frozen=True, slots=True)
class HealthReport:
    """`GET /health` 응답 (`contracts/interface.md` §2.1).

    - 200 은 기동 상태이며 작업 요청 수신 가능이라는 뜻
    - `runs` 는 계약에 없는 선택 필드. 있으면 단계 표와 대조하고, 없으면 대조 생략
    """

    component: str = ""
    component_version: str = ""
    #: 컴포넌트가 여는 모듈 이름 목록. 빈 튜플은 알 수 없음을 뜻함.
    runs: tuple[str, ...] = ()
    #: 계약 밖 필드(`queue_depth` 등)를 그대로 보관.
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
        """모듈 개방 여부. `runs` 가 비어 있으면 판단 불가라 `None`."""
        if not self.runs:
            return None
        return run in self.runs


class ComponentClient:
    """컴포넌트 1개에 대한 HTTP 클라이언트.

    호출 측이 정하는 것은 입출력 스키마와 응답에 버전을 실을 의무뿐. 내부 구현은 무관.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        # `transport` 는 테스트용 주입 지점. 컴포넌트 이미지와 네트워크 없이
        # 429 처리와 응답 해석을 검사하기 위함.
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ComponentClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ── health ───────────────────────────────────────────────────────

    def health(self) -> HealthReport:
        """`GET /health` 결과. 작업 요청 전에 호출.

        200 이 아니면 `ComponentUnreachable`(`Transient`). 해당 배치는 선점만 해제하고
        다음 주기로 넘어감. `bool` 대신 예외인 이유는 호출부가 실패를 무시하고
        진행하지 못하게 하기 위함.

        Raises:
            ComponentUnreachable: 연결 실패 또는 200 이외의 응답.
        """
        try:
            response = self._client.get("/health")
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"health 에 안 닿음: {exc}") from exc

        if response.status_code != 200:
            raise ComponentUnreachable(f"health 가 {response.status_code} — 지금은 받을 수 없다")
        return HealthReport.from_payload(response.json() if response.content else {})

    # ── 작업 전송 ─────────────────────────────────────────────────────

    def execute(self, request: ExecuteRequest, *, run: str = "main") -> ExecuteAccepted:
        """`POST [/v1]/{run}/execute` 전송과 202 접수 확인.

        HTTP 응답은 접수 확인뿐이라 즉시 반환됨. 실제 처리(1분~1시간)는 기다리지 않고,
        완료는 컨테이너가 `callback_url` 로 통지.

        - 호출 전에 run 행이 커밋돼 있어야 함. 빨리 끝나는 작업은 콜백이 이 함수의
          반환보다 먼저 도착하기 때문
        - `/v1/...` 이 404 면 버전 없는 경로로 1회 재호출. 둘 다 404 일 때만 모듈 부재로 판정

        Args:
            request: 요청 본문.
            run: 모듈 이름. 경로의 `{run}` 자리.

        Raises:
            Overloaded: 429.
            ComponentUnreachable: 연결 실패 또는 503.
            ContractViolation: 두 경로 모두 404, 202 이외의 2xx, 또는 `accepted: false`.
            Permanent: `PERMANENT_CODES` 의 나머지 코드.
            httpx.HTTPStatusError: 그 밖의 2xx 외 응답(주로 5xx).
        """
        payload = request.as_payload()
        path, response = self._post(EXECUTE.format(run=run.strip("/")), payload)
        if response.status_code == 404:
            path, response = self._post(UNVERSIONED_EXECUTE.format(run=run.strip("/")), payload)

        if response.status_code == 429:
            raise Overloaded(_retry_after(response))
        if response.status_code == 503:
            # 기동 상태이나 큐가 가득 참 (`contracts/interface.md` §2.1). 429 와 같은 일시 불가.
            raise ComponentUnreachable("503 — 떠 있으나 지금은 받을 수 없다")
        if response.status_code == 404:
            # 두 경로 모두 404. 단계 표(`stages/table.py`)가 컴포넌트에 없는 모듈을 가리킴.
            raise ContractViolation(
                f"{path} 가 404 — 컴포넌트가 «{run}» 모듈을 열지 않는다. "
                "stages/table.py 의 Stage.run 을 확인한다"
            )
        if response.status_code in PERMANENT_CODES:
            raise Permanent(
                f"{path} 가 {response.status_code} — 요청이 틀렸다. "
                f"재시도해도 같다: {response.text[:200]}"
            )
        # 남은 오류는 주로 5xx. 일반 실패로 처리해 시도를 늘리며 재시도.
        response.raise_for_status()

        # 200 은 처리를 기다렸다는 뜻이라 계약 위반. 허용하면 그 컴포넌트가 실행 슬롯을 점유.
        if response.status_code != 202:
            raise ContractViolation(
                f"202 가 아니라 {response.status_code} — "
                f"{path} 는 «받았다»만 답한다 (contracts/interface.md §2.2)"
            )

        accepted = ExecuteAccepted.from_payload(response.json() if response.content else {})
        if not accepted.accepted:
            # 접수 여부가 모호함. `RUNNING` 으로 올리면 그 run 은 타임아웃까지 방치되기 때문.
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
    """이번 런의 전송 가능 건수.

    `orc_run` 의 `RUNNING` 행 수를 컴포넌트의 처리 중 작업 수로 간주해 컴포넌트에 묻지 않음.
    컴포넌트가 이 오케스트레이터 전용일 때만 맞는 계산. 다른 기관과 이미지를 공유하면
    용량 조회가 필요하나 방식은 미정. 그때까지의 안전망은 컴포넌트의 429.

    Args:
        limit: 컴포넌트 동시 처리 한도.
        in_flight: 그 컴포넌트에서 `RUNNING` 인 run 수.
        chunk_size: 한 런의 전송 상한.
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
