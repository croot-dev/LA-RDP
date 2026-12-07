"""`python -m src` 운영 명령.

    doctor   기동 가능 여부. 의존 대상별로 개별 표시
    demo     파이프라인 단계표. 컴포넌트 · 모듈 · 묶음 단위 · 다음 단계
    status   현재 진행 상황. 단계 · 상태별 run 수
    migrate  소유 테이블 DDL 적용
    seed     샘플 Job 생성(`--reset` 으로 재생성)
    serve    콜백 · Job API 서버 기동 (:3071)

Dagster UI 없이 정의 로드 · 담당 컴포넌트 · 진행 건수를 확인하기 위함. UI 를 띄워야만
알 수 있으면 그 확인이 배포 뒤로 밀리기 때문.
"""

from __future__ import annotations

import sys
from importlib.resources import files
from pathlib import Path

import psycopg

from .adapters.component import ComponentClient, Transient
from .console import line, run
from .settings import OrchestratorSettings
from .stages.table import PIPELINE, next_stage
from .storage import ObjectStore

#: DDL 위치. 정본은 컴포넌트 루트 `schema/ddl/`. 컴포넌트를 교체하면 스키마 변경도
#: 함께 배포되어야 하기 때문.
#:
#: 소스 트리에서는 패키지(`src/`) 옆, 빌드된 휠에서는 force-include 로 패키지 안
#: (`src/schema/ddl`)에 위치하므로 둘 다 확인.
#: `importlib.resources` 기준인 이유는 저장소 구조를 가정한 `parents[N]` 계산이 네이티브
#: 아티팩트에서 깨지기 때문(규칙 4 · `test_08`). `files(__package__)` 는 `python -m src`
#: 로 뜨든 검사가 별칭으로 열든 자기 패키지를 가리킴.
_PKG = files(__package__)
SCHEMA_DIR = _PKG / "schema" / "ddl"
if not SCHEMA_DIR.is_dir():
    SCHEMA_DIR = Path(str(_PKG)).parent / "schema" / "ddl"

#: `doctor` 가 존재를 확인하는 테이블(`orc_` 접두사 생략). 카탈로그 셋 · Job · 접속 정보 사본 · run.
EXPECTED_TABLES = (
    "component",
    "component_module",
    "run_type",
    "job",
    "job_connection",
    "run",
    # 007. run 사이의 계보 간선.
    "run_edge",
)

#: 핵심 축 넷과 코드가 의존하는 컬럼. 마이그레이션이 덜 적용되면 첫 SQL 에서 실패하므로
#: `doctor` 에서 미리 확인.
EXPECTED_COLUMNS = (
    ("run", "job_id"),  # 축 ①
    ("component", "component_id"),  # 축 ②
    ("run", "run_id"),  # 축 ③
    ("run", "run_type"),  # 축 ④
    ("run", "module_id"),  # run 이 가리키는 모듈
    ("run", "attempt_seq"),  # 시도마다 한 행
    ("run", "status_msg"),
    ("job", "status_msg"),
    # 003 미적용 시 Job 등록이 첫 INSERT 에서 실패.
    ("run", "job_connection_id"),
    ("job_connection", "secret"),
    # 007 미적용 시 첫 콜백이 간선 INSERT 에서 실패.
    ("run", "component_version"),
    ("run", "retry_limit"),
    ("run_edge", "input_uri"),
)

#: 남아 있으면 안 되는 옛 스키마. 존재만 확인하고 부재를 확인하지 않으면 옛 스키마 위의
#: 새 코드가 정상으로 보이기 때문.
#:
#: - 옛 테이블 넷. 원장 · 대상 · 계보가 모두 `run` 하나로 통합됨
#: - `job.error` · `run.error`. `status_msg` 로 개명
DROPPED_TABLES = ("job_file", "pipeline_run", "pipeline_run_target", "pipeline_run_event")
DROPPED_COLUMNS = (("job", "error"), ("run", "error"))


