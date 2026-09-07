"""`python -m governance` — 판정이 «근거와 함께» 나오는지 눈으로 본다.

판정만 보면 맞는지 알 수 없다. 「어떤 규칙이 · 어떤 정책 버전에서 · 무엇을 보고」가
같이 나와야 감사에 쓸 수 있고, 이 명령은 그것이 실제로 채워지는지 보여준다.

    doctor   내가 설 수 있는가 — 정책 번들 · Postgres · 소유 테이블
    demo     대표 동작을 한 번 — 판정 셋을 근거와 함께
    serve    HTTP 서버 기동 — `ardp-governance` 명령과 동일한 진입점
    migrate  소유 테이블의 DDL 적용 (CLAUDE.md 8장)
    seed     Governance 3화면의 내용을 행으로
    release  지금의 판정 기준을 한 판으로 봉인 — job 이 무는 policy_version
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
    """소유 DDL 이 있는 자리.

    정본은 컴포넌트 루트의 `schema/` 이고, 휠은 그것을 패키지 «안»으로 싣는다
    (`pyproject.toml` 의 `force-include`). 그래서 설치본은 첫 후보에서 잡히고
    리포에서 그대로 돌릴 때만 둘째로 간다.

    **패키지 데이터로 읽는다** — `__file__` 로 거슬러 올라가면 네이티브
    아티팩트에서 사라진다 (`test_08_native_artifact`).
    """
    package = files(__package__)
    for candidate in (package / "schema", package.joinpath("..", "schema")):
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("schema/ 를 찾지 못했다 — 빌드에서 빠졌다")


#: 이 컴포넌트가 소유한 표. `doctor` 가 「닿기만 하고 표가 없다」를 잡는다 —
#: 배포 뒤 첫 질의에서 알 일이 아니다.
EXPECTED_TABLES = tuple(
    "gov_" + name
    for name in (
        "domain",
        "expression_type",
        "rule_policy",
        "rule_type",
        "origin",
        #: 근거가 가리키는 자리의 종류 (`008`).
        "ref_type",
        "term",
        "term_expression",
        "rule",
        "evidence",
        "change_log",
        #: 봉인된 판 (`007`). job 이 시작할 때 무는 기준이 여기 있다.
        "policy_version",
        "policy_rule",
        "policy_expression",
    )
)

#: **뷰도 확인한다.** 판정은 표가 아니라 `active_*` 뷰만 읽고(003), 화면은
#: `candidate` 뷰를 읽는다 — 뷰가 없으면 표가 다 있어도 아무것도 못 한다.
EXPECTED_VIEWS = ("candidate", "active_rule", "active_expression")

#: 눈으로 판정을 확인하기 위한 최소 번들. 운영 정책이 아니다 —
#: 정책은 데이터이고, 그 출처는 ADR 0004 이후 아직 정해지지 않았다.
SAMPLE_BUNDLE = {
    "version": "demo-1",
    "default": {
        "id": "default.allow",
        "classification": "internal",
        "action": "allow",
        "rationale": "규칙에 걸리지 않음",
    },
    "rules": [
        {
            "id": "pii.rrn",
            "when": {"matches": r"\d{6}-\d{7}"},
            "classification": "restricted",
            "action": "deny",
            "rationale": "주민등록번호 형태가 보인다",
        },
        {
            "id": "internal.keyword",
            "when": {"any_of": ["대외비", "internal only"]},
            "classification": "confidential",
            "action": "redact",
            "rationale": "대외비 표기",
        },
    ],
}

SAMPLE_ITEMS = [
    {"chunk_id": "c-1", "text": "분기 매출은 전년 대비 12% 늘었다."},
    {"chunk_id": "c-2", "text": "담당자 주민번호 900101-1234567 확인 요망"},
    {"chunk_id": "c-3", "text": "이 문서는 대외비입니다."},
]


def _loaded() -> BundleGovernance:
    """`bind` 는 제품 정의를 받는다. 그 계층이 사라졌으므로 번들을 직접 얹는다."""
    governance = BundleGovernance(strict=False)
    governance._bundle = dict(SAMPLE_BUNDLE)  # noqa: SLF001 — 데모 전용 주입점
    governance._rules = list(SAMPLE_BUNDLE["rules"])  # noqa: SLF001
    governance.policy_version = str(SAMPLE_BUNDLE["version"])
    return governance


def doctor() -> int:
    """의존하는 것에 **하나씩** 닿아 본다. 「연결 실패」 한 줄로 끝내지 않는다.

    **정책 번들의 출처가 아직 없다.** 그 사실도 숨기지 않는다.
    """
    governance = BundleGovernance(strict=False)
    empty = not governance.load_bundle()
    line("정책 번들", "출처 없음 — ADR 0004 이후 미정" if empty else "적재됨", not empty)
    line("판정 엔진", "규칙 없이도 default 로 떨어진다", True)

    ok = _check_storage()
    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def _check_storage() -> bool:
    """Postgres 와 소유 표. **닿는 것과 표가 있는 것은 다른 사실이다** —
    닿기만 하고 표가 없으면 첫 질의에서 죽고, 그때는 이미 배포한 뒤다.
    """
    try:
        settings = GovernanceSettings()
    except Exception as exc:  # noqa: BLE001 — 설정이 없으면 나머지를 볼 것도 없다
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
            #: 판정의 «재료»가 비어 있는가. **실패가 아니다** — 갓 만든 DB 는
            #: 비어 있는 것이 정상이다. 다만 「0건인데 판정이 통과한다」를
            #: 초록으로 읽으면 안 되므로 수를 그대로 보여준다.
            line("판정 재료", f"ACTIVE 표준용어 {counts[0]} · 실제로 쓰는 기준 {counts[1]}")
            line("검토 대기", f"승인 기다리는 후보 {counts[2]}건")
            line("변경 이력", f"{counts[3]}건 — 「누가 언제 무엇을」이 남는다")

            #: **판정은 마스터가 아니라 «봉인된 판»을 볼 것이다** (`007`).
            #: 판이 없으면 job 이 물 것이 없다.
            #:
            #: **아직 실패로 만들지 않는다** — `bundle.py` 는 YAML 규칙
            #: (`when.matches`)을 쓰고 `ardp.gov_rule`(`rule_type`·`pattern`)을
            #: 읽은 적이 없다. 둘은 아직 안 이어진 «두 규칙 모델»이라 이 봉인을
            #: 읽는 코드가 없다. 안 읽는 것이 없다고 「설 수 없다」를 내면
            #: 이 명령이 «진짜 못 서는 상태»를 말할 때의 무게를 깎는다.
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
    """지금의 판정 기준을 한 판으로 «봉인»한다 — `--note` 는 필수다.

    마스터는 승인이 날 때마다 바뀌지만 판정은 이 판 위에서 일어난다.
    그래서 **진행 중인 job 이 승인 한 건에 흔들리지 않는다** (`007`).
    """
    if "--note" not in sys.argv:
        #: 「무엇이 달라졌나」가 없는 판은 목록에서 서로 구별되지 않는다.
        line("release", '--note "무엇이 달라졌나" 가 필요하다', False)
        return 1
    note = sys.argv[sys.argv.index("--note") + 1]
    actor = sys.argv[sys.argv.index("--by") + 1] if "--by" in sys.argv else "cli"

    settings = GovernanceSettings()
    with psycopg.connect(settings.pg_dsn) as conn:
        conn.execute("SELECT set_config('ardp.actor', %s, true)", (actor,))
        version = conn.execute("SELECT ardp.seal_policy(%s)", (note,)).fetchone()[0]
        made = conn.execute(
            "SELECT rule_count, expression_count, sealed_at, sealed_by"
            "  FROM ardp.gov_policy_version WHERE policy_version = %s",
            (version,),
        ).fetchone()
        conn.commit()
    #: 내용이 이미 봉인된 판과 같으면 새 판을 안 만들고 그 판을 돌려준다 —
    #: 그때는 `sealed_by` 가 지금 부른 사람이 아니라 «처음 봉인한» 사람이다.
    line(version, f"기준 {made[0]} · 표현 {made[1]} — {made[2]:%Y-%m-%d %H:%M} {made[3]}", True)
    return 0


def migrate() -> int:
    """`schema/*.sql` 을 이름 오름차순으로 적용.

    「인프라 담당자가 먼저 뭘 해줘야」 서는 컴포넌트는 독립 가동이 아니다 (ADR 0006).
    배포 «전»에 이 이미지로 이것을 돌린다.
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


def _seed() -> int:
    """Governance 3화면의 내용을 행으로. `--reset` 이면 비우고 다시 넣는다."""
    from .seed import seed

    return seed(reset="--reset" in sys.argv)


def serve() -> int:
    """`ardp-governance` 명령과 동일한 진입점을 호출한다.

    둘이 갈리면 수동 기동과 배포본의 동작이 상이해진다.
    """
    from .api.app import main

    main()
    return 0


def demo() -> int:
    governance = _loaded()
    for item in SAMPLE_ITEMS:
        decision = governance.decide(item)
        print(f"  {decision.subject_id:6} {decision.classification:12} {decision.action:7}")
        print(
            f"         규칙 {decision.rule_id} (v{decision.policy_version}) — {decision.rationale}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(
        run(
            "ardp-governance",
            {
                "doctor": doctor,
                "demo": demo,
                "serve": serve,
                "migrate": migrate,
                "seed": _seed,
                "release": release,
            },
        )
    )
