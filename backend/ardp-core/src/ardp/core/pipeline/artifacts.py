"""아티팩트 입출력 — **산출물이 저장소에 놓이는 «단 하나의» 방법.**

여기를 통하지 않고 저장소에 쓰면 digest 가 남지 않고, digest 가 없으면
계보가 「그때 그 산출물인가」에 답하지 못한다. 그래서 파이프라인 단계는
`ObjectStorePort` 를 직접 부르지 않고 이 어댑터만 쓴다.

키 배치는 «사람이 읽을 수 있게» 둔다. 사고가 났을 때 콘솔에서 눈으로 따라갈 수
있는 것이 해시 기반 배치보다 낫다 — 불변성은 digest 가 이미 보장한다.

    runs/<run_id>/<partition>/<step>/<kind>.jsonl
    runs/<run_id>/<partition>/<step>/manifest.json
"""

from __future__ import annotations

import dataclasses
import json
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from typing import Any

from ardp.core.contract.artifact import ArtifactRef, digest_of
from ardp.core.contract.codec import from_dict, to_dict
from ardp.core.contract.step import StepManifest
from ardp.core.observability import Attr, span

MANIFEST_NAME = "manifest.json"


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _encode(records: Iterable[Any]) -> tuple[bytes, int]:
    lines: list[str] = []
    for record in records:
        payload = to_dict(record) if dataclasses.is_dataclass(record) else record
        lines.append(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    body = ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
    return body, len(lines)


class ArtifactStore:
    """`ObjectStorePort` 위의 얇은 겹. **저장소 추상화를 두 벌 만들지 않는다.**"""

    def __init__(self, object_store: Any) -> None:
        self._store = object_store

    # ── 키 ─────────────────────────────────────────────────────────
    @staticmethod
    def prefix(run_id: str, partition: str | None, step: str) -> str:
        part = (partition or "_").replace("|", "/")
        return f"runs/{run_id}/{part}/{step}"

    # ── 쓰기 ───────────────────────────────────────────────────────
    def write(
        self,
        *,
        run_id: str,
        partition: str | None,
        step: str,
        kind: str,
        records: Sequence[Any],
        labels: dict[str, str] | None = None,
    ) -> ArtifactRef:
        body, count = _encode(records)
        key = f"{self.prefix(run_id, partition, step)}/{kind}.jsonl"
        with span(
            "ardp.artifact.write",
            **{Attr.ARTIFACT_KIND: kind, Attr.ARTIFACT_BYTES: len(body), Attr.RECORD_COUNT: count},
        ):
            uri = self._store.put_bytes(key, body)
        return ArtifactRef(
            kind=kind,
            uri=uri,
            digest=digest_of(body),
            record_count=count,
            produced_by=step,
            run_id=run_id,
            partition=partition,
            produced_at=utc_now(),
            labels=labels or {},
        )

    def write_blob(
        self,
        *,
        run_id: str,
        partition: str | None,
        step: str,
        kind: str,
        name: str,
        body: bytes,
        media_type: str,
        record_count: int = 1,
    ) -> ArtifactRef:
        key = f"{self.prefix(run_id, partition, step)}/{name}"
        uri = self._store.put_bytes(key, body)
        return ArtifactRef(
            kind=kind,
            uri=uri,
            digest=digest_of(body),
            record_count=record_count,
            produced_by=step,
            run_id=run_id,
            partition=partition,
            produced_at=utc_now(),
            media_type=media_type,
        )

    # ── 읽기 ───────────────────────────────────────────────────────
    def read_raw(self, ref: ArtifactRef) -> bytes:
        """**digest 를 검증하고** 바이트를 준다. 검증 없는 읽기는 제공하지 않는다."""
        with span(
            "ardp.artifact.read",
            **{Attr.ARTIFACT_KIND: ref.kind, Attr.ARTIFACT_DIGEST: ref.digest},
        ):
            body = self._store.get_bytes(self._store.key_for(ref.uri))
        actual = digest_of(body)
        if actual != ref.digest:
            raise ArtifactIntegrityError(
                f"{ref.uri}: digest 불일치 — 선언 {ref.digest}, 실제 {actual}. "
                "산출물이 덮어써졌거나 참조가 다른 실행의 것이다"
            )
        return body

    def read(self, ref: ArtifactRef) -> list[dict[str, Any]]:
        """JSONL 아티팩트를 레코드 목록으로."""
        body = self.read_raw(ref)
        return [json.loads(line) for line in body.decode("utf-8").splitlines() if line.strip()]

    # ── 매니페스트 ─────────────────────────────────────────────────
    def put_manifest(self, manifest: StepManifest) -> str:
        key = f"{self.prefix(manifest.run_id, manifest.partition, manifest.step)}/{MANIFEST_NAME}"
        body = json.dumps(to_dict(manifest), ensure_ascii=False, indent=2, sort_keys=True)
        return self._store.put_bytes(key, body.encode("utf-8"))

    def get_manifest(self, run_id: str, partition: str | None, step: str) -> StepManifest | None:
        key = f"{self.prefix(run_id, partition, step)}/{MANIFEST_NAME}"
        if not self._store.exists(key):
            return None
        return from_dict(StepManifest, json.loads(self._store.get_bytes(key).decode("utf-8")))


class ArtifactIntegrityError(RuntimeError):
    """참조가 가리키는 것과 저장소에 있는 것이 다르다. 조용히 넘기지 않는다."""
