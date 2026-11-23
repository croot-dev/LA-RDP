"""파이프라인 표 — `(component_nm, module_nm)` 의 순서열

- `state.py` = 「어떤 상태가 있나」, 이 파일 = 「순서와 담당」
- 단계 신원은 **`(component_nm, module_nm)` 짝**. `ardp-packager` 가 5·6번에
  두 번 나옴 — 컴포넌트 하나가 모듈 둘을 연다
- `sequence_no` 는 표시·정렬용. PK·FK·`run_id` 재료 어디에도 안 씀
- run 이 실제로 가리키는 것은 `module_id`(카탈로그 `ardp.orc_component_module`)다 —
  bigserial 이라 여기 박아 둘 수 없고, `Transitions.module()` 이 이름 짝으로 찾는다
- `component_nm`(경로·계보에 남는 이름)와 `component`(`.env` 조회 키 어간)는 다른 값
- 상태 전이표가 없는 이유: 상태를 갖는 게 run 하나라 단계마다 전이가 동일

── 2026-09-07 — 5단계에서 6단계로 ──────────────────────────────────
`ardp-connector/deliver` 가 사라지고 `ardp-packager/publishing` 이 그 자리를 잇는다 —
팩을 목적지로 보내는 것은 봉인한 쪽의 일이다. 도메인 에이전트는 의미 분석과 관계
추출로, 패키저는 봉인과 발행으로 갈라졌다. 카탈로그 씨앗은 `schema/ddl/008` 이다.

── 2026-10-15 — 도메인 에이전트가 컴포넌트 둘로 ──────────────────────
의미 분석과 관계 분석은 이미지가 따로 온다. 교체 단위는 컨테이너라 각자
컴포넌트가 됐다 — `ardp-domain-context-semantic`(5) · `ardp-domain-context-relation`(6).
관계 추출 모듈 이름도 `relation_analysis` 로 바꿨다. 카탈로그는 `schema/ddl/014` 다.

── 2026-10-20 — 이미지는 하나로 ─────────────────────────────────────
두 모듈을 이미지 하나(`ardp-domain-context`)가 연다. 카탈로그는 둘 그대로 —
`component_id` 가 산출물 경로와 계보에 남기 때문. 컨테이너 이름은 `CONTAINER_OF`.
"""

from __future__ import annotations

from dataclasses import dataclass

from ..state import RunType

#: `component_nm` 으로 쓰이는 값 전부. **kebab-case 로 통일** (`OR-202`).
#:
#: - 값은 컴포넌트 «이름». `CONN` · `EXTR` 같은 축약 코드 아님
#: - 카탈로그(`ardp.orc_component`)의 씨앗과 같은 값이어야 한다 — 갈리면
#:   `Transitions.module()` 이 단계를 못 찾는다
COMPONENT_NAMES: tuple[str, ...] = (
    "ardp-app-api",
    "ardp-handler",
    "ardp-connector",
    "ardp-extractor",
    "ardp-domain-context-semantic",
    "ardp-domain-context-relation",
    "ardp-governance",
    "ardp-packager",
    #: 파이프라인 밖 — 모듈이 없다. 콜백이 아니라 status 조회로 일하는 외주 이미지 (ddl/024)
    "ardp-governance-builder",
)

#: 카탈로그 이름과 다른 컨테이너 이름. 의미 분석 · 관계 분석은 카탈로그에 둘이지만
#: (`component_id` 가 경로 · 계보에 남음) 이미지 하나 `ardp-domain-context` 가 두 모듈을
#: 처리하기 때문(2026-10-20). 여기 없는 컴포넌트는 카탈로그 이름이 곧 컨테이너 이름.
CONTAINER_OF: dict[str, str] = {
    "ardp-domain-context-semantic": "ardp-domain-context",
    "ardp-domain-context-relation": "ardp-domain-context",
}


def container_of(component_nm: str) -> str:
    """카탈로그 컴포넌트를 처리하는 컨테이너 이름. 배포 모델 · 표시용."""
    return CONTAINER_OF.get(component_nm, component_nm)


