"""③⑤ 제출 · ④⑥ 폴링 — 외주가 담당하는 두 단계.

추출과 분석은 «같은 모양»이다. 다른 것은 주소 · 입력 컬럼 · 출력 컬럼뿐이라
표 하나로 접었다. 네 벌을 따로 쓰면 그중 하나만 429 를 잘못 다루게 되고,
그 하나는 「가끔 파일이 실패한다」로만 드러난다.

세 가지가 여기서 지켜진다.

  · **제출 요청의 응답(작업번호)은 기다리지만, 실제 처리 완료는 기다리지
    않는다.** 처리 소요시간이 1분~1시간이라 그것까지 기다리면 슬롯을 점유한다
  · **전이는 폴링과 콜백(결과 포함) 둘 다 할 수 있다** — 대신 `WHERE status =
    제출 상태` 조건부 UPDATE 로 서로 겹치지 않는다. 먼저 반영되는 쪽만 실제로
    전이하고 나머지는 조용히 무시된다. 콜백에 결과가 없으면(신호뿐이면)
    전이 없이 `*_callback_at` 만 찍어 다음 폴링 우선순위를 앞당긴다
  · **429 는 실패가 아니다.** `Overloaded` 는 러너가 선점만 놓고 넘어간다
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from .. import uri as uri_rules
from ..adapters.outsourced import JobState, OutsourcedComponent, budget
from ..settings import PipelineSettings
from ..state import STAGE_BY_NAME, EventStatus, FileEvent, PipelineFile, StageResult
from .context import Context
from .runner import Outcome, in_threads, run_stage


class ExternalFailed(RuntimeError):
    """외주가 실패로 응답했다. 우리 쪽 버그와 구분해서 남긴다."""


class ExternalTimeout(RuntimeError):
    """제출 후 한도를 넘겼다. 응답이 영영 안 와도 영구 정지는 없다."""


@dataclass(frozen=True, slots=True)
class Component:
    """외주 하나. 두 단계(제출·폴링)가 이 표를 공유한다."""

    name: str
    input_field: str
    output_field: str
    bucket: Callable[[PipelineSettings], str]
    build_output: Callable[[str, int, int, str], str]

    @property
    def submit_stage(self) -> str:
        return f"{self.name}_submit"

    @property
    def poll_stage(self) -> str:
        return f"{self.name}_poll"

    @property
    def job_ref_field(self) -> str:
        return f"{self.name}_job_ref"

    @property
    def submitted_field(self) -> str:
        return f"{self.name}_submitted_at"

    @property
    def polled_field(self) -> str:
        return f"{self.name}_polled_at"


COMPONENTS: dict[str, Component] = {
    "extract": Component(
        name="extract",
        input_field="raw_uri",
        output_field="extract_uri",
        bucket=lambda s: s.bucket,
        build_output=uri_rules.extract_uri,
    ),
    "analyze": Component(
        name="analyze",
        input_field="extract_uri",
        output_field="analyze_uri",
        bucket=lambda s: s.bucket,
        build_output=uri_rules.analyze_uri,
    ),
}


# ── 제출 ─────────────────────────────────────────────────────────────


def submit(ctx: Context, *, component: str, limit: int | None = None) -> StageResult:
    """외주에 맡기고 **처리 완료는 기다리지 않는다**(작업번호 응답은 받는다).

    보내도 되는 건수는 우리가 센다 — `*_SUBMITTED` 상태의 개수가 곧 「외주가 물고
    있는 작업 수」이므로 외주에 물어볼 필요가 없다.
    이 계산은 **외주가 우리 전용일 때만** 맞다 — 다른 기관도 같은 이미지를
    쓴다면 별도 용량 조회가 필요한데, 아직 정해지지 않았다.
    """
    spec = COMPONENTS[component]
    stage = STAGE_BY_NAME[spec.submit_stage]

    #: 둘 다 «모르면 멈춘다». 기본값을 넣어 두면 협의가 끝난 것처럼 보인다.
    ceiling = ctx.settings.budget_for(component)
    url = ctx.settings.url_for(component)

    in_flight = ctx.repo.in_flight(
        component=component, timeout_minutes=ctx.settings.external_timeout_minutes
    )
    allowance = budget(
        limit=ceiling,
        in_flight=in_flight,
        chunk_size=limit if limit is not None else ctx.settings.chunk_size,
    )
    if allowance == 0:
        return StageResult(
            stage=stage.name,
            note=f"in-flight 예산 소진 ({in_flight}/{ceiling}) — 다음 주기",
        )

    bucket = spec.bucket(ctx.settings)

    with OutsourcedComponent(url) as client:

        def send(file: PipelineFile) -> Outcome:
            """**DB 를 건드리지 않는다.** httpx.Client 는 스레드 안전하다."""
            source = getattr(file, spec.input_field)
            if not source:
                raise ExternalFailed(f"{spec.input_field} 가 비었다 — 앞 단계가 채우지 않았다")

            target = spec.build_output(
                bucket, file.job_id, file.file_id, uri_rules.filename_of(file.source_uri)
            )
            job_ref = client.submit(input_uri=source, output_uri=uri_rules.output_prefix(target))
            return Outcome(
                fields={
                    spec.job_ref_field: job_ref,
                    spec.submitted_field: datetime.now(UTC),
                },
                #: 단계가 «시작»됐을 뿐 끝나지 않았다. SUCCEEDED 는 폴링이 남긴다.
                event_status=EventStatus.STARTED,
                input_uri=[source],
                external_job_ref=job_ref,
            )

        return run_stage(
            stage,
            ctx.repo,
            lambda batch: in_threads(send, batch, threads=ctx.settings.worker_threads),
            run_ref=ctx.run_ref,
            chunk_size=ctx.settings.chunk_size,
            stale_claim_minutes=ctx.settings.stale_claim_minutes,
            max_attempt_count=ctx.settings.max_attempt_count,
            limit=allowance,
        )


# ── 폴링 ─────────────────────────────────────────────────────────────


def poll(ctx: Context, *, component: str, limit: int | None = None) -> StageResult:
    """완료를 확인해 전이시킨다. **조회는 벌크로 한 번.**

    건당 조회는 규모를 못 버틴다 — 10만 건 × 2분 주기면 초당 800 요청이다.

    콜백이 안 온 건도 백오프가 지나면 집어오므로, 콜백이 유실돼도 타임아웃
    판정을 받고 정리된다. **영구 정지는 없다.**
    """
    spec = COMPONENTS[component]
    stage = STAGE_BY_NAME[spec.poll_stage]
    size = limit if limit is not None else ctx.settings.chunk_size

    expired = _expire(ctx, spec, stage_name=stage.name, limit=size)

    candidates = ctx.repo.poll_candidates(
        component=component,
        limit=size,
        backoff_minutes=ctx.settings.poll_min_interval_minutes,
    )
    if not candidates:
        return expired

    url = ctx.settings.url_for(component)
    now = datetime.now(UTC)

    with OutsourcedComponent(url) as client:
        #: 500건을 한 번에 묻는다. 여기서 「아직 running」인 건은 그대로 둔다.
        answers = client.poll([getattr(f, spec.job_ref_field) for f in candidates])

        def resolve(file: PipelineFile) -> Outcome:
            answer = answers.get(getattr(file, spec.job_ref_field))

            #: 응답에 없거나 아직 도는 중 — 전이하지 않고 백오프만 갱신한다.
            if answer is None or answer.state is JobState.RUNNING:
                return Outcome(fields={spec.polled_field: now}, hold=True)

            if answer.state is JobState.FAILED:
                raise ExternalFailed(answer.error or "외주가 실패로 응답했다")

            if not answer.output_uri:
                raise ExternalFailed(
                    "성공했다면서 산출물 위치가 없다 — 계보를 쓸 수 없으므로 받지 않는다"
                )

            return Outcome(
                fields={spec.output_field: answer.output_uri, spec.polled_field: now},
                input_uri=[getattr(file, spec.input_field)],
                output_uri=[answer.output_uri],
                external_job_ref=answer.job_ref,
                #: 버전 값을 안 실어 주는 이미지는 받지 않는다 — 그것이 없으면
                #: 계보가 「기록」이 아니라 「사후 추정」이 된다.
                component_version=answer.component_version,
            )

        result = run_stage(
            stage,
            ctx.repo,
            #: 벌크 조회가 이미 끝났다. 여기서 남은 일은 DB 반영뿐이라 스레드가 필요 없다.
            lambda batch: ((f, _safely(resolve, f)) for f in batch),
            run_ref=ctx.run_ref,
            chunk_size=size,
            stale_claim_minutes=ctx.settings.stale_claim_minutes,
            max_attempt_count=ctx.settings.max_attempt_count,
            batch=candidates,
        )

    result.claimed += expired.claimed
    result.failed += expired.failed
    return result


# ── 콜백(결과 포함) ──────────────────────────────────────────────────


def resolve_callback(
    ctx: Context,
    *,
    component: str,
    job_ref: str,
    output_uri: str,
    component_version: str | None = None,
) -> PipelineFile | None:
    """콜백이 결과(산출물 위치)를 싣고 왔을 때 부른다 — **폴링을 기다리지 않고
    그 자리에서 바로 전이한다.**

    콜백 payload 에 산출물 위치가 없으면(진행 신호뿐이면) 이걸 부르지 말고
    `repo.note_callback()` 을 쓴다 — 결과 없이 전이할 수는 없다.

    `repo.resolve_callback()` 이 조건부 UPDATE 로 멱등성을 보장하므로, 폴링이
    같은 파일을 먼저 처리했거나 콜백이 중복 도착해도 안전하다 — 둘 중 먼저
    반영되는 쪽만 실제로 전이하고, 나머지는 `None` 을 돌려받는다.
    """
    spec = COMPONENTS[component]
    file = ctx.repo.resolve_callback(component=component, job_ref=job_ref, output_uri=output_uri)
    if file is None:
        return None

    step = STAGE_BY_NAME[spec.poll_stage].step
    ctx.repo.record(
        FileEvent(
            file_id=file.file_id,
            step=step,
            status=EventStatus.SUCCEEDED,
            input_uri=[getattr(file, spec.input_field)],
            output_uri=[output_uri],
            external_job_ref=job_ref,
            #: 버전 값을 안 실어 주는 이미지는 받지 않는다 — 그것이 없으면
            #: 계보가 「기록」이 아니라 「사후 추정」이 된다.
            component_version=component_version,
        )
    )
    ctx.repo.commit()
    return file


def _expire(ctx: Context, spec: Component, *, stage_name: str, limit: int) -> StageResult:
    """한도를 넘긴 제출을 실패로 정리한다.

    이것이 없으면 외주가 응답하지 않는 건이 in-flight 예산을 영원히 잡고,
    그러면 새 제출이 못 나가면서 파이프라인 전체가 조용히 선다.
    """
    stale = ctx.repo.expired_submissions(
        component=spec.name,
        timeout_minutes=ctx.settings.external_timeout_minutes,
        limit=limit,
    )
    if not stale:
        return StageResult(stage=stage_name)

    minutes = ctx.settings.external_timeout_minutes

    def timeout(file: PipelineFile) -> Outcome:
        raise ExternalTimeout(
            f"외주 작업 {getattr(file, spec.job_ref_field)} 가 {minutes}분을 초과했다"
        )

    return run_stage(
        STAGE_BY_NAME[stage_name],
        ctx.repo,
        lambda batch: ((f, _safely(timeout, f)) for f in batch),
        run_ref=ctx.run_ref,
        chunk_size=limit,
        stale_claim_minutes=ctx.settings.stale_claim_minutes,
        max_attempt_count=ctx.settings.max_attempt_count,
        batch=stale,
    )


def _safely(fn: Callable[[PipelineFile], Outcome], file: PipelineFile) -> Outcome | Exception:
    try:
        return fn(file)
    except Exception as exc:  # noqa: BLE001 — 값으로 돌려주는 것이 의도다
        return exc


__all__ = [
    "COMPONENTS",
    "Component",
    "ExternalFailed",
    "ExternalTimeout",
    "poll",
    "resolve_callback",
    "submit",
]
