"""FTP로 파일을 전송한다. 기존 파일을 지우고 정식 이름으로 올린 뒤 크기를 확인한다.

커넥터의 FTP 드라이버는 import 할 수 없어 표준 `ftplib`로 따로 구현한다.
반드시 바이너리 모드(`storbinary`)로 보낸다. ASCII 모드는 줄바꿈을 바꿔 파일을 손상시킨다.
"""

from __future__ import annotations

import ftplib
import logging
import socket
from typing import BinaryIO

from .destination import FtpTarget

TIMEOUT = 30
#: STOR 한 번에 보내는 크기. 기본값(8KB)은 수 GB 팩에 너무 작다.
BLOCK_SIZE = 1024 * 1024
log = logging.getLogger("ardp-packager")


class DeliveryError(RuntimeError):
    """전송 실패. 메시지를 그대로 콜백 사유로 쓴다. 비밀번호를 담지 않는다."""


class SourceReadError(RuntimeError):
    """입력 스트림(S3)을 읽다가 실패했다."""


class FtpUploader:
    """`with`로 접속하고 `put()`으로 파일을 올린다."""

    def __init__(self, target: FtpTarget, *, timeout: float = TIMEOUT) -> None:
        self._target = target
        self._timeout = timeout
        self._ftp: ftplib.FTP | None = None
        #: 응답이 밀렸을 수 있는 상태. 닫을 때 QUIT 응답을 기다리지 않는다.
        self._broken = False

    def __enter__(self) -> FtpUploader:
        target = self._target
        ftp = ftplib.FTP(timeout=self._timeout)
        try:
            ftp.connect(target.host, target.port)
        except (OSError, ftplib.Error) as exc:
            raise DeliveryError(f"목적지 접속 실패: {target.display}: {exc}") from exc
        try:
            try:
                ftp.login(target.username, target.password)
            except ftplib.error_perm as exc:
                if str(exc).startswith("530"):
                    raise DeliveryError(f"목적지 인증 실패: {target.display}") from None
                raise DeliveryError(f"목적지 접속 실패: {target.display}: {exc}") from None
            except (OSError, ftplib.Error) as exc:
                raise DeliveryError(f"목적지 접속 실패: {target.display}: {exc}") from exc
            _keepalive(ftp.sock)
            ftp.set_pasv(target.is_passive)
            try:
                ftp.cwd(target.base_path)
            except (OSError, ftplib.Error) as exc:
                raise DeliveryError(f"목적지 쓰기 실패: {target.display}: {exc}") from exc
        except BaseException:
            _close(ftp)
            raise
        self._ftp = ftp
        return self

    def __exit__(self, *exc: object) -> None:
        if self._ftp is not None:
            if self._broken:
                self._ftp.close()
            else:
                _close(self._ftp)
            self._ftp = None

    def remove(self, name: str) -> None:
        """`name`을 지운다. 없으면(550) 그대로 둔다."""
        try:
            self._connection().delete(name)
        except ftplib.error_perm as exc:
            if not str(exc).startswith("550"):
                raise DeliveryError(f"목적지 쓰기 실패: {name}: {exc}") from exc
        except (OSError, ftplib.Error) as exc:
            raise DeliveryError(f"목적지 쓰기 실패: {name}: {exc}") from exc

    def put(self, name: str, stream: BinaryIO, size: int) -> None:
        """`name`으로 `stream`을 올린다. 기존 파일은 지우고 정식 이름으로 바로 쓴다.

        이름 바꾸기(RNFR/RNTO)를 쓰지 않는다. pure-ftpd 기본 이미지(`-G`)처럼 막아 둔 서버가 있다.
        수신 측은 `.sha256`이 있을 때만 완성으로 본다.
        """
        ftp = self._connection()
        self.remove(name)
        try:
            ftp.storbinary(f"STOR {name}", stream, blocksize=BLOCK_SIZE)
        except SourceReadError as exc:
            # 전송 도중에 끊기면 서버의 완료 응답이 제어 연결에 남는다.
            # 먼저 읽지 않으면 이후 명령의 응답이 한 칸씩 밀린다.
            _drain(ftp)
            self._discard(name)
            raise DeliveryError(f"입력 팩 읽기 실패: {exc}") from exc
        except (OSError, ftplib.Error) as exc:
            # 전송 중 오류면 응답이 밀렸을 수 있다. 닫을 때 QUIT 응답을 기다리지 않는다.
            self._broken = True
            self._discard(name)
            raise DeliveryError(f"목적지 쓰기 실패: {name}: {exc}") from exc
        try:
            sent = ftp.size(name)
        except (OSError, ftplib.Error) as exc:
            self._discard(name)
            raise DeliveryError(f"전송 크기 확인 실패: {name}: {exc}") from exc
        if sent != size:
            self._discard(name)
            raise DeliveryError(f"전송 크기 불일치: {name}: 기대 {size}, 실제 {sent}")

    def _connection(self) -> ftplib.FTP:
        if self._ftp is None:
            raise RuntimeError("FtpUploader 는 with 블록 안에서만 쓴다")
        return self._ftp

    def _discard(self, name: str) -> None:
        try:
            self._connection().delete(name)
        except Exception:  # noqa: BLE001  원래 실패 사유를 가리지 않는다
            log.warning("실패한 파일 삭제 실패 %s/%s", self._target.display, name)


def _keepalive(sock: socket.socket | None) -> None:
    """FTP 제어 연결에서 TCP keepalive를 활성화한다.

    큰 파일을 보내는 동안 제어 연결이 유휴 상태로 끊기지 않게 하기 위해서다.
    """
    if sock is None:
        return
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for option, value in (("TCP_KEEPIDLE", 60), ("TCP_KEEPINTVL", 30), ("TCP_KEEPCNT", 5)):
        if hasattr(socket, option):  # 리눅스 전용 옵션이다
            sock.setsockopt(socket.IPPROTO_TCP, getattr(socket, option), value)


def _drain(ftp: ftplib.FTP) -> None:
    try:
        ftp.voidresp()
    except Exception:  # noqa: BLE001  응답이 오류여도 다음 명령을 위해 비우기만 한다
        pass


def _close(ftp: ftplib.FTP) -> None:
    try:
        ftp.quit()
    except Exception:  # noqa: BLE001
        ftp.close()


__all__ = ["BLOCK_SIZE", "TIMEOUT", "DeliveryError", "FtpUploader", "SourceReadError"]
