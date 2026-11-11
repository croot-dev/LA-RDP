"""컴포넌트별 KPI 집계 — 실제 Postgres 위에서 (`GET /kpis/components`).

집계는 SQL 이 `status_msg` 를 JSON 으로 풀어서 한다. 그 모양은 컴포넌트의 것이라
가짜 저장소로는 「JSON 이 아닌 사유 문자열」 · 「그 칸이 없는 콜백」에서 터지지 않는지를
볼 수 없다.

    ① 최신 시도로 센다 — 재시도 끝에 성공한 run 은 성공 1건
    ② 콜백이 실어 보낸 수를 합한다 (용량 · 파일 수 · Claim · 관계 쌍)
    ③ JSON 이 아닌 `status_msg` · 칸이 없는 콜백은 합에서 빠진다. 터지지 않는다
    ④ 한 건도 못 셌으면 `None`
    ⑤ API — 카드 넷, 버전, 마지막 팩
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta

from ardp_handler.adapters.transitions import Transitions
from ardp_handler.api import _postgres_repo, create_app
from ardp_handler.settings import OrchestratorSettings
from fastapi.testclient import TestClient

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")
RELATION = ("ardp-domain-context-relation", "relation_analysis")
BUNDLING = ("ardp-packager", "bundling")
PUBLISHING = ("ardp-packager", "publishing")


def _settings(postgres_dsn: str) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn=postgres_dsn,
        handler_callback_url="http://handler.test:3071",
        callback_secret="s",
        _env_file=None,
    )


def _ago(**delta: float) -> str:
    """픽스처는 시각을 «값» 으로 받는다 — SQL 식이 아니라 ISO 문자열을 준다."""
    return (datetime.now(UTC) - timedelta(**delta)).isoformat()


def _semantic_msg(*kinds: str) -> str:
    return json.dumps(
        {"status": "COMPLETED", "chunks": [{"id": "sec-1", "items": [{"type": k} for k in kinds]}]}
    )


def test_counts_use_the_latest_attempt(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("재시도 끝에 성공")
    retried = make_runs(job_id, *EXTRACTOR, status="FAILED", status_msg="EOF")
    make_runs(job_id, *EXTRACTOR, status="COMPLETED", run_id=retried, attempt_seq=2)
    make_runs(job_id, *EXTRACTOR, status="FAILED", status_msg="timeout")
    make_runs(job_id, *EXTRACTOR, status="RUNNING", requested_at="now()")
    make_runs(job_id, *EXTRACTOR, status="REQUESTED", count=2)
    db.commit()

    row = repo.module_stats()[EXTRACTOR]
    assert (row["completed"], row["failed"], row["running"], row["waiting"]) == (1, 1, 1, 2)


def test_sums_what_the_callbacks_carried(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("콜백의 수치")
    for size in (100, 250):
        make_runs(
            job_id, *CONNECTOR, status="COMPLETED", status_msg=json.dumps({"size_bytes": size})
        )
    lineage = {"document_management": {"lineage": {"file_count": 27, "total_size": 4000}}}
    make_runs(
        job_id,
        *EXTRACTOR,
        status="COMPLETED",
        status_msg=json.dumps(lineage),
        requested_at=_ago(seconds=30),
        completed_at=_ago(),
    )
    make_runs(
        job_id,
        *SEMANTIC,
        status="COMPLETED",
        status_msg=_semantic_msg("term", "term", "claim", "entity", "field"),
    )
    make_runs(job_id, *SEMANTIC, status="COMPLETED", status_msg=_semantic_msg("claim", "claim"))
    make_runs(
        job_id,
        *RELATION,
        status="COMPLETED",
        run_type="n-file",
        status_msg=json.dumps({"pairs": {"total": 6, "candidates": 4, "judged": 3}}),
    )
    db.commit()

    stats = repo.module_stats()
    assert stats[CONNECTOR]["size_bytes"] == 350
    assert (stats[EXTRACTOR]["file_count"], stats[EXTRACTOR]["total_size"]) == (27, 4000)
    assert 29 <= stats[EXTRACTOR]["avg_seconds"] <= 31
    semantic = stats[SEMANTIC]
    assert (semantic["terms"], semantic["claims"], semantic["entities"], semantic["fields"]) == (
        2,
        3,
        1,
        1,
    )
    assert (stats[RELATION]["pairs_total"], stats[RELATION]["pairs_judged"]) == (6, 3)


def test_a_callback_of_another_shape_is_left_out_not_fatal(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("모양이 다른 콜백")
    for msg in ("그냥 문자열", "{깨진 JSON", "[1, 2]", "null", json.dumps({"size_bytes": "큰 수"})):
        make_runs(job_id, *CONNECTOR, status="COMPLETED", status_msg=msg)
    make_runs(job_id, *CONNECTOR, status="COMPLETED")
    make_runs(job_id, *SEMANTIC, status="COMPLETED", status_msg=json.dumps({"chunks": "없음"}))
    #: 실패한 run 의 사유가 우연히 JSON 이어도 수치로 세지 않는다.
    make_runs(job_id, *CONNECTOR, status="FAILED", status_msg=json.dumps({"size_bytes": 999}))
    db.commit()

    stats = repo.module_stats()
    assert stats[CONNECTOR]["completed"] == 6
    assert stats[CONNECTOR]["size_bytes"] is None, "못 센 것을 0 이나 999 로 냈다"
    assert stats[SEMANTIC]["claims"] is None

    make_runs(job_id, *CONNECTOR, status="COMPLETED", status_msg=json.dumps({"size_bytes": 5}))
    db.commit()
    assert repo.module_stats()[CONNECTOR]["size_bytes"] == 5


def test_api_component_kpis(db, postgres_dsn, make_job, make_runs) -> None:
    repo = Transitions(db)
    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )

    empty = client.get("/kpis/components")
    assert empty.status_code == 200, empty.text
    assert [c["component"] for c in empty.json()["components"]] == [
        "connector",
        "extractor",
        "dce",
        "packager",
    ]
    assert all(c["kpis"] for c in empty.json()["components"]), "지표가 없는 카드가 있다"

    job_id = make_job("대시보드")
    make_runs(job_id, *CONNECTOR, status="COMPLETED", status_msg=json.dumps({"size_bytes": 7}))
    make_runs(job_id, *SEMANTIC, status="COMPLETED", status_msg=_semantic_msg("claim", "term"))
    old_pack = {"outputs": [{"role": "primary", "bytes": 1}], "inputs": [{"documents": 1}]}
    new_pack = {"outputs": [{"role": "primary", "bytes": 900}], "inputs": [{"documents": 3}]}
    other = make_job("앞선 Job")
    make_runs(
        other,
        *BUNDLING,
        status="COMPLETED",
        run_type="n-file",
        status_msg=json.dumps(old_pack),
        completed_at=_ago(days=1),
    )
    make_runs(
        job_id,
        *BUNDLING,
        status="COMPLETED",
        run_type="n-file",
        status_msg=json.dumps(new_pack),
        completed_at="now()",
    )
    make_runs(job_id, *PUBLISHING, status="COMPLETED", run_type="n-file")
    make_runs(other, *PUBLISHING, status="FAILED", run_type="n-file", status_msg="530 Login")
    packager = repo.module(*BUNDLING)
    repo.note_component_version(packager.component_id, "0.2.0")
    db.commit()

    body = client.get("/kpis/components").json()
    cards = {c["component"]: c for c in body["components"]}

    def values(component: str) -> dict:
        return {k["key"]: k["value"] for k in cards[component]["kpis"]}

    assert values("connector")["bytes_collected"] == 7
    assert cards["dce"]["component_nms"] == [SEMANTIC[0], RELATION[0]]
    assert values("dce")["claims_per_document"] == 1.0
    assert values("extractor")["files_produced"] is None
    assert cards["packager"]["component_version"] == "0.2.0"
    assert (cards["packager"]["completed"], cards["packager"]["failed"]) == (3, 1)
    assert values("packager") == {
        "packs_sealed": 2,
        "packs_published": 1,
        "publish_failed": 1,
        "delivery_success_rate": 50.0,
        "last_pack_bytes": 900,
        "last_pack_documents": 3,
    }
    assert {k["unit"] for c in cards.values() for k in c["kpis"]} <= {
        "count",
        "bytes",
        "percent",
        "seconds",
        "ratio",
    }


# ── Job 처리 추이 (`GET /kpis/jobs`) ─────────────────────────────────
#
#     ⑥ 날마다 한 줄 — 닫힌 Job 이 없는 날도 0 으로
#     ⑦ 재시도율은 «실패 뒤» 다시 시도된 run 만 센다
#     ⑧ 정책 판은 가장 최근 판 스냅샷의 것


def test_api_job_kpis(db, postgres_dsn, make_job, make_runs) -> None:
    client = TestClient(
        create_app(_settings(postgres_dsn), repo_factory=_postgres_repo(postgres_dsn))
    )
    empty = client.get("/kpis/jobs?days=3").json()
    assert [(d["done"], d["failed"]) for d in empty["days"]] == [(0, 0)] * 3
    assert empty["retry_rate"] is None and empty["policy_version"] is None
    assert client.get("/kpis/jobs?tz=Mars/Olympus").status_code == 422
    assert client.get("/kpis/jobs?days=0").status_code == 422

    done = [make_job(f"완료 {n}", status="DONE") for n in range(2)]
    failed = make_job("실패", status="FAILED")
    old = make_job("지난주", status="DONE")
    make_job("도는 중")
    db.execute(
        "UPDATE ardp.orc_job SET status_changed_at = %s WHERE job_id = %s", (_ago(days=1), failed)
    )
    db.execute(
        "UPDATE ardp.orc_job SET status_changed_at = %s WHERE job_id = %s", (_ago(days=30), old)
    )
    #: 실패 뒤 재시도 1건 · 범위 재수행(실패 없이 시도 2) 1건 · 한 번에 끝난 2건.
    retried = make_runs(done[0], *EXTRACTOR, status="FAILED", status_msg="EOF")
    make_runs(done[0], *EXTRACTOR, status="COMPLETED", run_id=retried, attempt_seq=2)
    rerun = make_runs(done[0], *EXTRACTOR, status="COMPLETED")
    make_runs(done[0], *EXTRACTOR, status="COMPLETED", run_id=rerun, attempt_seq=2)
    make_runs(done[1], *EXTRACTOR, status="COMPLETED", count=2)
    for version, when in (("gov-old", _ago(days=2)), ("gov-new", _ago())):
        make_runs(
            done[0] if version == "gov-old" else done[1],
            "ardp-governance",
            "policy_snapshot",
            status="COMPLETED",
            run_type="n-file",
            status_msg=json.dumps({"policy_version": version}),
            completed_at=when,
        )
    db.commit()

    body = client.get("/kpis/jobs?days=7").json()
    assert len(body["days"]) == 7
    assert body["days"] == sorted(body["days"], key=lambda d: d["date"])
    assert (body["days"][-1]["done"], body["days"][-1]["failed"]) == (2, 0)
    assert (body["days"][-2]["done"], body["days"][-2]["failed"]) == (0, 1)
    assert sum(d["done"] for d in body["days"]) == 2, "창 밖의 Job 을 셌다"
    #: run 6건(추출 4 + 판 스냅샷 2) 중 실패 뒤 재시도는 1건.
    assert body["retry_rate"] == 16.7
    assert body["policy_version"] == "gov-new"