@dataclass(frozen=True, slots=True)
class Stage:
    """파이프라인 1단계. `(component_nm, module_nm)` 이 신원."""

    #: 표시·정렬용 번호. **식별자 아님.**
    sequence_no: int
    #: 컴포넌트 «이름». 카탈로그(`ardp.orc_component.component_nm`)의 값.
    component_nm: str
    #: 컴포넌트가 여는 모듈 이름 → `POST /{module_nm}/execute` 의 경로 세그먼트.
    #: `component_nm` 과 «짝»으로 단계를 가름 — 한 컴포넌트가 두 번 나올 수 있으므로.
    module_nm: str
    #: `.env` 조회 키 어간. `settings.{component}_url` · `in_flight_limit_{component}`.
    #: 빈 값 = 「아직 담당 없음」. 감추지 않음 — 「없다」와 「깨졌다」는 다른 사건.
    component: str
    #: 이 단계 run 1건의 묶음 단위. 문자열이고 key 아님 (`state.RunType`).
    #: `n-file` 은 배리어 — Job 의 앞단계가 «전부» 끝나야 1건이 생김.
    run_type: str = RunType.ONE_FILE
    #: **화면 카드의 칸 이름.** 여럿이 같은 값을 가지면 한 칸으로 합쳐 보인다
    #: (`bundling` · `publishing` 이 둘 다 `package`).
    #:
    #: 화면 어휘를 여기 두는 이유 — 조회 질의가 이 짝을 배열로 «받는다».
    #: 질의에 `VALUES` 로 박으면 단계가 느는 날 SQL 을 고쳐야 하고, 표와 SQL 이
    #: 갈렸는지는 돌려 봐야 안다.
    stage_id: str = ""
    #: **목적지로 보내는 단계인가.** 참이면 이 단계의 run 은 Job 의 목적지 사본
    #: (`orc_job_connection.direction_type = 'destination'`)을 `job_connection_id` 로 가리키고,
    #: 입력은 Job 프리픽스가 아니라 앞 단계가 «실제로 쓴» 산출물 하나(팩)다.
    #: 목적지 사본이 없으면 열지 않고 Job 을 닫는다 (`OR-203`) — 팩을 만들어 놓고
    #: 안 보내면 화면은 DONE 인데 고객에게는 아무것도 안 간다.
    to_destination: bool = False
    #: **앞 단계의 문서별 산출물을 읽는 단계인가.** 참이면 요청의 `parameters.documents`
    #: 에 `[{document_id, uri}]` 를 싣는다 — `document_id` 는 수집 run_id(계보의 뿌리),
    #: `uri` 는 앞 run 이 보고한 `output_uri` 다. `n-file` 이면 `input_uri` 는 Job
    #: 프리픽스가 아니라 앞 단계 컴포넌트의 프리픽스다.
    documents: bool = False
    #: **보내기 전에 판(gov.json)이 run 폴더에 있어야 하는 단계인가.** 참이면 Job 의
    #: 판 스냅샷(`POLICY`)이 끝날 때까지 보내지 않고, 끝났으면 그 파일을 이 run 의
    #: `output_uri` 밑으로 복사한 뒤 보낸다. 스냅샷이 실패했으면 판 없이 보낸다.
    needs_policy: bool = False
    #: **열기 전에 앞 단계가 낸 제안을 governance 에 넣어야 하는 단계인가** (2026-10-27).
    #: 참이면 배리어가 통과해도 바로 열지 않고 Job 의 제안 가져오기(`PROPOSALS`)를 먼저 연다.
    #: 그것이 끝나면 연다 — 새로 만든 후보가 있거나 가져오기가 실패했으면 `STANDBY`(검수
    #: 대기)로, 아니면 바로 대기열로. 사람이 화면에서 후보를 검토하고 승인해야 움직인다.
    needs_review: bool = False
    #: **standby 가 걸렸을 때의 동작** (019, 설계 0008 §3.5). 칸 단위로 같은 값이어야 한다.
    #:
    #: - `pass` — 컴포넌트를 부르지 않고 그 문서의 기존 성공 결과를 채택해 다음 단계로 간다.
    #:   문서마다 결과가 있는 1-file 단계에서만 뜻이 있다
    #: - `hold` — run 을 `STANDBY`(검수 대기)로 연다. 사람이 승인해야 큐에 들어간다
    #: - 빈 값 — standby 를 걸 수 없는 단계 (판 스냅샷)
    standby: str = ""
    #: 이 단계만 받는 `job.parameters` 의 키. 다른 단계의 요청에서는 제외.
    #: 여기 없는 키는 전 단계 공통 전달.
    own_parameters: tuple[str, ...] = ()


#: standby 의 두 종류 — `Stage.standby` 의 값.
STANDBY_PASS = "pass"
STANDBY_HOLD = "hold"

