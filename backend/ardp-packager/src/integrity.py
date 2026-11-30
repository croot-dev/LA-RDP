"""봉인 중 파일 무결성 검사. 컴포넌트가 신고한 해시와 봉인하며 읽은 해시를 대조한다.

결과는 `metadata/quality.json` 과 콜백 요약에 남기고 봉인을 막지 않는다 (architecture.md §4.1).
DB 와 S3 를 모르는 순수 로직이다.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

#: `quality.json` 형식. 규격은 최상위 필드 4개만 정해서 내부 구조는 packager 가 정한다.
FORMAT = "ardp.packager.quality/0.1"

VERIFIED, UNCHECKED = "verified", "unchecked"
MISMATCHED, MISSING, UNLISTED = "mismatched", "missing", "unlisted"
_KINDS = (VERIFIED, UNCHECKED, MISMATCHED, MISSING, UNLISTED)


def hex_of(value: Any) -> str | None:
    """해시 표기를 접두사 없는 소문자 hex 로 맞춘다. 계보는 `sha256:` 을 붙이기 때문이다."""
    if not isinstance(value, str) or not value:
        return None
    return value.removeprefix("sha256:").lower()


@dataclass(frozen=True)
class Expected:
    """컴포넌트가 신고한 파일 하나. `basis` 는 그 값을 읽은 곳이다."""

    sha256: str | None
    size: int | None
    basis: str


def _size(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def from_manifest(data: bytes, basis: str) -> dict[str, Expected] | None:
    """컴포넌트 manifest 의 `files[]`. JSON 이 아니거나 `files` 가 없으면 None 이다."""
    try:
        value = json.loads(data)
    except ValueError:
        return None
    files = value.get("files") if isinstance(value, dict) else None
    if not isinstance(files, list):
        return None
    out: dict[str, Expected] = {}
    for item in files:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("path")
        if isinstance(name, str) and name:
            out[name] = Expected(hex_of(item.get("sha256")), _size(item.get("bytes")), basis)
    return out


def from_outputs(outputs: Any, basis: str) -> dict[str, Expected]:
    """콜백 `status_msg.outputs`. 폴더 항목(`file_count`)은 파일이 아니라서 뺀다."""
    out: dict[str, Expected] = {}
    for item in outputs if isinstance(outputs, (list, tuple)) else ():
        if not isinstance(item, dict) or "file_count" in item:
            continue
        name = item.get("name")
        if isinstance(name, str) and name:
            out[name] = Expected(hex_of(item.get("sha256")), _size(item.get("bytes")), basis)
    return out


@dataclass
class Checker:
    """파일별 대조 결과를 모은다. 봉인 하나에 하나를 쓴다."""

    totals: dict[str, Counter[str]] = field(default_factory=dict)
    issues: list[dict[str, Any]] = field(default_factory=list)
    unchecked: list[dict[str, Any]] = field(default_factory=list)

    def _count(self, folder: str, kind: str) -> None:
        self.totals.setdefault(folder, Counter())[kind] += 1

    def check(
        self,
        folder: str,
        path: str,
        sha256: str,
        size: int,
        expected: Expected | None,
    ) -> None:
        """읽은 파일 하나를 기대값과 대조한다. `sha256` 은 접두사 없는 hex 다."""
        if expected is None:
            self._count(folder, UNLISTED)
            self.issues.append({"kind": UNLISTED, "path": path})
        elif expected.sha256 is None:
            self._unchecked(folder, path, "no_hash")
        elif expected.sha256 != sha256 or expected.size not in (None, size):
            self._count(folder, MISMATCHED)
            self.issues.append(
                {
                    "kind": MISMATCHED,
                    "path": path,
                    "basis": expected.basis,
                    "expected": {"sha256": expected.sha256, "bytes": expected.size},
                    "actual": {"sha256": sha256, "bytes": size},
                }
            )
        else:
            self._count(folder, VERIFIED)

    def missing(self, folder: str, path: str, expected: Expected) -> None:
        """신고됐는데 폴더에 없는 파일."""
        self._count(folder, MISSING)
        self.issues.append({"kind": MISSING, "path": path, "basis": expected.basis})

    def unreadable(self, folder: str, path: str) -> None:
        """manifest 를 읽지 못했다. 그 폴더의 나머지 파일은 기대값 없이 `unlisted` 가 된다."""
        self._unchecked(folder, path, "unreadable_manifest")
        self.issues.append({"kind": "unreadable_manifest", "path": path})

    def _unchecked(self, folder: str, path: str, reason: str) -> None:
        self._count(folder, UNCHECKED)
        self.unchecked.append({"check": "file_integrity", "path": path, "reason": reason})

    @property
    def status(self) -> str:
        return "issues_found" if self.issues else "passed"

    def summary(self) -> dict[str, Any]:
        """콜백 `status_msg.integrity`. 건수만 담는다."""
        total: Counter[str] = Counter()
        for counts in self.totals.values():
            total.update(counts)
        return {"status": self.status, **{k: total[k] for k in _KINDS}}

    def quality(self, report_refs: list[dict[str, Any]]) -> dict[str, Any]:
        """`metadata/quality.json`. 최상위 필드 이름은 규격 §7.6 을 따른다."""
        return {
            "format": FORMAT,
            "package_checks": [
                {
                    "check": "file_integrity",
                    "status": self.status,
                    "totals": {
                        folder: {k: counts[k] for k in _KINDS}
                        for folder, counts in sorted(self.totals.items())
                    },
                    "issues": self.issues,
                }
            ],
            "unresolved_checks": self.unchecked,
            "report_refs": report_refs,
            # 규격이 값과 판정 기준을 정하지 않아 자리만 둔다
            "release_decision": {},
        }


__all__ = [
    "FORMAT",
    "Checker",
    "Expected",
    "from_manifest",
    "from_outputs",
    "hex_of",
]