def doctor() -> int:
    """정의 로드 · 설정 · DB · 콜백 · 담당 컴포넌트 · S3 를 개별 점검.

    한 줄로 뭉치면 어느 대상이 실패했는지 식별 불가. 형제 컴포넌트 미기동과 S3 접속
    실패는 기동 불가로 판정하지 않음.
    """
    ok = True

    try:
        from .definitions import defs

        jobs = len(list(defs.jobs or []))
        sensors = len(list(defs.sensors or []))
        assets = len(list(defs.assets or []))
        line("정의 로드", f"잡 {jobs}개 · 센서 {sensors}개 · 에셋 {assets}개", True)
    except Exception as exc:  # noqa: BLE001 — 어떤 예외든 로드 실패로 표시
        line("정의 로드", f"{type(exc).__name__}: {exc}", False)
        ok = False

    try:
        settings = OrchestratorSettings()
    except Exception as exc:  # noqa: BLE001
        line("설정", f"{type(exc).__name__}: {exc}", False)
        line("  ─", "루트 `.env` 에 키가 빠졌다. `.env.example` 이 목차다", None)
        return 1

    ok = _check_storage(settings) and ok

    # 콜백 주소는 컴포넌트가 접근하는 주소. 비면 컴포넌트가 완료를 알릴 곳이 없어
    # 모든 run 이 타임아웃까지 RUNNING 으로 남음.
    line(
        "콜백 주소",
        f"{settings.handler_callback_url}/callback/{{run_id}}?a={{attempt_seq}}&t={{token}}"
        f" (:{settings.handler_callback_port} 에서 듣는다)",
        bool(settings.handler_callback_url),
    )

    # 값 출력 금지. 비밀값이 로그 · 터미널 기록에 남으면 토큰 계산이 가능해지기 때문.
    line(
        "콜백 비밀값",
        f"ARDP_CALLBACK_SECRET 있음 ({len(settings.callback_secret)}자)"
        if settings.callback_secret
        else "비었다 — 콜백 신원 검사가 무의미해진다",
        bool(settings.callback_secret),
    )
    ok = bool(settings.callback_secret) and ok

    ok = _check_components(settings) and ok
    _check_object_store(settings)

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def _check_storage(settings: OrchestratorSettings) -> bool:
    """Postgres 접속 · 테이블 존재 · 마이그레이션 상태 점검."""
    try:
        with psycopg.connect(settings.pg_dsn, connect_timeout=3) as conn:
            line("Postgres", "진행 상태 보관소에 닿는다", True)
            # 접속뿐 아니라 테이블 존재까지 확인. 테이블이 없으면 첫 런의 첫 SQL 에서 실패.
            missing = _missing_tables(conn)
            line(
                "스키마",
                f"테이블 {len(EXPECTED_TABLES)}개 있다"
                if not missing
                else f"없는 테이블: {', '.join(missing)}",
                not missing,
            )
            if missing:
                return False
            stale = _missing_columns(conn) + _leftovers(conn)
            line(
                "마이그레이션",
                "핵심 축 넷 · 기대 컬럼 전부 있음"
                if not stale
                else f"어긋난 것: {', '.join(stale)} — `migrate` 를 돌린다",
                not stale,
            )
            return not stale
    except Exception as exc:  # noqa: BLE001
        line("Postgres", f"{type(exc).__name__}: {exc}", False)
        return False


def _check_object_store(settings: OrchestratorSettings) -> None:
    """산출물 저장소 접속 확인. 다운로드 URL API 전용이라 전체 판정에 미반영."""
    where = f"{settings.s3_endpoint}/{settings.s3_bucket}"
    if not settings.s3_endpoint or not settings.s3_presigned_url_host:
        line("S3", "ENDPOINT · PRESIGNED_URL_HOST 중 빈 값 — 다운로드 URL API 가 503", None)
        return
    try:
        ObjectStore(settings).check(settings.s3_bucket)
    except Exception as exc:  # noqa: BLE001 (모든 예외를 접속 실패로 표시)
        line("S3", f"{where} — {type(exc).__name__}: {exc}", None)
        return
    line("S3", f"{where} 에 닿는다 · Presigned URL 주소 {settings.s3_presigned_url_host}", True)


