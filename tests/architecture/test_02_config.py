"""규칙 2 — 설정을 읽는 곳은 ardp-autoconfigure 뿐이다.

예외 구역이 한 곳뿐이어야 나머지 전부를 기계적으로 검사할 수 있다.
환경 분기가 코드에 있으면 «설정 파일만 바꿔서 배포한다»는 약속이 깨진다.
"""

from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EXEMPT = (REPO / "backend" / "ardp-autoconfigure", REPO / "deploy", REPO / "tests", REPO / "tools")

PATTERNS = {
    "환경변수 직접 조회": re.compile(r"\bos\.(getenv|environ)\b"),
    "프로파일 분기": re.compile(r"""\bprofile\b\s*==\s*["'](local|dev|stage|prod)["']"""),
    "고객명 분기": re.compile(r"""\bcustomer\b\s*==\s*["']"""),
    "설정파일 직접 로딩": re.compile(r"""["'][^"']*application-?\w*\.yaml"""),
}


def targets():
    for root in (REPO / "backend", REPO / "product", REPO / "customer"):
        if not root.exists():
            continue
        for p in root.rglob("*.py"):
            if not any(x in p.parents for x in EXEMPT):
                yield p


def test_no_config_reads_outside_autoconfigure() -> None:
    offenders: list[str] = []
    for path in targets():
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            code = line.split("#", 1)[0]
            for label, pat in PATTERNS.items():
                if pat.search(code):
                    offenders.append(f"{path.relative_to(REPO)}:{i}  [{label}]")
    assert not offenders, "설정은 ardp-autoconfigure 에서만 읽는다:\n" + "\n".join(offenders)
