"""`python -m src` — `doctor` · `demo` 는 눈으로 보는 것, `serve` 는 서비스로 서는 것.

목차만 있는 팩은 신뢰의 대상이 아니라 «믿어 달라는 부탁»이다. 이 명령은 구획마다
digest 가 실제로 박히는지, 그리고 그 구획들이 매니페스트와 본문에 «둘 다» 있는지
보여준다 — 둘이 어긋나면 받는 쪽이 무결성을 확인할 수 없다.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

from .bundle import BundlePackager
from .console import line, run

SAMPLE_SECTIONS = {
    "documents": [
        {
            "source_id": "spec-demo/report.pdf",
            "source_uri": "sources/spec-demo/report.pdf",
            "source_hash": "sha256:" + "ab" * 32,
            "collected_at": "2026-08-13T02:00:00+00:00",
            "producer": "spec",
            "object_key": "sources/spec-demo/report.pdf",
            "byte_size": 393365,
        }
    ],
    "chunks": [
        {
            "chunk_id": "c-1",
            "source_id": "spec-demo/report.pdf",
            "ordinal": 0,
            "text": "분기 매출 요약",
        }
    ],
    "decisions": [
        {
            "subject_id": "c-1",
            "subject_kind": "chunk",
            "classification": "internal",
            "action": "allow",
            "rule_id": "default.allow",
            "rationale": "규칙 미해당",
            "policy_version": "demo-1",
        }
    ],
}


def _packed():
    packager = BundlePackager(pretty=True, publish_prefix="datapacks")
    #: 봉인에 필요한 것은 «어느 실행의 어느 파티션인가» 둘뿐이다.
    #: 옛 `StepRequest` 를 만들지 않는다 — 그 계약은 ADR 0012 로 사라졌다.
    request = SimpleNamespace(run_id="run-demo", partition="2026-08-13|spec-demo")
    return packager.pack(
        {
            "request": request,
            # 제품 오버레이 계층은 ADR 0004 로 사라졌다. packager 는 전부 기본값과
            # 함께 읽으므로 없으면 없는 대로 봉인된다.
            "product": None,
            "sections": SAMPLE_SECTIONS,
            "operations": [],
            "embedding": {},
        }
    )


def doctor() -> int:
    pack = _packed()
    sealed = all(str(d).startswith("sha256:") for d in pack.manifest.sections.values())
    line("봉인", f"{len(pack.manifest.sections)}개 구획", sealed)
    line("발행 대상", "bind(context) 전에는 발행하지 않는다", True)
    print("  ─ 설 수 있다" if sealed else "  ─ 설 수 없다")
    return 0 if sealed else 1


def demo() -> int:
    pack = _packed()
    document = json.loads(pack.body.decode("utf-8"))
    print(f"  pack_id      {pack.manifest.pack_id}")
    print(f"  레코드        {pack.record_count}")
    print("  구획 digest:")
    for name, digest in sorted(pack.manifest.sections.items()):
        present = "본문에 있음" if name in document else "**본문에 없다**"
        print(f"    {name:12} {str(digest)[:26]}…  {present}")
    print(f"  provenance   {len(pack.manifest.provenance)}건 (원본 해시가 뿌리)")
    return 0


def serve() -> int:
    """`python -m src serve` — HTTP 로 선다 (:8104). 봉인은 오케스트레이터 계보를 읽어 한다."""
    from .service import main

    main()
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-packager", {"doctor": doctor, "demo": demo, "serve": serve}))