def _check_components(settings: OrchestratorSettings) -> bool:
    """단계마다 담당 컴포넌트의 `/health` 와 모듈 제공 여부를 개별 점검.

    작업 요청 전 `/health` 확인이 계약(contracts/interface.md §2.1). 같은 확인을 배포 전에 수행.

    | 상황 | 표시 | 이유 |
    |---|---|---|
    | 주소 없음 | 정보 | 아직 담당 없음. 고장 아님 |
    | 주소는 있으나 접속 불가 | 정보 | 형제 미기동이어도 handler 는 기동 가능. run 은 대기 |
    | 호출할 모듈을 제공하지 않음 | 실패 | 단계표 오류. 보내면 전부 404 |
    | 기동 중이고 모듈 제공 | 정상 | |

    형제 미기동을 실패로 판정하면 `doctor` 가 자기 상태가 아니라 형제 상태를 보고하게 됨.
    """
    ok = True
    for stage in PIPELINE:
        label = f"{stage.sequence_no}. {stage.component_nm}/{stage.module_nm}"
        url = settings.component_url(stage.component)
        if not url:
            line(label, f"주소 없음 (ARDP_{stage.component.upper()}_URL) — 아직 담당 없음", None)
            continue
        try:
            with ComponentClient(url, timeout=3.0) as client:
                report = client.health()
        except Transient as exc:
            # 실패로 세지 않음. 형제 미기동은 handler 의 기동 불가와 별개.
            line(label, f"{url} — 안 닿는다 ({exc}). 뜨면 대기열이 흘러간다", None)
            continue

        opens = report.opens(stage.module_nm)
        if opens is False:
            # handler 단계표가 없는 모듈을 가리키는 경우.
            line(
                label,
                f"«{stage.module_nm}» 모듈을 열지 않는다 (여는 것: {list(report.runs)})",
                False,
            )
            ok = False
        elif opens is None:
            line(label, f"{report.component_version} · runs 미보고 — 모듈 확인 불가", True)
        else:
            line(label, f"{report.component_version} · «{stage.module_nm}» 연다", True)
    return ok


def demo() -> int:
    """파이프라인 단계표와 run 모델 요약 출력."""
    print("  #  컴포넌트              모듈                  묶음       다음")
    for stage in PIPELINE:
        following = next_stage(stage.component_nm, stage.module_nm)
        nxt = f"{following.component_nm}/{following.module_nm}" if following else "(끝)"
        print(
            f"  {stage.sequence_no}  {stage.component_nm:<21} "
            f"{stage.module_nm:<21} {stage.run_type:<10} {nxt}"
        )
    print()
    print("  관리 ID 넷 — job_id · component_id · module_id · run_id.")
    print("  run_id = uuid5(job_id : module_id : input_uri)   ← 재료 셋, 만들기 «전»에 정해진다")
    print("  run_type 은 축이지만 key 가 아니다 — PK·FK·UK·run_id 재료 어디에도 안 쓴다.")
    print("  단계 신원은 (component_nm, module_nm) 짝 — packager 가 두 번 나온다.")
    print("  상태: REGISTERED → REQUESTED → RUNNING → COMPLETED | FAILED | ABORTED")
    print("  **재시도는 새 행이다** — (run_id, attempt_seq) 가 PK 라 사유가 시도마다 남는다.")
    print()
    print("  실행 요청은 POST /{모듈}/execute 이고,")
    print("  끝은 POST /callback/{run_id}?a={시도}&t={토큰} 으로 온다.")
    print("  RUNNING → COMPLETED 은 «콜백»이 하고, 그 트랜잭션이 다음 단계 run 을 만든다.")
    print("  n-file 단계는 배리어 — Job 의 앞단계가 전부 끝나야 1건이 생긴다.")
    return 0


