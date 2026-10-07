"""`python -m src` — 손으로 불러 볼 자리

    doctor   내가 설 수 있는가 — 항목을 «개별로» 표시
    demo     단계 한 장 — 어느 컴포넌트의 어느 모듈이 무엇을 하고, 다음은 무엇인가
    status   지금 무엇이 돌고 있나 — 살아 있는 run 수 · 단계별 대기열
    migrate  소유 테이블의 DDL 적용
    seed     샘플 Job 하나 — 모델을 «눈으로» 확인한다 (`--reset` 으로 다시)
    serve    듣는 문을 엶 (:3071) — 콜백 · Job API

Dagster UI 없이도 「정의가 로드되는가」·「담당이 누구인가」·「지금 몇 건이 떠 있나」를
알 수 있어야 함. UI 를 띄워야만 알면 그 확인은 배포 뒤로 밀림.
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

#: DDL 정본은 «컴포넌트 안» (CLAUDE.md 8장) — 컴포넌트를 교체하면 스키마 변경도
#: 같이 와야 하므로.
#:
#: DDL 은 컴포넌트 루트 `schema/ddl/` 에 산다 (2026-09-04 폴더 규약).
#: 소스 트리에서는 패키지(`src/`)의 «옆»이고, 빌드된 휠에서는 force-include 로
#: 패키지 «안»(`src/schema/ddl`)에 실린다 — 그래서 둘 다 본다.
#: `importlib.resources` 를 기준으로 삼는 이유는 그대로다: 리포 구조를 가정한
#: `parents[N]` 계산은 네이티브 아티팩트에서 깨진다 (규칙 4 · `test_08`).
#: `files(__package__)` — 이름을 박지 않는다. `python -m src` 로 뜨든 검사가
#: 별칭으로 열든 «자기» 패키지를 가리킨다 (규칙 9: `src` 는 절대 이름으로 안 부른다).
_PKG = files(__package__)
SCHEMA_DIR = _PKG / "schema" / "ddl"
if not SCHEMA_DIR.is_dir():
    SCHEMA_DIR = Path(str(_PKG)).parent / "schema" / "ddl"

#: `doctor` 가 있는지 확인하는 테이블 — 카탈로그 셋 · 지시서 · 접속 정보 사본 · 실행.
EXPECTED_TABLES = (
    "component",
    "component_module",
    "run_type",
    "job",
    "job_connection",
    "run",
    #: 007 — 실행 «사이»의 계보.
    "run_edge",
)

#: 핵심 축 넷 + 그 축이 실제로 서려면 있어야 하는 컬럼.
#: 마이그레이션이 덜 돌았으면 첫 SQL 에서 죽으므로 미리 확인한다.
EXPECTED_COLUMNS = (
    ("run", "job_id"),  # 축 ①
    ("component", "component_id"),  # 축 ②
    ("run", "run_id"),  # 축 ③
    ("run", "run_type"),  # 축 ④
    ("run", "module_id"),  # run 이 «가리키는» 것
    ("run", "attempt_seq"),  # 시도가 행이다
    ("run", "status_msg"),
    ("job", "status_msg"),
    #: 003 이 안 돌았으면 등록이 첫 INSERT 에서 죽는다. 배포 뒤에 알 일이 아니다.
    ("run", "job_connection_id"),
    ("job_connection", "secret"),
    #: 007 이 안 돌았으면 첫 콜백이 간선 INSERT 에서 죽는다.
    ("run", "component_version"),
    ("run", "retry_limit"),
    ("run_edge", "input_uri"),
)

#: **돌아오면 안 되는 것.** 있는지만 보고 없는지를 안 보면
#: 「옛 스키마 위에 새 코드」가 초록으로 보인다.
#:
#: - 옛 테이블 넷 — 원장·대상·계보가 전부 `run` 하나로 접혔다
#: - `job.error` — `status_msg` 로 이름을 바꿨다 (run 쪽과 같은 규약)
DROPPED_TABLES = ("job_file", "pipeline_run", "pipeline_run_target", "pipeline_run_event")
DROPPED_COLUMNS = (("job", "error"), ("run", "error"))


def doctor() -> int:
    """의존 대상에 하나씩 닿아 봄. **항목을 개별로 표시.**

    「연결 실패」 한 줄로 끝내면 무엇이 문제인지 몰라 설정을 세 번 고침.
    """
    ok = True

    try:
        from .definitions import defs

        jobs = len(list(defs.jobs or []))
        sensors = len(list(defs.sensors or []))
        assets = len(list(defs.assets or []))
        line("정의 로드", f"잡 {jobs}개 · 센서 {sensors}개 · 에셋 {assets}개", True)
    except Exception as exc:  # noqa: BLE001 — 무엇이든 «로드 실패»로 보고
        line("정의 로드", f"{type(exc).__name__}: {exc}", False)
        ok = False

    try:
        settings = OrchestratorSettings()
    except Exception as exc:  # noqa: BLE001
        line("설정", f"{type(exc).__name__}: {exc}", False)
        line("  ─", "루트 `.env` 에 키가 빠졌다. `.env.example` 이 목차다", None)
        return 1

    ok = _check_storage(settings) and ok

    #: 콜백 «주소»는 우리가 듣는 자리가 아니라 «컨테이너가 보는» 자리.
    #: 여기가 비면 컨테이너는 끝을 알릴 곳이 없고, 모든 run 이 타임아웃까지 매달림.
    line(
        "콜백 주소",
        f"{settings.orchestrator_callback_url}/callback/{{run_id}}?a={{attempt_seq}}&t={{token}}"
        f" (:{settings.orchestrator_callback_port} 에서 듣는다)",
        bool(settings.orchestrator_callback_url),
    )

    #: **값을 찍지 않는다.** 비밀값이 로그·터미널 기록에 남으면 토큰이 계산 가능해짐.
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
    """Postgres 와 스키마."""
    try:
        with psycopg.connect(settings.pg_dsn, connect_timeout=3) as conn:
            line("Postgres", "진행 상태 보관소에 닿는다", True)
            #: **테이블이 «있는지»까지 확인.** 닿기만 하고 테이블이 없으면
            #: 첫 런의 첫 SQL 에서 죽음 — 배포 뒤에 알 일이 아님.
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
    """단계마다 담당 컴포넌트에 «개별로» 닿아 봄.

    요청 «전» health 를 보는 것이 계약 (§2.1). 그 확인을 배포 전에 한 번 더 한다.

    ── 무엇이 «빨강»이고 무엇이 아닌가 ────────────────────────────
    | 상황 | 표시 | 왜 |
    |---|---|---|
    | 주소 없음 | 회색 | 아직 담당이 없다. 사실이지 고장이 아님 |
    | 주소 있는데 안 닿음 | 회색 | **형제가 안 떠도 우리는 선다.** run 은 대기열에서 기다림 |
    | 우리가 부를 모듈을 안 엶 | **빨강** | 우리 표가 틀렸다. 보내 봐야 전부 404 |
    | 떴고 그 모듈을 엶 | 초록 | |

    형제가 안 떴다고 「설 수 없다」를 내면 **`doctor` 가 우리 건강이 아니라
    남의 건강을 말하게 된다.** `/health` 를 자기 자신만 말하게 한 것과 같은 이유다.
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
            #: **실패로 세지 않는다.** 지금 없는 것과 우리가 못 서는 것은 다른 사건.
            line(label, f"{url} — 안 닿는다 ({exc}). 뜨면 대기열이 흘러간다", None)
            continue

        opens = report.opens(stage.module_nm)
        if opens is False:
            #: 여기만 우리 잘못이다 — 표가 없는 모듈을 가리키는 중.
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
    """파이프라인 한 장. 어느 컴포넌트의 어느 모듈이 무엇을 하고, 다음은 무엇인가."""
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
    print("  단계 신원은 (component_nm, module_nm) 짝 — domain-agent · packager 가 두 번씩 나온다.")
    print("  상태: REGISTERED → REQUESTED → RUNNING → COMPLETED | FAILED | ABORTED")
    print("  **재시도는 새 행이다** — (run_id, attempt_seq) 가 PK 라 사유가 시도마다 남는다.")
    print()
    print("  실행 요청은 POST /{모듈}/execute 이고,")
    print("  끝은 POST /callback/{run_id}?a={시도}&t={토큰} 으로 온다.")
    print("  RUNNING → COMPLETED 은 «콜백»이 하고, 그 트랜잭션이 다음 단계 run 을 만든다.")
    print("  n-file 단계는 배리어 — Job 의 앞단계가 전부 끝나야 1건이 생긴다.")
    return 0


