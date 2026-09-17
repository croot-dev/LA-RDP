"""팩은 계보를 «되짚어» 봉인된다 — DB · S3 · HTTP 없이 (OR-IF-014 응답 모양 + 가짜 스토리지)

로렌이 준 실제 extractor 산출물(tools/samples/extractor/xcal5-docx)을 가짜 S3 에 놓고,
오케스트레이터가 줄 `lineage/documents` · `lineage/graph` 를 그대로 흉내 낸다.

  ① 모듈 기록 — 놓인 파일 전부의 sha256, 구성명세 대조(QA: converted.pdf 가 없다)
  ② provenance — 커넥터의 source_hash, 옮긴 바이트와의 대조
  ③ lineage — 입력 digest → 출력 digest 가 run 사이로 이어진다 (trace 가 원본에 닿는다)
  ④ execution — 대역이면 `stub+…` 그대로, 모델 · 프롬프트 sha 는 구성명세에서
  ⑤ manifest — 팩의 모든 파일이 digest 로 봉인된다. 나 자신(봉인 run)은 팩에 없다
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from ardp_packager.assemble import Target, assemble
from ardp_packager.codec import from_dict
from ardp_packager.contract import DataPackManifest
from ardp_packager.storage import Obj

REPO = Path(__file__).resolve().parents[4]
SAMPLE = REPO / "tools" / "samples" / "extractor" / "xcal5-docx"
JOB = 81
CON, EXT, SEM, REL, BUN = (f"{i:08x}-0000-5000-8000-000000000001" for i in range(1, 6))
DOCX = b"not really a docx"
DOCX_SHA = hashlib.sha256(DOCX).hexdigest()


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def list(self, prefix):
        return [
            Obj(uri=u, name=u[len(prefix) :], size=len(b))
            for u, b in sorted(self.objects.items())
            if u.startswith(prefix)
        ]

    def get(self, uri):
        return self.objects[uri]

    def put(self, uri, data):
        self.objects[uri] = data


def _run(run_id, seq, stage, comp, mod, output_uri, *, version, info=None, run_type="1-file"):
    return {
        "run_id": run_id,
        "stage_id": stage,
        "sequence_no": seq,
        "component_nm": comp,
        "module_nm": mod,
        "run_type": run_type,
        "status": "COMPLETED",
        "attempt_seq": 1,
        "input_uri": "x",
        "output_uri": output_uri,
        "component_version": version,
        "status_msg": json.dumps(info) if info else None,
        "lineage_info": info,
        "dispatch_engine_run_id": "dag-1",
        "requested_at": "2026-09-15T00:00:00+00:00",
        "completed_at": "2026-09-15T00:01:00+00:00",
    }


def _fixture():
    store = FakeStorage()
    con_prefix, ext_prefix = f"s3://ardp/job/{JOB}/3/{CON}/", f"s3://ardp/job/{JOB}/4/{EXT}/"
    sem_prefix, rel_prefix = f"s3://ardp/job/{JOB}/5/{SEM}/", f"s3://ardp/job/{JOB}/5/{REL}/"
    store.put(con_prefix + "XCAL5.docx", DOCX)
    for f in SAMPLE.iterdir():
        store.put(ext_prefix + f.name, f.read_bytes())
    store.put(sem_prefix + "stub.json", b'{"stub": true}')
    store.put(rel_prefix + "stub.json", b'{"stub": true}')
    chain = [
        _run(
            CON,
            1,
            "ingest",
            "ardp-connector",
            "main",
            con_prefix + "XCAL5.docx",
            version="0.1.0",
            info={"size_bytes": len(DOCX), "source_hash": DOCX_SHA},
        ),
        _run(
            EXT,
            2,
            "extract",
            "ardp-extractor",
            "main",
            ext_prefix + "document.json",
            version="stub+extract-0.5.3",
            info={
                "stub": True,
                "sample": "xcal5-docx",
                "inputs": [{"uri": con_prefix + "XCAL5.docx"}],
                "outputs": [
                    {"name": "document.json", "role": "primary"},
                    {"name": "ghost.json", "role": "artifact"},
                ],
                "steps": [{"name": "extract", "tool": "ardp-extractor/extract-0.5.3"}],
            },
        ),
        _run(
            SEM,
            3,
            "semantic",
            "ardp-domain-agent",
            "semantic_analysis",
            sem_prefix + "stub.json",
            version="fake-0.1.0",
            info={"stub": True},
            run_type="n-file",
        ),
        _run(
            REL,
            4,
            "relation",
            "ardp-domain-agent",
            "relation_extraction",
            rel_prefix + "stub.json",
            version="fake-0.1.0",
            info={"stub": True},
            run_type="n-file",
        ),
        {
            **_run(
                BUN,
                5,
                "package",
                "ardp-packager",
                "bundling",
                None,
                version=None,
                run_type="n-file",
            ),
            "status": "RUNNING",
        },
    ]
    docs = [
        {
            "source_id": CON,
            "source_path": "/upload/XCAL5.docx",
            "job_connection_id": 1,
            "source_hash": DOCX_SHA,
            "byte_size": len(DOCX),
            "status": "RUNNING",
            "last_stage_id": "package",
            "chain": chain,
            "lineage_coverage": "EXPLICIT",
        }
    ]
    graph = {
        "job_id": JOB,
        "job_status": "RUNNING",
        "nodes": [
            {
                "sequence_no": r["sequence_no"],
                "stage_id": r["stage_id"],
                "component_nm": r["component_nm"],
                "module_nm": r["module_nm"],
                "run_type": r["run_type"],
                "counts": {r["status"]: 1},
                "runs": [],
            }
            for r in chain
        ],
        "edges": [],
        "pack_uri": None,
        "published_uri": None,
    }

    class Orch:
        def documents(self, job_id):
            assert job_id == JOB
            return docs

        def graph(self, job_id):
            return graph

    return store, Orch()


def test_pack_is_assembled_from_lineage_and_sealed() -> None:
    store, orch = _fixture()
    target = Target.of(f"s3://ardp/job/{JOB}/7/{BUN}/")
    pack = assemble(target, orch, store)

    # ⑤ 봉인 — manifest 가 나머지 파일 전부를 digest 로 묶는다. 나 자신은 팩에 없다
    manifest = from_dict(DataPackManifest, json.loads(pack.files["manifest.json"]))
    assert set(manifest.sections) == set(pack.files) - {"manifest.json"}
    for path, digest in manifest.sections.items():
        assert digest == "sha256:" + hashlib.sha256(pack.files[path]).hexdigest(), path
    assert manifest.run_id == BUN and manifest.partition == str(JOB)
    assert not any(BUN in p for p in pack.files), "봉인 중인 run 자신이 모듈로 들어갔다"

    # ① 모듈 기록 — 파일 전부 + 구성명세 QA
    ext = json.loads(pack.files[f"modules/ardp-extractor/main/{EXT}.json"])
    names = {f["name"] for f in ext["files"]}
    assert {"document.json", "blocks.jsonl", "plan.json", "구성명세.json"} <= names
    assert ext["stub"] is True and ext["run"]["component_version"] == "stub+extract-0.5.3"
    assert ext["spec"]["processing"]["pipeline_version"] == "extract-0.5.3"
    assert "converted.pdf" in ext["qa"]["missing"], "구성명세가 적었는데 없는 파일을 QA 가 놓쳤다"
    assert ext["qa"]["mismatch"] == [], "샘플의 sha256 은 전부 맞아야 한다"
    assert "callback:ghost.json" in ext["qa"]["missing"], (
        "콜백이 놓았다고 한 파일이 없는데 QA 가 조용하다"
    )
    assert ext["steps"][0]["name"] == "extract" and ext["inputs"][0]["uri"].endswith(
        "XCAL5.docx"
    ), "LINEAGE_INFO 의 steps · inputs 가 모듈 기록에 안 실렸다"

    # ② provenance — 커넥터 해시와 옮긴 바이트의 대조
    (prov,) = json.loads(pack.files["provenance.json"])
    assert prov["source_hash"] == "sha256:" + DOCX_SHA and prov["byte_size"] == len(DOCX)
    assert prov["labels"]["connector_copy_verified"] == "yes"
    assert prov["producer"] == "ardp-connector/0.1.0"
    doc_json = json.loads((SAMPLE / "document.json").read_text(encoding="utf-8"))
    assert doc_json["source"]["sha256"] != DOCX_SHA, (
        "(샘플은 다른 원본이다 — 두 계보의 이음쇠가 «다르다»는 것도 팩에서 보여야 한다)"
    )

    # ③ lineage — 역방향 접기가 원본에 닿는다
    lineage = json.loads(pack.files["lineage.json"])
    by_step = {e["step"]: e for e in lineage}
    assert by_step["ardp-connector/main"]["input_digests"] == ["sha256:" + DOCX_SHA]
    assert (
        by_step["ardp-extractor/main"]["input_digests"]
        == by_step["ardp-connector/main"]["output_digests"]
    )
    assert set(by_step["ardp-domain-agent/semantic_analysis"]["input_digests"]) == set(
        by_step["ardp-extractor/main"]["output_digests"]
    )
    doc_digest = next(f["sha256"] for f in ext["files"] if f["name"] == "document.json")
    trace = manifest.trace(doc_digest)
    assert [e.step for e in trace] == ["ardp-extractor/main", "ardp-connector/main"]

    # ④ execution — 대역 표시 · 모델 · 프롬프트
    execution = {e["step"]: e for e in json.loads(pack.files["execution.json"])}
    ex = execution["ardp-extractor/main"]
    assert ex["operation_version"] == "stub+extract-0.5.3" and ex["parameters"]["stub"] is True
    assert ex["model_version"] and ex["prompt_version"], (
        "구성명세의 모델 · 프롬프트 sha 가 실행 기록에 없다"
    )
    assert ex["parameters"]["dispatch_engine_run_id"] == "dag-1"

    index = json.loads(pack.files["index.json"])
    assert index["stubbed"] == [
        "ardp-domain-agent/relation_extraction",
        "ardp-domain-agent/semantic_analysis",
        "ardp-extractor/main",
    ]
    assert (
        index["documents"][0]["modules"]["ardp-extractor/main"]
        == f"modules/ardp-extractor/main/{EXT}.json"
    )
    assert pack.summary["qa_issues"] >= 1


def test_target_rejects_a_non_run_prefix() -> None:
    import pytest

    with pytest.raises(ValueError):
        Target.of("s3://ardp/job/81/")