def status() -> int:
    """단계 · 상태별 run 수 출력.

    폴링이 없어 콜백 유실은 RUNNING 수가 줄지 않는 것으로만 드러남.
    """
    from .adapters.transitions import Transitions, connect

    settings = OrchestratorSettings()
    with connect(settings.pg_dsn) as conn:
        rows = Transitions(conn).queue_depth()

    if not rows:
        line("run", "한 건도 없다", None)
        return 0

    print("  컴포넌트              모듈      상태           건수")
    for component_nm, module_nm, run_status, count in rows:
        print(f"  {component_nm:<21} {module_nm:<9} {run_status:<14} {count}")

    running = sum(n for _, _, s, n in rows if s == "RUNNING")
    waiting = sum(n for _, _, s, n in rows if s == "REQUESTED")
    print()
    line("보낸 뒤 답 대기", f"{running}건 — 이 수가 안 줄면 콜백 유실을 의심한다", None)
    line("제출 대기열", f"{waiting}건", None)
    line("타임아웃", f"{settings.execute_timeout_minutes}분 뒤 스윕이 되돌린다", None)
    return 0


def migrate() -> int:
    """`schema/ddl/*.sql` 중 미적용 파일을 번호 순으로 적용.

    인프라 담당자의 선행 작업 없이 컴포넌트 이미지만으로 스키마를 준비하기 위함.
    멱등이라 compose 가 `up` 마다 실행해도 안전.
    """
    scripts = pending_scripts(applied=set())
    if not scripts:
        line("DDL", "패키지에 .sql 이 없다 — 빌드에서 빠졌다", False)
        return 1
    settings = OrchestratorSettings()
    try:
        with psycopg.connect(settings.pg_dsn) as conn:
            applied = apply_pending(conn)
    except MigrationFailed as exc:
        line(exc.filename, f"실패 — 이 파일의 변경은 되돌렸다. {exc.__cause__}", False)
        return 1
    if not applied:
        line("DDL", "이미 최신. 적용할 마이그레이션이 없다", True)
    for name in applied:
        line(name, "적용", True)
    return 0


#: 적용한 파일 이름 기록 테이블. 없으면 카탈로그 INSERT 가 `up` 마다 다시 돌아 같은 이름의
#: 컴포넌트가 쌓임(2026-09-03 개발서버, 005 참고).
#: 커넥터의 `ardp.con_migrations` 와 같은 스키마라 `orc_` 접두사로 구분(006 참고).
#: 옛 이름 `ardp.orchestrator_migrations` 는 `apply_pending` 이 발견 시 개명.
_MIGRATIONS = "ardp.orc_migrations"

#: `migrate` 동시 실행을 직렬화하는 advisory lock 키. 고정값이면 충분.
_LOCK_KEY = 3071_0001

#: 기록 테이블 도입 전(2026-09-03, 1496d7e)에 있던 파일. 당시 `migrate` 는 기록 없이 매번
#: 전부 실행했으므로 005 의 흔적이 있는 DB 는 이 다섯이 모두 적용된 DB.
#: 그런 DB 에서 001 을 다시 돌리면 005 의 유니크 인덱스에 걸리므로 실행하지 않고 이름만
#: 기록(`_baseline`). 006 부터는 기록 테이블과 함께 도입되어 제외.
_PRE_RECORD_SCRIPTS = (
    "001_init.sql",
    "002_run_identity.sql",
    "003_job_connection.sql",
    "004_module_parameters.sql",
    "005_catalog_unique.sql",
)


