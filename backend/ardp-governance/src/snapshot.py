"""판 스냅샷 — 봉인된 판 하나를 `gov.json` 으로 run 의 `output_uri` 밑에 쓴다.

오케스트레이터가 Job 마다 한 번 부른다 (`POST /v1/policy_snapshot/execute`). 우리는 받은
자리에 쓰고 콜백으로 「여기에 썼다」를 알릴 뿐이다 — 그 파일을 누가 어디로 옮기는지는
모른다 (의미 분석 run 폴더로 복사하는 것은 오케스트레이터다).

문서 형식은 `policy_export` 와 같다 (`ardp.governance.policy/1`). 지문이 맞지 않는 판
(`digest.verified=false`)은 쓰지 않는다 — 받는 쪽 계약이 그 파일을 쓰지 말라고 한다.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import psycopg

from .policy_export import PolicyNotFound, export
from .storage import Storage

#: `output_uri` 밑의 파일 이름. 의미 분석이 같은 이름으로 찾는다 (interface.md `DC-IF-001`).
FILENAME = "gov.json"


class SnapshotRefused(Exception):
    """쓰면 안 되는 판이다. 다시 보내도 같다."""

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class Snapshot:
    """쓴 결과. 콜백 본문이 된다."""

    uri: str
    policy_version: str
    digest: str
    size: int
    sha256: str
    started_at: str
    ended_at: str


def take(
    conn: psycopg.Connection,
    storage: Storage,
    *,
    output_uri: str,
    version: str | None,
    tool: str,
) -> tuple[Snapshot, dict[str, Any]]:
    """판을 내보내 `output_uri` 밑에 쓴다. 쓴 결과와 콜백의 LINEAGE_INFO 를 돌려준다.

    Args:
        conn: `dict_row` 로 연 커넥션. 읽기만 한다.
        storage: 쓸 곳.
        output_uri: run 프리픽스. 슬래시로 끝난다.
        version: 판 이름. 없으면 가장 최근에 봉인된 판.
        tool: `steps[].tool` 에 남길 이름과 버전.

    Raises:
        SnapshotRefused: 판이 없거나 지문이 맞지 않는다.
    """
    if not output_uri.endswith("/"):
        raise SnapshotRefused(
            "output_uri_invalid", f"output_uri 는 슬래시로 끝나야 한다: {output_uri!r}"
        )
    started = _now()
    try:
        document = export(conn, version)
    except PolicyNotFound as exc:
        raise SnapshotRefused("policy_not_found", str(exc)) from exc
    if not document["digest"]["verified"]:
        raise SnapshotRefused(
            "policy_digest_unverified",
            f"판 {document['policy_version']} 의 지문이 사본과 맞지 않는다 — 쓰지 않는다",
        )

    data = json.dumps(document, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    uri = output_uri + FILENAME
    storage.put(uri, data, "application/json")
    snapshot = Snapshot(
        uri=uri,
        policy_version=document["policy_version"],
        digest=document["digest"]["value"],
        size=len(data),
        sha256="sha256:" + hashlib.sha256(data).hexdigest(),
        started_at=started,
        ended_at=_now(),
    )
    return snapshot, lineage_info(snapshot, document["counts"], tool)


def lineage_info(snapshot: Snapshot, counts: dict[str, int], tool: str) -> dict[str, Any]:
    """성공 콜백의 `status_msg` (component-surface.md §4.1)."""
    return {
        "outputs": [
            {
                "uri": snapshot.uri,
                "name": FILENAME,
                "role": "primary",
                "bytes": snapshot.size,
                "sha256": snapshot.sha256,
                "format": "application/json",
            }
        ],
        #: 입력은 파일이 아니라 우리 표의 판 하나다. 이름이 곧 신원이다.
        "inputs": [{"uri": f"ardp-governance:policy/{snapshot.policy_version}"}],
        "steps": [
            {
                "name": "policy_snapshot",
                "tool": tool,
                "inputs": [snapshot.policy_version],
                "outputs": [FILENAME],
                "parameters": {"digest": snapshot.digest, "counts": counts},
                "started_at": snapshot.started_at,
                "ended_at": snapshot.ended_at,
            }
        ],
        "policy_version": snapshot.policy_version,
        "digest": snapshot.digest,
    }


def _now() -> str:
    return datetime.now(UTC).isoformat()


__all__ = ["FILENAME", "Snapshot", "SnapshotRefused", "lineage_info", "take"]
