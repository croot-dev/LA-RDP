"""선점 공정성 — 같은 우선순위 안에서는 Job 마다 돌아가며 집는다 (설계 0008 R3).

정렬이 `created_at` 뿐이면 파일 1만 개 Job 이 뒤에 온 작은 Job 을 다 막는다. Job 마다 자기 안의
순번을 매기고 «우선순위 → 순번» 으로 집으므로, 작은 Job 도 첫 배치에 들어간다. 우선순위
층은 그대로다 — 높은 Job 이 먼저인 것은 같다.
"""

from __future__ import annotations

from ardp_handler.adapters.transitions import Transitions

EXTRACTOR = ("ardp-extractor", "main")


def _claimed_jobs(repo: Transitions, limit: int) -> list[int]:
    module = repo.module(*EXTRACTOR)
    assert module is not None
    return [r.job_id for r in repo.claim(module, limit=limit, stale_minutes=30)]


def test_a_small_job_is_not_starved_by_a_big_one(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    big = make_job("큰 Job")
    make_runs(big, *EXTRACTOR, status="REQUESTED", count=10)
    small = make_job("뒤에 온 작은 Job")
    make_runs(small, *EXTRACTOR, status="REQUESTED", count=2)
    db.commit()

    claimed = _claimed_jobs(repo, limit=4)

    assert claimed.count(small) == 2, "작은 Job 이 큰 Job 뒤에서 굶었다"
    assert claimed.count(big) == 2


def test_priority_still_comes_first(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    low = make_job("낮음")
    make_runs(low, *EXTRACTOR, status="REQUESTED", count=3)
    high = make_job("높음")
    make_runs(high, *EXTRACTOR, status="REQUESTED", count=3)
    db.execute("UPDATE ardp.orc_job SET priority = 10 WHERE job_id = %s", (high,))
    db.commit()

    assert _claimed_jobs(repo, limit=3) == [high, high, high], "우선순위 층이 무너졌다"


def test_one_job_alone_uses_the_whole_budget(db, make_job, make_runs) -> None:
    repo = Transitions(db)
    only = make_job("혼자")
    make_runs(only, *EXTRACTOR, status="REQUESTED", count=5)
    db.commit()

    assert _claimed_jobs(repo, limit=5) == [only] * 5, "Job 이 하나뿐인데 예산을 다 못 썼다"
