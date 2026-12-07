"""제안 묶음을 후보로 일괄 등록.

모든 항목은 `CANDIDATE` · `AGENT` 로 등록. 사람이 화면에서 승인(`ACTIVE`)한 뒤 다음
봉인(`release` 또는 판 스냅샷)부터 판에 반영.

처리 규칙:

- 한 트랜잭션. 거부가 하나라도 있으면 전부 롤백하고 거부 사유를 모두 보고
- 이미 있는 용어 · 표현 · 규칙은 거부가 아니라 `skipped`. 같은 묶음을 다시 넣어도
  안전해야 하기 때문
- 항목마다 savepoint. 한 항목의 실패가 나머지 항목의 검증을 막지 않도록
- `dry_run` 이면 끝까지 실행한 뒤 지연 제약(근거 필수 트리거)까지 확인하고 롤백
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import psycopg

from . import policy_repository as policy_repo
from . import repository as repo
from . import rules_repository as rules_repo
from .proposals import ProposalBatch, TermRef


class _Rejected(Exception):
    """항목 하나를 받을 수 없는 이유."""


@dataclass
class Outcome:
    """항목 하나의 처리 결과. `result` 는 `created` · `skipped` · `rejected` 중 하나."""

    kind: str
    label: str
    result: str
    id: int | None = None
    reason: str | None = None


@dataclass
class ImportReport:
    """묶음 하나의 처리 결과."""

    batch_id: str
    applied: bool = False
    warnings: list[str] = field(default_factory=list)
    outcomes: list[Outcome] = field(default_factory=list)

    @property
    def rejected(self) -> list[Outcome]:
        return [o for o in self.outcomes if o.result == "rejected"]

    def counts(self) -> dict[str, dict[str, int]]:
        """종류별 · 결과별 건수."""
        table: dict[str, dict[str, int]] = {}
        for o in self.outcomes:
            row = table.setdefault(o.kind, {"created": 0, "skipped": 0, "rejected": 0})
            row[o.result] += 1
        return table


def apply(
    conn: psycopg.Connection, batch: ProposalBatch, *, actor: str, dry_run: bool
) -> ImportReport:
    """묶음을 한 트랜잭션에서 등록하고 결과를 보고.

    Args:
        conn: `dict_row` 로 연 커넥션. 열린 트랜잭션이 없어야 함.
        batch: 파일 안 검증을 통과한 묶음.
        actor: 변경 이력의 행위자 (`ardp.actor`).
        dry_run: 참이면 끝까지 실행한 뒤 롤백.

    Returns:
        항목별 결과와 반영 여부.
    """
    run_id = str(batch.batch_id)
    report = ImportReport(batch_id=run_id)
    repo.set_actor(conn, actor)

    version = batch.base_policy_version
    if version and policy_repo.get_version(conn, version) is None:
        report.warnings.append(f"기준 판 {version!r} 이 이 DB 에 없다 — 다른 DB 에서 봉인한 판")

    keys: dict[str, int] = {}
    created_terms: set[int] = set()

    for term in batch.terms:
        outcome = _one(
            conn,
            "term",
            f"{term.domain_cd}/{term.term_nm}",
            lambda t=term: _term(conn, t, run_id, keys, created_terms),
        )
        report.outcomes.append(outcome)

    for term in batch.terms:
        term_id = keys.get(term.key)
        if term.parent is None or term_id not in created_terms:
            continue
        outcome = _one(
            conn,
            "parent",
            f"{term.domain_cd}/{term.term_nm}",
            lambda child=term_id, ref=term.parent: _parent(conn, child, ref, keys),
        )
        report.outcomes.append(outcome)

    for item in batch.expressions:
        report.outcomes.append(
            _one(
                conn,
                "expression",
                item.expression,
                lambda e=item: _expression(conn, e, run_id, keys),
            )
        )

    for rule in batch.rules:
        report.outcomes.append(
            _one(
                conn,
                "rule",
                f"{rule.domain_cd}/{rule.rule_nm}",
                lambda r=rule: _rule(conn, r, run_id, keys),
            )
        )

    # 근거 필수 트리거는 DEFERRED 라 커밋 시점에 발생. 롤백(dry-run · 거부)할 때도
    # 위반을 보고하기 위해 미리 확인.
    try:
        with conn.transaction():
            repo.check_deferred_constraints(conn)
    except psycopg.Error as exc:
        report.outcomes.append(Outcome("batch", run_id, "rejected", reason=_message(exc)))

    if dry_run or report.rejected:
        conn.rollback()
    else:
        conn.commit()
        report.applied = True
    return report


def _one(conn: psycopg.Connection, kind: str, label: str, work: Any) -> Outcome:
    """항목 하나를 savepoint 안에서 처리. 거부와 DB 오류는 `rejected` 결과로 변환."""
    try:
        with conn.transaction():
            result, row_id = work()
        return Outcome(kind, label, result, row_id)
    except _Rejected as exc:
        return Outcome(kind, label, "rejected", reason=str(exc))
    except psycopg.Error as exc:
        return Outcome(kind, label, "rejected", reason=_message(exc))


def _term(conn, term, run_id: str, keys: dict[str, int], created: set[int]) -> tuple[str, int]:
    if not repo.code_exists(conn, "gov_domain", "domain_cd", term.domain_cd):
        raise _Rejected(f"없는 도메인: {term.domain_cd}")
    existing = repo.find_term_by_name(conn, term.domain_cd, term.term_nm)
    if existing is not None:
        keys[term.key] = existing
        return "skipped", existing
    _check_ref_types(conn, term.evidence)
    term_id = repo.insert_candidate_term(
        conn,
        domain_cd=term.domain_cd,
        term_nm=term.term_nm,
        description=term.description,
        run_id=run_id,
    )["term_id"]
    _evidence(conn, term.evidence, run_id, term_id=term_id)
    keys[term.key] = term_id
    created.add(term_id)
    return "created", term_id


def _parent(conn, child: int, ref: TermRef, keys: dict[str, int]) -> tuple[str, int]:
    parent = _resolve(conn, ref, keys)
    repo.set_term_parent(conn, child, parent)
    return "created", parent


def _expression(conn, item, run_id: str, keys: dict[str, int]) -> tuple[str, int]:
    term_id = _resolve(conn, item.term, keys)
    if not repo.code_exists(conn, "gov_expression_type", "expression_type", item.expression_type):
        raise _Rejected(f"없는 표현 유형: {item.expression_type}")
    existing = repo.find_expression(conn, term_id, item.expression)
    if existing is not None:
        return "skipped", existing
    _check_ref_types(conn, item.evidence)
    expression_id = repo.insert_candidate_expression(
        conn,
        term_id=term_id,
        expression=item.expression,
        expression_type=item.expression_type,
        run_id=run_id,
    )["expression_id"]
    _evidence(conn, item.evidence, run_id, expression_id=expression_id)
    return "created", expression_id


def _rule(conn, rule, run_id: str, keys: dict[str, int]) -> tuple[str, int]:
    term_id = _resolve(conn, rule.term, keys)
    for table, column, value in (
        ("gov_domain", "domain_cd", rule.domain_cd),
        ("gov_rule_policy", "rule_policy", rule.rule_policy),
        ("gov_rule_type", "rule_type", rule.rule_type),
    ):
        if not repo.code_exists(conn, table, column, value):
            raise _Rejected(f"없는 코드: {column}={value}")
    if rule.rule_type == "FORMAT" and not rule.pattern:
        raise _Rejected("FORMAT 규칙에는 pattern 이 필요")
    existing = rules_repo.find_rule_by_name(conn, rule.domain_cd, rule.rule_nm)
    if existing is not None:
        return "skipped", existing
    _check_ref_types(conn, rule.evidence)
    rule_id = rules_repo.insert_candidate_rule(
        conn,
        domain_cd=rule.domain_cd,
        rule_nm=rule.rule_nm,
        rule_policy=rule.rule_policy,
        rule_type=rule.rule_type,
        term_id=term_id,
        pattern=rule.pattern,
        description=rule.description,
        run_id=run_id,
    )["rule_id"]
    _evidence(conn, rule.evidence, run_id, rule_id=rule_id)
    return "created", rule_id


def _resolve(conn, ref: TermRef, keys: dict[str, int]) -> int:
    """`TermRef` 를 `term_id` 로 변환. 거부된 `key` 나 없는 `term_id` 면 `_Rejected`."""
    if ref.key is not None:
        if ref.key not in keys:
            raise _Rejected(f"용어 key {ref.key!r} 가 거부되어 가리킬 수 없음")
        return keys[ref.key]
    if repo.get_term(conn, ref.term_id) is None:
        raise _Rejected(f"없는 용어: term_id={ref.term_id}")
    return ref.term_id


def _check_ref_types(conn, evidence) -> None:
    for ref_type in {e.ref_type for e in evidence}:
        if not repo.code_exists(conn, "gov_ref_type", "ref_type", ref_type):
            raise _Rejected(f"없는 근거 유형: {ref_type}")


def _evidence(conn, evidence, run_id: str, **target: int) -> None:
    for e in evidence:
        repo.insert_evidence(conn, run_id=run_id, **target, **e.model_dump())


def _message(exc: psycopg.Error) -> str:
    diag = getattr(exc, "diag", None)
    return (diag.message_primary if diag and diag.message_primary else str(exc)).strip()


__all__ = ["ImportReport", "Outcome", "apply"]
