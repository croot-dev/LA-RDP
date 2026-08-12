"""포트 적합성 스위트 — **구현이 무엇이든 «같은 한 벌»로 검증한다.**

포트를 두는 이유는 교체 가능성이다. 그런데 구현마다 다른 테스트를 쓰면
교체 가능성은 «검증되지 않은 주장»으로 남는다. 여기 있는 검사는 조립된
구현이 sqlite 든 pgvector 든 그대로 돈다 — 그것이 포트가 성립한다는 증거다.

새 구현(pgvector · Milvus · S3 …)을 넣을 때 할 일은 이 파일을 늘리는 것이 아니라
프로파일을 바꿔 «같은 것을 다시 돌리는» 것이다.
"""

from __future__ import annotations

import pytest

from ardp.core.contract import ArtifactKind, StepName


def test_every_port_in_the_registry_is_assembled(ctx) -> None:
    """설정에 선언된 컴포넌트가 전부 조립되지 않으면 부팅이 이미 실패했어야 한다."""
    for group in ("components", "stores"):
        for name in ctx.env.sub(group):
            assert ctx.beans.get(name) is not None, f"{group}.{name} 이 조립되지 않았다"
            assert getattr(ctx.beans[name], "name", None), f"{name}: 구현이 자기 이름을 모른다"


# ── ObjectStorePort ──────────────────────────────────────────────────
def test_object_store_round_trips_and_inverts_uris(ctx) -> None:
    """`key_for(uri_for(k)) == k` 가 깨지면 ArtifactRef 가 자기 데이터를 못 찾는다."""
    store = ctx.get("object")
    key = "contract/roundtrip.bin"
    uri = store.put_bytes(key, b"hello-\xea\xb3\x84\xeb\xb3\xb4")

    assert store.exists(key)
    assert store.get_bytes(key) == b"hello-\xea\xb3\x84\xeb\xb3\xb4"
    assert store.key_for(uri) == key
    assert store.uri_for(key) == uri


def test_object_store_reports_absence_rather_than_guessing(ctx) -> None:
    assert not ctx.get("object").exists("contract/definitely-absent")


# ── VectorStorePort ──────────────────────────────────────────────────
def test_vector_store_rejects_wrong_dimension(ctx) -> None:
    """차원이 어긋난 벡터는 «조용히» 검색 품질만 떨어뜨린다. 시끄럽게 실패해야 한다."""
    store = ctx.get("vector")
    with pytest.raises(Exception):
        store.upsert([{"chunk_id": "bad", "vector": [0.1, 0.2], "normalization": "l2", "model": "x"}])


def test_vector_search_ranks_the_identical_vector_first(ctx) -> None:
    store, extractor = ctx.get("vector"), ctx.get("extractor")
    # 청크 ID 규약(`<source_id>#<ordinal>`)을 지킨다 — 저장소에 남는 것은 어느
    # 테스트가 넣었든 «청크로 되짚을 수 있는» 것이어야 한다.
    embeddings = extractor.embed(
        [
            {"chunk_id": "contract/conformance.md#0", "text": "완전히 무관한 조경 설계 이야기"},
            {"chunk_id": "contract/conformance.md#1", "text": "포트 적합성 대조군 문장"},
        ]
    )
    store.upsert([{**vars(e), "vector": list(e.vector)} for e in embeddings])
    hits = store.search(list(embeddings[0].vector), limit=2)
    assert hits[0]["chunk_id"] == "contract/conformance.md#0"


# ── ExtractorPort ────────────────────────────────────────────────────
def test_extractor_declares_a_contract_and_honours_it(ctx) -> None:
    extractor = ctx.get("extractor")
    contract = extractor.embedding_contract
    assert contract.get("dimension") == extractor.dimension

    [embedding] = extractor.embed([{"chunk_id": "c", "text": "계약"}])
    assert len(embedding.vector) == extractor.dimension
    assert embedding.normalization == contract.get("normalization")


def test_extractor_is_deterministic(ctx) -> None:
    """같은 입력에 다른 출력이 나오면 계보는 기록이 아니라 이야기가 된다."""
    extractor = ctx.get("extractor")
    chunk = [{"chunk_id": "c", "text": "동일 입력 동일 출력"}]
    assert extractor.embed(chunk)[0].vector == extractor.embed(chunk)[0].vector


# ── GovernancePort ───────────────────────────────────────────────────
def test_governance_returns_a_rationale_with_every_decision(ctx) -> None:
    """근거 없는 판정은 감사에 쓸 수 없다."""
    governance = ctx.get("governance")
    governance.load_bundle()
    decision = governance.decide({"chunk_id": "c1", "text": "연락처는 a@b.com 입니다"})
    assert decision.rule_id and decision.rationale
    assert decision.policy_version == governance.policy_version
    assert decision.classification in ("public", "internal", "confidential", "restricted")


def test_governance_takes_the_strongest_match(ctx) -> None:
    """여러 규칙에 걸리면 «가장 강한» 것이 이긴다. 평균이나 선착순이 아니다."""
    governance = ctx.get("governance")
    governance.load_bundle()
    decision = governance.decide(
        {"chunk_id": "c2", "text": "대외비 문서. api_key=abcdef 포함. 문의 a@b.com"}
    )
    assert decision.classification == "restricted"


# ── JobRunnerPort ────────────────────────────────────────────────────
def test_runner_accepts_a_step_request_and_returns_a_manifest(ctx) -> None:
    from ardp.core.contract import StepRequest

    manifest = ctx.get("runner").submit(
        StepRequest(run_id="contract-run", step=StepName.COLLECT.value)
    )
    assert manifest.run_id == "contract-run"
    assert manifest.outputs and manifest.outputs[0].kind == ArtifactKind.DOCUMENTS.value
    assert manifest.outputs[0].digest.startswith("sha256:")


def test_runner_rejects_unknown_step_names(ctx) -> None:
    """단계 이름은 계약이다. 오타가 실행 시점까지 살아남으면 안 된다."""
    from ardp.core.contract import StepRequest

    with pytest.raises(ValueError):
        StepRequest(run_id="contract-run", step="embedd")
