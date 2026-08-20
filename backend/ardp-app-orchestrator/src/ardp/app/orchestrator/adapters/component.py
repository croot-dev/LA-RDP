"""컴포넌트 호출 — **제출은 건당, 조회는 벌크** (ADR 0012 §2).

`ardp-connector` · `ardp-extractor` · `ardp-domainAgent` · `ardp-packager` 가
전부 같은 표면을 연다 (`contracts/interface.md` §2). 그래서 이 클래스 하나가
넷 모두를 부른다 — 컴포넌트마다 클라이언트를 두면 타임아웃·재시도·백프레셔
처리가 넷으로 갈린다.

── 여기서 정해지는 세 가지 ─────────────────────────────────────────
  ① **조회는 벌크, 제출은 건당.** 건당 조회는 규모를 못 버틴다
     (10만 건 × 2분 주기 = 초당 800 요청). 반대로 «제출이 조회보다 비싸다».
  ② **`Transient` 는 실패가 «아니다».** 429 도, 연결 거부도 그렇다 — 아래.
  ③ **버전 값을 안 실어 주는 응답은 받지 않는다.** 그것이 없으면 계보가
     「기록」이 아니라 「사후 추정」이 된다.

── 오케스트레이터 안에 있어도 되는 이유 ────────────────────────────
`httpx` 만 쓴다. 형제 컴포넌트를 import 하지 않으므로 컴파일되지 않은 이
이미지로 엔진 소스가 새지 않는다 (규칙 7 · `test_09`).
"""

from __future__ import annotations

import httpx
from ardp.app.orchestrator.adapters.protocol import (
    POLL_CHUNK_MAX,
    JobReport,
    JobState,
    JobSubmission,
    JobTicket,
)


class Transient(RuntimeError):
    """**지금은 안 되지만 «고장»은 아니다. 재시도 횟수를 올리지 않는다.**

    ── 이것이 별도 타입인 이유 (ADR 0011) ──────────────────────────
    「연결이 안 된다」와 「연결됐는데 500 을 받았다」는 **다른 사건**이다.
    앞엣것은 「지금 없다」이고 뒤엣것은 「있는데 깨졌다」다.

    무중단 교체는 앞엣것에만 걸려 있다. 컨테이너를 갈아끼우면 새 파드가 뜰
    때까지 짧게 연결이 거부되는데, 그것을 실패로 세면 **컴포넌트가 90초만 안
    떠도** (센서 30초 × 재시도 한계 3회) 그 배치의 파일이 영구 `FAILED` 로
    격리된다. 파일에는 아무 잘못이 없는데도.

    이전에는 `Overloaded`(429) 하나만 이 취급을 받았다. 「외주가 잠깐 바빴을
    뿐」과 「외주가 잠깐 재시작 중일 뿐」은 같은 종류의 사건이므로 형제로 묶는다.
    """


class Overloaded(Transient):
    """429 — 지금 «바쁘다». 정상적인 백프레셔이지 에러가 아니다.

    **«안전망»이다.** 주 장치는 우리가 세는 in-flight 예산이고, 이것은
    그 계산이 틀렸을 때를 위한 것이다.
    """

    def __init__(self, retry_after: float | None = None) -> None:
        super().__init__("컴포넌트가 과부하 상태다 — 다음 주기에 다시 제출한다")
        self.retry_after = retry_after


class ComponentUnreachable(Transient):
    """연결 거부·타임아웃 — 지금 «없다». 교체 중이 여기에 해당한다.

    주소는 있는데 닿지 않는다. 「제출됐다」로 넘어가지 않는다.
    """


class ContractViolation(RuntimeError):
    """컴포넌트가 계약을 어겼다. **`Transient` 가 아니다 — 재시도해도 같다.**"""


