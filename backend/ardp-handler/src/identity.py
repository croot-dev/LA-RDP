"""`run_id` 와 콜백 토큰. 난수가 아니라 재료로 계산.

    run_id = uuid5(NAMESPACE, f"{job_id}:{module_id}:{job_connection_id or 0}:{input_uri}")
    token  = uuid5(NAMESPACE, f"{secret}:{run_id}:{attempt_seq}").hex

- 재료 넷은 run 생성 전에 확정. Job(`job_id`), 모듈(`module_id`),
  원천 커넥션(`job_connection_id`), 대상(`input_uri`)
- 결정론이라 산출물 자리(`s3://…/{run_id}/`)가 재시도마다 동일
- 중복 제출 방지는 PK 자체. 두 번째 INSERT 는 `ON CONFLICT DO NOTHING`
- 토큰은 저장하지 않고 검증 때 다시 계산
- 토큰은 시도(`attempt_seq`)에 귀속. 시도 1 의 늦은 콜백이 시도 2 를 덮는 것을 막는
  첫 번째 장치(두 번째는 `Transitions.settle` 의 `attempt_seq` 조건). 시도 번호 없는
  옛 토큰(`?t=` 만 있는 URL)은 롤링 배포 중 이미 나간 요청을 위해 계속 허용

같은 값을 계산하는 곳이 하나 더 있음. `schema/ddl/002_run_identity.sql` 의
`ardp.run_identity()`. 대상 수만 건을 SQL 한 문장으로 넣기 위함. 두 계산이 어긋나면
같은 파일이 다른 run 이 되어 산출물 자리가 갈림.
`integration-tests/test_run_identity_agrees_with_python.py` 가 일치를 검사.
"""

from __future__ import annotations

import uuid

#: 변경 불가. 바꾸면 기존 모든 run 의 신원이 달라져 실제 산출물 위치와
#: 계산한 위치가 어긋나기 때문.
NAMESPACE = uuid.UUID("6f9b5c4e-2a71-5d3f-9c8a-1e0b7d4a3c25")


def run_id(job_id: int, module_id: int, job_connection_id: int | None, input_uri: str) -> str:
    """재료 넷으로 계산한 결정론적 `run_id`.

    `job_connection_id` 가 재료인 이유는 커넥터 단계의 `input_uri` 가 원천 안의 경로
    (`/upload/a.pdf` · `ardp.con_scans`)이기 때문. 커넥션이 빠지면 다른 서버의 같은 경로가
    같은 `run_id` 가 되어 `ON CONFLICT DO NOTHING` 이 파일 하나를 조용히 버림.
    `None` 은 0 으로 바꿔 식을 하나로 유지.

    `run_type` 은 재료가 아님. 넣으면 묶음 규칙 변경만으로 산출물 자리가 바뀌기 때문.

    Args:
        job_id: Job.
        module_id: 실행할 모듈(`orc_component_module` 한 행).
        job_connection_id: 원천 · 목적지 접속 정보 사본. 커넥터 단계가 아니면 `None`.
        input_uri: 대상. 원천 경로 또는 스토리지 URI.
    """
    return str(uuid.uuid5(NAMESPACE, f"{job_id}:{module_id}:{job_connection_id or 0}:{input_uri}"))


def callback_token(run_id_value: str, secret: str, attempt_seq: int | None = None) -> str:
    """콜백 URL 에 싣는 토큰. 저장하지 않고 검증 때 다시 계산.

    `run_id` 는 재료만 알면 계산 가능하고 `NAMESPACE` 는 소스에 공개됨. 토큰의 비밀성은
    `ARDP_CALLBACK_SECRET` 하나에 의존.

    Args:
        run_id_value: 대상 run.
        secret: `ARDP_CALLBACK_SECRET`.
        attempt_seq: 시도 번호. 새 요청은 항상 지정
            (`/callback/{run_id}?a={attempt_seq}&t={token}`). `None` 은 시도 번호 없이 나간
            옛 URL 검증에만 사용.

    Raises:
        ValueError: `secret` 이 비었을 때.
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
