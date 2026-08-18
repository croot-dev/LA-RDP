"""외주 컴포넌트 연동.

세 가지가 여기서 결정된다.

  ① **폴링과 콜백(결과 포함) 둘 다 전이할 수 있다.** 조건부 UPDATE(`WHERE
     status = 제출 상태`)로 서로 안 겹치게 막는다 — 먼저 반영되는 쪽만
     실제로 전이한다. 콜백에 결과가 없으면 전이 없이 `*_callback_at` 만
     찍는다.
  ② **조회는 벌크, 제출은 건당.** 건당 조회는 규모를 못 버틴다
     (10만 건 × 2분 주기 = 초당 800 요청). 반대로 «제출이 조회보다 비싸다».
  ③ **429 는 실패가 아니다.** 정상적인 백프레셔를 평범한 에러로 다루면
     `attempt_count` 가 올라가고 3회 만에 FAILED 로 격리된다 — 외주가
     잠깐 바빴을 뿐인데.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

import httpx


class Overloaded(RuntimeError):
    """외주가 지금 못 받는다 (429). **재시도 횟수를 올리지 않는다.**

    **«안전망».** 주 장치는 우리가 세는 in-flight 예산이고, 이것은
    그 계산이 틀렸을 때를 위한 것이다.
    """

    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__("외주가 과부하 상태다 — 다음 주기에 다시 제출한다")
        self.retry_after = retry_after


class ComponentUnreachable(RuntimeError):
    """주소는 있는데 닿지 않는다. 「제출됐다」로 넘어가지 않는다."""


class JobState(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class PollResult:
    job_ref: str
    state: JobState
    output_uri: str | None = None
    component_version: str | None = None
    error: str | None = None


class OutsourcedComponent:
    """외주 이미지 하나에 대한 통로. 내부 구현은 우리가 모른다.

    우리가 정하는 것은 입력/출력 스키마와 «버전 값을 응답에 실을 의무»뿐이다.
    그 값이 없으면 계보가 「기록」이 아니라 「사후 추정」이 된다.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        #: `transport` 는 테스트가 «네트워크 없이» 규약을 확인하기 위한 자리다.
        #: 외주 이미지가 없어도 429 처리와 응답 해석은 검사할 수 있어야 한다.
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> OutsourcedComponent:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ── 제출 ─────────────────────────────────────────────────────────

    def submit(self, *, input_uri: str, output_uri: str) -> str:
        """`POST /jobs` → 외주가 발급한 작업번호.

        **이 HTTP 요청 자체는 기다린다** — 응답은 빠르다(작업번호만 받는다).
        **기다리지 않는 것은 실제 추출·분석이 끝나는 것이다.** 그 소요시간이
        1분~1시간이고 예측 불가라서, 여기서 끝날 때까지 붙잡고 있으면 런이
        실행 슬롯을 그만큼 점유한다. 완료 여부는 `poll()` 이 나중에 따로
        확인한다.

        산출물 위치는 우리가 결정론적으로 정해 넘긴다 (`job/{job_id}/{stage}/{file_id}/{filename}`).
        중복 제출이 생겨도 같은 자리에 같은 결과가 쓰이므로 스토리지에
        쓰레기가 남지 않고, 그래서 외주에 멱등키를 요구하지 않는다.
        """
        try:
            response = self._client.post(
                "/jobs", json={"input_uri": input_uri, "output_uri": output_uri}
            )
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"제출이 닿지 않았다: {exc}") from exc

        if response.status_code == 429:
            raise Overloaded(_retry_after(response))
        response.raise_for_status()

        payload = response.json()
        job_ref = payload.get("job_id") or payload.get("job_ref")
        if not job_ref:
            raise ComponentUnreachable(
                f"응답에 작업번호가 없다: {payload!r} — 그것이 없으면 폴링할 수 없다"
            )
        return str(job_ref)

    # ── 조회 ─────────────────────────────────────────────────────────

    def poll(self, job_refs: list[str]) -> dict[str, PollResult]:
        """`POST /jobs/status` — **한 번에 500건.** 건당 조회는 규모를 못 버틴다."""
        if not job_refs:
            return {}
        try:
            response = self._client.post("/jobs/status", json={"job_ids": job_refs})
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"상태 조회가 닿지 않았다: {exc}") from exc

        if response.status_code == 429:
            raise Overloaded(_retry_after(response))
        response.raise_for_status()

        out: dict[str, PollResult] = {}
        for item in response.json().get("jobs", []):
            ref = str(item.get("job_id") or item.get("job_ref") or "")
            if not ref:
                continue
            out[ref] = PollResult(
                job_ref=ref,
                state=JobState(item.get("state", "running")),
                output_uri=item.get("output_uri"),
                component_version=item.get("component_version"),
                error=item.get("error"),
            )
        return out

    def health(self) -> bool:
        try:
            return self._client.get("/health").status_code == 200
        except httpx.HTTPError:
            return False


def _retry_after(response: httpx.Response) -> float | None:
    raw = response.headers.get("Retry-After")
    try:
        return float(raw) if raw else None
    except ValueError:
        return None


# ── in-flight 예산 ───────────────────────────────────────────────────


def budget(*, limit: int, in_flight: int, chunk_size: int) -> int:
    """이번 런이 제출해도 되는 건수.

    `EXTRACT_SUBMITTED` 상태의 개수가 곧 「외주가 물고 있는 작업 수」다 —
    외주에 물어볼 필요가 없다. 다만 **외주가 우리 전용일 때만** 맞는 계산이고,
    다른 기관도 같은 이미지를 쓴다면 `GET /capacity` 가 필요한데, 아직
    정해지지 않았다.
    """
    return max(0, min(chunk_size, limit - in_flight))


__all__ = [
    "ComponentUnreachable",
    "JobState",
    "OutsourcedComponent",
    "Overloaded",
    "PollResult",
    "budget",
]
