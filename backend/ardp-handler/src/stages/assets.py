"""에셋 계층. 단계 완료를 실체화 재료로 만들고, 끊긴 단계를 다시 염. 엔진을 모름.

전송은 센서, 결과 반영과 다음 run 생성은 콜백이 담당 (`external.py`). 이 모듈은 그 위의
두 기능만 제공.

    poll(cursor)            새로 끝난 단계 조회. 실체화 이벤트와 파티션 등록의 재료
    resume_stage(단계, job)  끊긴 단계를 다시 염. 백필이 호출하며 완료를 기다리지 않음

── 에셋 단위 ──────────────────────────────────────────────────────
에셋 하나 = Job 파티션 × 단계의 결과 집합. 파일별 에셋은 만들지 않음. 파티션이 100만
단위로 늘기 때문. 파일별 run 은 계보 API(`/runs/{run_id}/lineage`)가 제공.

    ardp / 1_ardp_connector                  ← Stage(1)  main
    ardp / 2_ardp_extractor                  ← Stage(2)  main
    ardp / 3_ardp_domain_context_semantic     ← Stage(3)  semantic_analysis
    ardp / 4_ardp_domain_context_relation     ← Stage(4)  relation_analysis
    ardp / 5_ardp_packager                   ← Stage(5)  bundling
    ardp / 6_ardp_packager                   ← Stage(6)  publishing

키가 `{순번}_{컴포넌트}` 인 이유는 엔진 그래프와 목록이 마지막 세그먼트를 라벨로 쓰기
때문. `main` 이 넷이면 컴포넌트 구분 불가, 순번이 없으면 목록이 알파벳순으로 흩어짐. 패키저는
두 번 나오므로 순번으로 구분. 에셋 키는 저장된 실체화 이력의 식별자라 컨테이너가 통합되어도
카탈로그 이름 유지. 모듈 이름은 실체화 메타데이터(`module_nm`)에 기록.

── 재개 ───────────────────────────────────────────────────────────
`resume_stage` 의 동작은 셋 중 하나.

    단계가 전부 성공        → 실체화 재료 반환 (배선이 이벤트로 기록)
    FAILED run 있음        → 새 시도 행과 새 재시도 예산 (`retry_failed`). 대기열에만 올림
    앞 단계는 끝났는데 이 단계 run 없음 → 콜백과 같은 방식으로 run 생성 (`open_next`)

두 번째 · 세 번째는 run 을 열기만 하고 전송하지 않음. 전송은 dispatch 센서, 완료 기록은
`poll` 을 부르는 센서 담당. 백필 런이 초 단위로 끝나 실행 슬롯을 점유하지 않기 위함
(CLAUDE.md 3장).

성공한 결과는 재계산하지 않음. 재계산은 새 Job 으로 처리. `run_id` 에 코드 버전이 없어 같은
자리에 덮어쓰게 되고, 어느 결과가 어느 코드에서 나왔는지 추적 불가하기 때문.

── 버전 ───────────────────────────────────────────────────────────
실체화 한 건마다 `Versions` 를 함께 반환 (엔진의 code_version · data_version 으로 변환).

    code      결과를 낸 컴포넌트 버전. 콜백이 보낸 값이며 에셋 함수의 코드 버전이 아님.
              콜백에 없으면 None
    data      결과 집합의 지문. 성공한 시도(run_id · attempt_seq · 컴포넌트 버전)의 sha256.
              파일은 읽지 않음. 재시도가 새 행(`orc_run` PK)이라 행만으로 재생성 여부 판별 가능
    upstream  앞 단계의 같은 지문. 이 결과의 입력 버전

산출물 파일은 같은 자리에 덮어써 버전이 없음. 이 값은 기록의 버전이며 데이터 복원 장치가
아님. 엔진은 이 값으로 앞 단계가 다시 끝났는데 뒤 단계가 옛 입력 기반인 상태를 표시 가능.
단, `code` 가 None 이면 엔진이 provenance 를 만들지 않음. 콜백의 `component_version` 필요.

DB 연결 · 커서가 스레드 안전하지 않으므로 스레드풀에서 호출 불가.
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
from ..state import JobStatus, Run, RunStatus
from . import external
from .table import PIPELINE, Stage, stage_of

#: 실체화 이벤트 하나에 싣는 산출물 주소의 상한. 10만 건 Job 의 URI 전부를 실으면 엔진
#: 저장소가 과부하되기 때문. 전체 목록은 `/jobs/{job_id}/runs` 가 제공.
SAMPLE = 20

#: 센서 한 주기의 조회 상한. 나머지는 커서 위치부터 다음 주기에 조회.
BATCH = 200


@dataclass(frozen=True, slots=True)
class StageDone:
    """전부 성공으로 끝난 단계 하나. 실체화 한 건의 재료."""

    job_id: int
    component_nm: str
    module_nm: str
    runs: int
    output_uris: tuple[str, ...]
    versions: tuple[str, ...]
    done_at: datetime
    #: 성공한 시도 `(run_id, attempt_seq, component_version)`. 결과 집합 지문의 재료.
    attempts: tuple[tuple[str, int, str | None], ...] = ()


#: 성공한 시도 하나 `(run_id, attempt_seq, component_version)`.
Attempt = tuple[str, int, str | None]


@dataclass(frozen=True, slots=True)
class Versions:
    """실체화 한 건의 버전. 엔진 용어(code_version · data_version)로의 변환은 배선 담당."""

    #: 결과를 낸 컴포넌트 버전. 여럿이면 정렬해 `+` 로 연결. 콜백에 없으면 None.
    code: str | None
    #: 결과 집합의 지문 (`data_version()`).
    data: str
    #: 앞 단계의 지문 `(component_nm, module_nm, data)`. 1단계는 빈 값.
    upstream: tuple[tuple[str, str, str], ...]


@dataclass(frozen=True, slots=True)
class Record:
    """실체화 한 건. 배선이 그대로 이벤트로 변환. `metadata` 는 포인터, `versions` 는 지문."""

    done: StageDone
    metadata: dict[str, Any]
    versions: Versions


@dataclass(frozen=True, slots=True)
class Poll:
    """한 주기의 조회 결과. `jobs` 는 파티션으로 등록할 Job, `stages` 는 기록할 실체화."""

    jobs: tuple[int, ...]
    stages: tuple[Record, ...]
    cursor: str


def asset_key(component_nm: str, module_nm: str) -> list[str]:
    """에셋 키. 예: `["ardp", "1_ardp_connector"]`.

    순번은 `Stage.sequence_no`. 하이픈은 키에 사용 불가라 밑줄로 변환.
    """
    stage = stage_of(component_nm, module_nm)
    if stage is None:
        raise ValueError(f"표에 없는 단계: {component_nm}/{module_nm}")
    return ["ardp", f"{stage.sequence_no}_{component_nm.replace('-', '_')}"]


# ── ① 무엇이 새로 끝났나 ───────────────────────────────────────────


def poll(cursor: str | None) -> Poll:
    """마지막 커서 이후에 시작된 Job 과 끝난 단계.

    커서는 JSON. `jobs`(마지막으로 본 Job 상태 변경 시각) · `stages`(마지막으로 본 단계 완료
    시각) · `keys`(그 시각에 끝난 단계). 같은 시각의 단계가 주기 상한에서 잘리면 다음 주기가
    `>=` 로 다시 조회하고 `keys` 로 이미 기록한 것을 제외. 시각은 모두 DB 기준이며 프로세스
    시계는 미사용.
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
            # 사슬 밖 단계(판 스냅샷 · 제안 가져오기)는 에셋이 없어 기록 없이 커서만 전진.
            if _stage_in_table(r["component_nm"], r["module_nm"]) in PIPELINE
            and not (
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
        return {}  # 옛 형식의 커서. 처음부터 다시 조회. 중복 기록은 무해
    return loaded if isinstance(loaded, dict) else {}


def metadata_of(done: StageDone, settings: OrchestratorSettings | None = None) -> dict[str, Any]:
    """실체화 이벤트의 메타데이터. 산출물 내용 없이 주소 등 포인터만 기록."""
    base = (settings or OrchestratorSettings()).handler_callback_url.rstrip("/")
    return {
        "job_id": done.job_id,
        "component_nm": done.component_nm,
        "module_nm": done.module_nm,
        "completed_runs": done.runs,
        # 단계가 run 하나(배리어)면 그 산출물이 곧 이 에셋의 위치.
        "output_uri": done.output_uris[0] if done.runs == 1 and done.output_uris else None,
        "output_uris_sample": list(done.output_uris[:SAMPLE]),
        "output_uris_truncated": len(done.output_uris) > SAMPLE,
        "component_versions": list(done.versions),
        "completed_at": done.done_at.isoformat(),
        "runs_url": f"{base}/jobs/{done.job_id}/runs?component_nm={done.component_nm}",
        "lineage_url": f"{base}/jobs/{done.job_id}/lineage",
    }


def code_version(versions: Sequence[str]) -> str | None:
    """콜백이 보낸 컴포넌트 버전. 여러 버전이면 중복 제거 · 정렬 후 `+` 로 연결."""
    return "+".join(sorted(set(versions))) or None


def data_version(attempts: Sequence[Attempt]) -> str:
    """성공한 시도 집합의 지문. 순서와 무관하며 시도가 하나라도 바뀌면 값이 달라짐."""
    lines = sorted(f"{run_id}:{seq}:{version or ''}" for run_id, seq, version in attempts)
    return sha256("\n".join(lines).encode("utf-8")).hexdigest()


def versions_of(done: StageDone, upstream: Sequence[Attempt] = ()) -> Versions:
    """실체화 한 건의 버전. `upstream` 은 앞 단계의 성공한 시도이며 1단계는 빈 값."""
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
    """실체화 한 건. 포인터(`metadata_of`)와 지문(`versions_of`)의 묶음."""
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
    """앞 단계의 성공한 시도. 이 단계 입력의 지문 재료. 1단계는 빈 값."""
    if stage == PIPELINE[0]:
        return ()
    previous = PIPELINE[PIPELINE.index(stage) - 1]
    module = external._module_of(repo, previous)
    return _attempts_of(repo.completed_runs_in_stage(job_id, module.module_id))


# ── ② 끊긴 단계 재개 (백필) ─────────────────────────────────────────


def resume_stage(
    component_nm: str, module_nm: str, *, job_id: int, backfill_engine_run_id: str
) -> list[Record]:
    """단계 하나의 재개. 전부 성공이면 실체화 재료 1건, 아니면 run 을 열고 빈 목록 반환.

    목록 반환은 배선이 분기 없이 `yield from` 으로 전달하기 위함. 빈 목록은 이번 런에서
    실체화 없음을 뜻하며 엔진은 실패가 아니라 건너뜀으로 기록. 연 run 이 끝나면 `poll` 을
    부르는 센서가 기록.

    Raises:
        ValueError: 모르는 Job 이거나 `DRAFT` · `CANCELED` Job.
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

        # 재개 본체는 재실행 API(설계 0003 §5.4)와 같은 `external.reopen_stage`. 차이는 엔진
        # 실행 ID 전달과 완료 시 실체화 재료 반환뿐.
        external.reopen_stage(
            repo, settings, job_id, stage, backfill_engine_run_id=backfill_engine_run_id
        )
        repo.commit()
    return []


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
