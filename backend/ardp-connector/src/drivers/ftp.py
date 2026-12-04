"""FTP 원천의 연결 테스트, 탐색, 수집을 구현한다.

SFTP 는 별개 유형이므로 이 드라이버에서 처리하지 않는다. 화면 목업의 TYPE 배지도 FTP 와
SFTP 를 따로 구분한다.
"""

from __future__ import annotations

import asyncio
import contextlib
import ftplib
import io
import logging
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from src.drivers.base import (
    Column,
    ConnectionInfo,
    Option,
    ProbeResult,
    ScannedItem,
    Session,
    Sink,
    SinkFactory,
)
from src.enums import CollectErrorCode, ProbeCode
from src.errors import CollectFailure, ScanSourceLost, ScanTargetUnreadable

#: 압축 파일로 볼 확장자다. 압축 파일은 안에 든 파일이 실제 대상이므로 스캔 결과에 표시해 둔다.
ARCHIVE_SUFFIXES = frozenset({"zip", "7z", "rar", "tar", "gz", "tgz", "bz2", "xz", "jar"})

#: 데이터 소켓에서 한 번에 읽는 크기다. 너무 작으면 호출 횟수가 늘고, 너무 크면 진행 갱신이
#: 드물어진다.
_CHUNK = 1 << 20  # 1MB

_log = logging.getLogger("connector.driver.ftp")


def collect_error_of(exc: BaseException) -> CollectErrorCode:
    """FTP 수집 중 발생한 예외를 수집 오류 코드로 변환한다.

    FTP 예외 판별은 드라이버 안에서 끝낸다. 서비스 계층에서 판별하면 서비스에 유형별 분기가
    생기기 때문이다.
    """
    if isinstance(exc, TimeoutError):
        return CollectErrorCode.TIMEOUT
    # errno 28(디스크 부족)을 연결 오류 검사보다 먼저 확인한다. 순서가 바뀌면 디스크 부족이
    # 아래의 OSError 분기에서 UNREACHABLE 로 분류되어 잘못된 안내가 나간다.
    if isinstance(exc, OSError) and exc.errno == 28:
        return CollectErrorCode.DISK_FULL
    if isinstance(exc, ConnectionRefusedError | ConnectionResetError):
        return CollectErrorCode.UNREACHABLE
    if isinstance(exc, ftplib.error_temp | ftplib.error_perm):
        return _of_reply(str(exc))
    if isinstance(exc, OSError):
        return CollectErrorCode.UNREACHABLE
    return CollectErrorCode.UNKNOWN


def _of_reply(raw: str) -> CollectErrorCode:
    """FTP 응답 문자열의 앞 3자리 응답 코드로 수집 오류 코드를 정한다.

    550 은 권한 거부와 파일 없음에 함께 쓰이므로 메시지 문구로 둘을 구분한다.
    """
    reply_code = raw[:3]
    if reply_code == "421":
        return CollectErrorCode.SOURCE_BUSY
    if reply_code == "530":
        return CollectErrorCode.AUTH_FAILED
    if reply_code == "550":
        lowered = raw.lower()
        if "permission" in lowered or "denied" in lowered:
            return CollectErrorCode.SOURCE_UNREADABLE
        return CollectErrorCode.SOURCE_NOT_FOUND
    return CollectErrorCode.UNKNOWN


# 필드는 화면 목업의 FTP 등록 폼과 같다. 비밀번호는 이 모델에 두지 않고 secret 컬럼에 따로
# 저장하므로, 이 모델을 응답에 그대로 넣어도 자격증명이 노출되지 않는다.
class FtpConfig(BaseModel):
    """FTP 원천에 붙는 데 필요한 접속 정보입니다.

    비밀번호는 이 안에 넣지 않습니다. 요청 본문의 `secret` 으로 따로 보내세요.
    """

    #: 정의하지 않은 필드는 거절한다. 기본값(ignore)이면 실수로 넣은 자격증명이 오류 없이
    #: 무시되어, 값을 보내지 않은 경우와 보냈지만 무시된 경우를 구분할 수 없기 때문이다.
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: ftp.company.internal")
    port: int = Field(default=21, ge=1, le=65535)
    base_path: str = Field(min_length=1, description="예: /incoming/data")
    username: str = Field(min_length=1, description="예: data_user")
    is_passive: bool = Field(
        default=True, description="방화벽 환경에서 서버가 알려 준 포트로 데이터 연결을 엽니다"
    )


