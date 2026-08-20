"""로깅 — **여섯이 같은 모양으로 찍는다.** 그 이상은 하지 않는다.

컨테이너 여섯 개의 로그가 한 곳에 모이면, 사람이 가장 먼저 묻는 것은
**「이 줄을 «누가» 냈는가」**다. 그래서 컴포넌트 이름이 모든 줄에 들어간다.

    2026-08-20 15:04:11  INFO   ardp-connector   ingest: 237건 시작 job=7
    2026-08-20 15:04:12  ERROR  ardp-extractor   제출 실패 file=128374 ConnectError

── 왜 core 에 있나 ─────────────────────────────────────────────────
§1 의 기준(둘 이상이 «실제로» 같은 것을 쓰는가)을 통과하는 몇 안 되는 것이다 —
여섯이 전부 로그를 찍고, **형식이 갈리면 모아 놓았을 때 못 읽는다.**
`cli.py`(doctor/demo 뼈대)와 같은 자리다.

── 왜 설정을 «읽지» 않나 ───────────────────────────────────────────
core 는 `.env` 를 읽지 않는다 (규칙 2). 레벨은 **컴포넌트가 자기 설정에서
읽어 넘긴다** — 그래야 「설정을 읽는 곳」이 컴포넌트 하나로 유지된다.

── 왜 이것뿐인가 ───────────────────────────────────────────────────
분산 추적(OpenTelemetry)을 얹으면 컴포넌트마다 SDK·exporter·샘플러 설정이
따라붙고, 그것을 조립하는 코드가 여섯 벌 생긴다. 지금 필요한 것은
**「무엇이 돌고 있고 무엇이 실패했는가」**이고, 그건 로그 한 줄이면 된다.
"""

from __future__ import annotations

import logging
import sys

#: 컴포넌트 이름을 폭 고정으로 넣는다 — 모아 놓았을 때 눈이 열을 따라간다.
FORMAT = "%(asctime)s  %(levelname)-5s  %(name)-22s  %(message)s"
DATEFMT = "%Y-%m-%d %H:%M:%S"

LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def configure(component: str, level: str = "INFO") -> logging.Logger:
    """그 컴포넌트의 루트 로거를 세우고 돌려준다. **기동할 때 한 번 부른다.**

    `component` 는 컨테이너 이름을 그대로 쓴다 (`ardp-connector`). 로그를 모아 놓고
    「어느 파드가 냈나」를 물을 때 그 이름으로 찾게 된다.

    **모르는 레벨은 «거절하지 않고» INFO 로 떨어뜨린다.** 오타 하나로 서비스가
    안 뜨는 것보다, 뜨고 나서 레벨이 이상한 편이 낫다 — 그리고 그 사실을
    자기 로그로 말한다.
    """
    resolved = level.upper()
    if resolved not in LEVELS:
        resolved = "INFO"

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter(FORMAT, datefmt=DATEFMT))

    logger = logging.getLogger(component)
    #: 두 번 불러도 핸들러가 두 벌 붙지 않게 한다 — 붙으면 모든 줄이 두 번 찍힌다.
    logger.handlers.clear()
    logger.addHandler(handler)
    logger.setLevel(resolved)
    #: 루트로 올려보내지 않는다. 라이브러리가 basicConfig 를 해 두었으면
    #: 같은 줄이 다른 형식으로 한 번 더 나온다.
    logger.propagate = False

    if resolved != level.upper():
        logger.warning("모르는 로그 레벨 %r — INFO 로 돈다", level)
    return logger


def get(component: str, name: str = "") -> logging.Logger:
    """하위 로거. `configure()` 로 세운 설정을 그대로 물려받는다.

    log = get("ardp-connector", "ingest")   → ardp-connector.ingest
    """
    return logging.getLogger(f"{component}.{name}" if name else component)


__all__ = ["DATEFMT", "FORMAT", "LEVELS", "configure", "get"]
