"""CLI 가 **터미널 코드페이지에 좌우되지 않는가.**

윈도우 Git Bash 에서 실제로 터진 문제를 그대로 재현한다.

    UnicodeEncodeError: 'cp949' codec can't encode character '\\u2014'

파이프로 잡힌 stdout 이 cp949 를 쓰는 바람에, 파이프라인은 «이미 끝났는데»
결과를 인쇄하다가 죽었다. 작업이 성공했는데 종료 코드는 실패로 남는 종류의 실패다.

`PYTHONIOENCODING=cp949` 로 같은 조건을 만든다 — 리눅스 CI 에서도 cp949 코덱은 있다.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]

#: 한글과 em-dash 가 «둘 다» 나오는 커맨드. 어느 하나만으로는 이 버그를 못 잡는다.
COMMANDS = [
    ["run", "--partition", "2026-08-01|handbook"],
    ["lineage", "--partition", "2026-08-01|handbook"],
    ["doctor"],
]


@pytest.fixture(scope="module")
def legacy_console_env(tmp_path_factory):
    workspace = tmp_path_factory.mktemp("cp949")
    return {
        **os.environ,
        # 여기가 재현의 핵심. 이것 없이는 리눅스에서 영원히 통과한다.
        "PYTHONIOENCODING": "cp949",
        "ARDP_PROFILE": "local",
        "ARDP_CONFIG_DIR": str(REPO / "config"),
        "ARDP_PRODUCT_DIR": str(REPO / "product"),
        "ARDP_CUSTOMER_DIR": str(REPO / "customer"),
        "ARDP_COMPONENTS__CONNECTOR__ROOT": str(REPO / "seed"),
        "ARDP_STORES__OBJECT__ROOT": str(workspace / "objects"),
        "ARDP_STORES__RELATIONAL__PATH": str(workspace / "ardp.sqlite3"),
        "ARDP_STORES__VECTOR__PATH": str(workspace / "vector.sqlite3"),
        "ARDP_STORES__GRAPH__PATH": str(workspace / "graph.sqlite3"),
    }


@pytest.mark.parametrize("command", COMMANDS, ids=lambda c: c[0])
def test_cli_survives_a_legacy_console_codepage(command, legacy_console_env) -> None:
    run_id = "run-cp949fixture"
    proc = subprocess.run(
        [sys.executable, "-m", "ardp.app.cli.main", *command, "--run-id", run_id]
        if command[0] in ("run", "lineage")
        else [sys.executable, "-m", "ardp.app.cli.main", *command],
        cwd=REPO,
        env=legacy_console_env,
        capture_output=True,
        timeout=300,
    )
    assert proc.returncode == 0, (
        "레거시 코드페이지에서 CLI 가 죽었다 — 출력이 터미널 인코딩에 묶여 있다.\n"
        + proc.stderr.decode("utf-8", errors="replace")
    )
    assert b"UnicodeEncodeError" not in proc.stderr


def test_output_is_utf8_regardless_of_the_console(legacy_console_env) -> None:
    """깨진 글자가 아니라 «읽히는 한글»이 나와야 한다. 죽지 않는 것만으로는 부족하다."""
    proc = subprocess.run(
        [sys.executable, "-m", "ardp.app.cli.main", "doctor"],
        cwd=REPO,
        env=legacy_console_env,
        capture_output=True,
        timeout=120,
    )
    assert proc.returncode == 0
    proc.stdout.decode("utf-8")          # 깨져 있으면 여기서 죽는다
