"""에셋 층 — 「단계가 끝났다」를 기록하고, 끊긴 자리를 다시 연다. **엔진을 모른다.**

실행은 지금처럼 센서가 보내고 콜백이 정산하며 다음 run 을 연다 (`external.py`).
이 파일은 그 «위»에 얹는 두 가지다.

    poll(cursor)            무엇이 새로 끝났나 — 실체화 이벤트와 파티션 등록의 재료
    resume_stage(단계, job)  끊긴 자리를 다시 연다 — 백필이 부른다. **기다리지 않는다**

── 에셋의 단위 ────────────────────────────────────────────────────
에셋 하나 = 「Job 파티션 × 단계의 결과 집합」. 파일마다 에셋을 만들지 않는다 —
100만 파티션이 된다. 파일별 run 은 계보 API(`/runs/{run_id}/lineage`)가 답한다.

    ardp / 1_ardp_connector       ← Stage(1)  main
    ardp / 2_ardp_extractor       ← Stage(2)  main
    ardp / 3_ardp_domain_agent    ← Stage(3)  semantic_analysis
    ardp / 4_ardp_domain_agent    ← Stage(4)  relation_extraction
    ardp / 5_ardp_packager        ← Stage(5)  bundling
    ardp / 6_ardp_packager        ← Stage(6)  publishing

이름이 `{순번}_{컴포넌트}` 인 이유 — 엔진의 그래프와 목록은 마지막 세그먼트를 라벨로
쓴다. `main` 이 넷이면 어느 컴포넌트인지 읽히지 않고, 순번이 없으면 목록이 알파벳순으로
흩어진다. 도메인 에이전트와 패키저가 두 번씩 나오므로 순번이 둘을 가른다.
모듈 이름은 실체화 메타데이터(`module_nm`)에 있다.

── 「재개」의 뜻 ─────────────────────────────────────────────────────
`resume_stage` 는 세 가지 중 하나를 한다.

    단계가 전부 성공        → 실체화 재료를 돌려준다 (배선이 이벤트로 기록)
    격리된(FAILED) run 있음 → 새 시도 행 + 새 예산 (`retry_failed`). 대기열에 올려만 둔다
    앞 단계는 끝났는데 이 단계 run 이 없음 → 콜백이 하던 그대로 다음 run 을 연다 (`open_next`)

두 번째·세 번째는 «열어 둘 뿐» 보내지 않는다. 보내는 것은 dispatch 센서, 끝난 것을
기록하는 것은 `poll` 을 부르는 센서다. 그래서 백필 런은 초 단위로 끝나고 실행 슬롯을
안 쥔다 (CLAUDE.md 3장 「보내고 기다리지 않는다」).

**성공한 결과를 다시 계산하지 않는다.** 재계산은 새 Job 이다 — `run_id` 에 코드
버전이 없어 같은 자리에 덮어쓰게 되고, 어느 결과가 어느 코드인지 알 수 없어진다.

── 버전 — 「어느 코드가, 어느 입력에서, 이 결과를 냈나」 ────────────────
실체화 한 건마다 `Versions` 를 같이 낸다 (엔진의 code_version · data_version 이 된다).

    code      결과를 «낸 코드» = 콜백이 실어 온 컴포넌트 버전. 우리 에셋 함수의 코드가
              아니다 — 일은 컨테이너가 했다. 콜백이 안 실었으면 None (지어내지 않는다)
    data      결과 집합의 지문 = 성공한 시도 (run_id · attempt_seq · 컴포넌트 버전) 의 sha256.
              파일을 읽지 않는다 — 시도가 행이고(`orc_run` PK) 재시도가 새 행이므로,
              「무엇이 다시 만들어졌나」는 그 행들이 이미 말한다
    upstream  앞 단계의 같은 지문 — 이 결과가 어느 «입력 버전»에서 나왔나

산출물 파일은 버전이 없다 (같은 자리에 덮어쓴다). 이것은 «기록»의 버전이지 «데이터»의
버전이 아니다 — 옛 파일로 되돌리는 장치는 여기 없다. 엔진은 이 값으로 「앞 단계가 다시
끝났는데 뒤 단계는 옛 입력으로 만든 것이다」를 표시할 수 있다. 단, `code` 가 None 이면
엔진은 계보(provenance)를 만들지 않는다 — 콜백에 `component_version` 을 싣는 것이 조건이다.

⚠️ DB 를 건드림 → 스레드풀에 넣지 말 것.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Any

from ..adapters.transitions import Transitions, connect
from ..settings import OrchestratorSettings
from ..state import JobStatus, Run, RunStatus, RunType
from . import external
from .table import PIPELINE, Stage, stage_of

#: 실체화 이벤트 하나에 싣는 산출물 주소의 상한. 10만 건 Job 의 URI 전부를 이벤트
#: 하나에 넣으면 엔진 저장소가 그것을 삼킨다. 전부는 `/jobs/{job_id}/runs` 가 답한다.
SAMPLE = 20

#: 센서 한 주기가 집는 상한. 밀린 것은 다음 주기가 집는다 — 커서가 그 자리를 기억한다.
BATCH = 200


@dataclass(frozen=True, slots=True)
class StageDone:
    """단계 하나가 «전부» 성공으로 끝났다 — 실체화 한 건의 재료."""

    job_id: int
    component_nm: str
    module_nm: str
    runs: int
    output_uris: tuple[str, ...]
    versions: tuple[str, ...]
    done_at: datetime
    #: 성공한 시도 — `(run_id, attempt_seq, component_version)`. 결과 집합의 지문 재료.
    attempts: tuple[tuple[str, int, str | None], ...] = ()


#: 성공한 시도 하나 — `(run_id, attempt_seq, component_version)`.
Attempt = tuple[str, int, str | None]


@dataclass(frozen=True, slots=True)
class Versions:
    """실체화 한 건의 버전. 엔진 용어(code_version · data_version)로 옮기는 것은 배선의 일."""

    #: 결과를 낸 컴포넌트 버전. 여럿이면 정렬해 `+` 로 잇는다. None = 「콜백이 안 실었다」.
    code: str | None
    #: 결과 집합의 지문 — `data_version()`.
    data: str
    #: 앞 단계의 지문 — `(component_nm, module_nm, data)`. 1단계는 비어 있다.
    upstream: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True, slots=True)
class Record:
    """실체화 한 건 — 배선이 그대로 이벤트로 옮긴다. `metadata` 는 포인터, `versions` 는 지문."""

    done: StageDone
    metadata: dict[str, Any]
    versions: Versions


@dataclass(frozen=True, slots=True)
class Poll:
    """한 주기가 본 것. `jobs` 는 파티션으로 등록할 Job, `stages` 는 기록할 실체화."""

    jobs: tuple[int, ...]
    stages: tuple[Record, ...]
    cursor: str


def asset_key(component_nm: str, module_nm: str) -> list[str]:
    """`["ardp", "1_ardp_connector"]` — 순번은 표(`PIPELINE`)가 준다. 하이픈은 키에 못 들어간다."""
    stage = stage_of(component_nm, module_nm)
    if stage is None:
        raise ValueError(f"표에 없는 단계: {component_nm}/{module_nm}")
    return ["ardp", f"{stage.sequence_no}_{component_nm.replace('-', '_')}"]


# ── ① 무엇이 새로 끝났나 ───────────────────────────────────────────


def poll(cursor: str | None) -> Poll:
    """마지막 커서 이후에 시작된 Job 과 끝난 단계.

    커서는 JSON 이다 — `jobs`(마지막 본 Job 상태 변경 시각) · `stages`(마지막 본
    단계 완료 시각) · `keys`(그 시각에 끝난 단계들). 시각이 같은 단계가 한 주기의
    상한에 걸쳐 잘리면 다음 주기가 `>=` 로 다시 보고, `keys` 가 이미 기록한 것을 거른다.
    시각은 전부 DB 의 것이다 — 우리 시계를 섞지 않는다.
    """
    state = _cursor(cursor)
    settings = OrchestratorSettings()
    seen = {tuple(k) for k in state.get("keys", [])}
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        started = repo.jobs_started_since(state.get("jobs"), limit=BATCH)
        rows = repo.stages_completed_since(state.get("stages"), limit=BATCH)
        fresh = [
            r
            for r in rows
            if not (
                state.get("stages")
                and r["done_at"].isoformat() == state["stages"]
                and (r["job_id"], r["module_id"]) in seen
            )
        ]
        stages = [
            record_of(
                StageDone(
                    job_id=r["job_id"],
                    component_nm=r["component_nm"],
                    module_nm=r["module_nm"],
                    runs=r["runs"],
                    output_uris=tuple(r["output_uris"]),
                    versions=tuple(r["versions"]),
                    done_at=r["done_at"],
                    attempts=tuple(r.get("attempts", ())),
                ),
                settings,
                _upstream_attempts(
                    repo, r["job_id"], _stage_in_table(r["component_nm"], r["module_nm"])
                ),
            )
            for r in fresh
        ]

    new_state = dict(state)
    if started:
        new_state["jobs"] = started[-1][1].isoformat()
    if rows:
        last = rows[-1]["done_at"]
        new_state["stages"] = last.isoformat()
        new_state["keys"] = [[r["job_id"], r["module_id"]] for r in rows if r["done_at"] == last]
    return Poll(
        jobs=tuple(job_id for job_id, _ in started),
        stages=tuple(stages),
        cursor=json.dumps(new_state, sort_keys=True),
    )


def _cursor(raw: str | None) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        loaded = json.loads(raw)
    except ValueError:
        return {}  # 옛 모양의 커서 — 처음부터 다시 본다. 두 번 기록해도 해가 없다
    return loaded if isinstance(loaded, dict) else {}


def metadata_of(done: StageDone, settings: OrchestratorSettings | None = None) -> dict[str, Any]:
    """실체화 이벤트에 싣는 것. **포인터만** — 산출물은 스토리지에 있고 주소만 적는다."""
    base = (settings or OrchestratorSettings()).orchestrator_callback_url.rstrip("/")
    return {
        "job_id": done.job_id,
        "component_nm": done.component_nm,
        "module_nm": done.module_nm,
        "completed_runs": done.runs,
        #: 단계가 run 하나(배리어)면 그 산출물이 곧 이 에셋의 자리다.
        "output_uri": done.output_uris[0] if done.runs == 1 and done.output_uris else None,
        "output_uris_sample": list(done.output_uris[:SAMPLE]),
        "output_uris_truncated": len(done.output_uris) > SAMPLE,
        "component_versions": list(done.versions),
        "completed_at": done.done_at.isoformat(),
        "runs_url": f"{base}/jobs/{done.job_id}/runs?component_nm={done.component_nm}",
        "lineage_url": f"{base}/jobs/{done.job_id}/lineage",
    }


def code_version(versions: Sequence[str]) -> str | None:
    """콜백이 실어 온 컴포넌트 버전. 한 단계를 여러 버전이 처리했으면 전부 — 정렬해 `+`."""
    return "+".join(sorted(set(versions))) or None


def data_version(attempts: Sequence[Attempt]) -> str:
    """성공한 시도 집합의 지문. 순서와 무관하고, 시도가 하나라도 바뀌면 값이 바뀐다."""
    lines = sorted(f"{run_id}:{seq}:{version or ''}" for run_id, seq, version in attempts)
    return sha256("\n".join(lines).encode("utf-8")).hexdigest()


def versions_of(done: StageDone, upstream: Sequence[Attempt] = ()) -> Versions:
    """실체화 한 건의 버전. `upstream` 은 앞 단계의 성공한 시도 — 1단계면 비워 둔다."""
    stage = _stage_in_table(done.component_nm, done.module_nm)
    before = PIPELINE[PIPELINE.index(stage) - 1] if stage != PIPELINE[0] else None
    return Versions(
        code=code_version(done.versions),
        data=data_version(done.attempts),
        upstream=(
            ((before.component_nm, before.module_nm, data_version(upstream)),)
            if before is not None and upstream
            else ()
        ),
    )


def record_of(
    done: StageDone, settings: OrchestratorSettings | None = None, upstream: Sequence[Attempt] = ()
) -> Record:
    """실체화 한 건 — 포인터(`metadata_of`)와 지문(`versions_of`)을 한 벌로."""
    return Record(
        done=done, metadata=metadata_of(done, settings), versions=versions_of(done, upstream)
    )


def _stage_in_table(component_nm: str, module_nm: str) -> Stage:
    stage = stage_of(component_nm, module_nm)
    if stage is None:
        raise ValueError(f"표에 없는 단계: {component_nm}/{module_nm}")
    return stage


def _attempts_of(runs: Sequence[Run]) -> tuple[Attempt, ...]:
    return tuple((r.run_id, r.attempt_seq, r.component_version) for r in runs)


def _upstream_attempts(repo: Transitions, job_id: int, stage: Stage) -> tuple[Attempt, ...]:
    """앞 단계의 성공한 시도 — 이 단계가 «먹은» 입력의 지문 재료. 1단계는 없다."""
    if stage == PIPELINE[0]:
        return ()
    previous = PIPELINE[PIPELINE.index(stage) - 1]
    module = external._module_of(repo, previous)
    return _attempts_of(repo.completed_runs_in_stage(job_id, module.module_id))


# ── ② 끊긴 자리를 다시 연다 — 백필 ─────────────────────────────────


def resume_stage(
    component_nm: str, module_nm: str, *, job_id: int, backfill_engine_run_id: str
) -> list[Record]:
    """단계 하나를 «다시 본다». 끝나 있으면 실체화 재료 1건, 아니면 열어 두고 빈 목록.

    반환이 목록인 이유 — 배선이 `yield from` 으로 그대로 흘려 보내면 분기가 없다.
    빈 목록 = 「이번 런은 아무것도 실체화하지 않는다」이고, 엔진은 그것을 «실패»가
    아니라 «건너뜀»으로 적는다. 끝나면 `poll` 을 부르는 센서가 기록한다.
    """
    stage = _stage_in_table(component_nm, module_nm)
    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        repo = Transitions(conn)
        job = repo.job(job_id)
        if job is None:
            raise ValueError(f"모르는 Job: {job_id}")
        if job.status in (JobStatus.DRAFT, JobStatus.CANCELED):
            raise ValueError(
                f"Job {job_id} 은 {job.status.value} 다 — 시작은 POST /jobs/{job_id}/start,"
                " 취소는 되돌리지 않는다"
            )
        module = external._module_of(repo, stage)
        runs = repo.stage_runs(job_id, module.module_id)

        if runs and all(r.status is RunStatus.COMPLETED for r in runs):
            upstream = _upstream_attempts(repo, job_id, stage)
            return [record_of(_done(job_id, stage, runs), settings, upstream)]

        touched = _open_missing(repo, settings, job_id, stage, runs)
        for run in repo.stage_runs(job_id, module.module_id):
            if run.status is RunStatus.ABORTED:
                raise ValueError(f"{run.run_id} 는 ABORTED 다 — 접은 Job 은 새 Job 으로 돈다")
            touched += repo.retry_failed(
                run,
                retry_budget=settings.max_attempt_count,
                backfill_engine_run_id=backfill_engine_run_id,
            )
        if touched:
            #: 열어 둔 것이 있으면 Job 도 열어야 `settle_job` 이 나중에 닫을 수 있다.
            repo.resume_job(job_id)
        repo.commit()
    return []


def _open_missing(
    repo: Transitions, settings: OrchestratorSettings, job_id: int, stage: Stage, runs: list[Run]
) -> int:
    """앞 단계는 끝났는데 이 단계에 자식이 없는 부모가 있으면 콜백이 하던 그대로 연다.

    1단계는 부모가 없다 — 대상은 등록이 만들었고, 없으면 그 Job 은 대상이 0건이다.
    """
    if stage == PIPELINE[0]:
        return 0
    previous = PIPELINE[PIPELINE.index(stage) - 1]
    parents = repo.completed_runs_in_stage(job_id, external._module_of(repo, previous).module_id)
    if not parents:
        return 0
    if stage.run_type == RunType.N_FILE:
        #: 배리어는 부모 중 하나가 판정을 대표한다 — 나머지는 `ON CONFLICT` 로 접힌다.
        return 0 if runs else int(external.open_next(repo, settings, parents[0]) is not None)
    fed = {r.input_uri for r in runs}
    return sum(
        1
        for parent in parents
        if parent.output_uri not in fed and external.open_next(repo, settings, parent) is not None
    )


def _done(job_id: int, stage: Stage, runs: Sequence[Run]) -> StageDone:
    ordered = sorted(runs, key=lambda r: (r.created_at or datetime.min, r.run_id))
    return StageDone(
        job_id=job_id,
        component_nm=stage.component_nm,
        module_nm=stage.module_nm,
        runs=len(ordered),
        output_uris=tuple(r.output_uri for r in ordered if r.output_uri),
        versions=tuple(sorted({r.component_version for r in ordered if r.component_version})),
        done_at=max(r.completed_at for r in ordered if r.completed_at),
        attempts=_attempts_of(ordered),
    )


__all__ = [
    "BATCH",
    "SAMPLE",
    "Attempt",
    "Poll",
    "Record",
    "StageDone",
    "Versions",
    "asset_key",
    "code_version",
    "data_version",
    "metadata_of",
    "poll",
    "record_of",
    "resume_stage",
    "versions_of",
]