#: 파이프라인 전부. 여기 없는 단계는 안 일어남.
#:
#: 한 컴포넌트가 두 번 나올 수 있다 — 패키저는 봉인과 발행. 같은 컴포넌트의
#: 다른 모듈이고 `module_nm` 이 가름.
#: 마지막 단계(`publishing`)만 목적지를 갖는다 — 그것이 없으면 팩이 고객에게 안 간다.
PIPELINE: tuple[Stage, ...] = (
    Stage(
        1,
        "ardp-connector",
        "main",
        "connector",
        RunType.ONE_FILE,
        stage_id="ingest",
        standby=STANDBY_PASS,
    ),
    Stage(
        2,
        "ardp-extractor",
        "main",
        "extractor",
        RunType.ONE_FILE,
        stage_id="extract",
        documents=True,
        standby=STANDBY_PASS,
        #: 블록 신뢰도 등급 기준 `{green_min, yellow_min}`. 추출만 해석.
        own_parameters=("thresholds",),
    ),
    Stage(
        3,
        "ardp-domain-context-semantic",
        "semantic_analysis",
        "dce",
        RunType.ONE_FILE,
        stage_id="semantic",
        documents=True,
        needs_policy=True,
        standby=STANDBY_PASS,
        #: 의미 분석 설정과 후보 생성 여부. 의미 분석만 해석.
        own_parameters=("domain_expert", "governance", "enrichment", "generate_candidates"),
    ),
    Stage(
        4,
        "ardp-domain-context-relation",
        "relation_analysis",
        "dce",
        RunType.N_FILE,
        stage_id="relation",
        documents=True,
        needs_review=True,
        standby=STANDBY_HOLD,
        #: 관계 분석 수행 여부. 관계 분석만 해석.
        own_parameters=("analyze_relations",),
    ),
    Stage(
        5,
        "ardp-packager",
        "bundling",
        "packager",
        RunType.N_FILE,
        stage_id="package",
        standby=STANDBY_HOLD,
    ),
    Stage(
        6,
        "ardp-packager",
        "publishing",
        "packager",
        RunType.N_FILE,
        stage_id="package",
        to_destination=True,
        standby=STANDBY_HOLD,
    ),
)

#: **판 스냅샷 — 사슬 «밖»의 단계.** Job 이 시작될 때 1건 열리고(`n-file`, 입력은 Job
#: 프리픽스), `needs_policy` 인 단계가 보내기 전에 그 결과를 기다린다. 문서의 앞 단계가
#: 아니라 Job 의 조건이라 `PIPELINE` 에 없다 — `next_stage` 가 `None` 이고 화면 칸도 없다.
POLICY = Stage(0, "ardp-governance", "policy_snapshot", "governance", RunType.N_FILE)

#: **제안 가져오기 — 사슬 «밖»의 단계** (2026-10-27). 의미 분석이 문서마다 남긴
#: `candidates.json` 을 governance 가 후보로 등록한다. Job 당 1건이고 `needs_review` 인
#: 단계(관계 분석)의 배리어가 통과한 뒤 열린다. 읽을 문서는 그 앞 단계(의미 분석)의 성공
#: run 들이다 (`documents`). 판 스냅샷처럼 화면 칸이 없다.
PROPOSALS = Stage(
    0, "ardp-governance", "proposal_import", "governance", RunType.N_FILE, documents=True
)

#: 사슬 밖 단계 전부. 보내고 콜백을 받는 것은 사슬과 같다 — 한도 · 타임아웃 · 회수가 이것을 돈다.
SIDE_STAGES: tuple[Stage, ...] = (POLICY, PROPOSALS)

_BY_KEY: dict[tuple[str, str], Stage] = {
    (s.component_nm, s.module_nm): s for s in (*PIPELINE, *SIDE_STAGES)
}


#: 어느 한 단계에만 보내는 `job.parameters` 의 키 전부 (`Stage.own_parameters`).
OWNED_PARAMETERS: frozenset[str] = frozenset(
    key for stage in (*PIPELINE, *SIDE_STAGES) for key in stage.own_parameters
)


def reviewed_stage() -> Stage:
    """제안 가져오기 뒤에 열리는 단계 — `needs_review` 인 단 하나."""
    (stage,) = (s for s in PIPELINE if s.needs_review)
    return stage


#: 화면 카드의 칸 순서. `PIPELINE` 에서 «처음 나온 순서»를 그대로 따른다 —
#: 따로 적으면 단계를 끼워 넣을 때 두 곳을 고쳐야 한다.
SCREEN_STAGES: tuple[str, ...] = tuple(
    dict.fromkeys(stage.stage_id for stage in PIPELINE if stage.stage_id)
)

#: 검토를 걸 수 있는 칸 (ddl/023). 첫 칸은 검토할 앞 칸 결과가 없어 제외.
REVIEW_STAGES: tuple[str, ...] = SCREEN_STAGES[1:]


def first_stage() -> Stage:
    """Job 생성 시 이 단계의 run 이 `REGISTERED` 로 등록된다."""
    return PIPELINE[0]


def stage_of(component_nm: str, module_nm: str) -> Stage | None:
    """그 짝이 표에 있나. 없으면 `None` — 「내 일 아님」과 「고장」은 별개."""
    return _BY_KEY.get((component_nm, module_nm))


