"""AIReadyDataPack — **ARDP 가 파는 것.**

벡터 DB에 넣을 수 있는 청크 묶음은 상품이 아니다. 그건 어느 파이프라인이나 만든다.
소비하는 AI 쪽에서 다음을 물었을 때 답이 나와야 상품이 된다.

    이 데이터 어디서 왔어?      provenance
    무슨 처리 했어?             lineage · execution
    어떤 버전의 코드였어?       execution.engine_digest · operation_version
    어떤 모델이 만들었어?       execution.model_version · prompt_version
    왜 이렇게 됐어?             governance (판정과 근거)
    원본까지 돌아갈 수 있어?    lineage 를 역방향으로 접는다

그래서 팩의 구조는 이렇다.

    datapack/<pack_id>/
    ├── manifest.json           ← 이 파일이 나머지 전부를 digest 로 묶는다
    ├── data/                   청크 · 임베딩
    ├── semantic/               엔티티 · 관계 · 분류체계
    ├── governance/             분류 · 정책 · 승인 · 사용조건
    ├── provenance/             원천 URI · 원본 해시 · 수집 시각 · 생산자
    ├── lineage/                입력 → 연산 → 출력 간선
    └── execution/              엔진 digest · 연산 버전 · 파라미터 · 모델/프롬프트 버전

**manifest 는 팩의 목차가 아니라 봉인이다.** 각 구획의 digest 를 담으므로
팩을 받은 쪽이 「내가 받은 것이 만들어진 그것인가」를 혼자 확인할 수 있다.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field


def digest_of(payload: bytes) -> str:
    """내용 주소. **팩 봉인의 재료다** (ADR 0012 §5(b)).

    접두사를 붙여 두면 나중에 알고리즘을 바꿔도 옛 값이 읽힌다.

    ── 파일 «내용»의 해시와 헷갈리지 않는다 ────────────────────────
    ADR 0012 §5(a) 로 «처리 대상 파일»의 해시는 지웠다 — 100만 건을 해싱하는
    비용을 읽는 곳 없이 냈다. 여기 남은 것은 **팩 하나당 한 번** 계산하는
    구획 digest 이고, 받은 쪽이 우리에게 묻지 않고 「이게 그 팩인가」를
    확인하는 유일한 수단이다.
    """
    return f"sha256:{hashlib.sha256(payload).hexdigest()}"


@dataclass(frozen=True)
class ProvenanceRecord:
    """**원본 한 건**에 대한 사실. 파이프라인이 만든 것이 아니라 «받은» 것."""

    source_id: str
    source_uri: str
    source_hash: str
    collected_at: str
    producer: str  # 어느 커넥터가 가져왔는가
    media_type: str = ""
    byte_size: int = 0
    labels: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class SemanticRecord:
    """의미 계층. 청크만으로는 «검색»이 되지만 «이해»는 되지 않는다."""

    entities: tuple[dict[str, object], ...] = ()
    relations: tuple[dict[str, object], ...] = ()
    taxonomy: tuple[dict[str, object], ...] = ()
    ontology_version: str = ""


@dataclass(frozen=True)
class GovernanceRecord:
    """**왜 이 데이터를 써도 되는가.** 판정만이 아니라 근거와 유효기간까지."""

    classification: str  # public | internal | confidential | restricted
    policy_version: str
    decisions: tuple[dict[str, object], ...] = ()
    approvals: tuple[dict[str, object], ...] = ()
    usage: dict[str, object] = field(default_factory=dict)  # 허용 용도 · 보존 · 재배포


@dataclass(frozen=True)
class LineageEdge:
    """입력 → 연산 → 출력. **간선 하나가 계보의 최소 단위다.**

    간선을 역방향으로 접으면 원본에 닿는다. 그것이 이 구조를 두는 유일한 이유다.
    """

    operation_id: str
    step: str
    input_digests: tuple[str, ...] = ()
    output_digests: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExecutionRecord:
    """실행 환경의 지문. 같은 입력으로 같은 출력이 나오는지 판단할 재료."""

    operation_id: str
    step: str
    operation_version: str
    engine_digest: str
    started_at: str
    ended_at: str
    parameters: dict[str, object] = field(default_factory=dict)
    model_version: str | None = None
    prompt_version: str | None = None


@dataclass(frozen=True)
class DataPackManifest:
    """팩의 봉인. **이 객체가 곧 manifest.json 이다.**"""

    pack_id: str
    product: str
    product_version: str
    customer: str
    run_id: str
    partition: str | None
    created_at: str
    embedding: dict[str, object] = field(default_factory=dict)
    sections: dict[str, str] = field(default_factory=dict)  # 구획명 → digest
    provenance: tuple[ProvenanceRecord, ...] = ()
    semantic: SemanticRecord | None = None
    governance: GovernanceRecord | None = None
    lineage: tuple[LineageEdge, ...] = ()
    execution: tuple[ExecutionRecord, ...] = ()
    schema_version: str = "1"

    def trace(self, output_digest: str) -> tuple[LineageEdge, ...]:
        """출력 digest 에서 «원본까지» 역방향으로 접는다.

        이 메서드가 도는지가 곧 「원본까지 돌아갈 수 있어?」의 답이다.
        """
        by_output: dict[str, LineageEdge] = {}
        for edge in self.lineage:
            for digest in edge.output_digests:
                by_output[digest] = edge

        path: list[LineageEdge] = []
        frontier = [output_digest]
        seen: set[str] = set()
        while frontier:
            digest = frontier.pop()
            edge = by_output.get(digest)
            if edge is None or edge.operation_id in seen:
                continue
            seen.add(edge.operation_id)
            path.append(edge)
            frontier.extend(edge.input_digests)
        return tuple(path)