class MigrationFailed(RuntimeError):
    """마이그레이션 실패. `filename` 은 멈춘 파일이고 그 파일의 트랜잭션은 이미 롤백됨."""

    def __init__(self, filename: str) -> None:
        super().__init__(f"{filename} 적용 실패")
        self.filename = filename


def pending_scripts(applied: set[str]) -> list:
    """`applied` 에 없는 `.sql` 파일을 번호 순으로 정렬한 목록.

    파일명 앞 번호를 정수로 비교. 같은 번호의 파일(`012_*`)끼리는 순서 미보장.
    """
    found = [p for p in SCHEMA_DIR.iterdir() if p.name.endswith(".sql") and p.name not in applied]
    return sorted(found, key=lambda p: int(p.name.split("_", 1)[0]))


def _baseline(conn: psycopg.Connection) -> set[str]:
    """기록 테이블 도입 전에 적용된 DB 이면 001~005 를 적용 완료로 기록.

    판단 근거는 005 의 유니크 인덱스 존재. 2026-09-07 개발서버에서 001~005 는 적용됐으나
    `orc_migrations` 가 비어 001 이 다시 실행되고 `component_nm_key` 에 걸려 `migrate` 가
    매번 실패한 사례 때문.

    006 이 개명한 인덱스 이름도 확인. 기록이 지워진 DB 에서 001 이 옛 이름의 테이블을 하나
    더 만드는 것보다 006 재실행이 파일 이름과 함께 실패하는 편이 원인 파악에 유리하기 때문.
    """
    marker = conn.execute(
        "SELECT to_regclass('ardp.component_nm_key') IS NOT NULL"
        "    OR to_regclass('ardp.orc_component_nm_key') IS NOT NULL"
    ).fetchone()
    present = marker["?column?"] if isinstance(marker, dict) else marker[0]
    if not present:
        return set()
    for name in _PRE_RECORD_SCRIPTS:
        conn.execute(f"INSERT INTO {_MIGRATIONS} (filename) VALUES (%s)", (name,))
    conn.commit()
    return set(_PRE_RECORD_SCRIPTS)


