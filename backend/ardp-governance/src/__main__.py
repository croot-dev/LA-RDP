"""Governance 운영 명령.

doctor   의존 자원 항목별 점검. 정책 번들 · Postgres · 소유 테이블·뷰 · S3
serve    HTTP 서버 기동. `ardp-governance` 명령과 같은 진입점
migrate  `schema/*.sql` 적용
release  현재 ACTIVE 기준을 새 판으로 봉인. Job 이 고정하는 `policy_version`
export   봉인된 판 하나를 JSON 파일로 저장. `--version` 미지정 시 가장 최근 판
import   Domain Agent 의 제안 묶음 파일을 후보로 일괄 등록. `--dry-run` 이면 확인만
"""

from __future__ import annotations

import sys
from importlib.resources import files
from importlib.resources.abc import Traversable

import psycopg

from .bundle import BundleGovernance
from .console import line, run
from .settings import GovernanceSettings


def schema_dir() -> Traversable:
    """소유 DDL 디렉터리.

    정본은 컴포넌트 루트의 `schema/`. 휠은 `pyproject.toml` 의 `force-include` 로
    이를 패키지 안에 싣기 때문에 설치본은 첫 후보, 저장소에서 직접 실행하면 둘째
    후보에서 찾음.

    패키지 데이터로 읽어야 함. `__file__` 기준 경로는 네이티브 아티팩트에서
    사라지기 때문(`test_08_native_artifact`).
    """
    package = files(__package__)
    for candidate in (package / "schema", package.joinpath("..", "schema")):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("schema/ 를 찾지 못했다 — 빌드에서 빠졌다")


#: 이 컴포넌트가 소유한 테이블. 접속은 되는데 테이블이 없는 상태를 배포 후 첫
#: 질의가 아니라 `doctor` 에서 잡기 위함.
EXPECTED_TABLES = tuple(
    "gov_" + name
    for name in (
        "domain",
        "expression_type",
        "rule_policy",
        "rule_type",
        "origin",
        # 근거가 가리키는 위치의 종류 (`008`).
        "ref_type",
        "term",
        "term_expression",
        "rule",
        "evidence",
        "change_log",
        # 봉인된 판 (`007`). Job 시작 시 고정하는 기준.
        "policy_version",
        "policy_rule",
        "policy_expression",
        # 판의 표준용어 사본 (`009`).
        "policy_term",
    )
)

#: 함께 확인할 뷰. 봉인(`seal_policy`)은 `active_*` 뷰를, 화면은 `candidate` 뷰를
#: 읽으므로 테이블이 모두 있어도 뷰가 없으면 동작 불가.
EXPECTED_VIEWS = ("candidate", "active_rule", "active_expression", "active_term")


def doctor() -> int:
    """의존 자원 항목별 점검. 실패 항목을 개별로 표시함.

    정책 번들은 아직 출처가 없어 항상 `출처 없음` 으로 표시됨.
    """
    governance = BundleGovernance(strict=False)
    empty = not governance.load_bundle()
    line("정책 번들", "출처 없음 — 미정" if empty else "적재됨", not empty)
    line("판정 엔진", "규칙 없이도 default 로 떨어진다", True)

    ok = _check_storage()
    ok = _check_snapshot_store() and ok
    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def _check_snapshot_store() -> bool:
    """판 스냅샷(gov.json)을 쓸 S3 점검. 접속 불가 시 `policy_snapshot` 은 모두 실패로 콜백함."""
    from .storage import S3Storage

    try:
        settings = GovernanceSettings()
        store = S3Storage(settings)
        bucket = settings.s3_bucket
        store.check(bucket)
    except Exception as exc:  # noqa: BLE001 — 원인을 그대로 표시
        line("S3 (스냅샷)", f"{type(exc).__name__}: {exc} — 루트 `.env` 의 ARDP_S3_*", False)
        return False
    line("S3 (스냅샷)", f"{settings.s3_endpoint} 의 버킷 `{bucket}` 에 닿는다", True)
    return True


