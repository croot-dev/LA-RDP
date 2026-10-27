"""한도 키를 공유하는 모듈의 in-flight 합산 (R1) · 모듈별 실행 타임아웃 (R4) — 설계 0008.

R1 — 의미 분석과 관계 분석은 컨테이너 하나(`dce`)다. 한도도 `ARDP_IN_FLIGHT_LIMIT_DCE` 하나다.
     한쪽이 처리 중인 수는 다른 쪽의 예산에서도 빠져야 한다 — 봉인 · 발행(`packager`)도 같다
R4 — 스윕은 모듈마다 자기 한계로 만료를 판정한다. 짧은 모듈만 걸리고 긴 모듈은 남는다
"""

from __future__ import annotations

from ardp_handler.adapters.transitions import Transitions
from ardp_handler.stages import external
from ardp_handler.stages.table import stage_of


def _module_id(repo: Transitions, component_nm: str, module_nm: str) -> int:
    module = repo.module(component_nm, module_nm)
    assert module is not None
    return module.module_id


def test_dce_modules_share_one_in_flight_count(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("공유 한도")
    make_runs(
        job_id, "ardp-domain-context-semantic", "semantic_analysis", status="RUNNING", count=3
    )
    make_runs(
        job_id,
        "ardp-domain-context-relation",
        "relation_analysis",
        status="RUNNING",
        count=1,
        run_type="n-file",
    )
    make_runs(job_id, "ardp-extractor", "main", status="RUNNING", count=5)

    relation = stage_of("ardp-domain-context-relation", "relation_analysis")
    semantic = stage_of("ardp-domain-context-semantic", "semantic_analysis")
    extractor = stage_of("ardp-extractor", "main")
    assert external._in_flight(repo, relation) == 4, "의미 분석의 처리 중 수가 안 세였다"
    assert external._in_flight(repo, semantic) == 4
    assert external._in_flight(repo, extractor) == 5, "다른 컨테이너가 섞였다"


def test_packager_modules_share_one_in_flight_count(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("봉인 · 발행")
    make_runs(job_id, "ardp-packager", "bundling", status="RUNNING", run_type="n-file")
    make_runs(job_id, "ardp-packager", "publishing", status="RUNNING", run_type="n-file")
    assert external._in_flight(repo, stage_of("ardp-packager", "publishing")) == 2


def test_the_sweep_uses_each_module_s_own_limit(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    job_id = make_job("모듈별 타임아웃")
    sent_40_minutes_ago = "now() - interval '40 minutes'"
    semantic = make_runs(
        job_id, "ardp-domain-context-semantic", "semantic_analysis", status="RUNNING"
    )
    relation = make_runs(
        job_id,
        "ardp-domain-context-relation",
        "relation_analysis",
        status="RUNNING",
        run_type="n-file",
    )
    db.execute(
        f"UPDATE ardp.orc_run SET requested_at = {sent_40_minutes_ago} WHERE job_id = %s",
        (job_id,),
    )

    per_module = {
        _module_id(repo, "ardp-domain-context-semantic", "semantic_analysis"): 30,
        _module_id(repo, "ardp-domain-context-relation", "relation_analysis"): 240,
    }
    expired = repo.expired(timeout_minutes=120, limit=100, per_module=per_module)
    assert [r.run_id for r in expired] == [semantic], "관계 분석(240분)이 40분에 잘렸다"

    assert repo.expired(timeout_minutes=120, limit=100) == [], "전역 120분인데 40분에 잘렸다"
    assert relation
