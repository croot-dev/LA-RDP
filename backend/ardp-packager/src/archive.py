"""tar.gz 스트리밍. S3 에서 읽은 바이트를 압축해 멀티파트 업로드로 바로 올린다.

메모리에는 업로드 조각 하나 정도만 둔다. 설계서 §4.1 참고.
"""

from __future__ import annotations

import hashlib
import io
import tarfile
import time
from typing import BinaryIO

from .storage import Storage

#: S3 멀티파트 업로드 조각 크기. 마지막 조각을 빼면 5MB 이상이어야 한다.
PART_SIZE = 64 * 1024 * 1024


def digest_of(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class SizeMismatch(RuntimeError):
    """S3 목록의 크기와 실제로 읽은 크기가 다르다."""


class MultipartUpload(io.RawIOBase):
    """쓰는 바이트를 조각 단위로 멀티파트 업로드하는 쓰기 객체."""

    def __init__(self, storage: Storage, uri: str, *, part_size: int = PART_SIZE) -> None:
        super().__init__()
        self.uri = uri
        self.bytes = 0
        self._storage = storage
        self._part_size = part_size
        self._buffer = bytearray()
        self._etags: list[str] = []
        self._hash = hashlib.sha256()
        self._aborted = False
        self._upload_id = storage.start_multipart(uri)

    def writable(self) -> bool:
        return True

    def write(self, data) -> int:  # type: ignore[override]
        if self._aborted:
            # 취소한 뒤 tarfile 정리 과정이 남은 바이트를 보내도 업로드하지 않는다.
            return len(data)
        chunk = bytes(data)
        self._buffer += chunk
        self._hash.update(chunk)
        self.bytes += len(chunk)
        while len(self._buffer) >= self._part_size:
            with memoryview(self._buffer) as view:
                part = bytes(view[: self._part_size])
            del self._buffer[: self._part_size]
            self._send(part)
        return len(chunk)

    def complete(self) -> str:
        """남은 버퍼를 올리고 업로드를 완료한다. 업로드한 전체 바이트의 해시를 돌려준다."""
        if self._buffer or not self._etags:
            self._send(bytes(self._buffer))
            self._buffer.clear()
        self._storage.complete_multipart(self.uri, self._upload_id, self._etags)
        return "sha256:" + self._hash.hexdigest()

    def abort(self) -> None:
        self._aborted = True
        self._storage.abort_multipart(self.uri, self._upload_id)

    def _send(self, part: bytes) -> None:
        number = len(self._etags) + 1
        self._etags.append(self._storage.upload_part(self.uri, self._upload_id, number, part))


class _Hashing:
    """읽은 바이트의 sha256 과 바이트 수를 함께 센다."""

    def __init__(self, stream: BinaryIO) -> None:
        self._stream = stream
        self._hash = hashlib.sha256()
        self.bytes = 0

    def read(self, size: int = -1) -> bytes:
        data = self._stream.read(size)
        self._hash.update(data)
        self.bytes += len(data)
        return data

    @property
    def digest(self) -> str:
        return "sha256:" + self._hash.hexdigest()


class TarWriter:
    """`{root}/{path}` 이름으로 파일을 차례로 tar.gz 에 추가한다."""

    def __init__(self, upload: MultipartUpload, root: str, *, mtime: float | None = None) -> None:
        # 기본값 pax 는 100바이트 넘는 경로·한글 이름에 PaxHeader 를 붙인다.
        # pax 를 모르는 tar 가 그것을 파일로 풀고 이름을 깨뜨리므로 GNU 형식으로 고정한다.
        # name 이 없으면 gzip 머리의 파일 이름이 빈 문자열로 들어가고, 반디집 GUI 가 큰 팩을
        # 풀지 못한다(오류 3). 스트림 모드에서 name 은 gzip 머리에만 쓰이고 파일을 열지 않는다.
        self._tar = tarfile.open(
            name=f"{root}.tar.gz",
            fileobj=upload,
            mode="w|gz",
            format=tarfile.GNU_FORMAT,
            encoding="utf-8",
        )
        self._root = root
        self._mtime = int(time.time() if mtime is None else mtime)

    def add_stream(self, path: str, size: int, stream: BinaryIO) -> str:
        info = tarfile.TarInfo(f"{self._root}/{path}")
        info.size, info.mtime, info.mode = size, self._mtime, 0o644
        reader = _Hashing(stream)
        try:
            self._tar.addfile(info, reader)
        except OSError as exc:
            # tarfile 은 스트림이 size 보다 짧으면 OSError 를 낸다. 네트워크 오류는 그대로 올린다.
            if reader.bytes < size:
                raise SizeMismatch(f"{path}: 목록 크기 {size}, 읽은 크기 {reader.bytes}") from exc
            raise
        if stream.read(1):
            raise SizeMismatch(f"{path}: 목록 크기 {size} 보다 길다")
        return reader.digest

    def add_bytes(self, path: str, data: bytes) -> str:
        return self.add_stream(path, len(data), io.BytesIO(data))

    def add_dir(self, path: str) -> None:
        """빈 폴더. 파일이 있는 폴더는 풀 때 저절로 생기므로 빈 폴더에만 쓴다."""
        info = tarfile.TarInfo(f"{self._root}/{path}")
        info.type, info.mtime, info.mode = tarfile.DIRTYPE, self._mtime, 0o755
        self._tar.addfile(info)

    def close(self) -> None:
        self._tar.close()


__all__ = ["PART_SIZE", "MultipartUpload", "SizeMismatch", "TarWriter", "digest_of"]
