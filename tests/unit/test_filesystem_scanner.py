"""파일시스템 스캐너 — **고객이 root_path 를 정한다는 것의 결과.**

여기서 지키는 것은 둘이다.

  (a) 하위 «전부»가 대상이다 — root_path 를 높게 잡으면 깊은 곳도 나온다
  (b) 허용 루트 밖은 «훑기 전에» 거절한다 — 목록이 나온 뒤면 이미 늦다

경로 화이트리스트는 보안 경계다. 그래서 통과하는 경우보다 **막히는 경우**를
더 많이 검사한다.
"""

from __future__ import annotations

import pytest
from ardp.connector.adapters.filesystem import (
    ARCHIVE_SUFFIXES,
    FilesystemScanner,
    RootNotAllowed,
)
from ardp.connector.domain import Connection, ConnectionKind
from ardp.connector.settings import ConnectorSettings


def settings_for(*roots) -> ConnectorSettings:
    return ConnectorSettings(connector_allowed_roots=",".join(str(r) for r in roots))


def connection_to(path) -> Connection:
    return Connection(
        id="c1", name="테스트 원천", kind=ConnectionKind.FILESYSTEM, root_path=str(path)
    )


@pytest.fixture
def tree(tmp_path):
    """`data/` 와 같은 모양 — 루트에 하나, 한 계층 아래에 하나."""
    (tmp_path / "top.pdf").write_bytes(b"top")
    nested = tmp_path / "data2" / "deep"
    nested.mkdir(parents=True)
    (nested / "buried.pdf").write_bytes(b"buried" * 10)
    (tmp_path / "archive.zip").write_bytes(b"PK\x03\x04")
    return tmp_path


# ── (a) 재귀 ─────────────────────────────────────────────────────────
def test_scan_reaches_every_depth(tree) -> None:
    """**root_path 를 높게 잡으면 하위 전부가 대상이다.** 이 제품의 약속이다."""
    scanner = FilesystemScanner(settings_for(tree))
    found = {f.path for f in scanner.scan(connection_to(tree))}
    assert found == {"top.pdf", "data2/deep/buried.pdf"}


def test_paths_are_relative_and_posix(tree) -> None:
    """절대 경로를 들고 다니면 원천을 옮겼을 때 확정 목록이 통째로 무효가 된다.

    화면에 고객 서버의 내부 구조가 그대로 나가는 문제도 같이 막는다.
    """
    scanner = FilesystemScanner(settings_for(tree))
    for scanned in scanner.scan(connection_to(tree)):
        assert not scanned.path.startswith("/")
        assert "\\" not in scanned.path, "윈도우 구분자가 새어 나갔다 — S3 키가 갈린다"
        assert ":" not in scanned.path


def test_size_and_mtime_come_from_the_file(tree) -> None:
    """화면의 «크기 · 수정일» 열이 이 값을 그대로 쓴다."""
    scanner = FilesystemScanner(settings_for(tree))
    by_path = {f.path: f for f in scanner.scan(connection_to(tree))}
    assert by_path["top.pdf"].size_bytes == 3
    assert by_path["data2/deep/buried.pdf"].size_bytes == 60
    assert by_path["top.pdf"].ext == "pdf"
    assert by_path["top.pdf"].modified_at.startswith("20")


# ── 압축 ─────────────────────────────────────────────────────────────
def test_archives_are_excluded_by_default(tree) -> None:
    """압축은 «한 파일»이 아니라 «담긴 것들»이 대상이다. 화면의 기본값과 같다."""
    scanner = FilesystemScanner(settings_for(tree))
    assert not [f for f in scanner.scan(connection_to(tree)) if f.ext == "zip"]


def test_archives_come_in_when_asked(tree) -> None:
    scanner = FilesystemScanner(settings_for(tree))
    found = {f.path for f in scanner.scan(connection_to(tree), include_archives=True)}
    assert "archive.zip" in found


def test_every_archive_suffix_starts_with_a_dot() -> None:
    """`path.suffix` 와 비교하므로 점이 빠지면 «조용히» 아무것도 안 걸린다."""
    assert all(s.startswith(".") for s in ARCHIVE_SUFFIXES)


# ── (b) 허용 루트 ────────────────────────────────────────────────────
def test_a_path_outside_the_whitelist_is_refused(tmp_path) -> None:
    allowed = tmp_path / "allowed"
    outside = tmp_path / "outside"
    allowed.mkdir()
    outside.mkdir()

    scanner = FilesystemScanner(settings_for(allowed))
    with pytest.raises(RootNotAllowed):
        list(scanner.scan(connection_to(outside)))


def test_dot_dot_cannot_climb_out(tmp_path) -> None:
    """**문자열 비교로는 안에 있는 것처럼 보인다.** 실제 경로로 펴서 판정한다."""
    allowed = tmp_path / "allowed"
    (allowed / "sub").mkdir(parents=True)
    (tmp_path / "secret").mkdir()

    scanner = FilesystemScanner(settings_for(allowed))
    with pytest.raises(RootNotAllowed):
        scanner.resolve_root(str(allowed / "sub" / ".." / ".." / "secret"))


def test_an_empty_whitelist_allows_nothing(tmp_path) -> None:
    """**기본값이 «전부 허용»이면 설정을 빠뜨린 환경에서 조용히 열린다.**"""
    scanner = FilesystemScanner(ConnectorSettings(connector_allowed_roots=""))
    with pytest.raises(RootNotAllowed):
        scanner.resolve_root(str(tmp_path))


def test_the_root_itself_is_allowed(tree) -> None:
    scanner = FilesystemScanner(settings_for(tree))
    assert scanner.resolve_root(str(tree)) == tree.resolve()


# ── 연결 확인 ────────────────────────────────────────────────────────
def test_check_reports_why_it_failed(tmp_path) -> None:
    """등록 모달은 «안 된다»가 아니라 «왜 안 되는지»를 보여준다."""
    scanner = FilesystemScanner(settings_for(tmp_path))

    ok = scanner.check(connection_to(tmp_path))
    assert ok.ok and str(tmp_path.resolve()) == ok.message

    missing = scanner.check(connection_to(tmp_path / "없는폴더"))
    assert not missing.ok and missing.message

    a_file = tmp_path / "file.txt"
    a_file.write_text("x", encoding="utf-8")
    assert not scanner.check(connection_to(a_file)).ok


def test_unreadable_entries_are_reported_not_swallowed(tree, monkeypatch) -> None:
    """**비어 있는 것과 못 읽는 것은 다르다.**

    삼키면 권한 문제가 「폴더가 비었네」로 보이고, 고객은 원천이 잘못됐다고 믿는다.
    """
    import pathlib

    real_stat = pathlib.Path.stat

    def explode(self, *args, **kwargs):
        if self.name == "buried.pdf":
            raise PermissionError(13, "액세스가 거부되었습니다")
        return real_stat(self, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "stat", explode)

    scanner = FilesystemScanner(settings_for(tree))
    unreadable: list[str] = []
    found = {f.path for f in scanner.scan(connection_to(tree), unreadable=unreadable)}

    assert found == {"top.pdf"}, "읽을 수 있는 것은 계속 나와야 한다"
    assert len(unreadable) == 1 and "buried.pdf" in unreadable[0]
