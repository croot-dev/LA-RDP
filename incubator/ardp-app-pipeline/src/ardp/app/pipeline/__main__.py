"""손으로 불러 보는 자리 — `doctor` · `demo` · `submit` (ADR 0010).

여섯 컴포넌트가 같은 이름의 명령을 갖는다. 이름이 컴포넌트마다 다르면 여섯 개를
각각 외워야 한다. `submit` 은 그 관례 밖의 이 모듈 전용 명령이다 — 실제 폴더를
파이프라인에 흘려 보기 위한 것이다.

    python -m ardp.app.pipeline doctor [--create-schema]
    python -m ardp.app.pipeline demo
    python -m ardp.app.pipeline submit --root <폴더> --title <이름>
    python -m ardp.app.pipeline start --job-id <id>

`[project.scripts]` 를 두지 않는 이유 — 라이브러리에 설치되는 명령을 주면
언젠가 누군가 운영에서 그것을 돌린다. `python -m` 은 사람이 «의도해야» 닿는다.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

import psycopg

from . import uri as uri_rules
from .adapters.repository import Repository, connect
from .adapters.storage import ObjectStore
from .settings import BudgetUnset, DatabaseSettings, PipelineSettings, S3Settings
from .stages import Context, discover, ingest
from .stages import submit as submit_stage
from .state import STAGES, JobFile, Status

OK = "  ok "
NO = "  ✗  "
HM = "  ─  "


def _env_line() -> str:
    """자기 환경에서 도는지 보여준다 (ADR 0006).

    루트 venv 에서 나온 초록은 「배포 가능」이 아니다 — 형제가 깔아 둔 패키지로
    돌고 있을 수 있다.
    """
    prefix = Path(sys.prefix)
    own = prefix.name == ".venv" and prefix.parent.name == "ardp-app-pipeline"
    where = "자기 환경" if own else "공유 환경 — 형제 패키지가 섞여 있을 수 있다"
    return f"  env  {prefix}  [{where}]"


# ── doctor ───────────────────────────────────────────────────────────


def doctor(create_schema: bool = False) -> int:
    print("[ardp-app-pipeline] doctor")
    print(_env_line())

    pipeline = PipelineSettings()
    database = DatabaseSettings()
    s3 = S3Settings()
    failures = 0

    print(f"{OK}단계 표              {len(STAGES)}단계 · {' → '.join(s.name for s in STAGES)}")

    # ── DB ──
    try:
        with connect(database.pg_dsn) as conn:
            repo = Repository(conn)
            if create_schema:
                repo.create_schema()
                print(f"{OK}스키마               생성/갱신했다")
            if repo.schema_exists():
                print(f"{OK}Postgres            ardp 스키마 준비됨")
                _print_queue(repo)
            else:
                print(f"{NO}Postgres            ardp.pipeline_file 이 없다 — --create-schema")
                failures += 1
    except psycopg.Error as exc:
        print(f"{NO}Postgres            닿지 않는다: {_brief(exc)}")
        failures += 1

    # ── 오브젝트 스토리지 ──
    try:
        store = ObjectStore(s3)
        store.ensure_bucket(pipeline.bucket)
        print(f"{OK}오브젝트 스토리지      s3://{pipeline.bucket}/")
    except Exception as exc:  # noqa: BLE001 — 무엇이 오든 「닿지 않는다」로 보고한다
        print(f"{NO}오브젝트 스토리지      닿지 않는다: {_brief(exc)}")
        failures += 1

    # ── 외주 ──
    # 없는 것을 «없다»고 말한다. 기본값으로 채워 두면 「설정했는데 안 된다」와
    # 「아직 없다」가 구분되지 않는다.
    for component in ("extract", "analyze"):
        try:
            url = pipeline.url_for(component)
            limit = pipeline.budget_for(component)
            print(f"{OK}외주 {component:<8}       {url} · 동시 {limit}건")
        except BudgetUnset as exc:
            print(f"{HM}외주 {component:<8}       {exc}")

    print(f"  ─ {'설 수 있다' if not failures else f'{failures}곳이 서지 않는다'}")
    return 1 if failures else 0


def _print_queue(repo: Repository) -> None:
    waiting = [(s, repo.pending(s)) for s in Status if s is not Status.FAILED]
    busy = ", ".join(f"{s.value}={n}" for s, n in waiting if n) or "비어 있다"
    print(f"{HM}대기열               {busy}")
    print(f"{HM}등록 대기            job_file {repo.pending_job_files()}건")


def _brief(exc: Exception) -> str:
    text = str(exc).strip().splitlines()
    return text[0][:120] if text else type(exc).__name__


# ── demo ─────────────────────────────────────────────────────────────


def demo() -> int:
    """로컬 파일 3건을 «실제로» 흘려 본다.

    수집까지는 끝까지 가고, 추출에서 멈춘다 — 외주가 아직 없기 때문이다.
    가짜를 끼워 초록으로 만들지 않는다. 멈추는 자리가 곧 「지금 어디까지 됐나」다.
    """
    print("[ardp-app-pipeline] demo")
    print(_env_line())

    database = DatabaseSettings()
    root = Path(tempfile.mkdtemp(prefix="ardp-pipeline-demo-"))
    names = ["a.txt", "b.txt", "c.txt"]
    for index, name in enumerate(names):
        (root / name).write_text(f"demo document {index}\n" * (index + 1), encoding="utf-8")
    print(f"{HM}원본                 {root} · {len(names)}건")

    try:
        with connect(database.pg_dsn) as conn:
            repo = Repository(conn)
            repo.require_schema()
            connection_id = _ensure_connection(
                conn, "demo-local", "file", {"root": str(root), "max_concurrency": 4}
            )
            print(f"{OK}커넥션               demo-local (connection_id={connection_id})")

            job_id = repo.create_job(
                title="demo",
                dest_type="file",
                dest_config={"path": str(root / "out")},
                files=[
                    JobFile(
                        job_file_id=0,
                        job_id=0,
                        connection_id=connection_id,
                        source="demo-local",
                        source_uri=f"file://demo-local/{name}",
                        #: 스캔이 만드는 값과 같은 형태다 — `size|mtime`.
                        #: 데모마다 mtime 이 달라 새 파일로 잡히고, 그래서
                        #: 두 번째 실행이 「이미 처리됨」으로 막히지 않는다.
                        source_version=(
                            f"{(root / name).stat().st_size}|{(root / name).stat().st_mtime_ns}"
                        ),
                    )
                    for name in names
                ],
            )
            print(f"{OK}Job                  job_id={job_id}")

            started = repo.start_job(job_id)
            print(f"{OK}Job 시작             {'RUNNING' if started else '실패'}")

            ctx = Context(
                repo=repo,
                settings=PipelineSettings(),
                run_ref="demo",
                store=ObjectStore(S3Settings()),
            )

            print(f"{OK}{discover(ctx, job_id=job_id)}")
            print(f"{OK}{ingest(ctx, connection_id=connection_id)}")

            try:
                print(f"{OK}{submit_stage(ctx, component='extract')}")
            except BudgetUnset as exc:
                print(f"{HM}extract_submit       {exc}")

            for row in repo.progress(job_id):
                print(
                    f"{HM}  {row.status.value:<20} {row.file_count}건"
                    f" (처리중 {row.in_progress_count})"
                )

    except psycopg.Error as exc:
        print(f"{NO}Postgres            닿지 않는다: {_brief(exc)}")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"{NO}{type(exc).__name__}: {_brief(exc)}")
        return 1

    print("  ─ 여기까지가 지금 실제로 도는 구간이다")
    return 0


def _ensure_connection(conn: psycopg.Connection, name: str, source_type: str, config: dict) -> int:
    """⚠️ `demo` · `submit` 전용.

    `source_connection` 은 **Data Connector 소유**라 이 모듈은 평소 읽기만 한다.
    그래서 이 INSERT 는 `Repository` 가 아니라 여기 있다 — 리포지토리에 쓰기를
    넣어 두면 언젠가 단계 코드가 그것을 부른다.
    """
    row = conn.execute(
        """
        INSERT INTO ardp.source_connection (name, source_type, config)
             VALUES (%s, %s, %s)
        ON CONFLICT (name) DO UPDATE SET config = EXCLUDED.config, updated_at = now()
          RETURNING connection_id
        """,
        (name, source_type, psycopg.types.json.Json(config)),
    ).fetchone()
    conn.commit()
    assert row is not None
    return row["connection_id"]


# ── submit ───────────────────────────────────────────────────────────


def submit_folder(root: Path, *, title: str, connection: str, dest: Path | None = None) -> int:
    """실제 폴더의 파일을 Job 으로 «등록만» 한다. 여기서 처리하지 않는다.

    Job 은 `DRAFT` 로 생성된다 — `start` 명령(또는 UI 의 start 액션)이 불려야
    `RUNNING` 이 되고, 그래야 `discover_sensor` 가 집어간다. 센서가 켜져 있어도
    (기본은 STOPPED — UI 의 Sensors 탭에서 직접 켜야 한다) `start` 전에는 움직이지
    않는다. `demo` 는 임시 파일을 만들어 파이프라인을 «끝까지 손으로» 불러 보는
    것이고, 이것은 실제 폴더를 등록해 두고 **Dagster 가 도는 것을 지켜보기**
    위한 것이다.
    """
    print("[ardp-app-pipeline] submit")
    print(_env_line())

    if not root.is_dir():
        print(f"{NO}폴더가 없다: {root}")
        return 1

    files = sorted(p for p in root.rglob("*") if p.is_file())
    if not files:
        print(f"{NO}폴더에 파일이 없다: {root}")
        return 1

    database = DatabaseSettings()
    try:
        with connect(database.pg_dsn) as conn:
            repo = Repository(conn)
            repo.require_schema()

            connection_id = _ensure_connection(
                conn, connection, "file", {"root": str(root), "max_concurrency": 4}
            )
            print(f"{OK}커넥션               {connection} (connection_id={connection_id})")

            job_files = [
                JobFile(
                    job_file_id=0,
                    job_id=0,
                    connection_id=connection_id,
                    source=connection,
                    #: 스캔이 만드는 것과 같은 형태 — {source_type}://{커넥션명}/{경로}.
                    source_uri=uri_rules.source_uri(
                        "file", connection, str(path.relative_to(root)).replace("\\", "/")
                    ),
                    size_bytes=path.stat().st_size,
                    #: `size|mtime` — 다시 돌려도 파일이 안 바뀌었으면 중복으로 잡힌다.
                    source_version=f"{path.stat().st_size}|{path.stat().st_mtime_ns}",
                )
                for path in files
            ]

            job_id = repo.create_job(
                title=title,
                dest_type="file",
                dest_config={"path": str(dest or (root / "_out"))},
                files=job_files,
            )
            print(f"{OK}Job                  job_id={job_id} · 파일 {len(job_files)}건")

    except psycopg.Error as exc:
        print(f"{NO}Postgres            닿지 않는다: {_brief(exc)}")
        return 1

    print(f"{HM}배포 목적지            {dest or (root / '_out')}")
    print(f"{HM}Job 은 DRAFT 다 — 시작하려면: python -m ardp.app.pipeline start --job-id {job_id}")
    print(f"{HM}Dagster UI 의 Sensors 탭에서 discover_sensor · ingest_sensor 를 켜 두면 진행된다")
    print(f"{HM}상태 확인              python -m ardp.app.pipeline doctor")
    return 0


# ── start ────────────────────────────────────────────────────────────


def start_job(job_id: int) -> int:
    """`DRAFT` Job 을 `RUNNING` 으로 — UI 의 "start" 액션과 같은 자리다."""
    print("[ardp-app-pipeline] start")
    database = DatabaseSettings()
    try:
        with connect(database.pg_dsn) as conn:
            repo = Repository(conn)
            started = repo.start_job(job_id)
    except psycopg.Error as exc:
        print(f"{NO}Postgres            닿지 않는다: {_brief(exc)}")
        return 1

    if not started:
        print(f"{NO}job_id={job_id} 는 DRAFT 가 아니다 — 이미 시작됐거나 없는 Job")
        return 1
    print(f"{OK}job_id={job_id}         RUNNING")
    return 0


# ── 진입점 ───────────────────────────────────────────────────────────


def _force_utf8() -> None:
    """Windows 콘솔의 기본 코드페이지(cp949)가 기호를 못 실어 «진단 도구가 죽는다».

    실제로 그랬다 — Postgres 가 안 뜬 상태를 보고하려던 `✗` 한 글자에서
    UnicodeEncodeError 가 나면서, 「닿지 않는다」 대신 트레이스백이 떴다.
    진단 도구가 진단 대상보다 먼저 죽으면 안 된다.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def main(argv: list[str] | None = None) -> int:
    _force_utf8()
    parser = argparse.ArgumentParser(prog="python -m ardp.app.pipeline")
    commands = parser.add_subparsers(dest="command", required=True)

    check = commands.add_parser("doctor", help="설정 · DB · 스토리지가 서는가")
    check.add_argument("--create-schema", action="store_true", help="ardp 스키마 DDL 적용")
    commands.add_parser("demo", help="로컬 파일 3건을 흘려 본다")

    up = commands.add_parser("submit", help="실제 폴더의 파일을 Job 으로 등록한다")
    up.add_argument("--root", required=True, type=Path, help="스캔할 폴더")
    up.add_argument("--title", required=True, help="Job 제목")
    up.add_argument("--connection", default="local", help="커넥션 이름 (기본: local)")
    up.add_argument("--dest", type=Path, default=None, help="배포 목적지 폴더 (기본: <root>/_out)")

    go = commands.add_parser("start", help="DRAFT Job 을 RUNNING 으로 시작한다")
    go.add_argument("--job-id", required=True, type=int, help="시작할 job_id")

    args = parser.parse_args(argv)
    if args.command == "doctor":
        return doctor(create_schema=args.create_schema)
    if args.command == "submit":
        return submit_folder(
            args.root, title=args.title, connection=args.connection, dest=args.dest
        )
    if args.command == "start":
        return start_job(args.job_id)
    return demo()


if __name__ == "__main__":
    raise SystemExit(main())