def apply_pending(conn: psycopg.Connection) -> list[str]:
    """미적용 파일만 적용하고 이름을 기록. 파일 하나가 트랜잭션 하나.

    두 번째 호출은 빈 목록 반환. 기록 테이블 도입 전의 DB 중 005 미적용 DB 는 001 이
    다시 돌고 005 가 중복을 지워 결과가 같음. 005 까지 적용된 DB 는 `_baseline` 이
    001~005 를 기록만 함.

    Returns:
        이번 호출에서 적용한 파일 이름 목록.

    Raises:
        MigrationFailed: 파일 하나가 실패했을 때. 그 파일만 롤백되고 앞서 적용한 파일은
            기록이 남아 다음 호출은 실패한 파일부터 재시도.
    """
    conn.execute("SELECT pg_advisory_lock(%s)", (_LOCK_KEY,))
    try:
        conn.execute("CREATE SCHEMA IF NOT EXISTS ardp")
        # 옛 이름의 기록 테이블을 CREATE 보다 먼저 개명. 006 에서 개명하면 아래 CREATE 가
        # 새 이름의 빈 테이블을 먼저 만들어 기록이 빈 것으로 보이고 001 부터 다시 실행되기 때문.
        conn.execute(
            "DO $$ BEGIN"
            "  IF to_regclass('ardp.orc_migrations') IS NULL THEN"
            "    ALTER TABLE IF EXISTS ardp.orchestrator_migrations RENAME TO orc_migrations;"
            "    ALTER TABLE IF EXISTS ardp.orc_migrations"
            "      RENAME CONSTRAINT orchestrator_migrations_pkey TO orc_migrations_pkey;"
            "  END IF;"
            "END $$"
        )
        conn.execute(
            f"CREATE TABLE IF NOT EXISTS {_MIGRATIONS} ("
            " filename text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.commit()
        rows = conn.execute(f"SELECT filename FROM {_MIGRATIONS}").fetchall()
        applied = {r["filename"] if isinstance(r, dict) else r[0] for r in rows}
        if not applied:
            applied = _baseline(conn)

        done: list[str] = []
        for path in pending_scripts(applied):
            try:
                conn.execute(path.read_text(encoding="utf-8"))
                conn.execute(f"INSERT INTO {_MIGRATIONS} (filename) VALUES (%s)", (path.name,))
                conn.commit()
            except psycopg.Error as exc:
                conn.rollback()
                raise MigrationFailed(path.name) from exc
            done.append(path.name)
        return done
    finally:
        # 실패한 트랜잭션에서는 unlock 도 실행 불가라 먼저 롤백.
        # advisory lock 은 세션 단위라 롤백으로 풀리지 않으므로 unlock 필요.
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
        conn.commit()


def _seed() -> int:
    """샘플 Job 생성. `--reset` 이면 이전 시드를 지우고 재생성.

    컴포넌트 · 콜백 없이 행만 생성. 테이블 구조 확인 목적.
    """
    from .seed import seed

    return seed(reset="--reset" in sys.argv)


def serve() -> int:
    """콜백(`OR-IF-001`)과 Job API(`OR-IF-003` 이후) 서버 기동.

    Dagster 와 별도 프로세스. 콜백 수신은 상시 필요하고 Dagster 런은 단발이기 때문.

    `http="h11"` 을 명시하는 이유는 선언한 의존성만으로 동작을 고정하기 위함.
    `pyproject.toml` 은 `uvicorn[standard]` 가 아닌 `uvicorn` 만 선언하는데, uvicorn 은
    설치된 `httptools` 가 있으면 자동 선택함. 공유 `.venv` 에 `__init__.py` 없이 설치된
    httptools 0.8.0 때문에 포트는 LISTENING 인데 모든 요청이 멈춰 콜백이 전부 유실된
    사례가 있음.
    """
    import uvicorn

    from .api import create_app

    settings = OrchestratorSettings()
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104 — 컨테이너 안이다. 밖은 배포가 정한다
        port=settings.handler_callback_port,
        log_level=settings.log_level.lower(),
        http="h11",
    )
    return 0


#: handler 소유 테이블 접두사(ddl/006). `EXPECTED_*` 는 접두사 없이 적고 조회 시 붙임.
_PREFIX = "orc_"


def _missing_tables(conn: psycopg.Connection) -> list[str]:
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'ardp'").fetchall()
    have = {r[0] for r in rows}
    return [name for name in EXPECTED_TABLES if _PREFIX + name not in have]


def _columns(conn: psycopg.Connection) -> set[tuple[str, str]]:
    rows = conn.execute(
        "SELECT table_name, column_name FROM information_schema.columns WHERE table_schema = 'ardp'"
    ).fetchall()
    return {(r[0], r[1]) for r in rows}


def _missing_columns(conn: psycopg.Connection) -> list[str]:
    have = _columns(conn)
    return [f"{t}.{c} 없음" for t, c in EXPECTED_COLUMNS if (_PREFIX + t, c) not in have]


def _leftovers(conn: psycopg.Connection) -> list[str]:
    """남아 있는 옛 스키마(`DROPPED_*`) 목록. 덜 적용된 마이그레이션 탐지용."""
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'ardp'").fetchall()
    tables = {r[0] for r in rows}
    out = [f"{name} 테이블 남음" for name in DROPPED_TABLES if name in tables]
    have = _columns(conn)
    out += [f"{t}.{c} 남음" for t, c in DROPPED_COLUMNS if (t, c) in have]
    return out


if __name__ == "__main__":
    sys.exit(
        run(
            "ardp-handler",
            {
                "doctor": doctor,
                "demo": demo,
                "status": status,
                "migrate": migrate,
                "seed": _seed,
                "serve": serve,
            },
        )
    )
