"""판 스냅샷. 판을 `gov.json` 으로 run 의 `output_uri` 밑에 기록.

오케스트레이터가 Job 마다 한 번 호출(`POST /v1/policy_snapshot/execute`, `GV-IF-001`).
이 컴포넌트는 받은 위치에 쓰고 콜백으로 위치만 알림. 의미 분석 run 폴더로의 복사는
오케스트레이터 담당.

판 미지정 시 먼저 봉인(2026-10-15). 화면에서 승인한 `ACTIVE` 를 다음 Job 부터 반영하기
위함. 내용이 기존 판과 같으면 `seal_policy` 가 그 판을 반환하므로 판은 내용이 바뀔 때만
증가. 판 지정 시(`policy_version`) 봉인 없이 그 판 사용.

문서 형식은 `policy_export` 와 동일(`ardp.governance.policy/1`). 지문이 맞지 않는 판
(`digest.verified=false`)은 기록하지 않음. 받는 쪽 계약이 그 파일 사용을 금지하기 때문.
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

#: `output_uri` 밑의 파일 이름. 의미 분석이 같은 이름으로 찾음 (interface.md `DC-IF-001`).
FILENAME = "gov.json"
#: 자동 봉인의 `note`. 사람이 `release` 로 만든 판과 목록에서 구별하기 위함.
SEAL_NOTE = "판 스냅샷 자동 봉인 — Job 시작 시점의 ACTIVE 기준"


class SnapshotRefused(Exception):
    """스냅샷 거절. 재시도해도 같은 결과이며 `error_code` 로 실패 콜백."""

    def __init__(self, error_code: str, message: str) -> None:
        super().__init__(message)
        self.error_code = error_code


@dataclass(frozen=True)
class Snapshot:
    """기록 결과. 콜백 본문과 LINEAGE_INFO 의 재료."""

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
    """판을 `output_uri` 밑 `gov.json` 으로 기록.

    Args:
        conn: `dict_row` 로 연 커넥션. 판 미지정 시 봉인 후 커밋.
        storage: 기록할 저장소.
        output_uri: run 프리픽스. 슬래시로 끝나야 함.
        version: 판 이름. `None` 이면 현재 ACTIVE 기준으로 봉인한 판.
        tool: `steps[].tool` 에 남길 이름과 버전. 자동 봉인의 행위자(`sealed_by`)로도 사용.

    Returns:
        기록 결과와 성공 콜백의 LINEAGE_INFO.

    Raises:
        SnapshotRefused: `output_uri` 형식 오류, 봉인할 기준 없음, 판 없음, 지문 불일치.
    """
    if not output_uri.endswith("/"):
        raise SnapshotRefused(
            "output_uri_invalid", f"output_uri 는 슬래시로 끝나야 한다: {output_uri!r}"
        )
    started = _now()
    if version is None:
        version = seal(conn, actor=tool)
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


def seal(conn: psycopg.Connection, *, actor: str) -> str:
    """현재 ACTIVE 기준을 봉인하고 판 이름 반환. 내용이 같으면 기존 판.

    봉인 규칙(대상 · 같은 판 재사용 · 규칙 0건 거절)은 SQL `ardp.seal_policy` 에 있음.
    `release` 명령과 같은 함수. 행위자는 이 트랜잭션에만 설정.

    Raises:
        SnapshotRefused: `seal_policy` 가 거절할 때(`policy_not_sealable`).
    """
    try:
        conn.execute("SELECT set_config('ardp.actor', %s, true)", (actor,))
        row = conn.execute("SELECT ardp.seal_policy(%s) AS version", (SEAL_NOTE,)).fetchone()
    except psycopg.errors.RaiseException as exc:
        conn.rollback()
        raise SnapshotRefused("policy_not_sealable", str(exc).splitlines()[0]) from exc
    conn.commit()
    return row["version"]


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
        # 입력은 파일이 아니라 DB 의 판 하나. 판 이름이 곧 식별자.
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


__all__ = ["FILENAME", "SEAL_NOTE", "Snapshot", "SnapshotRefused", "lineage_info", "seal", "take"]