def status() -> int:
    """지금 무엇이 돌고 있나 — **관측 대상은 「살아 있는 run 의 수」**.

    콜백 유실은 조용한 사고다. 폴링이 없으므로 그 수가 안 줄면 그것이 유일한 신호.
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
    """`schema/*.sql` 중 아직 안 돌린 것만 순서대로 적용.

    인프라 담당자가 먼저 뭘 해줘야 서는 컴포넌트는 독립 가동이 아님.
    배포 전에 이 이미지로 이것을 돌림. compose 가 `up` 마다 돌려도 안전하다.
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


#: 적용한 파일 이름을 기억하는 표. 이것이 없으면 카탈로그 INSERT 가 `up` 마다
#: 다시 돌아 같은 이름의 컴포넌트가 쌓인다 (2026-09-03 개발서버, 005 참고).
#: 커넥터의 `ardp.con_migrations` 와 같은 스키마에 있으므로 이름을 달리 한다 —
#: 컴포넌트 프리픽스 `orc_` 가 그 역할이다 (006 참고). 옛 이름은
#: `ardp.orchestrator_migrations` 였고, `apply_pending` 이 만나면 바꾼다.
_MIGRATIONS = "ardp.orc_migrations"

#: 두 프로세스가 같은 순간에 migrate 를 돌려도 한 줄로 세운다. 값은 고정이면 된다.
_LOCK_KEY = 3071_0001

