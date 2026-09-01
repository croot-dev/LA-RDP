"""끝났다고 알리기 — **컨테이너가 «부르는» 유일한 주소.**

    POST {callback_url}
    { "status": COMPLETED | FAILED, "status_msg": …,
      "output_uri": …, "component_version": …, "model_version": … }

`status_msg` 는 「지금 status 의 사유」다 (`contracts/interface.md` §2.2) —
성공이면 계보 단서(LINEAGE_INFO), 실패면 실패 사유(FAILED_MSG).
`model_version` 은 계약 밖 «추가» 필드다 — 받는 쪽은 모르는 필드를 통과시키므로
싣는 것이 안전하고, 같은 코드가 다른 모델로 다른 결과를 내는 것을 남길 자리가 필요하다.

── 응답 코드가 «지시»다 (§2.2) ─────────────────────────────────────
| 받은 것 | 할 일 |
|---|---|
| 2xx | 끝. 잊는다 |
| **4xx** | **재시도하지 않는다** — 부르는 쪽이 이미 그 run 을 닫았다 |
| 5xx · 무응답 | 지수 백오프로 3회. 그래도 안 되면 포기한다 |

**3회에서 그치는 것이 게으름이 아니다.** 이 재시도는 「잠깐 끊겼다」를 위한
것이지 「저쪽이 오래 죽어 있었다」를 위한 것이 아니다. 뒤엣것은 저쪽의
타임아웃 스윕이 처리한다 — 그쪽이 우리를 다시 부른다 (§2.2).
"""

from __future__ import annotations

import logging
import time

import httpx

from .version import MODEL_VERSION, component_version

log = logging.getLogger("pipeline.service.callback")

#: 콜백 `status` 의 어휘 — 계약이 정한 둘 (§2.2).
COMPLETED = "COMPLETED"
FAILED = "FAILED"

#: 1s · 5s · 25s. 「잠깐」의 폭이다.
BACKOFF = (1.0, 5.0, 25.0)


def notify(
    callback_url: str,
    *,
    status: str,
    output_uri: str | None = None,
    status_msg: str | None = None,
    sleep=time.sleep,
) -> bool:
    """결과를 알린다. 알렸으면 `True`.

    **예외를 밖으로 던지지 않는다** — 알리는 데 실패한 것은 워커가 죽을 이유가
    아니다. 다음 작업은 계속 처리해야 한다.
    """
    payload = {
        "status": status,
        "status_msg": status_msg,
        "output_uri": output_uri,
        "component_version": component_version(),
        "model_version": MODEL_VERSION,
    }

    for attempt, wait in enumerate((0.0, *BACKOFF), start=1):
        if wait:
            sleep(wait)
        try:
            response = httpx.post(callback_url, json=payload, timeout=30.0)
        except httpx.HTTPError as exc:
            log.warning("콜백이 닿지 않았다 (%d회): %s", attempt, exc)
            continue

        if response.is_success:
            return True
        if 400 <= response.status_code < 500:
            #: **여기서 멈춘다.** 우리 요청이 틀렸거나 그 run 이 이미 닫혔다 —
            #: 어느 쪽이든 다시 보내도 같은 답이 온다.
            log.warning(
                "콜백을 거절당했다 (%d) — 재시도하지 않는다: %s",
                response.status_code,
                response.text[:200],
            )
            return False
        log.warning("콜백에 %d 를 받았다 (%d회)", response.status_code, attempt)

    log.error("콜백을 포기한다: %s — 저쪽 타임아웃이 이 작업을 되돌릴 것이다", callback_url)
    return False


__all__ = ["BACKOFF", "COMPLETED", "FAILED", "notify"]