def _check_storage() -> bool:
    """Postgres 접속과 소유 테이블·뷰 점검.

    접속 성공과 테이블 존재는 별개. 테이블이 없으면 배포 후 첫 질의에서 실패하기 때문.
    """
    try:
        settings = GovernanceSettings()
    except Exception as exc:  # noqa: BLE001 — 설정이 없으면 이후 점검 불가
        line("설정", f"{type(exc).__name__}: {exc} — 루트 `.env` 의 ARDP_PG_DSN", False)
        return False

    try:
        with psycopg.connect(settings.pg_dsn, connect_timeout=3) as conn:
            line("Postgres", "표준용어 · 기준 · 제안의 보관소에 닿는다", True)
            rows = conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'ardp'"
            ).fetchall()
            have = {r[0] for r in rows}
            missing = [t for t in EXPECTED_TABLES if t not in have]
            line(
                "스키마",
                f"소유 표 {len(EXPECTED_TABLES)}개 있다"
                if not missing
                else f"없는 표: {', '.join(missing)} — `migrate` 를 돌린다",
                not missing,
            )
            if missing:
                return False

            views = {
                r[0]
                for r in conn.execute(
                    "SELECT table_name FROM information_schema.views WHERE table_schema = 'ardp'"
                ).fetchall()
            }
            gone = [v for v in EXPECTED_VIEWS if v not in views]
            line(
                "뷰",
                f"판정·화면이 읽는 {len(EXPECTED_VIEWS)}개 있다"
                if not gone
                else f"없는 뷰: {', '.join(gone)} — `migrate` 를 돌린다",
                not gone,
            )
            if gone:
                return False

            counts = conn.execute(
                "SELECT (SELECT count(*) FROM ardp.gov_term WHERE status = 'ACTIVE'),"
                "       (SELECT count(*) FROM ardp.active_rule),"
                "       (SELECT count(*) FROM ardp.candidate"
                "         WHERE status = 'CANDIDATE'),"
                "       (SELECT count(*) FROM ardp.gov_change_log)"
            ).fetchone()
            # 건수는 실패 판정 없이 표시만 함. 새 DB 는 비어 있는 것이 정상이지만,
            # 0건을 정상으로 오인하지 않도록 수를 그대로 보여 줌.
            line("판정 재료", f"ACTIVE 표준용어 {counts[0]} · 실제로 쓰는 기준 {counts[1]}")
            line("검토 대기", f"승인 기다리는 후보 {counts[2]}건")
            line("변경 이력", f"{counts[3]}건 — 「누가 언제 무엇을」이 남는다")

            # 봉인된 판이 없으면 Job 이 고정할 판이 없음 (`007`). 그래도 반환값은
            # 실패로 만들지 않음. `bundle.py` 는 YAML 규칙(`when.matches`)만 쓰고
            # `ardp.gov_rule` 을 읽지 않아 이 컴포넌트 안에는 판을 읽는 코드가 없기 때문.
            sealed = conn.execute(
                "SELECT ardp.current_policy_version(),"
                "       (SELECT count(*) FROM ardp.gov_policy_version)"
            ).fetchone()
            line(
                "정책 판",
                f"{sealed[0]} — 지금 시작하는 job 이 무는 판 (봉인 {sealed[1]}개)"
                if sealed[0]
                else "봉인된 판이 없다 — `release` 를 한 번 돌린다",
                bool(sealed[0]),
            )
            return True
    except Exception as exc:  # noqa: BLE001
        line("Postgres", f"{type(exc).__name__}: {exc}", False)
        return False


def release() -> int:
    """현재 ACTIVE 기준을 새 판으로 봉인. `--note` 필수.

    마스터는 승인마다 바뀌지만 Job 은 봉인된 판을 고정해 쓰므로, 진행 중인 Job 이
    승인 한 건에 영향받지 않음 (`007`). `--by` 미지정 시 행위자는 `cli`.
    """
    if "--note" not in sys.argv:
        # 변경 내용이 없는 판은 목록에서 구별 불가.
        line("release", '--note "무엇이 달라졌나" 가 필요하다', False)
        return 1
    note = sys.argv[sys.argv.index("--note") + 1]
    actor = sys.argv[sys.argv.index("--by") + 1] if "--by" in sys.argv else "cli"

    settings = GovernanceSettings()
    with psycopg.connect(settings.pg_dsn) as conn:
        conn.execute("SELECT set_config('ardp.actor', %s, true)", (actor,))
        version = conn.execute("SELECT ardp.seal_policy(%s)", (note,)).fetchone()[0]
        made = conn.execute(
            "SELECT rule_count, expression_count, sealed_at, sealed_by, term_count"
            "  FROM ardp.gov_policy_version WHERE policy_version = %s",
            (version,),
        ).fetchone()
        conn.commit()
    # 내용이 기존 판과 같으면 새 판 없이 기존 판을 반환. 이때 `sealed_by` 는 처음
    # 봉인한 행위자. 용어 수가 NULL 이면 `009` 이전에 봉인된 판.
    terms = "용어 미봉인" if made[4] is None else f"용어 {made[4]}"
    line(
        version,
        f"{terms} · 기준 {made[0]} · 표현 {made[1]} — {made[2]:%Y-%m-%d %H:%M} {made[3]}",
        True,
    )
    return 0


