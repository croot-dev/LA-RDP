"""재시도 한계가 «수명 제한»으로 작동하지 않음 — 그리고 **시도는 «행»이다**

옛 모델은 카운터 하나(`attempt`)를 올리고 사유(`error`)를 덮어썼다. 그러면
「1차는 연결이 끊겨서, 3차는 타임아웃으로 죽었다」가 마지막 한 줄로 뭉개진다.

새 모델 — PK 가 `(run_id, attempt_seq)` 다.

- `fail()` = 지금 시도 행을 `FAILED` 로 «닫고», 한계 안이면 다음 시도 행을 INSERT
- 그 새 행이 곧 재제출 대기열 — 재제출 코드가 따로 없다
- 사유·시각이 시도마다 자기 행에 남는다 → **계보 테이블이 필요 없어진다**
- 한계는 `attempt_seq >= max` — run 은 단계 1개짜리라 앞 단계의 빚이 안 넘어온다

── 두 층으로 검사하는 이유 ─────────────────────────────────────────
- 고쳐야 하는 것이 **SQL** 이라 파이썬 목으로는 못 잡음
- 가짜 저장소가 그럴듯해도 진짜 `UPDATE` 문의 내용은 DB 에 물어봐야 앎

  · **구조 검사** — DB 없이 돎. 이 파일
  · **계약 검사** — 실제 Postgres. 값이 정말 그렇게 되는가 (`tests/contract/`)
"""

from __future__ import annotations

import ast
import inspect
import sys
import textwrap
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ardp.app.orchestrator.adapters import transitions  # noqa: E402
from ardp.app.orchestrator.state import RunStatus  # noqa: E402


def _sql_of(method) -> str:
    """메서드가 «실행하는» 코드만 추출.

    - docstring 과 주석 제외
    - 「왜 그렇게 했는지」를 적은 문장이 검사를 통과시키면,
      설명만 있고 코드는 안 고친 상태가 초록으로 보임. 실제로 있었던 사고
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


def test_failing_closes_the_attempt_row() -> None:
    """`fail()` 이 지금 시도를 «닫는다» — 덮어쓰기가 아니라 종결."""
    sql = _sql_of(transitions.Transitions.fail)
    assert RunStatus.FAILED.value in sql, "실패인데 FAILED 로 안 닫는다"
    assert "completed_at = now()" in sql, "닫힌 시각이 없다 — 시도에 걸린 시간을 못 잰다"
    assert "status_msg" in sql, "사유가 안 남는다 — 시도마다 행인 이유가 사라진다"


def test_failing_under_the_limit_opens_the_next_attempt() -> None:
    """한계 안이면 **다음 시도 행을 INSERT** — 그 행이 곧 재제출 대기열.

    재제출 «경로»를 따로 안 만드는 것이 여기서 보임 — `REQUESTED` 행을
    평소 제출 스테이지가 집어감.
    """
    sql = _sql_of(transitions.Transitions.fail)
    assert "INSERT INTO ardp.run" in sql, "다음 시도 행을 안 연다 — 재시도가 조용히 사라진다"
    assert "attempt_seq'] + 1" in sql or 'attempt_seq"] + 1' in sql, (
        "다음 시도의 순번이 +1 이 아니다"
    )
    assert RunStatus.REQUESTED.value in sql, "새 시도가 대기열(REQUESTED)로 안 들어간다"


def test_the_limit_is_measured_on_the_attempt_seq() -> None:
    """한계는 `attempt_seq >= max`. 카운터가 아니라 **행의 순번**으로 잰다."""
    sql = _sql_of(transitions.Transitions.fail)
    assert "attempt_seq'] >= max_attempt" in sql or 'attempt_seq"] >= max_attempt' in sql, (
        "한계를 attempt_seq 로 재지 않는다 — 무한 재시도가 된다"
    )
    assert "attempt = attempt + 1" not in sql, "카운터 모델이 돌아왔다 — 시도는 행이다"


def test_releasing_does_not_touch_the_attempt() -> None:
    """일시 신호(429 · 연결 거부 · health 비정상)는 **시도한 적 없음.**

    선점 표시(`requested_at`)만 놓는다 — 행도 상태도 그대로.
    """
    sql = _sql_of(transitions.Transitions.release)
    assert "requested_at = NULL" in sql
    assert "INSERT" not in sql, "release() 가 행을 만든다 — 시도한 적이 없는데"
    assert "FAILED" not in sql, "release() 가 상태를 바꾼다 — 선점만 놓아야 한다"


def test_only_open_attempts_can_fail() -> None:
    """이미 끝난 시도를 다시 실패시키지 않음 — 늦게 온 신호가 결과를 덮으면 안 됨."""
    sql = _sql_of(transitions.Transitions.fail)
    assert "status = ANY" in sql, "조건 없이 UPDATE 한다 — COMPLETED 를 덮을 수 있다"


def test_the_claim_mark_is_the_same_clock_as_the_send_mark() -> None:
    """선점과 발송이 **한 시계**(`requested_at`)를 두 상태에서 달리 읽는다.

    - `REQUESTED + 시각` = 「집었다」 — 만료되면 `claim` 조건이 다시 집는다
    - `RUNNING + 시각` = 「보냈다」 — 만료되면 스윕이 되돌린다
    - 별도 `claimed_at` 컬럼이 되살아나면 두 시계가 갈리기 시작한 신호
    """
    claim = _sql_of(transitions.Transitions.claim)
    assert "requested_at = now()" in claim, "선점 표시가 없다 — 만료 회수가 안 된다"
    assert "SKIP LOCKED" in claim, "잠금 경합이 런을 세운다"
    assert "claimed_at" not in claim, "claimed_at 이 돌아왔다 — 한 시계다 (schema 규칙 ②)"

    running = _sql_of(transitions.Transitions.mark_running)
    assert "requested_at = now()" in running, "발송 시각을 안 찍는다 — 스윕이 기준을 잃는다"
    assert RunStatus.RUNNING.value in running


def test_the_run_columns_are_declared() -> None:
    """단계가 «읽는» 컬럼 목록. 빈 집합 위에서 통과하지 않는지 같이 확인."""
    assert transitions.RUN_FIELDS, "읽는 컬럼 목록이 비었다 — 검사가 공회전한다"
    assert "attempt_seq" in transitions.RUN_FIELDS, "시도 순번이 없다 — 한계를 못 잰다"
    assert "output_uri" in transitions.RUN_FIELDS, (
        "다음 단계의 입력이 될 값이 목록에 없다 — 체인이 끊긴다"
    )
    assert "status_msg" in transitions.RUN_FIELDS, "사유 컬럼이 없다"
    assert "module_id" in transitions.RUN_FIELDS, (
        "`module_id` 가 없다 — 실행 요청이 어느 모듈로 갈지 모른다"
    )
    assert "run_type" in transitions.RUN_FIELDS
    #: 옛 모델의 잔재가 되살아나면 여기서 걸린다.
    for gone in ("file_id", "step", "run_level", "attempt", "callback_token", "ordinal", "error"):
        assert gone not in transitions.RUN_FIELDS, (
            f"`{gone}` 가 돌아왔다 — schema/001_init.sql 규칙 ②가 지운 것이다"
        )
