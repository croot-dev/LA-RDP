"""조립 — 오케스트레이터의 계보를 되짚어 팩을 «봉인»한다.

팩은 «컴포넌트 · 모듈의 산출물» 단위로 묶인다 (2026-09-15 결정). 청크나 임베딩 같은
소비자 쪽 가공은 넣지 않는다 — 블록과 절이 원자이고 청킹은 받는 쪽의 결정이다.

    <output_uri>/
    ├── manifest.json        봉인 — 아래 파일 전부의 digest (contract.DataPackManifest)
    ├── index.json           목차 — 문서마다 어느 모듈 기록이 그 문서의 것인가
    ├── provenance.json      원천 — 커넥터가 옮긴 파일의 해시 · 크기 · 시각
    ├── lineage.json         잡 단위 계보 — run → run 의 입력 digest → 출력 digest
    ├── execution.json       실행 지문 — 컴포넌트 버전 · 시각 · 모델 · 프롬프트 · 엔진 run
    ├── governance.json      판정 — 아직 판정 run 이 없어 기본값 (숨기지 않는다)
    └── modules/<component>/<module>/<run_id>.json
                             모듈 한 실행이 놓은 파일 목록 + sha256 + 구성명세 + QA

두 계보가 여기서 만난다. 잡 단위(run 사이, `orc_run_edge`)는 이 팩이 말하고, 컴포넌트 안
(절 → 블록 → 위치)은 모듈이 놓은 `document.json` · `blocks.jsonl` 이 말한다. 이음쇠는
`provenance.source_hash == document.source.sha256` 과 `block_id` 다.

**추정하지 않는다.** 간선이 없으면 없다고, 대역이 처리했으면 `stub+…` 그대로,
구성명세가 적은 파일이 없으면 QA 에 적는다.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from .codec import to_dict
from .contract import (
    DataPackManifest,
    ExecutionRecord,
    GovernanceRecord,
    LineageEdge,
    ProvenanceRecord,
    digest_of,
)
from .storage import Storage

SPEC_FILE = "구성명세.json"
_RUN_PREFIX = re.compile(
    r"^s3://[^/]+/job/(?P<job>\d+)/(?P<component>\d+)/(?P<run>[0-9a-f-]{36})/$"
)


class Orchestrator(Protocol):
    """계보를 «답하는» 쪽 (OR-IF-014). HTTP 구현은 `service.py`, 테스트는 dict 가짜."""

    def documents(self, job_id: int) -> list[dict[str, Any]]: ...
    def graph(self, job_id: int) -> dict[str, Any]: ...


@dataclass(frozen=True)
class Target:
    """`POST /bundling/execute` 의 `output_uri` 에서 읽어 낸 «누구의 일인가»."""

    job_id: int
    component_id: int
    run_id: str
    prefix: str

    @classmethod
    def of(cls, output_uri: str) -> Target:
        m = _RUN_PREFIX.match(output_uri)
        if not m:
            raise ValueError(
                "output_uri 가 run 프리픽스 모양(s3://…/job/{job}/{component}/{run}/)이 "
                f"아니다: {output_uri!r}"
            )
        return cls(int(m["job"]), int(m["component"]), m["run"], output_uri)


@dataclass
class ModuleRecord:
    """모듈 한 실행이 놓은 것 — 팩의 `modules/…/<run_id>.json` 한 장."""

    run: dict[str, Any]
    files: list[dict[str, Any]] = field(default_factory=list)
    spec: dict[str, Any] | None = None
    #: 콜백 LINEAGE_INFO(component-surface.md §4)의 «컴포넌트 안» 과정 — 그대로 싣는다.
    #: 해석하지 않는다.
    steps: list[dict[str, Any]] = field(default_factory=list)
    inputs: list[dict[str, Any]] = field(default_factory=list)
    qa: dict[str, list[str]] = field(
        default_factory=lambda: {"missing": [], "undeclared": [], "mismatch": []}
    )
    stub: bool = False

    @property
    def path(self) -> str:
        r = self.run
        return f"modules/{r['component_nm']}/{r['module_nm']}/{r['run_id']}.json"

    @property
    def output_digests(self) -> tuple[str, ...]:
        return tuple(f["sha256"] for f in self.files)


@dataclass(frozen=True)
class Pack:
    """봉인된 팩 — 경로 → 바이트. `manifest.json` 이 나머지 전부를 digest 로 묶는다."""

    files: dict[str, bytes]
    manifest: DataPackManifest
    summary: dict[str, Any]


def assemble(
    target: Target, orchestrator: Orchestrator, storage: Storage, *, product: str = "ardp"
) -> Pack:
    """계보 → 팩. 순수 함수에 가깝다 — 바깥과의 접점은 두 프로토콜뿐."""
    docs = orchestrator.documents(target.job_id)
    graph = orchestrator.graph(target.job_id)

    # ── ① 모듈 기록 — run 마다 한 번. 같은 배리어 run 이 문서마다 나와도 한 번만 읽는다
    modules: dict[str, ModuleRecord] = {}
    parents: dict[str, set[str]] = {}
    for doc in docs:
        chain = doc["chain"]
        for i, run in enumerate(chain):
            if run["run_id"] == target.run_id or run["status"] != "COMPLETED":
                continue  # 나 자신(봉인 중)과 끝나지 않은 run 은 팩에 넣지 않는다
            if run["run_id"] not in modules:
                modules[run["run_id"]] = _module_record(run, storage)
            if i:
                parents.setdefault(run["run_id"], set()).add(chain[i - 1]["run_id"])

    # ── ② provenance — 뿌리(커넥터) run 하나가 원천 문서 하나
    provenance: list[ProvenanceRecord] = []
    for doc in docs:
        root = doc["chain"][0] if doc["chain"] else None
        rec = modules.get(root["run_id"]) if root else None
        provenance.append(
            ProvenanceRecord(
                source_id=doc["source_id"],
                source_uri=(root or {}).get("output_uri") or "",
                source_hash=_sha_prefixed(doc.get("source_hash")),
                collected_at=(root or {}).get("completed_at") or "",
                producer=f"{root['component_nm']}/{root.get('component_version') or 'unknown'}"
                if root
                else "",
                media_type=doc["source_path"].rsplit(".", 1)[-1].lower()
                if "." in doc["source_path"]
                else "",
                byte_size=int(doc.get("byte_size") or 0),
                labels={
                    "source_path": doc["source_path"],
                    "status": doc["status"],
                    "lineage_coverage": doc["lineage_coverage"],
                    "connector_copy_verified": _verified(doc, rec),
                },
            )
        )

    # ── ③ lineage · execution — run 마다 간선 하나, 실행 기록 하나
    ordered = sorted(modules.values(), key=lambda m: (m.run["sequence_no"], m.run["run_id"]))
    lineage: list[LineageEdge] = []
    execution: list[ExecutionRecord] = []
    for m in ordered:
        r = m.run
        step = f"{r['component_nm']}/{r['module_nm']}"
        if r["sequence_no"] == 1:
            inputs: tuple[str, ...] = (
                (_sha_prefixed(_info(r).get("source_hash")),) if _info(r).get("source_hash") else ()
            )
        else:
            inputs = tuple(
                d
                for p in sorted(parents.get(r["run_id"], ()))
                if p in modules
                for d in modules[p].output_digests
            )
        lineage.append(
            LineageEdge(
                operation_id=r["run_id"],
                step=step,
                input_digests=inputs,
                output_digests=m.output_digests,
            )
        )
        proc = (m.spec or {}).get("processing", {}) if m.spec else {}
        execution.append(
            ExecutionRecord(
                operation_id=r["run_id"],
                step=step,
                operation_version=r.get("component_version") or "unknown",
                engine_digest="",  # 컴포넌트가 이미지 digest 를 주지 않는다 — 비워 둔다
                started_at=r.get("requested_at") or "",
                ended_at=r.get("completed_at") or "",
                parameters={
                    "input_uri": r["input_uri"],
                    "attempt_seq": r["attempt_seq"],
                    "dispatch_engine_run_id": r.get("dispatch_engine_run_id"),
                    "stub": m.stub,
                    **({"processing": proc} if proc else {}),
                },
                model_version=",".join(proc.get("models", [])) or None,
                prompt_version=(proc.get("parameters") or {}).get("intent_prompt_sha256"),
            )
        )

    governance = GovernanceRecord(
        classification="internal",
        policy_version="0",
        decisions=(),
        approvals=(),
        usage={"note": "판정 단계가 파이프라인에 없다 — 기본값이다. 숨기지 않는다"},
    )

    # ── ④ 파일로 펼치고 봉인
    stages = [
        {
            k: n[k]
            for k in ("sequence_no", "stage_id", "component_nm", "module_nm", "run_type", "counts")
        }
        for n in graph.get("nodes", [])
    ]
    index = {
        "job_id": target.job_id,
        "job_status": graph.get("job_status"),
        "stages": stages,
        "documents": [
            {
                "source_id": d["source_id"],
                "source_path": d["source_path"],
                "source_hash": _sha_prefixed(d.get("source_hash")),
                "status": d["status"],
                "modules": {
                    f"{r['component_nm']}/{r['module_nm']}": modules[r["run_id"]].path
                    for r in d["chain"]
                    if r["run_id"] in modules
                },
            }
            for d in docs
        ],
        "modules": [m.path for m in ordered],
        "stubbed": sorted(
            {f"{m.run['component_nm']}/{m.run['module_nm']}" for m in ordered if m.stub}
        ),
    }
    files: dict[str, bytes] = {
        "index.json": _json(index),
        "provenance.json": _json([to_dict(p) for p in provenance]),
        "lineage.json": _json([to_dict(e) for e in lineage]),
        "execution.json": _json([to_dict(e) for e in execution]),
        "governance.json": _json(to_dict(governance)),
    }
    for m in ordered:
        files[m.path] = _json(
            {
                "run": m.run,
                "stub": m.stub,
                "files": m.files,
                "inputs": m.inputs,
                "steps": m.steps,
                "spec": m.spec,
                "qa": m.qa,
            }
        )

    manifest = DataPackManifest(
        pack_id=f"pack-{uuid.uuid5(uuid.NAMESPACE_URL, target.prefix).hex[:16]}",
        product=product,
        product_version="0.1.0",
        customer="_default",
        run_id=target.run_id,
        partition=str(target.job_id),
        created_at=datetime.now(UTC).isoformat(timespec="seconds"),
        sections={path: digest_of(data) for path, data in sorted(files.items())},
        provenance=tuple(provenance),
        governance=governance,
        lineage=tuple(lineage),
        execution=tuple(execution),
    )
    files["manifest.json"] = _json(to_dict(manifest))
    summary = {
        "pack_id": manifest.pack_id,
        "documents": len(docs),
        "modules": len(ordered),
        "stubbed": index["stubbed"],
        "qa_issues": sum(len(v) for m in ordered for v in m.qa.values()),
        "files": {
            p: manifest.sections[p]
            for p in ("index.json", "lineage.json", "execution.json", "provenance.json")
        },
    }
    return Pack(files=files, manifest=manifest, summary=summary)


# ── 모듈 한 실행 읽기 ────────────────────────────────────────────────


def _module_record(run: dict[str, Any], storage: Storage) -> ModuleRecord:
    """run 의 프리픽스 밑을 «전부» 읽어 sha256 을 잰다. 구성명세가 있으면 대조한다."""
    info = _info(run)
    rec = ModuleRecord(
        run=run,
        stub=bool(info.get("stub")),
        steps=[x for x in info.get("steps", []) if isinstance(x, dict)],
        inputs=[x for x in info.get("inputs", []) if isinstance(x, dict)],
    )
    prefix = _prefix_of(run.get("output_uri"))
    if not prefix:
        rec.qa["missing"].append("output_uri 없음")
        return rec
    contents: dict[str, bytes] = {}
    for obj in storage.list(prefix):
        data = storage.get(obj.uri)
        contents[obj.name] = data
        rec.files.append(
            {"name": obj.name, "uri": obj.uri, "bytes": len(data), "sha256": digest_of(data)}
        )
    #: 콜백이 «놓았다»고 적은 것과 실제로 놓인 것을 대조한다 — 둘이 다르면 QA 에 적는다.
    declared_out = {
        o.get("name"): o for o in info.get("outputs", []) if isinstance(o, dict) and o.get("name")
    }
    for name, o in declared_out.items():
        if name not in contents:
            rec.qa["missing"].append(f"callback:{name}")
        elif o.get("sha256") and _sha_prefixed(o["sha256"]) != digest_of(contents[name]):
            rec.qa["mismatch"].append(f"callback:{name}")
    if SPEC_FILE in contents:
        try:
            spec = json.loads(contents[SPEC_FILE].decode("utf-8"))
        except ValueError as exc:
            rec.qa["mismatch"].append(f"{SPEC_FILE}: JSON 아님 ({exc})")
            spec = None
        if isinstance(spec, dict):
            rec.spec = {k: spec[k] for k in ("processing", "files", "authoritative") if k in spec}
            declared = {f.get("name"): f for f in spec.get("files", []) if isinstance(f, dict)}
            for name, f in declared.items():
                if name not in contents:
                    rec.qa["missing"].append(name)
                elif f.get("sha256") and f["sha256"] != hashlib.sha256(contents[name]).hexdigest():
                    rec.qa["mismatch"].append(name)
            for name in contents:
                if name not in declared and name != SPEC_FILE:
                    rec.qa["undeclared"].append(name)
    return rec


def _verified(doc: dict[str, Any], root: ModuleRecord | None) -> str:
    """커넥터가 «옮긴» 바이트의 해시가 콜백의 `source_hash` 와 같은가. 못 재면 «unknown»."""
    want = _sha_prefixed(doc.get("source_hash"))
    if not want or root is None or not root.files:
        return "unknown"
    return "yes" if any(f["sha256"] == want for f in root.files) else "no"


def _prefix_of(output_uri: str | None) -> str | None:
    """콜백의 `output_uri` 는 대표 파일 «하나»다 — 그 run 의 프리픽스는 그 파일의 폴더."""
    if not output_uri or not output_uri.startswith("s3://"):
        return None
    return output_uri if output_uri.endswith("/") else output_uri.rsplit("/", 1)[0] + "/"


def _info(run: dict[str, Any]) -> dict[str, Any]:
    info = run.get("lineage_info")
    return info if isinstance(info, dict) else {}


def _sha_prefixed(value: Any) -> str:
    if not isinstance(value, str) or not value:
        return ""
    return value if value.startswith("sha256:") else f"sha256:{value}"


def _json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode("utf-8")


__all__ = ["Orchestrator", "Pack", "Target", "assemble"]
