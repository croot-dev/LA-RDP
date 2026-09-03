"""샘플 데이터 — **화면설계서의 Governance 3화면을 그대로 재현한다.**

`python -m governance seed [--reset]` 이 아래를 넣는다.

    용어 관리        표준용어 6(ACTIVE) + 후보 2 + 무시 1
    Rule 관리        기준 5(ACTIVE 4 · INACTIVE 1) + 후보 1
    Candidate 검토   CANDIDATE 4 · ACTIVE 1 · REJECTED 1  — **뷰가 만든다**
    변경 이력        위 전부가 change_log 에 남는다 (누가 = admin)

코드표(`domain` · `expression_type` · `rule_policy` · `rule_type` ·
`candidate_type`… 이제 `origin` 도)는 DDL 이 넣는다 — 값이 느는 자리이지 시드가 아니다.

── 후보는 «별도 표»가 아니다 (003) ─────────────────────────────────
옛 시드는 `candidate` 표에 제안을 따로 넣었다. 이제 제안은 **같은 표의
`status = 'CANDIDATE'`** 다. 그래서 이 파일에도 「후보 목록」이 따로 없다 —
`TERMS` · `EXPRESSIONS` · `RULES` 안에 상태만 다른 줄로 섞여 있다.
**그것이 이 모델의 요점이다.**

── 장표 둘이 어긋난 자리 ───────────────────────────────────────────
「용어 관리」는 `장비 식별번호` 를 장비ID 의 활성 표현으로 보여주고,
「Candidate 검토」는 같은 문자열을 PENDING 제안으로 보여준다. 둘 다일 수는 없다.

**후보가 같은 표에 살면서 이 충돌이 저절로 풀린다** — 그 표현을 `CANDIDATE` 로
한 줄만 넣으면 「표현 수 3」(용어 화면)과 「PENDING 제안」(검토 화면)이
**같은 한 줄로** 동시에 성립한다. 승인하면 그 줄이 ACTIVE 가 될 뿐이다.

── `term_id` 를 못 박는 이유 ───────────────────────────────────────
장표가 「장비ID (TERM-001)」와 「장비코드 (TERM-014)」를 보여준다.
`TERM-014` 는 저장하는 값이 아니라 `term_id = 14` 의 표기이므로,
그 표기가 실제로 그렇게 보이려면 id 를 그 값으로 넣어야 한다.
"""

from __future__ import annotations

import sys
from datetime import datetime, timedelta, timezone

import psycopg

from governance.console import line
from governance.settings import GovernanceSettings

#: 장표의 시각은 «화면에 보이는 그대로»다. KST 로 넣어야 KST 로 보는 사람이
#: 「2026-08-27 14:30」을 그대로 본다.
KST = timezone(timedelta(hours=9))

#: 이 시드를 «누가» 넣은 것으로 할까. `SET LOCAL governance.actor` 로 알려 주면
#: 트리거가 `updated_by` 와 `change_log.changed_by` 에 이 이름을 찍는다 —
#: 안 알려 주면 접속 계정(`ardp`)이 남고, 장표의 「수정자 admin」과 어긋난다.
ACTOR = "admin"


