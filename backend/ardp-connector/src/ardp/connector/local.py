"""connector.local — ConnectorPort 의 한 구현. **로컬 파일 트리에서 수집한다.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.
Spring Boot 의 @Bean 메서드 하나에 해당하며, 조건이 맞을 때만 호출된다.

── 이 구현이 «인프라 없이 도는» 조합의 출발점인 이유 ──────────────────
개발자가 리포를 받아 `make run` 을 쳤을 때 아무것도 안 뜨면 그 다음 질문이
「그럼 뭘 띄워야 하죠」가 된다. 그 마찰이 vertical slice 를 죽인다.
`seed/` 아래 파일을 읽는 것만으로 파이프라인 전체가 끝까지 돌아야 한다.

── provenance 를 «여기서» 만드는 이유 ──────────────────────────────
`source_hash` 는 원본을 손에 쥔 이 순간에만 정직하게 계산할 수 있다.
뒤에서 만들면 그것은 파이프라인이 만든 사실이지 원천의 사실이 아니다.
"""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ardp.autoconfigure import conditional_on_property
from ardp.core.domain import SourceDocument

#: 텍스트로 읽을 확장자. 바이너리 파서는 별도 구현(external)의 일이다.
TEXT_SUFFIXES = (".md", ".txt", ".json", ".csv", ".yaml", ".yml", ".html")


class LocalConnector:
    """폴더 = 원천. 하위 폴더 하나가 원천 하나로 보인다 — 파티션 축과 맞춘다."""

    name = "local"

    def __init__(self, root: Path, suffixes: tuple[str, ...], max_bytes: int) -> None:
        self._root = root
        self._suffixes = suffixes
        self._max_bytes = max_bytes

    # ── 원천 목록 — 센서가 이것을 묻는다 ─────────────────────────────
    def list_sources(self) -> list[str]:
        if not self._root.is_dir():
            return []
        found = sorted(p.name for p in self._root.iterdir() if p.is_dir())
        return found or ["default"]

    def discover(self) -> list[dict[str, Any]]:
        return [{"source": self._source_of(path), "path": str(path)} for path in self._files()]

    # ── 수집 ─────────────────────────────────────────────────────────
    def ingest(self, specs: list[Any] | None = None) -> list[SourceDocument]:
        wanted = set(specs or [])
        documents: list[SourceDocument] = []
        for path in self._files():
            source = self._source_of(path)
            if wanted and source not in wanted:
                continue
            documents.append(self._read(path, source))
        return documents

    # ── 내부 ─────────────────────────────────────────────────────────
    def _files(self) -> list[Path]:
        if not self._root.is_dir():
            return []
        return sorted(
            p for p in self._root.rglob("*") if p.is_file() and p.suffix.lower() in self._suffixes
        )

    def _source_of(self, path: Path) -> str:
        relative = path.relative_to(self._root)
        return relative.parts[0] if len(relative.parts) > 1 else "default"

    def _read(self, path: Path, source: str) -> SourceDocument:
        raw = path.read_bytes()
        if len(raw) > self._max_bytes:
            raise ValueError(
                f"{path}: {len(raw)}바이트로 상한 {self._max_bytes} 를 넘는다 — "
                "대용량은 스트리밍 커넥터의 일이다"
            )
        relative = path.relative_to(self._root).as_posix()
        return SourceDocument(
            source_id=relative,
            source_uri=path.resolve().as_uri(),
            source_hash=f"sha256:{hashlib.sha256(raw).hexdigest()}",
            collected_at=datetime.now(UTC).isoformat(timespec="seconds"),
            producer=self.name,
            media_type="text/markdown" if path.suffix == ".md" else "text/plain",
            byte_size=len(raw),
            text=raw.decode("utf-8", errors="replace"),
            labels={"source": source},
        )


@conditional_on_property("components.connector.binding", having_value="local")
def autoconfigure(props: dict[str, Any]) -> LocalConnector:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return LocalConnector(
        root=Path(str(props.get("root", "seed"))),
        suffixes=tuple(props.get("suffixes", TEXT_SUFFIXES)),
        max_bytes=int(props.get("max_bytes", 8 * 1024 * 1024)),
    )
