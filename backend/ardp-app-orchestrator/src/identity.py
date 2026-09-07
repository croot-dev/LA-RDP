"""`run_id` 와 콜백 토큰 — 뽑지 않고 «계산»

    run_id = uuid5(NAMESPACE, f"{job_id}:{module_id}:{job_connection_id}:{input_uri}")
    token  = uuid5(NAMESPACE, f"{secret}:{run_id}:{attempt_seq}").hex

- 재료 넷이 전부 run 을 만들기 «전»에 정해져 있다 — 어느 지시서로(`job_id`),
  어느 모듈에(`module_id`), 어디에서(`job_connection_id`), 무엇을 주고(`input_uri`)
- 결정론이라 산출물 자리(`s3://…/{run_id}/`)가 재시도마다 같다
- 덤으로 중복 제출 방지가 **PK 자체** — 두 번째 INSERT 는 `ON CONFLICT DO NOTHING`
- 토큰은 저장하지 않는다. 검증할 때 다시 계산한다
- **토큰은 시도(`attempt_seq`)에 묶인다.** 시도 1 의 늦은 콜백이 시도 2 의 토큰이
  되지 않는다 — 늦은 콜백이 새 시도를 덮는 것을 막는 첫 번째 울타리다 (두 번째는
  `Transitions.settle` 의 `attempt_seq` 조건). 시도 번호 없이 만든 옛 토큰
  (`?t=` 만 있는 URL)은 롤링 중 이미 나간 요청을 위해 그대로 받는다

⚠️ **같은 값을 내는 곳이 하나 더 있다** — `schema/ddl/002_run_identity.sql` 의
   `ardp.run_identity()`. 대상 수만 건을 한 문장으로 넣으려고 둔 것이다.
   어긋나면 같은 파일이 다른 run 이 되고 산출물 자리가 갈린다.
   `tests/integration/test_run_identity_agrees_with_python.py` 가 그것을 지킨다.
"""

from __future__ import annotations

import uuid

#: 변경 금지. 바꾸는 순간 기존 모든 run 의 신원이 달라지고,
#: 산출물이 놓인 위치와 우리가 계산한 위치가 갈림.
NAMESPACE = uuid.UUID("6f9b5c4e-2a71-5d3f-9c8a-1e0b7d4a3c25")


def run_id(job_id: int, module_id: int, job_connection_id: int | None, input_uri: str) -> str:
    """같은 재료 넷 → 항상 같은 `run_id`.

    | 재료 | 무엇을 가른다 |
    |---|---|
    | `job_id` | 어느 배포 지시서인가 |
    | `module_id` | 어느 컴포넌트의 어느 API 인가 (`component_module` 한 줄) |
    | `job_connection_id` | **어디에서 가져오나** — 커넥터 단계가 아니면 `None` |
    | `input_uri` | **어느 대상인가** — 원천 경로든 Job 프리픽스든 |

    ── `job_connection_id` 가 재료인 이유 ──────────────────────────
    커넥터 단계의 `input_uri` 는 원천 «경로»다(`/upload/a.pdf` · `ardp.con_scans`).
    커넥션이 재료에 없으면 **서로 다른 서버의 같은 경로가 같은 `run_id`** 가 되고,
    `ON CONFLICT DO NOTHING` 이 파일 하나를 조용히 버린다.

    `None` 을 0 으로 접는 것은 식을 하나로 유지하려는 것이다. 단계마다 다른 식을
    쓰면 어느 것이 쓰였는지 값만 보고는 알 수 없다.

    `run_type` 은 재료가 아니다 — 묶는 규칙을 바꾸면 산출물 자리가 달라진다.
    """
    return str(uuid.uuid5(NAMESPACE, f"{job_id}:{module_id}:{job_connection_id or 0}:{input_uri}"))


def callback_token(run_id_value: str, secret: str, attempt_seq: int | None = None) -> str:
    """콜백 주소에 실을 토큰. **저장하지 않고 검증할 때 다시 계산한다.**

    `run_id` 는 재료 셋만 알면 계산 가능하고 `NAMESPACE` 는 소스에 있다.
    그 빈자리를 비밀값(`ARDP_CALLBACK_SECRET`)이 지킨다.

    `attempt_seq` 가 있으면 토큰이 그 시도에만 맞는다 — 새 요청은 전부 이 모양이다
    (`/callback/{run_id}?a={attempt_seq}&t={token}`). `None` 은 시도 번호 없이 나간
    옛 URL 을 검증할 때만 쓴다.
    """
    if not secret:
        raise ValueError(
            "ARDP_CALLBACK_SECRET 이 비었다 — 토큰이 계산 가능해지고 콜백 신원 검사가 무의미해진다"
        )
    material = f"{secret}:{run_id_value}"
    if attempt_seq is not None:
        material += f":{attempt_seq}"
    return uuid.uuid5(NAMESPACE, material).hex


__all__ = ["NAMESPACE", "callback_token", "run_id"]
