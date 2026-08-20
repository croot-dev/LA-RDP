"""**`attempt_count` 는 「이 단계에서 연속 몇 번」이지 「평생 몇 번」이 아니다.**

되돌리지 않으면 재시도 한계가 **수명 제한**으로 작동한다 (ADR 0011 §3).

    3월  ingest 중 NAS 가 잠깐 응답 없음        attempt_count = 1
    3월  재시도 → 성공, INGESTED 로 전진        attempt_count = 1  ← 안 지워지면
    5월  extract 중 컴포넌트 교체                attempt_count = 2
    5월  재시도 → 성공, EXTRACTED 로 전진        attempt_count = 2
    7월  analyze 중 네트워크 순단 «한 번»        attempt_count = 3 → FAILED

7월의 그 한 번은 평범한 순단인데, 3월과 5월의 빚 때문에 파일이 죽는다.
오래 살아남은 파일일수록 죽기 쉬워지는데, 아무도 그것을 의도하지 않았다.

── 왜 두 층으로 검사하는가 ─────────────────────────────────────────
고쳐야 하는 것이 **SQL** 이라 파이썬 목으로는 못 잡는다. 가짜 저장소가 아무리
그럴듯해도 진짜 `UPDATE` 문에 `attempt_count = 0` 이 들어갔는지는 DB 에
물어봐야 안다.

  · **구조 검사** — DB 없이 돈다. `complete` 가 그 컬럼을 건드리는가
  · **계약 검사** — 실제 Postgres. 값이 정말 0 이 되는가 (`tests/contract/`)

구조 검사만 두면 컬럼 이름이 틀려도 통과하고, 계약 검사만 두면 인프라 없는
개발자에게는 아무 검사도 없는 것과 같다.
"""

from __future__ import annotations

import ast
import inspect
import textwrap

from ardp.app.orchestrator.adapters import transitions
from ardp.app.orchestrator.state import Status


def _sql_of(method) -> str:
    """메서드가 «실행하는» 코드만 뽑는다.

    docstring 과 주석은 뺀다 — 「왜 그렇게 했는지」를 적어 둔 문장이
    검사를 통과시키면, 설명만 있고 코드는 안 고친 상태가 초록으로 보인다.
    이 파일에서 실제로 한 번 그랬다.
    """
    tree = ast.parse(textwrap.dedent(inspect.getsource(method)))
    fn = tree.body[0]
    assert isinstance(fn, ast.FunctionDef)
    if (
        fn.body
        and isinstance(fn.body[0], ast.Expr)
        and isinstance(fn.body[0].value, ast.Constant)
        and isinstance(fn.body[0].value.value, str)
    ):
        fn.body = fn.body[1:]
    return ast.unparse(fn)


def test_advancing_clears_the_attempt_count() -> None:
    """**전진하면 빚을 갚는다.** 이 단계를 통과했으므로."""
    sql = _sql_of(transitions.Transitions.complete)
    assert "attempt_count = 0" in sql, (
        "complete() 가 attempt_count 를 되돌리지 않는다 — "
        "재시도 한계가 수명 제한으로 작동한다 (ADR 0011 §3)"
    )


def test_holding_does_not_clear_the_attempt_count() -> None:
    """**전진이 아니면 갚지 않는다.** 폴링에서 아직 running 인 건은 같은 단계에 있다."""
    sql = _sql_of(transitions.Transitions.touch)
    assert "attempt_count" not in sql, "touch() 는 전이가 아니다 — 빚을 지우면 안 된다"


def test_releasing_does_not_touch_the_attempt_count() -> None:
    """일시적 신호는 올리지도 않았으니 되돌릴 것도 없다."""
    sql = _sql_of(transitions.Transitions.release)
    assert "attempt_count" not in sql
    assert "status" not in sql, "release() 는 상태를 바꾸지 않는다 — 선점만 놓는다"


def test_failing_still_counts() -> None:
    """**짝이 되는 검사.** 이것이 없으면 「전부 0 으로」가 통과한다."""
    sql = _sql_of(transitions.Transitions.fail)
    assert "attempt_count = attempt_count + 1" in sql
    assert Status.FAILED.value in sql or "failed" in sql


def test_writable_columns_are_declared() -> None:
    """단계가 채울 수 있는 컬럼을 표로 둔다 — 오타를 조용히 넘기지 않는다.

    **빈 집합 위에서 통과하지 않는지 같이 본다.**
    """
    assert transitions.WRITABLE, "쓸 수 있는 컬럼 목록이 비었다 — 검사가 공회전한다"
    assert "raw_uri" in transitions.WRITABLE
    assert "attempt_count" not in transitions.WRITABLE, (
        "단계가 attempt_count 를 직접 쓰면 전이 규칙이 두 곳이 된다"
    )
