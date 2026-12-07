"""파이프라인 표. 단계의 순서와 담당 컴포넌트의 정본.

- 단계 신원은 `(component_nm, module_nm)` 짝. 한 컴포넌트가 모듈 둘을 열 수 있기 때문
  (`ardp-packager` 의 5번 `bundling` · 6번 `publishing`)
- `sequence_no` 는 표시 · 정렬용. PK · FK · `run_id` 재료로 미사용
- run 이 가리키는 것은 카탈로그(`ardp.orc_component_module`)의 `module_id`. bigserial 이라
  여기에 고정 불가. `Transitions.module()` 이 이름 짝으로 조회
- `component_nm`(경로 · 계보에 남는 이름)과 `component`(`.env` 조회 키 어간)는 별개 값
- 상태 목록은 `state.py` 담당. 상태를 갖는 것이 run 하나라 단계별 전이표는 불필요

카탈로그 씨앗은 `schema/ddl/008`(6단계) · `014`(의미 분석 · 관계 분석 분리).
의미 분석 · 관계 분석은 카탈로그에 컴포넌트 둘이지만 컨테이너는 `ardp-domain-context`
하나임. `component_id` 가 산출물 경로와 계보에 남기 때문에 카탈로그는 둘로 유지
(`CONTAINER_OF`).
"""

from __future__ import annotations

from dataclasses import dataclass

from ..state import RunType

#: `component_nm` 값 전부. kebab-case 컴포넌트 이름이며 축약 코드가 아님 (`OR-202`).
#: 카탈로그(`ardp.orc_component`) 씨앗과 같은 값이어야 함. 다르면 `Transitions.module()` 이
#: 단계 조회 불가.
COMPONENT_NAMES: tuple[str, ...] = (
    "ardp-app-api",
    "ardp-handler",
    "ardp-connector",
    "ardp-extractor",
    "ardp-domain-context-semantic",
    "ardp-domain-context-relation",
    "ardp-governance",
    "ardp-packager",
    # 파이프라인 밖이라 모듈 없음. 콜백 대신 status 조회로 일하는 외주 이미지 (ddl/024)
    "ardp-governance-builder",
)

#: 카탈로그 이름과 다른 컨테이너 이름. 의미 분석 · 관계 분석은 카탈로그에 둘이지만 이미지
#: 하나(`ardp-domain-context`)가 두 모듈을 처리하기 때문. 여기 없는 컴포넌트는 카탈로그
#: 이름이 곧 컨테이너 이름.
CONTAINER_OF: dict[str, str] = {
    "ardp-domain-context-semantic": "ardp-domain-context",
    "ardp-domain-context-relation": "ardp-domain-context",
}


def container_of(component_nm: str) -> str:
    """카탈로그 컴포넌트를 처리하는 컨테이너 이름."""
    return CONTAINER_OF.get(component_nm, component_nm)


