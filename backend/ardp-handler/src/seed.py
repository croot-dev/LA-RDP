"""샘플 데이터. 스키마와 run 모델을 직접 확인하는 용도.

`python -m src seed [--reset]` 이 진행 단계가 다른 Job 셋을 생성. 컴포넌트 · 콜백 없이
행만 만듦.

    Job 1  7월 배포   DONE     6단계 모두 COMPLETED. 계보 전체
    Job 2  8월 배포   RUNNING  추출 1건 FAILED(시도 3회) · 의미 분석 2건 RUNNING
    Job 3  9월 초안   DRAFT    1단계 run 이 REGISTERED. 등록만 된 대상 목록

카탈로그(`orc_component` · `orc_component_module` · `orc_run_type`)는 DDL 이 미리 넣음.

`Transitions` 를 거치지 않고 SQL 을 직접 실행. 어댑터 계층이 바뀌는 중에도 스키마를
보여 줄 수 있어야 하기 때문.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Json

from . import identity
from .settings import OrchestratorSettings

#: 시드 Job 제목 접두사. `--reset` 이 이것으로 삭제 대상을 찾음.
MARK = "[seed]"

#: 시드 URI 의 버킷. 설정 `s3_bucket` 과 무관한 고정값.
BUCKET = "ardp"

_TERMINAL = frozenset({"COMPLETED", "FAILED", "ABORTED"})

#: 파이프라인 6단계의 `(component_nm, module_nm, run_type)`. 정본은 `stages/table.py`.
#: `module_id` 는 bigserial 이라 상수로 둘 수 없어 이름으로 카탈로그를 조회.
ORDER = (
    ("ardp-connector", "main", "1-file"),
    ("ardp-extractor", "main", "1-file"),
    ("ardp-domain-context-semantic", "semantic_analysis", "1-file"),
    ("ardp-domain-context-relation", "relation_analysis", "n-file"),
    ("ardp-packager", "bundling", "n-file"),
    ("ardp-packager", "publishing", "n-file"),
)


def seed(reset: bool = False) -> int:
    """진행 단계가 다른 Job 셋 생성 후 결과 출력.

    Args:
        reset: `True` 면 이전 시드 Job 을 먼저 삭제(run 은 CASCADE).
    """
    settings = OrchestratorSettings()
    with psycopg.connect(settings.pg_dsn, row_factory=dict_row) as conn:
        if reset:
            removed = conn.execute(
                "DELETE FROM ardp.orc_job WHERE title LIKE %s RETURNING job_id", (MARK + "%",)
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
    """`ORDER` 각 단계에 카탈로그의 `module_id` · `component_id` 를 붙인 목록.

    `module_id` 는 run 이 가리키는 값, `component_id` 는 산출물 경로의 한 부분.

    Raises:
        RuntimeError: 카탈로그에 없는 단계가 있을 때. migrate 미적용 의심.
    """
    rows = conn.execute(
        "SELECT m.module_id, m.module_nm, c.component_id, c.component_nm"
        "  FROM ardp.orc_component_module m"
        "  JOIN ardp.orc_component c ON c.component_id = m.component_id"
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
    """6단계가 모두 끝난 Job. `publishing` 의 `output_uri` 가 팩 전달 위치."""
    job_id = _job(conn, "7월 정기 배포", "RUNNING", {"domain_code": "insurance"})
    source_id, destination_id = _connections(conn, job_id)
    made = 0
    inputs = _sources(job_id, ["2026_07_약관_생명.pdf", "2026_07_약관_손해.pdf"])
    # `inputs` 와 같은 순서의 문서 ID. 수집 run 이 정하고 1-file 단계가 물려받음.
    docs: list[str | None] = [None] * len(inputs)

    for i, st in enumerate(stage):
        if st["run_type"] == "n-file":
            # 배리어. 앞 단계가 여러 건이어도 1건으로 합침. Job 단위라 문서 ID 없음.
            inputs = [_bundle(job_id) if st["module_nm"] == "publishing" else _job_prefix(job_id)]
            docs = [None]
        outputs = []
        made_docs = []
        for source, doc_id in zip(inputs, docs, strict=True):
            run_id = _run(
                conn,
                job_id,
                st,
                source,
                status="COMPLETED",
                minutes=600 - i * 90,
                job_connection_id=_conn_for(st, source_id, destination_id),
                doc_id=doc_id,
            )
            outputs.append(_result(job_id, st, run_id))
            made_docs.append(run_id if i == 0 else doc_id)
            made += 1
        inputs, docs = outputs, made_docs

    conn.execute(
        "UPDATE ardp.orc_job SET status = 'DONE', status_changed_at = now() WHERE job_id = %s",
        (job_id,),
    )
    return made


def _running_job(conn, stage) -> int:
    """진행 중인 Job. 추출 1건이 확정 실패하고 의미 분석 2건이 RUNNING."""
    job_id = _job(conn, "8월 정기 배포", "RUNNING", {"domain_code": "insurance"})
    source_id, destination_id = _connections(conn, job_id)
    made = 0

    ingest = stage[0]
    extracted = []
    for source in _sources(
        job_id, ["2026_08_약관_생명.pdf", "2026_08_약관_손해.pdf", "2026_08_특약.pdf"]
    ):
        run_id = _run(
            conn,
            job_id,
            ingest,
            source,
            status="COMPLETED",
            minutes=95,
            job_connection_id=source_id,
        )
        # 수집 run_id 가 곧 문서 ID (017).
        extracted.append((_result(job_id, ingest, run_id), run_id))
        made += 1

    extract = stage[1]
    analyzed_inputs = []
    for i, (source, doc_id) in enumerate(extracted):
        if i == 2:
            # 세 번 시도 후 확정 실패. 시도마다 행이 있어 사유가 각각 남음.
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
                    status_msg=why,
                    doc_id=doc_id,
                )
                made += 1
            continue
        run_id = _run(conn, job_id, extract, source, status="COMPLETED", minutes=55, doc_id=doc_id)
        analyzed_inputs.append((_result(job_id, extract, run_id), doc_id))
        made += 1

    # 성공한 추출 파일마다 의미 분석 run 1건.
    for source, doc_id in analyzed_inputs:
        _run(conn, job_id, stage[2], source, status="RUNNING", minutes=8, doc_id=doc_id)
        made += 1
    return made


def _draft_job(conn, stage) -> int:
    """저장만 하고 시작하지 않은 Job.

    1단계 run 이 `REGISTERED` 상태로 대상 목록 역할. 별도 원장 테이블이 없는 이유.
    """
    job_id = _job(conn, "9월 정기 배포 (초안)", "DRAFT", {"domain_code": "insurance"})
    source_id, _ = _connections(conn, job_id)
    sources = _sources(job_id, ["2026_09_약관_초안.pdf", "2026_09_특약_초안.pdf"])
    for source in sources:
        _run(conn, job_id, stage[0], source, status="REGISTERED", job_connection_id=source_id)
    return len(sources)


# ── 행 만들기 ────────────────────────────────────────────────────────


def _job(conn, title: str, status: str, parameters: dict) -> int:
    row = conn.execute(
        "INSERT INTO ardp.orc_job (title, status, parameters) VALUES (%s, %s, %s) RETURNING job_id",
        (f"{MARK} {title}", status, Json(parameters)),
    ).fetchone()
    return int(row["job_id"])


def _conn_for(stage: dict, source_id: int, destination_id: int) -> int | None:
    """단계가 가리킬 접속 정보 사본. 수집(원천)과 발행(목적지)만 보유.

    추출부터 봉인까지는 입력이 handler 스토리지라 커넥션 없음.
    """
    if stage["module_nm"] == "publishing":
        return destination_id
    return source_id if stage["component_nm"] == "ardp-connector" else None


def _connections(conn, job_id: int) -> tuple[int, int]:
    """원천 · 목적지 접속 정보 사본 생성. `(source_id, destination_id)` 반환.

    Job 등록 시점에 고정되는 값. 커넥션 원본이 바뀌거나 삭제돼도 진행 중인 Job 이
    끝까지 돌게 하기 위함.
    """
    made = []
    for direction_type, origin, nm, config in (
        ("source", 3, "nas-archive", {"host": "10.253.9.190", "port": 15002}),
        ("destination", None, "10.253.9.190:15002", {"host": "10.253.9.190", "port": 15002}),
    ):
        row = conn.execute(
            """
            INSERT INTO ardp.orc_job_connection
                (job_id, direction_type, origin_connection_id, connection_nm, connection_type,
                 config, secret)
                 VALUES (%s, %s, %s, %s, 'ftp', %s, 'seed')
              RETURNING job_connection_id
            """,
            (job_id, direction_type, origin, nm, Json(config)),
        ).fetchone()
        made.append(int(row["job_connection_id"]))
    return made[0], made[1]


def _sources(job_id: int, names: list[str]) -> list[str]:
    """원천 안의 경로 목록. 1단계 run 의 `input_uri` 이자 `run_id` 재료.

    URI 가 아님. 서버는 `run.job_connection_id` 가 지정. 유형마다 형태가 달라
    (FTP 는 경로, PostgreSQL 은 `schema.table`) URI 로 감싸지 않음.
    """
    return [f"/archive/{job_id}/{name}" for name in names]


def _job_prefix(job_id: int) -> str:
    """`n-file` 단계 입력. Job 이 쌓은 산출물 전체의 프리픽스."""
    return f"s3://{BUCKET}/job/{job_id}/"


def _bundle(job_id: int) -> str:
    """봉인(`bundling`)이 만든 번들. `publishing` 이 목적지로 전달."""
    return f"s3://{BUCKET}/job/{job_id}/bundle.tar.gz"


def _result(job_id: int, stage: dict, run_id: str) -> str:
    """run 의 대표 산출물 URI. 다음 단계의 `input_uri`."""
    name = "bundle.tar.gz" if stage["module_nm"] == "bundling" else "result.json"
    # `/{job_id}/{component_id}/{run_id}/` 경로 규격(contracts/interface.md §2.2).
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
    status_msg: str | None = None,
    job_connection_id: int | None = None,
    doc_id: str | None = None,
) -> str:
    """run 한 행 생성. `run_id` 는 `identity.run_id()` 로 계산.

    `job_connection_id` 는 수집 · 발행 단계만 지정. `run_id` 재료라 빠지면 다른 서버의
    같은 경로가 같은 run 이 됨.

    `doc_id` 는 뒤 1-file 단계가 앞 run 에서 물려받은 값. 수집 run 은 자기 `run_id` 를
    쓰므로 여기서 결정(017).
    """
    run_id = identity.run_id(job_id, stage["module_id"], job_connection_id, input_uri)
    if stage["component_nm"] == "ardp-connector" and stage["module_nm"] == "main":
        doc_id = run_id
    now = datetime.now(UTC)
    registered = status == "REGISTERED"
    conn.execute(
        """
        INSERT INTO ardp.orc_run (run_id, job_id, module_id, run_type, status,
                              input_uri, output_uri, attempt_seq, status_msg,
                              job_connection_id, doc_id,
                              created_at, requested_at, completed_at)
             VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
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
            status_msg,
            job_connection_id,
            doc_id,
            now - timedelta(minutes=minutes + 5),
            None if registered else now - timedelta(minutes=minutes),
            now - timedelta(minutes=max(0, minutes - 5)) if status in _TERMINAL else None,
        ),
    )
    return run_id