class ComponentClient:
    """컴포넌트 하나에 대한 통로. 내부 구현은 우리가 모른다.

    우리가 정하는 것은 입출력 스키마와 «버전 값을 응답에 실을 의무»뿐이다.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        #: `transport` 는 테스트가 «네트워크 없이» 규약을 확인하기 위한 자리다.
        #: 컴포넌트 이미지가 없어도 429 처리와 응답 해석은 검사할 수 있어야 한다.
        self._client = httpx.Client(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> ComponentClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ── 제출 ─────────────────────────────────────────────────────────

    def submit(self, submission: JobSubmission) -> JobTicket:
        """`POST /jobs` → 컴포넌트가 발급한 작업번호.

        **이 HTTP 요청 자체는 기다린다** — 응답이 빠르다(작업번호만 받는다).
        **기다리지 않는 것은 실제 처리가 끝나는 것이다.** 그 소요시간이 1분~1시간이고
        예측 불가라서, 여기서 끝날 때까지 붙잡고 있으면 런이 실행 슬롯을 그만큼
        점유한다. 완료 여부는 `poll()` 이 나중에 따로 확인한다.
        """
        try:
            response = self._client.post(
                "/jobs",
                json={
                    "job_id": submission.job_id,
                    "file_id": submission.file_id,
                    "input_uri": submission.input_uri,
                    "output_uri": submission.output_uri,
                    "parameters": submission.parameters,
                },
            )
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"제출이 닿지 않았다: {exc}") from exc

        if response.status_code == 429:
            raise Overloaded(_retry_after(response))
        #: 4xx·5xx 는 `HTTPStatusError` 다 — `Transient` 가 «아니다».
        #: 「있는데 깨졌다」와 「지금 없다」를 여기서 가른다.
        response.raise_for_status()

        payload = response.json()
        job_ref = payload.get("job_id") or payload.get("job_ref")
        if not job_ref:
            raise ContractViolation(
                f"응답에 작업번호가 없다: {payload!r} — 그것이 없으면 폴링할 수 없다"
            )
        return JobTicket(job_ref=str(job_ref))

    # ── 조회 ─────────────────────────────────────────────────────────

    def poll(self, job_refs: list[str]) -> dict[str, JobReport]:
        """`POST /jobs/status` — **한 번에 500건.** 건당 조회는 규모를 못 버틴다."""
        if not job_refs:
            return {}
        if len(job_refs) > POLL_CHUNK_MAX:
            raise ValueError(f"한 번에 {POLL_CHUNK_MAX} 건까지다 — {len(job_refs)} 건을 물었다")
        try:
            response = self._client.post("/jobs/status", json={"job_ids": job_refs})
        except httpx.HTTPError as exc:
            raise ComponentUnreachable(f"상태 조회가 닿지 않았다: {exc}") from exc

        if response.status_code == 429:
            raise Overloaded(_retry_after(response))
        response.raise_for_status()

        out: dict[str, JobReport] = {}
        for item in response.json().get("jobs", []):
            ref = str(item.get("job_id") or item.get("job_ref") or "")
            if not ref:
                continue
            #: 모르는 상태값은 «모른다»로 다룬다 — 죽지 않는다 (ADR 0011 §2).
            #: 새 상태가 생겨도 아직 안 올라간 우리가 그것 때문에 멈추지 않는다.
            state = JobState.parse(item.get("state")) or JobState.RUNNING
            out[ref] = JobReport(
                job_ref=ref,
                state=state,
                output_uri=item.get("output_uri"),
                component_version=item.get("component_version"),
                model_version=item.get("model_version"),
                prompt_version=item.get("prompt_version"),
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

    `*_SUBMITTED` 상태의 개수가 곧 「컴포넌트가 물고 있는 작업 수」다 —
    컴포넌트에 물어볼 필요가 없다. 다만 **그 컴포넌트가 우리 전용일 때만** 맞는
    계산이고, 다른 기관도 같은 이미지를 쓴다면 용량 조회가 필요한데
    아직 정해지지 않았다.
    """
    return max(0, min(chunk_size, limit - in_flight))


__all__ = [
    "ComponentClient",
    "ComponentUnreachable",
    "ContractViolation",
    "Overloaded",
    "Transient",
    "budget",
]