#: 기록 표가 생기기 «전»(2026-09-03, 1496d7e)에 있던 파일. 그때의 `migrate` 는 기록
#: 없이 매번 전부를 돌렸으므로, 005 의 흔적이 있는 DB 는 이 다섯이 전부 적용된 DB 다.
#: 그런 DB 에서 001 을 다시 돌리면 005 가 건 유니크 인덱스에 걸린다 — 돌리지 않고
#: 이름만 적는다 (`_baseline`). 006 부터는 기록 표와 같이 태어났으므로 여기 없다.
_PRE_RECORD_SCRIPTS = (
    "001_init.sql",
    "002_run_identity.sql",
    "003_job_connection.sql",
    "004_module_parameters.sql",
    "005_catalog_unique.sql",
)


class MigrationFailed(RuntimeError):
    """어느 파일에서 멈췄는지를 지닌다. 그 파일의 트랜잭션은 이미 되돌린 뒤다."""

    def __init__(self, filename: str) -> None:
        super().__init__(f"{filename} 적용 실패")
        self.filename = filename


def pending_scripts(applied: set[str]) -> list:
    """번호 순서로 정렬한 아직 안 돌린 .sql. 문자열 정렬이면 010 이 002 앞에 온다."""
    found = [p for p in SCHEMA_DIR.iterdir() if p.name.endswith(".sql") and p.name not in applied]
    return sorted(found, key=lambda p: int(p.name.split("_", 1)[0]))