# ── 결과 출력 ────────────────────────────────────────────────────────


def _report(settings: OrchestratorSettings) -> None:
    """Job · 시도 이력 · 단계별 run 수를 질의로 출력. 관리 ID 축으로 조회 가능함을 확인."""
    with psycopg.connect(settings.pg_dsn, row_factory=dict_row) as conn:
        print("  Job — 파일 수·배달 자리는 «질의»로 만든다 (컬럼이 아니다)")
        for r in conn.execute(
            """
            SELECT j.job_id, j.title, j.status,
                   (SELECT count(*) FROM ardp.orc_run r
                      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                     WHERE r.job_id = j.job_id AND r.run_type = '1-file'
                       AND m.module_nm = 'main'
                       AND m.component_id = (SELECT component_id FROM ardp.orc_component
                                              WHERE component_nm = 'ardp-connector')
                   ) AS files,
                   (SELECT count(*) FROM ardp.orc_run r WHERE r.job_id = j.job_id) AS runs,
                   (SELECT r.output_uri FROM ardp.orc_run r
                      JOIN ardp.orc_component_module m ON m.module_id = r.module_id
                     WHERE r.job_id = j.job_id AND m.module_nm = 'publishing'
                       AND r.status = 'COMPLETED' LIMIT 1) AS delivered
              FROM ardp.orc_job j ORDER BY j.job_id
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
            SELECT r.attempt_seq, r.status, r.status_msg
              FROM ardp.orc_run r
             WHERE r.run_id = (SELECT run_id FROM ardp.orc_run
                                WHERE status = 'FAILED' ORDER BY attempt_seq DESC LIMIT 1)
             ORDER BY r.attempt_seq
            """
        ).fetchall():
            print(f"   {r['attempt_seq']}차  {r['status']:<10} {r['status_msg']}")

        print()
        print("  단계별 run — component_nm · module_nm 은 «조인»해서 얻는다")
        for r in conn.execute(
            """
            SELECT c.component_nm, m.module_nm, r.run_type, r.status, count(*) AS n
              FROM ardp.orc_run r
              JOIN ardp.orc_component_module m ON m.module_id = r.module_id
              JOIN ardp.orc_component c ON c.component_id = m.component_id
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