def _at(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%d %H:%M").replace(tzinfo=KST)


#: 시드가 «비우는» 표. 자식이 먼저다.
#: `change_log` 는 없다 — **이력은 지우지 않는다.** 지우려 해도 트리거가 막는다.
SEEDED_TABLES = ("evidence", "rule", "term_expression", "term")

#: `--reset` 이 되돌리는 시퀀스. **id 가 시드마다 달라지면 안 된다** —
#: `evidence.ref_id` 에 그 값이 문자열로 들어가므로 눈으로 못 따라간다.
RESET_SEQUENCES = (
    "evidence_evidence_id_seq",
    "rule_rule_id_seq",
    "term_expression_expression_id_seq",
)

TERM_SEQ_AFTER_SEED = 100

#: EXPERT 로 들어온 줄이 «어느 패치에서» 왔는지 (`004`). 전문가 집단의 산출물은
#: 한 번이 아니라 v1 · v2 로 반복해서 들어오므로, 그 지목이 없으면 되돌릴 수도
#: 두 번 돌렸는지 확인할 수도 없다. **DDL 의 CHECK 가 EXPERT 에 이것을 요구한다.**
SEED_EXPERT_PATCH = "expert-2026-08"

#: 어느 층이 더 «정밀»한가. 원문 조각(`context`)을 붙일 한 행을 고르는 데만 쓴다 —
#: DB 는 층의 순서를 모르고, 알 필요도 없다 (`008`).
REF_DEPTH = {"doc": 0, "section": 1, "page": 2, "block": 3, "chunk": 4}

# ── 표준용어 ────────────────────────────────────────────────────────
# ACTIVE 여섯은 「용어 관리」 목록, 나머지 셋은 「Candidate 검토」 목록에 나온다.
# **같은 표다.** 상태만 다르다.
TERMS = (
    # id, domain, 용어명, 설명, status, origin, 시각, 부가
    (
        1,
        "DEFENSE",
        "장비ID",
        "장비를 식별하는 고유 식별자",
        "ACTIVE",
        "EXPERT",
        "2026-08-27 14:30",
        {},
    ),
    (
        14,
        "DEFENSE",
        "장비코드",
        "장비 분류 및 식별 코드",
        "ACTIVE",
        "EXPERT",
        "2026-08-27 11:05",
        {},
    ),
    (21, "COMMON", "계약번호", "계약 문서 식별 번호", "ACTIVE", "EXPERT", "2026-08-26 17:40", {}),
    (22, "COMMON", "계약일자", "계약 체결 기준 일자", "ACTIVE", "EXPERT", "2026-08-26 09:12", {}),
    (
        35,
        "DEFENSE",
        "보안등급",
        "문서에 부여하는 데이터 보안 분류",
        "ACTIVE",
        "EXPERT",
        "2026-08-25 15:20",
        {},
    ),
    (
        47,
        "COMMON",
        "문서번호",
        "문서를 식별하는 일련번호",
        "ACTIVE",
        "EXPERT",
        "2026-08-22 10:00",
        {},
    ),
    # ── 여기부터가 「Candidate 검토」 화면의 TERM 행 ──────────────────
    (
        None,
        "DEFENSE",
        "작전구역",
        "작전이 수행되는 지리적 범위",
        "CANDIDATE",
        "AGENT",
        "2026-08-27 13:40",
        {},
    ),
    # **RULE 후보가 가리키는 대상.** 옛 모양에서는 「없는 용어를 가리키는 제안」이라
    # FK 를 걸 수 없었다. 이제는 «용어 후보를 먼저» 만들면 그만이다.
    (
        None,
        "DEFENSE",
        "정비코드",
        "정비 작업을 식별하는 코드",
        "CANDIDATE",
        "AGENT",
        "2026-08-27 12:20",
        {},
    ),
    (
        None,
        "DEFENSE",
        "임무계획",
        "임무 수행 절차와 자원을 정리한 계획",
        "REJECTED",
        "AGENT",
        "2026-08-26 14:03",
        {
            "review_comment": "기존 표준용어 「작전계획」과 중복되어 등록하지 않음",
            "reviewed_by": "admin",
            "reviewed_at": "2026-08-26 16:12",
        },
    ),
)

# ── 변형표현 ────────────────────────────────────────────────────────
# 장비ID 의 「표현 수 3」 = ACTIVE 2 + CANDIDATE 1. 세 번째가 곧 검토 화면의
# EXPRESSION 제안이다 — **한 줄이 두 화면에 나온다.**
EXPRESSIONS = (
    # 용어명, 표현, 유형, status, origin, 시각, 부가
    ("장비ID", "장비번호", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-27 14:30", {}),
    ("장비ID", "EQUIP_ID", "FIELD_NAME", "ACTIVE", "EXPERT", "2026-08-27 14:30", {}),
    (
        "장비ID",
        "장비 식별번호",
        "SYNONYM",
        "CANDIDATE",
        "AGENT",
        "2026-08-27 13:55",
        {},
    ),
    ("장비코드", "장비분류코드", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-27 11:05", {}),
    ("장비코드", "EQUIP_CD", "FIELD_NAME", "ACTIVE", "EXPERT", "2026-08-27 11:05", {}),
    ("계약번호", "계약No", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-26 17:40", {}),
    ("계약번호", "계약 일련번호", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-26 17:40", {}),
    ("계약번호", "CONTRACT_NO", "FIELD_NAME", "ACTIVE", "EXPERT", "2026-08-26 17:40", {}),
    ("계약번호", "CNTR_NO", "ABBREVIATION", "ACTIVE", "EXPERT", "2026-08-26 17:40", {}),
    ("계약일자", "계약체결일", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-26 09:12", {}),
    ("계약일자", "CONTRACT_DT", "FIELD_NAME", "ACTIVE", "EXPERT", "2026-08-26 09:12", {}),
    ("보안등급", "보안분류", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-25 15:20", {}),
    ("보안등급", "비밀등급", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-25 15:20", {}),
    ("보안등급", "SEC_LEVEL", "FIELD_NAME", "ACTIVE", "EXPERT", "2026-08-25 15:20", {}),
    ("문서번호", "문서 일련번호", "SYNONYM", "ACTIVE", "EXPERT", "2026-08-22 10:00", {}),
    ("문서번호", "DOC_NO", "FIELD_NAME", "ACTIVE", "EXPERT", "2026-08-22 10:00", {}),
    # 검토 화면의 APPROVED 행 — **승인됐어도 같은 표의 같은 줄이다.**
    # 승인이 행을 옮기지 않으므로 아래 evidence 가 그대로 붙어 있다.
    (
        "문서번호",
        "운물번호",
        "SYNONYM",
        "ACTIVE",
        "AGENT",
        "2026-08-27 11:18",
        {
            "review_comment": "표기 변형으로 확인. 문서번호의 동의어로 등록",
            "reviewed_by": "admin",
            "reviewed_at": "2026-08-27 11:30",
        },
    ),
)

# ── 기준 ────────────────────────────────────────────────────────────
RULES = (
    # domain, rule명, policy, type, 대상 용어명, pattern, 설명, status, origin, 시각, 부가
    (
        "DEFENSE",
        "장비코드 형식",
        "STANDARD",
        "FORMAT",
        "장비코드",
        r"^[A-Z]{3}-[0-9]{4}$",
        "장비코드는 영문 3자리 - 숫자 4자리 형식을 사용",
        "ACTIVE",
        "LEGACY",
        "2026-08-27 11:05",
        {},
    ),
    (
        "COMMON",
        "계약일자 형식",
        "STANDARD",
        "FORMAT",
        "계약일자",
        r"^\d{4}-\d{2}-\d{2}$",
        "계약일자는 YYYY-MM-DD 형식을 사용",
        "ACTIVE",
        "LEGACY",
        "2026-08-26 09:12",
        {},
    ),
    (
        "DEFENSE",
        "보안등급 코드",
        "STANDARD",
        "FORMAT",
        "보안등급",
        "^(공개|대외비|비밀|극비)$",
        "보안등급은 정해진 네 값 중 하나만 사용",
        "ACTIVE",
        "LEGACY",
        "2026-08-25 15:20",
        {},
    ),
    (
        "COMMON",
        "문서번호 형식",
        "STANDARD",
        "FORMAT",
        "문서번호",
        r"^DOC-[0-9]{6}$",
        "문서번호는 DOC- 뒤에 숫자 6자리",
        "INACTIVE",
        "LEGACY",
        "2026-08-22 10:00",
        {},
    ),
    # 장표에 없다. **일부러 넣는다** — 코드표에 값이 하나뿐이면 그 표가 있는 이유가
    # 안 보이고, 「FORMAT 아니면 패턴 없이도 선다」도 확인되지 않는다.
    (
        "DEFENSE",
        "보안등급 필수",
        "SECURITY",
        "REQUIRED",
        "보안등급",
        None,
        "국방 도메인 문서는 보안등급이 반드시 표기되어야 한다",
        "ACTIVE",
        "LEGACY",
        "2026-08-25 15:25",
        {},
    ),
    # 검토 화면의 RULE 제안. **대상이 후보 용어(정비코드)다** — FK 가 성립한다.
    (
        "DEFENSE",
        "정비코드 형식",
        "STANDARD",
        "FORMAT",
        "정비코드",
        r"^MNT-[0-9]{4}$",
        "정비코드는 MNT- 뒤에 숫자 4자리",
        "CANDIDATE",
        "AGENT",
        "2026-08-27 12:22",
        {},
    ),
)

# ── 근거 — 대상 «그 자체»에 붙는다 ──────────────────────────────────
#   (종류, 대상 이름, source_ref, block_ref, page_no, context)
# 「운물번호」의 근거가 승인 «뒤»에도 남아 있는 것이 003 의 요점이다.
#: 근거 하나가 «어느 문서의 어느 블록」인지는 층마다 한 행으로 쌓는다 (`008`).
#: 종류가 늘어도 컬럼이 아니라 행이 늘어난다.
#:
#:     kind · 대상이름 · [(ref_type, ref_id), …] · 원문조각 · 이유 · 확신
#:
#: `context` 는 **가장 정밀한 층에만** 붙는다 — 세 층에 복사하면 같은 문장이
#: 세 벌이 되고 하나를 고칠 때 갈린다.
EVIDENCE = (
    # 대상 · ref_type · ref_id · 이유 · 확신
    #
    # **한 줄 = 한 이유다** (`008`). 「이 블록에서 봤다」가 한 건이고, 같은 대상에
    # 이유가 둘이면 두 줄이다 — `장비 식별번호` 가 그렇다(다른 문서에서 각각).
    #
    # `ref_type` 은 그 이유의 «종류»다. 문서 통째를 근거로 들면 `doc` 이고
    # ref_id 는 완전한 URI 다 — 조립해야 아는 위치는 나중에 어디였는지 잃는다.
    ("EXPRESSION", "장비 식별번호", "block", "BLOCK-102", "장비ID의 표기 변형으로 사용됨", 0.93),
    ("EXPRESSION", "장비 식별번호", "block", "BLOCK-043", "같은 문서군에서 반복 사용됨", 0.90),
    (
        "EXPRESSION",
        "운물번호",
        "block",
        "BLOCK-021",
        "문서번호와 같은 자리에 같은 형식으로 나타남",
        0.88,
    ),
    (
        "TERM",
        "작전구역",
        "doc",
        "s3://ardp/job/12/4/2146512.pdf",
        "표준용어에 없는 말이 다섯 문서에서 반복 사용됨",
        0.81,
    ),
    (
        "TERM",
        "정비코드",
        "block",
        "BLOCK-055",
        "MNT- 로 시작하는 코드가 정비 문서 전반에 나타남",
        0.79,
    ),
    ("TERM", "임무계획", "block", "BLOCK-011", "표준용어에 없는 말이 세 문서에서 사용됨", 0.62),
    ("RULE", "정비코드 형식", "block", "BLOCK-056", "정비 문서에서 형식이 일관되게 관찰됨", 0.76),
)


def seed(reset: bool = False) -> int:
    """3화면의 내용을 행으로. **API 도 에이전트도 거치지 않는다.**"""
    settings = GovernanceSettings()
    with psycopg.connect(settings.pg_dsn) as conn:
        # **「누가」를 DB 에 알려 준다.** 이 한 줄이 없으면 트리거가 접속 계정을 찍고,
        # 장표의 「수정자 admin」이 `ardp` 로 보인다 (003 §1).
        #: `SET LOCAL` 은 파라미터를 못 받는다. 값을 문자열로 이어 붙이면
        #: 그 자리가 주입 지점이 되므로 `set_config` 를 쓴다 — 세 번째 인자 `true` 가
        #: 「이 트랜잭션 동안만」이다.
        conn.execute("SELECT set_config('governance.actor', %s, true)", (ACTOR,))

        if reset:
            for table in SEEDED_TABLES:
                conn.execute(f"DELETE FROM governance.{table}")
            #: **시퀀스도 되돌린다.** 안 하면 재시드마다 id 가 계속 올라가서
            #: 같은 시드가 어제는 `expression 17`, 오늘은 `expression 357` 이 된다 —
            #: 표를 열어 보는 사람이 그 숫자를 읽을 수 없고, `evidence.ref_id` 에
            #: 그 값이 문자열로 들어가 있어서 더 헷갈린다.
            #: `term` 은 빠진다 — 장표의 `TERM-001`·`TERM-014` 를 맞추려고
            #: id 를 못 박고 `TERM_SEQ_AFTER_SEED` 로 따로 옮긴다.
            for seq in RESET_SEQUENCES:
                conn.execute(f"ALTER SEQUENCE governance.{seq} RESTART WITH 1")
            print(f"  이전 시드 삭제 — {len(SEEDED_TABLES)}개 표를 비웠다 (이력은 남는다)")
        elif conn.execute("SELECT count(*) FROM governance.term").fetchone()[0]:
            print("  이미 데이터가 있다 — 다시 넣으려면 `seed --reset`")
            return 0

        terms = _terms(conn)
        expressions = _expressions(conn, terms)
        rules = _rules(conn, terms)
        made = _evidence(conn, terms, expressions, rules)
        conn.commit()

    print(
        f"  표준용어 {len(TERMS)} · 변형표현 {len(EXPRESSIONS)} · 기준 {len(RULES)} · 근거 {made}"
    )
    print()
    _report(settings)
    return 0


def _terms(conn: psycopg.Connection) -> dict[str, int]:
    """표준용어와 후보. 이름 → id 를 돌려준다 — 뒤에 오는 것들이 이것으로 잇는다."""
    found: dict[str, int] = {}
    for term_id, domain_cd, term_nm, description, status, origin, at, extra in TERMS:
        row = conn.execute(
            "INSERT INTO governance.term"
            " (term_id, domain_cd, term_nm, description, status, origin, source_ref,"
            "  review_comment, reviewed_by, reviewed_at, updated_at)"
            " VALUES (coalesce(%s, nextval('governance.term_term_id_seq')),"
            "         %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING term_id",
            (
                term_id,
                domain_cd,
                term_nm,
                description,
                status,
                origin,
                _ref(origin),
                *_extra(extra),
                *_when(at, extra),
            ),
        ).fetchone()
        found[term_nm] = row[0]

    #: 못 박은 id 뒤로 시퀀스를 옮긴다. 안 하면 화면이 만드는 첫 용어가
    #: `term_id = 1` 을 노리고 PK 충돌로 죽는다.
    conn.execute("SELECT setval('governance.term_term_id_seq', %s)", (TERM_SEQ_AFTER_SEED,))
    return found


def _expressions(conn: psycopg.Connection, terms: dict[str, int]) -> dict[str, int]:
    found: dict[str, int] = {}
    for term_nm, expression, expression_type, status, origin, at, extra in EXPRESSIONS:
        row = conn.execute(
            "INSERT INTO governance.term_expression"
            " (term_id, expression, expression_type, status, origin, source_ref,"
            "  review_comment, reviewed_by, reviewed_at, updated_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING expression_id",
            (
                terms[term_nm],
                expression,
                expression_type,
                status,
                origin,
                _ref(origin),
                *_extra(extra),
                *_when(at, extra),
            ),
        ).fetchone()
        found[expression] = row[0]
    return found


def _rules(conn: psycopg.Connection, terms: dict[str, int]) -> dict[str, int]:
    found: dict[str, int] = {}
    for (
        domain_cd,
        rule_nm,
        policy,
        rule_type,
        term_nm,
        pattern,
        desc,
        status,
        origin,
        at,
        extra,
    ) in RULES:
        row = conn.execute(
            "INSERT INTO governance.rule"
            " (domain_cd, rule_nm, rule_policy, rule_type, term_id, pattern, description,"
            "  status, origin, source_ref, review_comment, reviewed_by, reviewed_at,"
            "  updated_at)"
            " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
            " RETURNING rule_id",
            (
                domain_cd,
                rule_nm,
                policy,
                rule_type,
                terms[term_nm],
                pattern,
                desc,
                status,
                origin,
                _ref(origin),
                *_extra(extra),
                *_when(at, extra),
            ),
        ).fetchone()
        found[rule_nm] = row[0]
    return found


def _evidence(
    conn: psycopg.Connection,
    terms: dict[str, int],
    expressions: dict[str, int],
    rules: dict[str, int],
) -> int:
    """제안의 «이유». **대상은 컬럼, 이유의 종류는 값** (`008`).

    한 줄이 한 이유다. 대상은 `term_id`·`expression_id`·`rule_id` 셋 중 하나로
    가리키고(진짜 FK), 이유의 종류는 `ref_type` 이 말한다 — 종류가 늘어도
    컬럼이 아니라 행이 는다.
    """
    by_kind = {
        "TERM": ("term_id", terms),
        "EXPRESSION": ("expression_id", expressions),
        "RULE": ("rule_id", rules),
    }
    for kind, name, ref_type, ref_id, reason, confidence in EVIDENCE:
        column, table = by_kind[kind]
        conn.execute(
            f"INSERT INTO governance.evidence"
            f" ({column}, ref_type, ref_id, ref_reason, ref_confidence)"
            f" VALUES (%s, %s, %s, %s, %s)",
            (table[name], ref_type, ref_id, reason, confidence),
        )
    return len(EVIDENCE)


def _ref(origin: str) -> str | None:
    """`source_ref` — 그 집단의 «어느» 산출물인가 (`004`).

    이름이 `evidence.source_ref` 와 같은 것은 우연이 아니다 — 둘 다
    「이 스키마 밖의 무언가를 가리키는 식별자」이고, **같은 논리에는
    같은 물리명을 쓴다.**

    EXPERT 만 필수다. LEGACY 는 이 시드에서 «사람이 화면에서 등록한» 줄이므로
    가리킬 배치가 없고, 그 NULL 이 곧 「일괄로 들어온 것이 아니다」를 뜻한다.
    """
    return SEED_EXPERT_PATCH if origin == "EXPERT" else None


def _extra(extra: dict) -> tuple:
    """검토 세 칸. 없으면 전부 NULL — 사람이 직접 넣은 줄이 그렇다.

    **「왜 그렇게 봤나」는 여기 없다** — `discovery_reason` · `confidence` 는
    대상이 아니라 «근거»에 붙는다 (`008`). `EVIDENCE` 를 본다.
    """
    return (
        extra.get("review_comment"),
        extra.get("reviewed_by"),
        _at(extra["reviewed_at"]) if extra.get("reviewed_at") else None,
    )


def _when(at: str, extra: dict) -> tuple:
    """`updated_at` 하나. **감사 컬럼은 `updated_*` 둘뿐이다** —
    `created_at` 을 없앴고, 생성 시각은 `change_log` 의 INSERT 이력이 갖는다.

    **마지막 변화는 「검토」다** — 검토됐으면 그 시각, 아니면 만들어진 그대로.
    기본값에 맡기면 2026-08-27 에 올라온 제안이 「오늘 고쳐졌다」고 말한다.
    """
    return (_at(extra.get("reviewed_at") or at),)


def _report(settings: GovernanceSettings) -> None:
    """**넣은 것을 다시 «읽어» 보여준다.** 화면이 볼 질의를 그대로 쓴다."""
    with psycopg.connect(settings.pg_dsn) as conn:
        terms = conn.execute(
            "SELECT t.term_id, t.term_nm, t.domain_cd, t.status, count(e.expression_id)"
            "  FROM governance.term t"
            "  LEFT JOIN governance.term_expression e ON e.term_id = t.term_id"
            " GROUP BY t.term_id, t.term_nm, t.domain_cd, t.status, t.updated_at"
            " ORDER BY t.status, t.updated_at DESC"
        ).fetchall()
        rules = conn.execute(
            "SELECT r.rule_nm, r.rule_policy, r.rule_type, t.term_nm, r.status"
            "  FROM governance.rule r JOIN governance.term t ON t.term_id = r.term_id"
            " ORDER BY r.status, r.updated_at DESC"
        ).fetchall()
        tabs = conn.execute(
            "SELECT status, count(*) FROM governance.candidate GROUP BY status ORDER BY 1"
        ).fetchall()
        pending = conn.execute(
            "SELECT candidate_type, discovered_text, domain_cd, origin"
            "  FROM governance.candidate WHERE status = 'CANDIDATE'"
            " ORDER BY updated_at DESC"
        ).fetchall()
        log = conn.execute(
            "SELECT action, changed_by, count(*) FROM governance.change_log"
            " GROUP BY action, changed_by ORDER BY 1, 2"
        ).fetchall()

    print("  용어 관리 — 표준용어 (표현 수는 «세어» 나온다)")
    for term_id, term_nm, domain_cd, status, count in terms:
        line(f"TERM-{term_id:03d} {term_nm}", f"{domain_cd:8} {status:10} 표현 {count}")

    print()
    print("  Rule 관리 — 기준")
    for rule_nm, policy, rule_type, term_nm, status in rules:
        line(rule_nm, f"{policy:9} {rule_type:9} {term_nm:8} {status}")

    print()
    print("  Candidate 검토 — **표가 아니라 뷰다** (세 표의 한 상태)")
    for status, count in tabs:
        line(status, f"{count}건")
    for candidate_type, text, domain_cd, origin in pending:
        line(f"  {candidate_type:11}", f"{text:14} {domain_cd:8} {origin}")

    print()
    print("  변경 이력 — 누가 무엇을 했나 (트리거가 남긴다)")
    for action, changed_by, count in log:
        line(f"{action:7} by {changed_by}", f"{count}건")


if __name__ == "__main__":
    raise SystemExit(seed(reset="--reset" in sys.argv))
