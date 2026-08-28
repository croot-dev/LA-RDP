"""샘플 데이터 — 모델을 «눈으로» 확인하는 자리

`python -m ardp.app.orchestrator seed [--reset]` 이 Job 셋을 서로 다른 단계까지
밀어 넣는다. 컴포넌트도 콜백도 없이 **행만** 만든다.

    Job 1  7월 배포   DONE     5단계 전부 COMPLETED — 계보 한 바퀴
    Job 2  8월 배포   RUNNING  extract 에서 1건 FAILED · analyze 가 배리어로 RUNNING
    Job 3  9월 초안   DRAFT    1단계 run 이 REGISTERED — 등록만 된 대상 목록

카탈로그(`component` · `component_module` · `run_type`)는 DDL 이 이미 넣는다.

⚠️ **`Transitions` 를 안 거친다.** 시드는 「스키마가 이렇게 생겼다」를 보이는 것이
목적이라, 어댑터 계층이 바뀌는 중에도 돌아야 한다.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

import psycopg
from ardp.app.orchestrator import identity
from ardp.app.orchestrator.settings import OrchestratorSettings
from psycopg.rows import dict_row
from psycopg.types.json import Json

#: 시드가 만든 Job 을 알아보는 표시. `--reset` 이 이것으로 찾는다.
MARK = "[seed]"

BUCKET = "ardp"

_TERMINAL = frozenset({"COMPLETED", "FAILED", "ABORTED"})

#: 파이프라인 5단계. `(component_nm, module_nm)` 으로 카탈로그를 찾는다 —
#: `module_id` 는 bigserial 이라 여기 박아 둘 수 없다.
ORDER = (
    ("ardp-connector", "main", "1-file"),
    ("ardp-extractor", "main", "1-file"),
    ("ardp-domain-agent", "main", "n-file"),
    ("ardp-packager", "main", "n-file"),
    ("ardp-connector", "deliver", "n-file"),
)


def seed(reset: bool = False) -> int:
    """Job 셋을 서로 다른 단계까지 넣는다."""
    settings = OrchestratorSettings()
    with psycopg.connect(settings.pg_dsn, row_factory=dict_row) as conn:
        if reset:
            removed = conn.execute(
                "DELETE FROM ardp.job WHERE title LIKE %s RETURNING job_id", (MARK + "%",)
            ).fetchall()
            print(f"  이전 시드 Job {len(removed)}건 삭제 (run 은 CASCADE)")

        stage = _pipeline(conn)
        made = _finished_job(conn, stage) + _running_job(conn, stage) + _draft_job(conn, stage)
        conn.commit()

    print(f"  run {made}건 생성")
    print()
    _report(settings)
    return 0


def _pipeline(conn) -> list[dict]:
    """5단계를 **DB 에서** 읽는다. 코드 상수를 다시 적지 않는다.

    나오는 것은 `module_id`(run 이 가리키는 것)와 `component_id`(산출물 경로 한 칸).
    """
    rows = conn.execute(
        "SELECT m.module_id, m.module_nm, c.component_id, c.component_nm"
        "  FROM ardp.component_module m"
        "  JOIN ardp.component c ON c.component_id = m.component_id"
    ).fetchall()
    found = {(r["component_nm"], r["module_nm"]): r for r in rows}

    stage = []
    for component_nm, module_nm, run_type in ORDER:
        row = found.get((component_nm, module_nm))
        if row is None:
            raise RuntimeError(f"카탈로그에 없는 단계: {component_nm}/{module_nm} — migrate 확인")
        stage.append({**row, "run_type": run_type})
    return stage


# ── Job 셋 ───────────────────────────────────────────────────────────


def _finished_job(conn, stage) -> int:
    """5단계가 전부 끝난 Job. `deliver` 의 `output_uri` 가 「팩이 어디로 갔나」."""
    job_id = _job(conn, "7월 정기 배포", "RUNNING", {"destination_connection_id": 7})
    made = 0
    inputs = _sources(job_id, ["2026_07_약관_생명.pdf", "2026_07_약관_손해.pdf"])

    for i, st in enumerate(stage):
        if st["run_type"] == "n-file":
            #: 배리어 — 앞 단계가 여럿이어도 여기서 1건으로 접힌다.
            inputs = [_bundle(job_id) if st["module_nm"] == "deliver" else _job_prefix(job_id)]
        outputs = []
        for source in inputs:
            run_id = _run(conn, job_id, st, source, status="COMPLETED", minutes=600 - i * 90)
            outputs.append(_result(job_id, st, run_id))
            made += 1
        inputs = outputs

    conn.execute(
        "UPDATE ardp.job SET status = 'DONE', status_changed_at = now() WHERE job_id = %s",
        (job_id,),
    )
    return made


def _running_job(conn, stage) -> int:
    """돌고 있는 Job. 1건이 확정 실패했고, 배리어가 접혀 analyze 1건이 RUNNING."""
    job_id = _job(conn, "8월 정기 배포", "RUNNING", {"destination_connection_id": 7})
    made = 0

    ingest = stage[0]
    extracted = []
    for source in _sources(
        job_id, ["2026_08_약관_생명.pdf", "2026_08_약관_손해.pdf", "2026_08_특약.pdf"]
    ):
        run_id = _run(conn, job_id, ingest, source, status="COMPLETED", minutes=95)
        extracted.append(_result(job_id, ingest, run_id))
        made += 1

    extract = stage[1]
    for i, source in enumerate(extracted):
        #: 마지막 1건은 세 번 시도하고 확정 실패. run 행은 하나이고
        #: `attempt` 가 그 횟수를, `error` 가 마지막 사유를 갖는다.
        if i == 2:
            #: 세 번 시도하고 확정 실패 — **행이 셋이다.** 사유가 각자 남는다.
            #: 옛 모양(카운터 + error 하나)이면 마지막 한 줄로 뭉개졌을 것이다.
            for seq, (why, mins) in enumerate(
                (
                    ("연결이 끊겼다 — 읽는 중 EOF", 70),
                    ("OCR 엔진이 3페이지에서 죽었다", 55),
                    ("120분 동안 콜백 없음", 40),
                ),
                start=1,
            ):
                _run(
                    conn,
                    job_id,
                    extract,
                    source,
                    status="FAILED",
                    minutes=mins,
                    attempt_seq=seq,
                    error=why,
                )
                made += 1
            continue
        _run(conn, job_id, extract, source, status="COMPLETED", minutes=55)
        made += 1

    #: **배리어가 접힌 자리.** 앞 단계 여럿이 run 1건이 되고, 지금 컨테이너가 물고 있다.
    _run(conn, job_id, stage[2], _job_prefix(job_id), status="RUNNING", minutes=8)
    return made + 1


def _draft_job(conn, stage) -> int:
    """저장만 하고 아직 시작 안 한 Job.

    **1단계 run 이 `REGISTERED` 로 있다 — 이것이 대상 목록이다.**
    별도 원장 테이블을 두지 않은 이유가 여기 보인다.
    """
    job_id = _job(conn, "9월 정기 배포 (초안)", "DRAFT", {"domain_code": "insurance"})
    sources = _sources(job_id, ["2026_09_약관_초안.pdf", "2026_09_특약_초안.pdf"])
    for source in sources:
        _run(conn, job_id, stage[0], source, status="REGISTERED")
    return len(sources)


# ── 행 만들기 ────────────────────────────────────────────────────────


def _job(conn, title: str, status: str, parameters: dict) -> int:
    row = conn.execute(
        "INSERT INTO ardp.job (title, status, parameters) VALUES (%s, %s, %s) RETURNING job_id",
        (f"{MARK} {title}", status, Json(parameters)),
    ).fetchone()
    return int(row["job_id"])


def _sources(job_id: int, names: list[str]) -> list[str]:
    """원천 파일의 완전한 URI. **1단계 run 의 `input_uri` 가 되고 그것이 신원이다.**"""
    return [f"nas://nas-archive/{job_id}/{name}" for name in names]


def _job_prefix(job_id: int) -> str:
    """`n-file` 의 입력 — 개별 파일이 아니라 Job 이 쌓은 것 전부."""
    return f"s3://{BUCKET}/job/{job_id}/"


def _bundle(job_id: int) -> str:
    """packager 가 낸 번들. `deliver` 가 이것을 집어 목적지로 보낸다."""
    return f"s3://{BUCKET}/job/{job_id}/bundle.tar.gz"


def _result(job_id: int, stage: dict, run_id: str) -> str:
    """그 run 이 «실제로 쓴» 자리. 다음 단계의 `input_uri` 가 된다."""
    name = "bundle.tar.gz" if stage["component_nm"] == "ardp-packager" else "result.json"
    #: `/{job_id}/{component_id}/{run_id}/` — 계약 §1 의 경로 규격.
    return f"s3://{BUCKET}/job/{job_id}/{stage['component_id']}/{run_id}/{name}"


def _run(
    conn,
    job_id: int,
    stage: dict,
    input_uri: str,
    *,
    status: str,
    minutes: int = 0,
    attempt_seq: int = 1,
    error: str | None = None,
) -> str:
    """run 1행. `run_id` 는 «계산»한다 — 뽑지 않는다."""
    run_id = identity.run_id(job_id, stage["module_id"], input_uri)
    now = datetime.now(UTC)
    registered = status == "REGISTERED"
    conn.execute(
        """
        INSERT INTO ardp.run (run_id, job_id, module_id, run_type, status,
                              input_uri, output_uri, attempt_seq, error,
                              created_at, requested_at, completed_at)
             VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (run_id, attempt_seq) DO NOTHING
        """,
        (
            run_id,
            job_id,
            stage["module_id"],
            stage["run_type"],
            status,
            input_uri,
            _result(job_id, stage, run_id) if status == "COMPLETED" else None,
            attempt_seq,
            error,
            now - timedelta(minutes=minutes + 5),
            None if registered else now - timedelta(minutes=minutes),
            now - timedelta(minutes=max(0, minutes - 5)) if status in _TERMINAL else None,
        ),
    )
    return run_id


# ── 넣은 것을 그대로 보여준다 ────────────────────────────────────────


def _report(settings: OrchestratorSettings) -> None:
    """「축으로 물어볼 수 있다」가 여기서 확인된다."""
    with psycopg.connect(settings.pg_dsn, row_factory=dict_row) as conn:
        print("  Job — 파일 수·배달 자리는 «질의»로 만든다 (컬럼이 아니다)")
        for r in conn.execute(
            """
            SELECT j.job_id, j.title, j.status,
                   (SELECT count(*) FROM ardp.run r
                      JOIN ardp.component_module m ON m.module_id = r.module_id
                     WHERE r.job_id = j.job_id AND r.run_type = '1-file'
                       AND m.module_nm = 'main'
                       AND m.component_id = (SELECT component_id FROM ardp.component
                                              WHERE component_nm = 'ardp-connector')
                   ) AS files,
                   (SELECT count(*) FROM ardp.run r WHERE r.job_id = j.job_id) AS runs,
                   (SELECT r.output_uri FROM ardp.run r
                      JOIN ardp.component_module m ON m.module_id = r.module_id
                     WHERE r.job_id = j.job_id AND m.module_nm = 'deliver'
                       AND r.status = 'COMPLETED' LIMIT 1) AS delivered
              FROM ardp.job j ORDER BY j.job_id
            """
        ).fetchall():
            print(
                f"   {r['job_id']}  {r['status']:<8} 파일 {r['files']} · run {r['runs']:>2}"
                f"   {r['title']}"
            )
            if r["delivered"]:
                print(f"          배달됨 → {r['delivered']}")

        print()
        print("  시도 이력 — 재시도가 «새 행»이라 사유가 각자 남는다")
        for r in conn.execute(
            """
            SELECT r.attempt_seq, r.status, r.error
              FROM ardp.run r
             WHERE r.run_id = (SELECT run_id FROM ardp.run
                                WHERE status = 'FAILED' ORDER BY attempt_seq DESC LIMIT 1)
             ORDER BY r.attempt_seq
            """
        ).fetchall():
            print(f"   {r['attempt_seq']}차  {r['status']:<10} {r['error']}")

        print()
        print("  단계별 run — component_nm · module_nm 은 «조인»해서 얻는다")
        for r in conn.execute(
            """
            SELECT c.component_nm, m.module_nm, r.run_type, r.status, count(*) AS n
              FROM ardp.run r
              JOIN ardp.component_module m ON m.module_id = r.module_id
              JOIN ardp.component c ON c.component_id = m.component_id
             GROUP BY 1,2,3,4 ORDER BY 1,2,4
            """
        ).fetchall():
            print(
                f"   {r['component_nm']:<20} {r['module_nm']:<8} {r['run_type']:<7}"
                f" {r['status']:<11} {r['n']}"
            )


def main(argv: list[str] | None = None) -> int:
    return seed(reset="--reset" in (argv if argv is not None else sys.argv))


__all__ = ["MARK", "seed"]
