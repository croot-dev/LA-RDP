"""ardp.core.contract — **플랫폼 계약.** 포트가 «누가»라면 계약은 «무엇이 오가는가»다.

포트(`ardp.core.ports`)는 교체 가능한 상대를 정의한다. 계약은 그 상대와 주고받는
값의 모양을 정의하며 **교체되지 않는다.** 커넥터가 바뀌어도 `ArtifactRef` 는 그대로다.

    Source ──▶ Artifact ──▶ Operation ──▶ Artifact ──▶ … ──▶ AIReadyDataPack

이 사슬이 1급 객체인 것이 ARDP 가 «모듈형 파이프라인»과 갈리는 지점이다.
계보를 나중에 붙일 수는 없다. 산출물을 만드는 순간 같이 만들어야 한다.

여기 있는 것은 전부 **frozen dataclass** 이고 **stdlib 만 쓴다.**
네이티브 아티팩트·오케스트레이터 봉투·REST 응답이 같은 객체를 지나가야 하므로
직렬화가 한 벌이어야 하고, 그래서 코덱(`codec.py`)도 여기 있다.
"""

from ardp.core.contract.artifact import ArtifactKind, ArtifactRef, digest_of
from ardp.core.contract.codec import from_dict, to_dict
from ardp.core.contract.component import (
    POLL_CHUNK_MAX,
    JobReport,
    JobState,
    JobSubmission,
    JobTicket,
)
from ardp.core.contract.datapack import (
    DataPackManifest,
    ExecutionRecord,
    GovernanceRecord,
    LineageEdge,
    ProvenanceRecord,
    SemanticRecord,
)
from ardp.core.contract.governance import (
    Decision,
    GovernanceRequest,
    GovernanceUnavailable,
    PolicyBundle,
    Verdict,
)
from ardp.core.contract.pipeline import (
    TERMINAL,
    Connection,
    Direction,
    EventStatus,
    FileEvent,
    Job,
    JobFile,
    JobStatus,
    PipelineFile,
    Status,
    Step,
)
from ardp.core.contract.step import (
    OperationManifest,
    StepManifest,
    StepName,
    StepRequest,
    StepStatus,
)

__all__ = [
    "POLL_CHUNK_MAX",
    "TERMINAL",
    "ArtifactKind",
    "Connection",
    "Decision",
    "Direction",
    "EventStatus",
    "FileEvent",
    "GovernanceRequest",
    "GovernanceUnavailable",
    "Job",
    "JobFile",
    "JobReport",
    "JobState",
    "JobStatus",
    "JobSubmission",
    "JobTicket",
    "PipelineFile",
    "PolicyBundle",
    "Status",
    "Step",
    "Verdict",
    "ArtifactRef",
    "DataPackManifest",
    "ExecutionRecord",
    "GovernanceRecord",
    "LineageEdge",
    "OperationManifest",
    "ProvenanceRecord",
    "SemanticRecord",
    "StepManifest",
    "StepName",
    "StepRequest",
    "StepStatus",
    "digest_of",
    "from_dict",
    "to_dict",
]
