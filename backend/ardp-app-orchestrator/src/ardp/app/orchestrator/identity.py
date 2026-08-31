"""`run_id` 와 콜백 토큰 — 뽑지 않고 «계산»

    run_id = uuid5(NAMESPACE, f"{job_id}:{module_id}:{input_uri}")
    token  = uuid5(NAMESPACE, f"{secret}:{run_id}").hex

- 재료 셋이 전부 run 을 만들기 «전»에 정해져 있다 —
  어느 지시서로(`job_id`), 어느 모듈에(`module_id`), 무엇을 주고(`input_uri`)
- 결정론이라 산출물 자리(`s3://…/{run_id}/`)가 재시도마다 같다
- 덤으로 중복 제출 방지가 **PK 자체** — 두 번째 INSERT 는 `ON CONFLICT DO NOTHING`
- 토큰은 저장하지 않는다. 검증할 때 다시 계산한다
"""

from __future__ import annotations

import uuid

#: 변경 금지. 바꾸는 순간 기존 모든 run 의 신원이 달라지고,
#: 산출물이 놓인 위치와 우리가 계산한 위치가 갈림.
NAMESPACE = uuid.UUID("6f9b5c4e-2a71-5d3f-9c8a-1e0b7d4a3c25")


def run_id(job_id: int, module_id: int, input_uri: str) -> str:
    """같은 재료 셋 → 항상 같은 `run_id`.

    | 재료 | 무엇을 가른다 |
    |---|---|
    | `job_id` | 어느 배포 지시서인가 |
    | `module_id` | 어느 컴포넌트의 어느 API 인가 (`component_module` 한 줄) |
    | `input_uri` | **어느 대상인가** — 파일이든 Job 프리픽스든 |

    `run_type` 은 재료가 아니다 — 묶는 규칙을 바꾸면 산출물 자리가 달라진다.
    """
    return str(uuid.uuid5(NAMESPACE, f"{job_id}:{module_id}:{input_uri}"))


def callback_token(run_id_value: str, secret: str) -> str:
    """콜백 주소에 실을 토큰. **저장하지 않고 검증할 때 다시 계산한다.**

    `run_id` 는 재료 셋만 알면 계산 가능하고 `NAMESPACE` 는 소스에 있다.
    그 빈자리를 비밀값(`ARDP_CALLBACK_SECRET`)이 지킨다.
    """
    if not secret:
        raise ValueError(
            "ARDP_CALLBACK_SECRET 이 비었다 — 토큰이 계산 가능해지고 콜백 신원 검사가 무의미해진다"
        )
    return uuid.uuid5(NAMESPACE, f"{secret}:{run_id_value}").hex


__all__ = ["NAMESPACE", "callback_token", "run_id"]
