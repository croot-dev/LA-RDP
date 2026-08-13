"""계약 — **원천의 파일이 오브젝트 스토리지로 «실제로» 옮겨지는가.**

여기가 DataConnector 와 파이프라인이 만나는 지점이다. 검사하는 것은 넷.

  (a) 원본 바이트가 그대로 올라간다 — 크기·해시가 맞아야 계보가 성립한다
  (b) `documents.jsonl` 은 **포인터다** — 본문이 들어가면 큰 파일에서만 죽는다
  (c) 두 번 돌려도 원본을 다시 옮기지 않는다 — 재실행 비용이 파일 수에 비례하면 안 된다
  (d) 매니페스트가 남는다 — 「그때 그 산출물인가」에 답할 근거

가짜 저장소로는 (a)를 검사할 수 없으므로 진짜 SeaweedFS 를 쓴다. 없으면 건너뛴다.
"""

from __future__ import annotations

import hashlib
import json
import uuid

import pytest
from ardp.connector.adapters.filesystem import FilesystemScanner
from ardp.connector.adapters.seaweed import S3ObjectStore
from ardp.connector.pipeline import SpecConnector, build_context, run_step
from ardp.connector.service import DataConnectorService
from ardp.connector.settings import ConnectorSettings
from ardp.core.contract import ArtifactKind, StepName, StepRequest
from ardp.core.pipeline.artifacts import ArtifactStore

from tests.support.spec_store import InMemorySpecStore

#: 「512MB 압축 파일이 본문으로 들어오면 죽는다」를 작은 크기로 흉내낸다.
BIG = b"\x00\xff" * 40_000  # 80KB — 봉투 상한(16KB)보다 크다


@pytest.fixture(scope="module")
def objects() -> S3ObjectStore:
    store = S3ObjectStore()
    try:
        store.ensure_bucket()
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"오브젝트 스토리지에 닿지 못했다 ({type(exc).__name__}) — make infra-up")
    return store


@pytest.fixture
def source(tmp_path):
    (tmp_path / "report.pdf").write_bytes(BIG)
    nested = tmp_path / "2026" / "q1"
    nested.mkdir(parents=True)
    (nested / "memo.txt").write_bytes(b"memo" * 100)
    return tmp_path


@pytest.fixture
def applied(objects, source):
    """연결 → 정의 → 스캔 → 선택 → 확정. 파이프라인이 도는 «전제»가 여기까지다."""
    scanner = FilesystemScanner(ConnectorSettings(connector_allowed_roots=str(source)))
    service = DataConnectorService(InMemorySpecStore(), scanner, objects=objects)

    connection = service.register_connection("계약 원천", str(source))
    spec = service.create_spec(f"계약 정의 {uuid.uuid4().hex[:6]}", connection.id)
    service.run_scan(service.start_scan(spec.id).id)

    files, _ = service.list_files(spec.id, limit=100)
    service.set_selected(spec.id, [f.id for f in files], selected=True)
    service.apply(spec.id)
    return service, spec


def collect(service, spec, objects):
    context = build_context(service, objects, engine_digest="sha256:test")
    request = StepRequest(
        run_id=f"run-{uuid.uuid4().hex[:12]}",
        step=StepName.COLLECT.value,
        partition=f"2026-08-13|{spec.id}",
        operation_version="1",
    )
    return context, run_step(context, request)


# ── (a) 원본이 «실제로» 옮겨진다 ─────────────────────────────────────
def test_the_original_bytes_land_in_object_storage(applied, objects) -> None:
    service, spec = applied
    _, manifest = collect(service, spec, objects)

    assert manifest.status == "succeeded"
    assert manifest.record_count == 2

    targets = {t.file.path: t for t in service.targets_of(spec.id)}
    stored = objects.get_bytes(targets["report.pdf"].object_key)
    assert stored == BIG, "원본 바이트가 그대로 올라가지 않았다"
    assert targets["report.pdf"].source_hash == f"sha256:{hashlib.sha256(BIG).hexdigest()}"


def test_the_key_mirrors_the_source_tree(applied, objects) -> None:
    """해시 배치보다 낫다 — 사고가 났을 때 filer UI 에서 눈으로 따라갈 수 있다."""
    service, spec = applied
    collect(service, spec, objects)
    keys = {t.file.path: t.object_key for t in service.targets_of(spec.id)}
    assert keys["2026/q1/memo.txt"] == f"sources/{spec.id}/2026/q1/memo.txt"


# ── (b) 산출물은 포인터다 ────────────────────────────────────────────
def test_documents_carry_pointers_not_content(applied, objects) -> None:
    """**본문이 들어가면 «가장 큰 파일에서만» 죽는다.** 재현이 어려운 종류다."""
    service, spec = applied
    context, manifest = collect(service, spec, objects)

    ref = manifest.output_of(ArtifactKind.DOCUMENTS.value)
    rows = ArtifactStore(objects).read(ref)

    for row in rows:
        assert row["object_key"], "포인터가 없다"
        assert row["source_hash"].startswith("sha256:")
        assert not row.get("text"), f"본문이 아티팩트에 들어갔다: {row['source_id']}"

    body = json.dumps(rows, ensure_ascii=False).encode()
    assert len(body) < len(BIG), "산출물이 원본만큼 크다 — 포인터가 아니다"


def test_labels_carry_the_source_axis(applied, objects) -> None:
    """파티션의 원천 축이 산출물에도 남아야 「어느 spec 의 것인가」에 답한다."""
    service, spec = applied
    _, manifest = collect(service, spec, objects)
    rows = ArtifactStore(objects).read(manifest.output_of(ArtifactKind.DOCUMENTS.value))
    assert {row["labels"]["source"] for row in rows} == {spec.id}


# ── (c) 재실행 ───────────────────────────────────────────────────────
def test_running_twice_does_not_copy_the_original_again(applied, objects) -> None:
    """재실행 비용이 파일 수에 비례하면 큰 원천에서 감당이 안 된다."""
    service, spec = applied
    collect(service, spec, objects)
    first = {t.file.path: t.collected_at for t in service.targets_of(spec.id)}

    collect(service, spec, objects)
    second = {t.file.path: t.collected_at for t in service.targets_of(spec.id)}

    assert first == second, "이미 수집된 파일을 다시 옮겼다"


# ── (d) 매니페스트 ───────────────────────────────────────────────────
def test_the_manifest_is_kept_for_lineage(applied, objects) -> None:
    service, spec = applied
    _, manifest = collect(service, spec, objects)

    kept = ArtifactStore(objects).get_manifest(
        manifest.run_id, manifest.partition, StepName.COLLECT.value
    )
    assert kept is not None and kept.external_id == manifest.external_id
    assert kept.operation and kept.operation.engine_digest == "sha256:test"


# ── 전제 ─────────────────────────────────────────────────────────────
def test_an_unapplied_spec_is_refused(objects, source) -> None:
    """확정 전에 수집이 시작되면 «고르는 중»인 목록이 대상이 된다."""
    scanner = FilesystemScanner(ConnectorSettings(connector_allowed_roots=str(source)))
    service = DataConnectorService(InMemorySpecStore(), scanner, objects=objects)
    connection = service.register_connection("미확정", str(source))
    spec = service.create_spec("draft", connection.id)
    service.run_scan(service.start_scan(spec.id).id)

    with pytest.raises(Exception, match="확정"):
        SpecConnector(service).ingest([spec.id])
