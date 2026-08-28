"""재시도 한계가 «수명 제한»으로 작동하지 않음

옛 모델은 `pipeline_file.attempt_count` 하나로 파일의 «평생»을 셌고, 그래서
전진할 때마다 0 으로 되돌려야 했다. 안 되돌리면 이렇게 된다.

    3월  ingest 중 NAS 가 잠깐 응답 없음        attempt_count = 1
    5월  extract 중 컴포넌트 교체                attempt_count = 2
    7월  analyze 중 네트워크 순단 «한 번»        attempt_count = 3 → FAILED

7월의 그 한 번은 평범한 순단인데, 3월과 5월의 빚 때문에 파일이 죽었다.

── 새 모델에서는 되돌릴 일 자체가 없음 ─────────────────────────────
- `attempt` 가 **run 의 컬럼**이고 run 은 단계 1개짜리
- 3월 ingest run 과 7월 analyze run 은 **다른 행** → 빚이 안 넘어감
- 「이 단계에서 연속 몇 번」이라는 뜻이 **구조로** 보장

그래서 이 파일이 보는 것도 「0 으로 되돌리는가」가 아니라
**「누가 올리고, 누가 안 올리는가」**.

── 두 층으로 검사하는 이유 ─────────────────────────────────────────
- 고쳐야 하는 것이 **SQL** 이라 파이썬 목으로는 못 잡음
- 가짜 저장소가 그럴듯해도 진짜 `UPDATE` 문의 내용은 DB 에 물어봐야 앎

  · **구조 검사** — DB 없이 돎. 이 파일
  · **계약 검사** — 실제 Postgres. 값이 정말 그렇게 되는가 (`tests/contract/`)

구조 검사만 두면 컬럼 이름이 틀려도 통과. 계약 검사만 두면 인프라 없는
개발자에게는 아무 검사도 없는 것과 같음.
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


def test_sending_is_what_counts() -> None:
    """`attempt` = 「실제로 보낸 횟수」. 그래서 보내는 자리에서 +1."""
    sql = _sql_of(transitions.Transitions.mark_running)
    assert "attempt = attempt + 1" in sql, "보냈는데 세지 않는다 — 재시도 한계가 영원히 안 걸린다"
    assert RunStatus.RUNNING.value in sql


def test_releasing_does_not_count() -> None:
    """일시 신호(429 · 연결 거부 · health 비정상)는 **보낸 적 없음.** 안 셈."""
    sql = _sql_of(transitions.Transitions.release)
    assert "attempt" not in sql
    assert "status" not in sql, "release() 는 상태를 바꾸지 않는다 — 선점만 놓는다"


def test_failing_under_the_limit_goes_back_to_the_queue() -> None:
    """한계 안이면 대기열로 복귀. 그게 곧 재제출.

    재제출 «경로»를 따로 안 만드는 것이 여기서 보임 — `REQUESTED` 로
    되돌리면 평소 제출 스테이지가 집어감.
    """
    sql = _sql_of(transitions.Transitions.fail)
    assert RunStatus.REQUESTED.value in sql, "한계 안인데 대기열로 안 돌아간다 — 조용히 멈춘다"
    assert RunStatus.FAILED.value in sql, "한계를 넘어도 확정되지 않는다"
    #: 한계를 «세고 난 값»으로 잰다 — `REQUESTED` 에서 온 실패는 이 UPDATE 가
    #: 세는 시도이므로, 세기 «전» 값으로 재면 마지막 한 번이 더 나간다 (`OR-102`).
    assert ">= %(limit)s" in sql, "한계를 attempt 로 재지 않는다"


def test_failing_does_not_double_count() -> None:
    """`fail()` 은 «REQUESTED 에서 온 것만» 셈 (`OR-102`).

    - `RUNNING` 에서 왔으면 `mark_running()` 이 이미 셌으므로 +0
    - `REQUESTED` 에서 왔으면 202 를 못 받은 것 = 아직 안 센 시도이므로 +1
    - 둘 다 무조건 올리면 1번 보내고 1번 실패했을 뿐인데 2가 되고,
      한계 3이 「2번 만에 죽는다」로 바뀜
    - 반대로 아무것도 안 세면 제출 중 실패가 `attempt=0` 인 채 **영원히** 재시도됨
    """
    sql = _sql_of(transitions.Transitions.fail)
    assert "attempt = attempt + 1" not in sql, "무조건 세면 콜백 실패가 두 번 세어진다"
    assert "CASE WHEN status = %(requested)s THEN 1 ELSE 0 END" in sql, (
        "REQUESTED 에서 온 실패를 안 센다 — 제출 중 실패가 영원히 재시도된다 (OR-102)"
    )


def test_only_open_runs_can_fail() -> None:
    """이미 끝난 run 을 다시 실패시키지 않음 — 늦게 온 신호가 결과를 덮으면 안 됨."""
    sql = _sql_of(transitions.Transitions.fail)
    assert "status = ANY" in sql, "조건 없이 UPDATE 한다 — COMPLETED 를 덮을 수 있다"


def test_the_run_columns_are_declared() -> None:
    """단계가 «읽는» 컬럼 목록. 빈 집합 위에서 통과하지 않는지 같이 확인."""
    assert transitions.RUN_FIELDS, "읽는 컬럼 목록이 비었다 — 검사가 공회전한다"
    assert "attempt" in transitions.RUN_FIELDS
    assert "result_uri" in transitions.RUN_FIELDS, (
        "다음 단계의 입력이 될 값이 목록에 없다 — 체인이 끊긴다"
    )
    assert "file_id" not in transitions.RUN_FIELDS, (
        "`file_id` 가 돌아왔다 — 관리 ID 는 3개뿐이다 (ADR 0003)"
    )
    #: 002 · 003 이 지운 것들. 되살아나면 여기서 걸린다.
    assert "run_level" not in transitions.RUN_FIELDS, (
        "`run_level` 이 돌아왔다 — `run_type` 이 대체했다 (002)"
    )
    assert "step" not in transitions.RUN_FIELDS, (
        "`step` 이 돌아왔다 — 단계 신원은 (component_id, run) 짝이다 (003 · OR-201)"
    )
    #: 002 가 더한 것들. 빠지면 실행 요청이 어느 모듈로 갈지 알 수 없다.
    assert "run" in transitions.RUN_FIELDS, (
        "`run` 이 없다 — POST /{run}/execute 의 모듈 이름을 못 읽는다"
    )
    assert "run_type" in transitions.RUN_FIELDS
    #: 003 이 되살린 것. 없으면 콜백 신원 검사가 통째로 사라진다 (OR-105).
    assert "callback_token" in transitions.RUN_FIELDS, (
        "`callback_token` 이 없다 — 콜백에 인증이 없는 상태로 돌아간다"
    )
    #: 003 이 더한 것. 없으면 콜백이 순번을 원장 조회로 구한다 (OR-104).
    assert "ordinal" in transitions.RUN_FIELDS, (
        "`ordinal` 이 없다 — 콜백마다 job_file 원장 전체를 읽게 된다"
    )