@dataclass(frozen=True, slots=True)
class Stage:
    """파이프라인 1단계. `(component_nm, module_nm)` 짝이 신원."""

    #: 표시 · 정렬용 번호. 식별자 아님.
    sequence_no: int
    #: 카탈로그(`ardp.orc_component.component_nm`)의 컴포넌트 이름.
    component_nm: str
    #: 실행 경로 `POST [/v1]/{module_nm}/execute` 의 세그먼트. 한 컴포넌트가 두 번 나올 수
    #: 있어 `component_nm` 과 짝으로 단계를 구분.
    module_nm: str
    #: `.env` 조회 키 어간. `settings.component_url()` · `settings.limit_for()` 의 인자.
    #: 빈 값은 담당 미지정. 설정 누락과 장애를 구분하기 위해 감추지 않음.
    component: str
    #: 이 단계 run 1건의 묶음 단위 (`state.RunType`). `n-file` 은 배리어이며 Job 의 앞
    #: 단계가 전부 끝나야 1건 생성.
    run_type: str = RunType.ONE_FILE
    #: 화면 카드의 칸 이름. 같은 값을 가진 단계는 한 칸으로 합쳐 표시
    #: (`bundling` · `publishing` 은 둘 다 `package`).
    #:
    #: 조회 질의가 이 값을 배열 파라미터로 받기 때문에 여기 둠(`as_arrays`). SQL 에 `VALUES`
    #: 로 고정하면 단계 추가 시 SQL 도 수정해야 하고 불일치는 실행해야 드러남.
    stage_id: str = ""
    #: 목적지로 보내는 단계 여부. 참이면 run 이 Job 의 목적지 사본
    #: (`orc_job_connection.direction_type = 'destination'`)을 `job_connection_id` 로 가리키고,
    #: 입력은 앞 단계가 실제로 쓴 산출물(팩) 하나. 목적지 사본이 없으면 열지 않고 Job 을
    #: 닫음 (`OR-203`). 팩을 만들고 보내지 않으면 화면은 DONE 인데 고객은 받은 것이 없기 때문.
    to_destination: bool = False
    #: 앞 단계의 문서별 산출물을 읽는 단계 여부. 참이면 `parameters.documents` 에
    #: `[{document_id, uri}]` 를 실음. `document_id` 는 수집 run_id(계보의 뿌리), `uri` 는 앞
    #: run 이 보고한 `output_uri`. `n-file` 이면 `input_uri` 는 앞 단계 컴포넌트의 프리픽스.
    documents: bool = False
    #: 보내기 전에 판(gov.json)이 run 폴더에 있어야 하는 단계 여부. 참이면 판 스냅샷
    #: (`POLICY`)이 끝날 때까지 미전송. 끝나면 그 파일을 이 run 의 `output_uri` 밑으로 복사한
    #: 뒤 전송. 스냅샷이 실패했으면 판 없이 전송.
    needs_policy: bool = False
    #: 열기 전에 앞 단계의 제안을 governance 에 넣어야 하는 단계 여부 (`GV-IF-002`).
    #: 참이면 배리어 통과 후 제안 가져오기(`PROPOSALS`)를 먼저 열고, 그것이 끝나면 염.
    #: 새 후보가 있거나 가져오기가 실패했으면 `STANDBY`(검수 대기), 아니면 `REQUESTED`.
    needs_review: bool = False
    #: standby 를 켰을 때의 동작 (ddl/019, 설계 0008 §3.5). 칸 안의 단계는 같은 값이어야 함.
    #:
    #: - `pass`: 컴포넌트를 부르지 않고 그 문서의 기존 성공 결과를 채택해 다음 단계로 진행.
    #:   문서별 결과가 있는 `1-file` 단계에서만 유효
    #: - `hold`: run 을 `STANDBY`(검수 대기)로 염. 승인해야 대기열 진입
    #: - 빈 값: standby 불가 단계 (사슬 밖 단계)
    standby: str = ""
    #: 이 단계만 받는 `job.parameters` 키. 다른 단계 요청에서는 제외. 여기 없는 키는 전
    #: 단계에 공통 전달.
    own_parameters: tuple[str, ...] = ()


#: `Stage.standby` 의 값.
STANDBY_PASS = "pass"
STANDBY_HOLD = "hold"

#: 파이프라인 전체. 여기 없는 단계는 미실행.
#:
#: 마지막 단계(`publishing`)만 목적지를 가짐. 없으면 팩이 고객에게 전달되지 않음.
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
        # 블록 신뢰도 등급 기준 `{green_min, yellow_min}`. 추출만 해석.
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
        # 의미 분석 설정과 후보 생성 여부. 의미 분석만 해석.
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
        # 관계 분석 수행 여부. 관계 분석만 해석.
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

#: 판 스냅샷. 사슬 밖 단계 (`GV-IF-001`). Job 시작 시 1건 열림(`n-file`, 입력은 Job
#: 프리픽스). `needs_policy` 단계가 전송 전에 이 결과를 대기. 문서의 앞 단계가 아니라 Job 의
#: 조건이라 `PIPELINE` 에 없음. `next_stage` 는 `None`, 화면 칸 없음.
POLICY = Stage(0, "ardp-governance", "policy_snapshot", "governance", RunType.N_FILE)

#: 제안 가져오기. 사슬 밖 단계 (`GV-IF-002`). 의미 분석이 문서마다 남긴 `candidates.json` 을
#: governance 가 후보로 등록. Job 당 1건이며 `needs_review` 단계(관계 분석)의 배리어 통과 후
#: 열림. 읽을 문서는 의미 분석의 성공 run. 화면 칸 없음.
PROPOSALS = Stage(
    0, "ardp-governance", "proposal_import", "governance", RunType.N_FILE, documents=True
)

#: 사슬 밖 단계 전부. 전송 · 콜백 방식은 사슬과 같아 한도 · 타임아웃 · 회수 대상에 포함.
SIDE_STAGES: tuple[Stage, ...] = (POLICY, PROPOSALS)

_BY_KEY: dict[tuple[str, str], Stage] = {
    (s.component_nm, s.module_nm): s for s in (*PIPELINE, *SIDE_STAGES)
}


