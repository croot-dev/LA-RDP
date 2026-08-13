"""`SourceScannerPort` 의 파일시스템 구현 — NAS · 공유 폴더 · 로컬 트리.

고객이 `root_path` 를 정하고, **그 아래 전부**가 대상이 된다.

── 허용 루트를 «반드시» 통과시키는 이유 ────────────────────────────
경로를 고객이 정한다는 것은, 잘못 적으면 우리 서버의 아무 데나 훑을 수 있다는
뜻이다. `C:\\` 나 `/` 를 넣으면 그대로 돈다. 그래서 화이트리스트를 통과하지
못한 경로는 **스캔이 아니라 등록에서** 막는다 — 목록이 나온 뒤에 막으면
이미 파일 이름이 화면에 나간 뒤다.

화이트리스트가 비어 있으면 **아무 경로도 허용하지 않는다.** 기본값이 «전부
허용»이면 설정을 빠뜨린 환경에서 조용히 열린다 (`ConnectorSettings`).

── 심볼릭 링크를 따라가지 않는 이유 ────────────────────────────────
NAS 에는 상위를 가리키는 링크가 흔하다. 따라가면 같은 파일이 여러 경로로
중복 수집되거나 순환에 빠진다. `Path.rglob` 의 `**` 는 디렉터리 링크를
따라가지 않으므로 그 성질을 그대로 쓴다.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from pathlib import Path
from typing import BinaryIO

from ardp.connector.domain import Connection, ConnectionCheck, ScannedFile
from ardp.connector.settings import ConnectorSettings

#: 압축은 «한 파일»이 아니라 «담긴 것들»이 대상이다. 푸는 것은 파싱의 일이므로
#: 기본으로 빼고, 화면의 «압축 파일 포함» 이 켜지면 넣는다.
ARCHIVE_SUFFIXES = frozenset({".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".xz", ".jar"})


class RootNotAllowed(ValueError):
    """허용 루트 밖을 가리킨다. 조용히 좁히지 않고 거절한다.

    「허용된 데까지만 훑어 준다」로 처리하면 고객은 자기가 지정한 경로가
    훑어졌다고 믿고, 목록이 짧은 이유를 «파일이 없어서» 로 읽는다.
    """


class FilesystemScanner:
    """`SourceScannerPort`. 상태를 갖지 않는다 — 설정만 들고 있다."""

    kind = "filesystem"

    def __init__(self, settings: ConnectorSettings | None = None) -> None:
        self._settings = settings or ConnectorSettings()
        self._allowed = [Path(p).expanduser().resolve() for p in self._settings.allowed_roots()]

    # ── 허용 판정 ──────────────────────────────────────────────────
    def resolve_root(self, root_path: str) -> Path:
        """**등록 시점에 부른다.** 여기를 통과한 경로만 저장한다.

        `resolve()` 를 먼저 하는 이유: `..` 이 섞인 경로는 문자열 비교로는
        안에 있는 것처럼 보인다. 실제 경로로 편 뒤에 비교해야 한다.
        """
        if not self._allowed:
            raise RootNotAllowed(
                "허용된 원천 루트가 없다 — ARDP_CONNECTOR_ALLOWED_ROOTS 를 설정한다. "
                "비어 있으면 «전부 허용»이 아니라 «전부 거절»이다"
            )
        candidate = Path(root_path).expanduser()
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise RootNotAllowed(f"{root_path}: 경로를 열 수 없다 ({type(exc).__name__})") from exc

        for allowed in self._allowed:
            if resolved == allowed or resolved.is_relative_to(allowed):
                return resolved
        raise RootNotAllowed(
            f"{resolved}: 허용된 루트 밖이다. 허용: {[str(p) for p in self._allowed]}"
        )

    # ── 연결 확인 ──────────────────────────────────────────────────
    def check(self, connection: Connection) -> ConnectionCheck:
        """닿는가. **세지 않는다** — 개수는 스캔이 답한다."""
        try:
            root = self.resolve_root(connection.root_path)
        except RootNotAllowed as exc:
            return ConnectionCheck(ok=False, message=str(exc))

        if not root.is_dir():
            return ConnectionCheck(ok=False, message=f"{root}: 디렉터리가 아니다")
        try:
            next(root.iterdir(), None)  # 읽기 권한을 «실제로» 확인한다
        except OSError as exc:
            return ConnectionCheck(
                ok=False, message=f"{root}: 읽을 수 없다 ({exc.strerror or exc})"
            )
        return ConnectionCheck(ok=True, message=str(root))

    # ── 스캔 ───────────────────────────────────────────────────────
    def scan(
        self,
        connection: Connection,
        *,
        include_archives: bool = False,
        unreadable: list[str] | None = None,
    ) -> Iterator[ScannedFile]:
        root = self.resolve_root(connection.root_path)
        for path in sorted(root.rglob("*")):
            try:
                if not path.is_file():
                    continue
                suffix = path.suffix.lower()
                if not include_archives and suffix in ARCHIVE_SUFFIXES:
                    continue
                stat = path.stat()
            except OSError as exc:
                # 파일 하나를 못 읽는다고 스캔 전체를 멈추지 않는다. 대신 «남긴다».
                if unreadable is not None:
                    unreadable.append(f"{_relative(path, root)}: {exc.strerror or exc}")
                continue

            yield ScannedFile(
                path=_relative(path, root),
                name=path.name,
                ext=suffix.lstrip("."),
                size_bytes=stat.st_size,
                modified_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(
                    timespec="seconds"
                ),
            )

    # ── 읽기 ───────────────────────────────────────────────────────
    def open(self, connection: Connection, path: str) -> AbstractContextManager[BinaryIO]:
        """**허용 루트 검사를 여기서도 한다.**

        스캔이 이미 통과시켰으니 안전할 것 같지만, 이 메서드는 스캔 결과가 아니라
        «저장된 경로»를 받는다. 그 사이에 목록이 손댈 수 있는 곳(DB · 요청 본문)을
        지나왔으므로, 경계는 바깥에서 값이 들어올 때마다 다시 선다.
        """
        root = self.resolve_root(connection.root_path)
        target = (root / path).resolve()
        if target != root and not target.is_relative_to(root):
            raise RootNotAllowed(f"{path}: 원천 루트 밖을 가리킨다")
        return target.open("rb")


def _relative(path: Path, root: Path) -> str:
    """원천 기준 상대 경로를 «항상 POSIX 로». 화면·저장소·S3 키가 같은 모양이어야 한다."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


__all__ = ["ARCHIVE_SUFFIXES", "FilesystemScanner", "RootNotAllowed"]