def export() -> int:
    """봉인된 판 하나를 JSON 파일로 저장.

    `--version` 미지정 시 가장 최근에 봉인된 판. `--out` 미지정 시 현재
    폴더의 `policy-<판 이름>.json`. 사본의 지문이 봉인 때와 다르면 파일은 남기되
    실패로 종료. 내용이 바뀐 판을 정상으로 읽으면 안 되기 때문.
    """
    import json
    from pathlib import Path

    from psycopg.rows import dict_row

    from .policy_export import PolicyNotFound
    from .policy_export import export as export_policy

    version = sys.argv[sys.argv.index("--version") + 1] if "--version" in sys.argv else None
    settings = GovernanceSettings()
    try:
        with psycopg.connect(settings.pg_dsn, row_factory=dict_row) as conn:
            conn.read_only = True
            document = export_policy(conn, version)
    except PolicyNotFound as exc:
        line("export", str(exc), False)
        return 1

    name = document["policy_version"]
    out = Path(
        sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else f"policy-{name}.json"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    counts, verified = document["counts"], document["digest"]["verified"]
    line(
        name,
        f"용어 {counts['terms']} · 기준 {counts['rules']} · 표현 {counts['expressions']} → {out}",
        True,
    )
    line("지문", "봉인 때와 같다" if verified else "봉인 때와 다르다 — 사본이 바뀌었다", verified)
    return 0 if verified else 1


def import_proposals() -> int:
    """제안 묶음 파일을 후보로 일괄 등록.

    사용: `import <파일> [--dry-run] [--by 이름] [--report 결과.json]`. 형식은
    `contracts/governance-policy-exchange.md`. 거부가 하나라도 있으면 아무것도 반영하지
    않고 실패로 종료. `--report` 는 항목별 결과를 파일로 남김 — 보낸 쪽에 돌려줄 용도.
    """
    import json
    from dataclasses import asdict
    from pathlib import Path

    from psycopg.rows import dict_row
    from pydantic import ValidationError

    from .proposal_import import apply
    from .proposals import ProposalBatch

    args = sys.argv[2:]
    if not args or args[0].startswith("--"):
        line("import", "제안 묶음 파일 경로가 필요하다", False)
        return 1
    source = Path(args[0])
    try:
        batch = ProposalBatch.model_validate_json(source.read_text(encoding="utf-8"))
    except (OSError, ValidationError) as exc:
        line("파일", f"{source} 을 받을 수 없다", False)
        for err in exc.errors() if isinstance(exc, ValidationError) else [{"msg": str(exc)}]:
            where = ".".join(str(p) for p in err.get("loc", ()))
            print(f"       {where} {err['msg']}")
        return 1

    dry_run = "--dry-run" in args
    actor = args[args.index("--by") + 1] if "--by" in args else f"agent:{batch.proposed_by}"
    settings = GovernanceSettings()
    with psycopg.connect(settings.pg_dsn, row_factory=dict_row) as conn:
        report = apply(conn, batch, actor=actor, dry_run=dry_run)

    line("묶음", f"{report.batch_id} — {batch.proposed_by}", None)
    for warning in report.warnings:
        line("주의", warning, None)
    for kind, n in report.counts().items():
        detail = f"새로 {n['created']} · 이미 있음 {n['skipped']} · 거부 {n['rejected']}"
        line(kind, detail, n["rejected"] == 0)
    for o in report.rejected:
        print(f"       거부  {o.kind} {o.label}: {o.reason}")

    if "--report" in args:
        out = Path(args[args.index("--report") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        body = {**asdict(report), "counts": report.counts(), "dry_run": dry_run}
        out.write_text(json.dumps(body, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        line("결과 파일", str(out), None)

    if report.rejected:
        line("결과", f"거부 {len(report.rejected)}건 — 아무것도 반영하지 않았다", False)
        return 1
    line("결과", "확인만 했다 (dry-run) — 반영하지 않았다" if dry_run else "후보로 반영했다", True)
    return 0


def migrate() -> int:
    """`schema/*.sql` 을 이름 오름차순으로 한 트랜잭션에서 적용.

    배포 전에 같은 이미지로 실행. 인프라 담당자의 선행 작업 없이 스키마를 갖추기
    위함(CLAUDE.md 0장 독립 가동).
    """
    try:
        scripts = sorted(
            (p for p in schema_dir().iterdir() if p.name.endswith(".sql")), key=lambda p: p.name
        )
    except FileNotFoundError as exc:
        line("DDL", str(exc), False)
        return 1
    if not scripts:
        line("DDL", "schema/ 에 .sql 이 없다", False)
        return 1
    settings = GovernanceSettings()
    with psycopg.connect(settings.pg_dsn) as conn:
        for path in scripts:
            conn.execute(path.read_text(encoding="utf-8"))
            line(path.name, "적용", True)
        conn.commit()
    return 0


def serve() -> int:
    """`ardp-governance` 명령과 같은 진입점 호출.

    둘이 갈리면 수동 기동과 배포본의 동작이 상이해지기 때문.
    """
    from .api.app import main

    main()
    return 0


if __name__ == "__main__":
    raise SystemExit(
        run(
            "ardp-governance",
            {
                "doctor": doctor,
                "serve": serve,
                "migrate": migrate,
                "release": release,
                "export": export,
                "import": import_proposals,
            },
        )
    )