#: 특정 단계에만 보내는 `job.parameters` 키 전부 (`Stage.own_parameters`).
OWNED_PARAMETERS: frozenset[str] = frozenset(
    key for stage in (*PIPELINE, *SIDE_STAGES) for key in stage.own_parameters
)


def reviewed_stage() -> Stage:
    """제안 가져오기 뒤에 열리는 단계. `needs_review` 인 단계는 하나뿐."""
    (stage,) = (s for s in PIPELINE if s.needs_review)
    return stage


#: 화면 카드의 칸 순서. `PIPELINE` 에 처음 나온 순서를 따름. 따로 적으면 단계 추가 시
#: 두 곳을 수정해야 하기 때문.
SCREEN_STAGES: tuple[str, ...] = tuple(
    dict.fromkeys(stage.stage_id for stage in PIPELINE if stage.stage_id)
)

#: 검토를 걸 수 있는 칸 (ddl/023). 첫 칸은 검토할 앞 칸 결과가 없어 제외.
REVIEW_STAGES: tuple[str, ...] = SCREEN_STAGES[1:]


def first_stage() -> Stage:
    """첫 단계. Job 생성 시 이 단계의 run 이 `REGISTERED` 로 등록됨."""
    return PIPELINE[0]


def stage_of(component_nm: str, module_nm: str) -> Stage | None:
    """이름 짝에 해당하는 단계. 사슬 밖 단계 포함. 표에 없으면 `None`."""
    return _BY_KEY.get((component_nm, module_nm))


def next_stage(component_nm: str, module_nm: str) -> Stage | None:
    """사슬에서 다음 단계. 마지막 단계와 사슬 밖 단계는 `None`."""
    for before, after in zip(PIPELINE, PIPELINE[1:], strict=False):
        if before.component_nm == component_nm and before.module_nm == module_nm:
            return after
    return None


def stages_of(stage_id: str) -> tuple[Stage, ...]:
    """칸을 이루는 단계. `PIPELINE` 순서 유지.

    마지막 원소가 그 칸의 끝. `package` 는 봉인이 아니라 발행이 끝나야 완료이며, 조회
    질의의 `ORDER BY seq DESC` 도 같은 기준.
    """
    return tuple(stage for stage in PIPELINE if stage.stage_id == stage_id)


def screen_index(stage_id: str) -> int:
    """칸의 순서 번호(0부터). 범위 비교의 기준.

    Raises:
        ValueError: 모르는 칸.
    """
    try:
        return SCREEN_STAGES.index(stage_id)
    except ValueError:
        raise ValueError(
            f"모르는 단계: {stage_id!r} — {', '.join(SCREEN_STAGES)} 중 하나"
        ) from None


def standby_kind(stage_id: str) -> str:
    """칸의 standby 종류(`pass` · `hold`).

    Raises:
        ValueError: 모르는 칸이거나 칸 안 단계들의 값이 서로 다름.
    """
    kinds = {stage.standby for stage in stages_of(stage_id)}
    if len(kinds) != 1:
        raise ValueError(f"{stage_id}: 칸의 단계들이 standby 종류가 다르다 — 표를 확인한다")
    return kinds.pop()


def beyond(stage: Stage, to_stage_id: str | None) -> bool:
    """단계가 범위의 끝 칸(`to_stage_id`)보다 뒤인지 여부.

    끝 칸이 없거나 칸이 없는 단계(사슬 밖 단계)면 거짓.
    """
    if not to_stage_id or not stage.stage_id:
        return False
    return screen_index(stage.stage_id) > screen_index(to_stage_id)


def ends_range(stage: Stage, to_stage_id: str | None) -> bool:
    """단계 완료가 범위의 끝인지 여부. 끝 칸의 마지막 단계이거나 그보다 뒤면 참.

    `package` 는 봉인이 아니라 발행이 끝나야 완료 (`stages_of` 의 마지막 원소).
    """
    if not to_stage_id or not stage.stage_id:
        return False
    if beyond(stage, to_stage_id):
        return True
    return stage.stage_id == to_stage_id and stages_of(to_stage_id)[-1] == stage


def as_arrays() -> dict[str, list]:
    """조회 질의에 파라미터로 넘길 `PIPELINE` 의 열별 배열.

    배열 길이가 하나라도 다르면 `unnest` 가 행을 누락하므로 한 곳에서 함께 생성.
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
    """단계 전송 1회의 결과 집계. 배선(`definitions.py`)이 엔진 메타데이터로 기록."""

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
