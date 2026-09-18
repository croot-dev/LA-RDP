"""잡 하나의 계보를 «눈으로» 본다 — 오케스트레이터 계보 API(OR-IF-014)만 부른다.

    python tools/lineage_check.py 81                       # 로컬 compose (:3071)
    python tools/lineage_check.py 81 --base http://10.240.1.10:3071

문서마다 어느 run 을 거쳐 어디까지 갔는지, 단계별 run 수, 팩이 어디 놓였는지를 찍는다.
표준 라이브러리만 쓴다 (fake_processor.py 와 같은 이유).
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request


def _get(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("job_id", type=int)
    p.add_argument("--base", default="http://localhost:3071", help="orchestrator-api 주소")
    a = p.parse_args(argv)

    graph = _get(f"{a.base}/jobs/{a.job_id}/lineage/graph")
    print(f"job {a.job_id}  {graph['job_status']}")
    for n in graph["nodes"]:
        counts = " ".join(f"{k}={v}" for k, v in sorted(n["counts"].items())) or "-"
        stubbed = [
            r for r in n["runs"] if (r.get("component_version") or "").startswith(("stub", "fake"))
        ]
        tag = "  ← 대역" if stubbed else ""
        print(f"  {n['sequence_no']}. {n['component_nm']}/{n['module_nm']:<20} {counts}{tag}")
    edges = ", ".join(
        f"{e['parent_sequence_no']}→{e['child_sequence_no']}×{e['count']}" for e in graph["edges"]
    )
    print(f"  간선: {edges or '없음'}")
    print(f"  pack_uri:      {graph['pack_uri']}")
    print(f"  published_uri: {graph['published_uri']}")

    page, n = 1, 0
    while True:
        body = _get(f"{a.base}/jobs/{a.job_id}/lineage/documents?page={page}&size=50")
        for d in body["documents"]:
            n += 1
            print(
                f"\n  문서 {d['source_path']}  {d['status']}@{d['last_stage_id']}  "
                f"hash={d['source_hash'] or '?'}  coverage={d['lineage_coverage']}"
            )
            for r in d["chain"]:
                ver = r.get("component_version") or "-"
                head = f"{r['sequence_no']}. {r['stage_id']:<9} {r['status']:<9}"
                print(f"      {head} {ver:<22} {r['output_uri'] or ''}")
        if page >= body["total_pages"]:
            break
        page += 1
    print(
        f"\n  문서 {n}/{body['total']}건 · 간선 잘림={body['edges_truncated']}"
        f" · 문서 잘림={body['documents_truncated']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