class FtpDriver:
    connection_type: str = "ftp"
    label: str = "FTP"
    config_model: type[BaseModel] = FtpConfig
    probe_config_model: type[BaseModel] = FtpConfig
    supported_directions: frozenset[str] = frozenset({"source", "destination"})

    def list_columns(self) -> list[Column]:
        return [
            Column("name", "파일명", "text"),
            Column("source_path", "경로", "text"),
            Column("item_type", "형식", "text"),
            Column("size_bytes", "크기", "bytes"),
            Column("modified_at", "수정일", "datetime"),
        ]

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        assert isinstance(config, FtpConfig)
        return ConnectionInfo(
            primary=f"{config.host}:{config.port}",
            secondary=f"Path: {config.base_path}",
        )

    def output_name(self, source_path: str) -> str:
        """경로의 마지막 부분을 반환한다. 산출물에 원본 파일 이름을 그대로 쓴다."""
        return source_path.rstrip("/").rsplit("/", 1)[-1]

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """원천 안의 항목 이름으로 전체 경로를 그대로 반환한다."""
        return source_path

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        """`path` 를 `base_path` 로 대체하지 않고 `base_path` 아래 경로로 붙인다.

        두 값 사이에는 슬래시를 하나만 남긴다. 예를 들어 `base_path="/download/"`,
        `path="/upload"` 이면 `"/download/upload"` 를 반환한다.
        """
        assert isinstance(config, FtpConfig)
        if path is None:
            return config.base_path
        return f"{config.base_path.rstrip('/')}/{path.strip('/')}"

    async def options(
        self,
        config: dict[str, Any],
        secret: str | None,
        *,
        field_name: str,
        timeout_seconds: int = 10,
    ) -> list[Option]:
        """빈 목록을 반환한다. FTP 등록 폼에는 목록에서 고르는 필드가 없어 값을 직접 입력한다."""
        return []

    async def verify_direction(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        direction_type: str,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """방향별 권한을 확인한다. `probe` 와 같은 이유로 `to_thread` 에서 실행한다."""
        assert isinstance(config, FtpConfig)
        target = self.resolve_path(config, path)
        return await asyncio.to_thread(
            self._verify_direction_blocking,
            config,
            secret,
            target,
            direction_type,
            timeout_seconds,
        )

    @staticmethod
    def _verify_direction_blocking(
        config: FtpConfig,
        secret: str | None,
        target: str,
        direction_type: str,
        timeout_seconds: int,
    ) -> ProbeResult:
        """접속, 로그인, 경로 이동 후 읽기 또는 쓰기를 실제로 시도해 권한을 확인한다.

        FTP 에는 권한을 조회하는 명령이 없어 읽기는 경로 이동(`cwd`), 쓰기는 빈 임시 파일 업로드로
        확인한다. 사용자가 고칠 곳을 알 수 있도록 단계마다 예외를 따로 잡아 결과 코드를 정한다.
        """

        def failed(code: ProbeCode, exc: BaseException) -> ProbeResult:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=True,
                code=code,
            )

        with ftplib.FTP() as ftp:  # noqa: S321 (고객이 지정한 원천이다)
            try:
                ftp.connect(config.host, config.port, timeout=timeout_seconds)
            except TimeoutError as exc:
                return failed(ProbeCode.TIMEOUT, exc)
            except ftplib.all_errors as exc:
                return failed(ProbeCode.UNREACHABLE, exc)

            try:
                ftp.login(config.username, secret or "")
            except ftplib.all_errors as exc:
                return failed(ProbeCode.AUTH_FAILED, exc)

            ftp.set_pasv(config.is_passive)

            try:
                ftp.cwd(target)
            except ftplib.all_errors as exc:
                return failed(ProbeCode.PATH_NOT_FOUND, exc)

            if direction_type == "source":
                # `cwd` 성공을 읽기 권한 확인으로 본다. 목록을 받으면 항목이 수백만 개인 원천에서
                # 확인 한 번에 목록 전체를 받기 때문이다. 대신 목록 권한만 없는 계정은 여기서
                # 통과하고 스캔에서 실패한다 (`test_probing_never_opens_a_data_connection`).
                return ProbeResult(
                    connected=True,
                    detail=f"{target} 에 들어갈 수 있습니다.",
                    path_checked=True,
                    code=ProbeCode.OK,
                )

            # 검증 파일 이름을 점으로 시작하지 않는다. pure-ftpd 는 숨김 파일 쓰기를 553 으로
            # 거절한다. uuid 를 붙여 같은 목적지를 동시에 등록해도 서로의 검증 파일을 덮어쓰거나
            # 지우지 않게 한다.
            probe_name = f"ardp_write_probe_{uuid.uuid4().hex}.tmp"
            try:
                ftp.storbinary(f"STOR {probe_name}", io.BytesIO(b""))
            except ftplib.all_errors as exc:
                return failed(ProbeCode.PATH_NOT_FOUND, exc)

            try:
                ftp.delete(probe_name)
            except ftplib.all_errors:
                # 쓰기는 성공했으므로 검증은 성공으로 처리하고, 목적지에 남은 검증 파일을 경고
                # 로그로 남긴다.
                _log.warning("쓰기 검증용 임시 파일을 못 지웠다: %s", probe_name)

            return ProbeResult(
                connected=True,
                detail=f"{target} 에 쓸 수 있습니다.",
                path_checked=True,
                code=ProbeCode.OK,
            )

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """FTP 서버에 접속할 수 있는지 확인한다. `path` 가 있으면 그 경로까지 확인한다.

        ftplib 는 blocking 이므로 `to_thread` 로 실행한다. 그렇지 않으면 FTP 서버 하나가 응답하지
        않는 동안 이벤트 루프 전체가 멈춘다.
        """
        assert isinstance(config, FtpConfig)
        target = self.resolve_path(config, path)
        return await asyncio.to_thread(
            self._probe_blocking, config, secret, target, path is not None, timeout_seconds
        )

    @staticmethod
    def _probe_blocking(
        config: FtpConfig, secret: str | None, target: str, path_given: bool, timeout_seconds: int
    ) -> ProbeResult:
        """접속, 로그인, 경로 이동을 차례로 실행하고, 실패한 단계에 맞는 결과 코드를 반환한다.

        인증 실패와 경로 없음은 둘 다 `error_perm` 이고 서버마다 응답 코드가 다를 수 있다. 실패한
        명령(login, cwd)으로 결과 코드를 정하면 응답 코드를 해석하지 않아도 된다.
        """

        def failed(code: ProbeCode, exc: BaseException) -> ProbeResult:
            return ProbeResult(
                connected=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path_given,
                code=code,
            )

        try:
            with ftplib.FTP() as ftp:  # noqa: S321 (고객이 지정한 원천이다)
                try:
                    ftp.connect(config.host, config.port, timeout=timeout_seconds)
                except TimeoutError as exc:
                    # TimeoutError 는 OSError 의 하위 클래스라 아래 `all_errors` 에도 해당한다.
                    # 먼저 잡아야 서버가 없는 경우와 응답이 느린 경우를 구분할 수 있다.
                    return failed(ProbeCode.TIMEOUT, exc)
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.UNREACHABLE, exc)

                try:
                    ftp.login(config.username, secret or "")
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.AUTH_FAILED, exc)

                ftp.set_pasv(config.is_passive)

                try:
                    # CWD 로 경로만 확인하고 목록은 받지 않는다. 항목이 수백만 개인 원천에서 목록
                    # 전체를 받지 않기 위해서다. CWD 는 데이터 커넥션을 열지 않으므로 passive 모드가
                    # 방화벽에 막힌 원천은 여기서 통과하고 스캔에서 처음 실패한다.
                    ftp.cwd(target)
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.PATH_NOT_FOUND, exc)
        except ftplib.all_errors as exc:
            # 위 3단계 밖의 실패로, 대부분 `with` 블록을 나가며 보내는 QUIT 의 실패다. 실패한
            # 단계를 알 수 없어 UNKNOWN 으로 반환한다.
            return failed(ProbeCode.UNKNOWN, exc)

        return ProbeResult(
            connected=True,
            detail=f"{config.host}:{config.port} 에 접속하고 {target} 경로를 확인했습니다.",
            path_checked=path_given,
            code=ProbeCode.OK,
        )

    async def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """`path` 아래 파일을 `max_depth` 깊이까지 탐색해 하나씩 반환한다.

        항목이 20만 개인 원천에서도 메모리가 부족하지 않도록 목록을 모으지 않고 하나씩 반환한다.
        ftplib 가 blocking 이므로 디렉터리 하나를 읽을 때마다 `to_thread` 로 실행한다.
        """
        assert isinstance(config, FtpConfig)

        def connect() -> ftplib.FTP:
            ftp = ftplib.FTP()  # noqa: S321 (고객이 지정한 원천이다)
            ftp.connect(config.host, config.port, timeout=timeout_seconds)
            ftp.login(config.username, secret or "")
            ftp.set_pasv(config.is_passive)
            return ftp

        ftp = await asyncio.to_thread(connect)
        try:
            pending: list[tuple[str, int]] = [(path, 0)]
            while pending:
                current, depth = pending.pop()
                entries = await asyncio.to_thread(_list_dir, ftp, current, is_root=(depth == 0))

                for name, facts in entries:
                    child = f"{current.rstrip('/')}/{name}"
                    if facts.get("type") == "dir":
                        # `max_depth` 까지만 내려간다. 상한이 없으면 깊은 디렉터리 구조 하나 때문에
                        # 스캔이 끝나지 않는다.
                        if depth + 1 < max_depth:
                            pending.append((child, depth + 1))
                        continue
                    if facts.get("type") != "file":
                        # 심볼릭 링크는 따라가지 않는다. NAS 에는 상위 디렉터리를 가리키는 링크가
                        # 흔해서, 따라가면 항목이 중복되거나 순환에 빠지기 때문이다.
                        continue
                    yield _item_of(child, name, facts)
        finally:
            await asyncio.to_thread(_close_quietly, ftp)

    @contextlib.asynccontextmanager
    async def open_session(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[Session]:
        """FTP 접속 하나를 열어 여러 파일 전송에 재사용하는 세션을 반환한다.

        `probe`, `walk` 와 같은 이유로 ftplib 호출을 `to_thread` 로 실행한다.
        """
        assert isinstance(config, FtpConfig)

        def connect() -> ftplib.FTP:
            ftp = ftplib.FTP()  # noqa: S321 (고객이 지정한 원천이다)
            try:
                ftp.connect(config.host, config.port, timeout=timeout_seconds)
                ftp.login(config.username, secret or "")
                ftp.set_pasv(config.is_passive)
            except ftplib.all_errors:
                # `connect()` 후 `login()` 이 실패하면 열린 소켓을 닫는 곳이 없으므로 여기서 닫고
                # 예외를 다시 낸다.
                _close_quietly(ftp)
                raise
            return ftp

        try:
            ftp = await asyncio.to_thread(connect)
        except ftplib.all_errors as exc:
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc

        try:
            yield FtpSession(ftp)
        finally:
            await asyncio.to_thread(_close_quietly, ftp)


class FtpSession:
    """`FtpDriver.open_session` 이 만드는 FTP 세션이다. 여러 파일을 순서대로 전송한다."""

    def __init__(self, ftp: ftplib.FTP) -> None:
        self._ftp = ftp

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """FTP 파일 하나를 원본 이름의 `primary` 산출물로 쓴다. `open_sink` 는 한 번만 호출한다."""
        async with open_sink(source_path.rstrip("/").rsplit("/", 1)[-1], role="primary") as sink:
            try:
                await asyncio.to_thread(self._copy_blocking, source_path, sink)
            except Exception as exc:  # noqa: BLE001 (sink.write 가 ftplib 예외가 아닌 예외도 낼 수 있다)
                raise CollectFailure(collect_error_of(exc), str(exc)) from exc
        return {}

    def _copy_blocking(self, source_path: str, sink: Sink) -> None:
        """작업 스레드에서 데이터 소켓으로 파일을 받아 `sink` 에 쓴다.

        실패해도 데이터 소켓을 닫고 `voidresp` 를 호출해 226/426 응답이 다음 명령의 응답으로 읽히지
        않게 한다. `voidresp` 실패는 무시하고 원래 예외를 낸다.
        """
        # 전송할 때마다 바이너리 모드로 바꾼다. ASCII 모드에서는 서버(pure-ftpd)가 줄바꿈을 바꿔
        # 보내고, ftplib 의 목록 명령은 모드를 ASCII 로 되돌리기 때문이다.
        self._ftp.voidcmd("TYPE I")
        sock = self._ftp.transfercmd(f"RETR {source_path}")
        try:
            while True:
                chunk = sock.recv(_CHUNK)
                if not chunk:
                    break
                sink.write(chunk)
        except Exception:
            sock.close()
            with contextlib.suppress(Exception):
                self._ftp.voidresp()
            raise
        sock.close()
        self._ftp.voidresp()


def _list_dir(ftp: ftplib.FTP, path: str, *, is_root: bool) -> list[tuple[str, dict[str, str]]]:
    """MLSD 로 디렉터리 하나의 항목과 유형·크기·수정일을 읽는다.

    최상위 경로를 못 읽으면 `ScanTargetUnreadable`, 연결이 끊기면 `ScanSourceLost` 를 낸다. 하위
    폴더 하나의 실패는 경고 로그를 남기고 건너뛴다.
    """
    try:
        return [(name, facts) for name, facts in ftp.mlsd(path) if name not in (".", "..")]
    except ftplib.all_errors as exc:
        if is_root:
            raise ScanTargetUnreadable(f"{path} 를 읽지 못했다: {exc}") from exc
        # 연결이 끊긴 경우를 폴더 하나의 실패로 처리하면 남은 항목이 빠진 목록이 완료로 끝나므로
        # NOOP 으로 연결 상태를 확인해 구분한다.
        if not _still_connected(ftp):
            raise ScanSourceLost(f"{path} 를 읽던 중 연결이 끊겼다: {exc}") from exc
        # 건너뛴 폴더를 로그로 남긴다. 기록이 없으면 스캔 결과에 그 폴더가 없는 이유를 확인할 수
        # 없다. 하위 폴더를 건너뛴 스캔을 완료로 볼지는 미정이다
        # (`docs/design/0001-connection-management.md` 의 미정 항목).
        _log.warning("건너뛴다: %s (%s)", path, exc)
        return []


def _still_connected(ftp: ftplib.FTP) -> bool:
    """NOOP 명령으로 제어 연결이 유지되고 있는지 확인한다. NOOP 은 서버 상태를 바꾸지 않는다."""
    try:
        ftp.voidcmd("NOOP")
    except ftplib.all_errors:
        return False
    return True


def _item_of(source_path: str, name: str, facts: dict[str, str]) -> ScannedItem:
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return ScannedItem(
        source_path=source_path,
        name=name,
        item_type=suffix,
        size_bytes=int(facts["size"]) if facts.get("size") else None,
        modified_at=_modified_at(facts.get("modify")),
        is_archive=suffix in ARCHIVE_SUFFIXES,
    )


def _modified_at(raw: str | None) -> datetime | None:
    """MLSD 의 `modify` 값(YYYYMMDDHHMMSS, UTC)을 시각으로 바꾼다. 해석하지 못하면 `None` 이다.

    오늘 날짜로 채우면 수정일을 모르는 항목이 방금 수정된 항목으로 보이기 때문이다.
    """
    if not raw:
        return None
    try:
        return datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def _close_quietly(ftp: ftplib.FTP) -> None:
    """FTP 접속을 닫는다. 닫는 중 발생한 예외는 밖으로 내지 않는다.

    `finally` 에서 예외가 나면 이미 전달 중이던 원래 예외를 덮기 때문이다.
    """
    with contextlib.suppress(Exception):
        try:
            ftp.quit()
        except ftplib.all_errors:
            ftp.close()