def next_stage(component_nm: str, module_nm: str) -> Stage | None:
    """이 단계 다음. 없으면 파이프라인 끝."""
    for before, after in zip(PIPELINE, PIPELINE[1:], strict=False):
        if before.component_nm == component_nm and before.module_nm == module_nm:
            return after
    return None


def stages_of(stage_id: str) -> tuple[Stage, ...]:
    """그 칸을 이루는 단계들. `PIPELINE` 순서를 유지한다.

    **마지막 원소가 그 칸의 «끝»이다** — `package` 는 봉인이 아니라 발행이
    끝나야 끝난 것이고, 질의의 `ORDER BY seq DESC` 가 그것을 집는다.
    """
    return tuple(stage for stage in PIPELINE if stage.stage_id == stage_id)


def screen_index(stage_id: str) -> int:
    """칸의 순서 번호(0부터). 모르는 칸이면 `ValueError` — 범위 비교의 기준이다."""
    try:
        return SCREEN_STAGES.index(stage_id)
    except ValueError:
        raise ValueError(
            f"모르는 단계: {stage_id!r} — {', '.join(SCREEN_STAGES)} 중 하나"
        ) from None


def standby_kind(stage_id: str) -> str:
    """그 칸에 standby 를 걸면 어떻게 되나 — `pass` · `hold`. 칸의 단계들이 같은 값을 갖는다."""
    kinds = {stage.standby for stage in stages_of(stage_id)}
    if len(kinds) != 1:
        raise ValueError(f"{stage_id}: 칸의 단계들이 standby 종류가 다르다 — 표를 확인한다")
    return kinds.pop()


def beyond(stage: Stage, to_stage_id: str | None) -> bool:
    """이 단계가 범위의 끝 칸(`to_stage_id`) «뒤»인가. 끝 칸이 없으면 늘 거짓이다.

    판 스냅샷처럼 칸이 없는 단계는 범위와 무관하다 — 거짓.
    """
    if not to_stage_id or not stage.stage_id:
        return False
    return screen_index(stage.stage_id) > screen_index(to_stage_id)


def ends_range(stage: Stage, to_stage_id: str | None) -> bool:
    """이 단계가 끝나면 범위가 끝나는가 — 끝 칸의 «마지막» 단계이거나 그보다 뒤다.

    `package` 는 봉인이 아니라 발행이 끝나야 끝난 것이다 (`stages_of` 의 마지막 원소).
    """
    if not to_stage_id or not stage.stage_id:
        return False
    if beyond(stage, to_stage_id):
        return True
    return stage.stage_id == to_stage_id and stages_of(to_stage_id)[-1] == stage


def as_arrays() -> dict[str, list]:
    """`PIPELINE` 을 조회 질의에 넘길 배열로 푼다.

    질의가 표를 «받는» 이유 — SQL 안에 `VALUES` 로 박으면 단계가 느는 날
    고칠 자리가 둘이 되고, 갈렸는지는 돌려 봐야 안다. 파라미터로 넘기면
    표가 곧 질의가 보는 것이다.

    배열의 길이가 하나라도 다르면 `unnest` 가 조용히 행을 잃는다 —
    한 자리에서 만들어 그 사고를 막는다.
    """
    return {
        "seqs": [stage.sequence_no for stage in PIPELINE],
        "components": [stage.component_nm for stage in PIPELINE],
        "modules": [stage.module_nm for stage in PIPELINE],
        "run_types": [stage.run_type for stage in PIPELINE],
        "stage_ids": [stage.stage_id for stage in PIPELINE],
    }


# ── 결과 ─────────────────────────────────────────────────────────────


@dataclass(slots=True)
class StageResult:
    """단계 런 1회의 성적표. Dagster 가 메타데이터로 기록."""

    stage: str
    claimed: int = 0
    succeeded: int = 0
    failed: int = 0
    skipped: int = 0
    note: str = ""

    def __str__(self) -> str:
        parts = [f"claimed={self.claimed}", f"ok={self.succeeded}"]
        if self.failed:
            parts.append(f"failed={self.failed}")
        if self.skipped:
            parts.append(f"skipped={self.skipped}")
        if self.note:
            parts.append(self.note)
        return f"{self.stage}: " + " ".join(parts)


__all__ = [
    "COMPONENT_NAMES",
    "CONTAINER_OF",
    "PIPELINE",
    "POLICY",
    "PROPOSALS",
    "SCREEN_STAGES",
    "SIDE_STAGES",
    "Stage",
    "StageResult",
    "as_arrays",
    "container_of",
    "first_stage",
    "next_stage",
    "reviewed_stage",
    "stage_of",
    "stages_of",
]