def _baseline(conn: psycopg.Connection) -> set[str]:
    """기록이 비었는데 005 의 유니크 인덱스가 있으면 「기록 표 이전에 적용된 DB」다.

    개발서버가 그랬다 (2026-09-07). 001~005 는 있는데 `orc_migrations` 가 비어 있어
    001 이 다시 돌았고, `component_nm_key` 에 걸려 `migrate` 가 매번 죽었다.
    인덱스가 있다는 것이 005 까지 돌았다는 증거이므로 그 다섯을 기록만 한다.

    006 이 바꾼 새 이름도 본다 — 기록이 지워진 DB 에서 001 이 옛 이름의 표를 «하나
    더» 만드는 것보다, 006 이 다시 돌다가 파일 이름과 함께 멈추는 쪽이 낫다.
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
    """아직 안 돌린 파일만 적용하고 이름을 기록한다. 파일 하나가 한 트랜잭션이다.

    두 번째 호출은 빈 목록이다. 기록 표 이전의 DB 는 둘로 나뉜다 — 005 가 아직 안
    돈 DB 는 001 이 한 번 더 돌고 005 가 중복을 지워 결과가 같다. 005 까지 돈 DB 는
    001 이 유니크 인덱스에 걸리므로 `_baseline` 이 001~005 를 기록만 한다.

    파일 하나가 실패하면 그 파일의 변경을 되돌리고 `MigrationFailed` 로 파일 이름을
    말한다. 앞서 적용된 파일들은 이미 기록됐으므로 다음 호출은 그 파일부터 다시 본다.
    """
    conn.execute("SELECT pg_advisory_lock(%s)", (_LOCK_KEY,))
    try:
        conn.execute("CREATE SCHEMA IF NOT EXISTS ardp")
        # 옛 이름의 적용 기록 표를 먼저 바꾼다. 이것을 006 에 두면 순서가 꼬인다 —
        # 아래 CREATE 가 «새 이름의 빈 표»를 만들고, 기록이 빈 것으로 보여
        # 001 부터 전부 다시 돈다. 그래서 CREATE 보다 먼저, 여기서 바꾼다.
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
        # 실패한 트랜잭션 위에서는 어떤 문장도 안 돈다 — unlock 도 그렇다. 되돌리고 푼다.
        # 잠금은 세션 단위라 rollback 에 풀리지 않으므로 아래 unlock 이 꼭 필요하다.
        conn.rollback()
        conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_KEY,))
        conn.commit()


def _seed() -> int:
    """샘플 Job 하나를 넣는다. `--reset` 이면 앞서 넣은 것을 지우고 다시.

    컴포넌트도 콜백도 없이 «행만» 만든다 — 테이블의 모양을 보여주는 것이 목적.
    """
    from .seed import seed

    return seed(reset="--reset" in sys.argv)


def serve() -> int:
    """듣는 문을 엶 — 콜백(`OR-IF-001`)과 Job API(`OR-IF-003`~`006`).

    Dagster 와 **다른 프로세스** — 콜백 수신은 상시, 배선은 런마다.

    ── `http="h11"` 을 «명시»하는 이유 ─────────────────────────────
    - 우리 `pyproject.toml` 이 선언한 것은 `uvicorn[standard]` 가 아니라 `uvicorn`
    - 그런데 uvicorn 은 `httptools` 가 «보이면» 그걸 집는다 —
      형제가 깔아 둔 패키지로 우리 동작이 갈리는 자리
    - 실제로 그렇게 깨졌다: 공유 `.venv` 의 httptools 0.8.0 이 `__init__.py` 없이
      설치돼 있었고, **포트는 LISTENING 인데 모든 요청이 멈췄다.**
      TCP readiness 는 통과하고 콜백만 전부 유실되는 «조용한» 실패
    - 선언한 것만으로 도는 것이 독립 빌드다. 그래서 여기서 못 박는다
    """
    import uvicorn

    from .api import create_app

    settings = OrchestratorSettings()
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104 — 컨테이너 안이다. 밖은 배포가 정한다
        port=settings.orchestrator_callback_port,
        log_level=settings.log_level.lower(),
        http="h11",
    )
    return 0


#: 우리 표는 전부 `orc_` 로 시작한다 (ddl/006). 목록은 «뜻»으로 적고 여기서 이름을 붙인다.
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
    """옛 스키마의 흔적이 남아 있나 — 「덜 된 마이그레이션」을 잡는다."""
    rows = conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'ardp'").fetchall()
    tables = {r[0] for r in rows}
    out = [f"{name} 테이블 남음" for name in DROPPED_TABLES if name in tables]
    have = _columns(conn)
    out += [f"{t}.{c} 남음" for t, c in DROPPED_COLUMNS if (t, c) in have]
    return out


if __name__ == "__main__":
    sys.exit(
        run(
            "ardp-app-orchestrator",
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
