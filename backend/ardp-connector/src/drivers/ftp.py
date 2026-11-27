"""FTP 드라이버.

sftp 는 **별개 유형**이다. 목업의 TYPE 배지에도 FTP 와 SFTP 가 따로 있다.
여기에 섞지 않는다.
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

#: 압축 파일은 파일 하나가 아니라 그 안에 담긴 것들이 대상이다. 스캔은 전부 담고 표시만 해 둔다.
ARCHIVE_SUFFIXES = frozenset({"zip", "7z", "rar", "tar", "gz", "tgz", "bz2", "xz", "jar"})

#: 한 번에 읽는 크기. 너무 작으면 왕복이 늘고, 너무 크면 진행 표시가 뜸해진다.
_CHUNK = 1 << 20  # 1MB

_log = logging.getLogger("connector.driver.ftp")


def collect_error_of(exc: BaseException) -> CollectErrorCode:
    """예외를 우리 분류로 옮긴다. **유형별 판별은 여기서 끝난다.**

    이 판별이 서비스 층으로 나가면 거기 유형별 분기가 생긴다.
    """
    if isinstance(exc, TimeoutError):
        return CollectErrorCode.TIMEOUT
    # errno 28(디스크 부족)을 ConnectionRefusedError 검사보다 먼저 본다.
    # 순서가 바뀌면 디스크 부족이 UNREACHABLE 로 분류되어 엉뚱한 안내가 나간다.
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
    """FTP 응답의 앞 세 자리로 나눈다."""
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


# 목업의 FTP 폼 그대로다 (spec 16장). 비밀번호는 **여기 없고** secret 컬럼에
# 따로 산다. 그래서 이 모델을 그대로 응답에 실어도 자격증명이 안 샌다.
class FtpConfig(BaseModel):
    """FTP 원천에 붙는 데 필요한 접속 정보입니다.

    비밀번호는 이 안에 넣지 않습니다. 요청 본문의 `secret` 으로 따로 보내세요.
    """

    #: 모르는 필드를 **거절한다.** 기본값(ignore)이면 자격증명을 실수로 넘겨도
    #: 조용히 사라져서 값을 넘기지 않은 것과 넘겼는데 무시된 것을 구분할 수 없다.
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
        """경로의 마지막 세그먼트다. 원본 파일 이름을 그대로 남긴다."""
        return source_path.rstrip("/").rsplit("/", 1)[-1]

    def lineage_path(self, config: BaseModel, source_path: str) -> str:
        """전체 경로가 곧 원천 안의 이름이다."""
        return source_path

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        """`path` 를 `base_path` 아래에 이어 붙인다. 대체하는 것이 아니다.

        디렉터리 경계 하나만 남기고 양쪽의 슬래시를 정리한다. 예)
        base_path="/download/", path="/upload" → "/download/upload".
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
        """목록에서 고를 값이 없다. 빈 목록은 직접 입력한다는 뜻이다."""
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
        """probe 와 같은 이유로 to_thread 로 감싼다. ftplib 는 blocking 이다."""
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
        """**FTP 에는 권한을 묻는 명령이 없다.** 해 보는 것이 유일하게 확실한 방법이라
        읽기는 목록을, 쓰기는 임시 파일을 실제로 시도한다.

        `_probe_blocking` 과 같은 이유로 단계마다 예외를 따로 잡는다. 접속이 안 된 것과
        권한이 없는 것이 같은 code 로 나가면 사용자가 무엇을 고쳐야 할지 모른다.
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
                # **목록을 읽지 않는다.** `cwd` 까지가 읽기 확인이다. 목록을 받으면
                # 항목이 수백만인 원천에서 확인 한 번이 그 전부를 전송받는다
                # (`test_probing_never_opens_a_data_connection` 참고). 목록 권한만
                # 따로 없는 계정은 여기서 안 걸리고 스캔에서 걸린다 — 그 대가를
                # 알고 고른 것이다.
                return ProbeResult(
                    connected=True,
                    detail=f"{target} 에 들어갈 수 있습니다.",
                    path_checked=True,
                    code=ProbeCode.OK,
                )

            # **점으로 시작하지 않는다.** pure-ftpd 는 숨김 파일의 쓰기를 553 으로
            # 거절해서, 점을 붙이면 목적지 등록이 어떤 서버에서도 되지 않는다.
            # 2026-09-18 에 실제 인프라에서 걸렸다.
            #
            # uuid 를 붙이는 이유는 다르다 — 같은 목적지를 동시에 등록해도 서로의
            # 검증 파일을 덮거나 지우지 않는다.
            probe_name = f"ardp_write_probe_{uuid.uuid4().hex}.tmp"
            try:
                ftp.storbinary(f"STOR {probe_name}", io.BytesIO(b""))
            except ftplib.all_errors as exc:
                return failed(ProbeCode.PATH_NOT_FOUND, exc)

            try:
                ftp.delete(probe_name)
            except ftplib.all_errors:
                # 쓰기는 됐으므로 검증 자체는 성공이다. 다만 흔적이 남았다는 사실은
                # 남겨 둔다. 지울 권한이 없는 목적지가 있다는 뜻이다.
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
        """ftplib 는 **blocking 이다.** to_thread 로 감싸지 않으면 FTP 하나가
        안 붙는 동안 이벤트 루프 전체가 멈춘다.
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
        """**단계마다 예외를 따로 잡는다.** 그것이 `code` 를 나누는 유일한 근거다.

        FTP 는 예외의 종류로 인증 실패와 경로 없음을 구분하지 못한다. 둘 다 `error_perm`
        이고 응답 코드만 530 · 550 으로 갈린다. 그 숫자를 보는 방법도 있지만
        서버마다 쓰는 코드가 다를 수 있고, **어느 명령에서 났는지는 우리가 아는
        사실**이라 추측할 필요가 없다.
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
                    # TimeoutError 는 OSError 의 하위라 아래 all_errors 에도 걸린다.
                    # 먼저 잡아야 서버가 없는 경우와 느린 경우가 구분된다.
                    return failed(ProbeCode.TIMEOUT, exc)
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.UNREACHABLE, exc)

                try:
                    ftp.login(config.username, secret or "")
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.AUTH_FAILED, exc)

                ftp.set_pasv(config.is_passive)

                try:
                    # CWD 로 경로만 확인하고 목록은 읽지 않는다. NLST 로 이름을 다
                    # 받으면 항목이 수백만 개인 원천에서 연결 테스트 한 번이 그 전부를
                    # 전송받는다.
                    #
                    # 대신 passive 모드가 방화벽에 막힌 경우를 여기서 못 잡는다. 데이터
                    # 커넥션은 전송 명령에서만 열리고 CWD 는 제어 커넥션만 쓰기 때문이다.
                    # 그런 원천은 스캔에서 처음 실패한다 (docs/STATUS.md 참고).
                    ftp.cwd(target)
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.PATH_NOT_FOUND, exc)
        except ftplib.all_errors as exc:
            # 위 세 단계 밖에서 실패한 경우다. 대개 with 를 빠져나가며 QUIT 이 실패한다.
            # 어느 단계인지 우리가 모르므로 안다고 하지 않는다.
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
        """제너레이터로 만든다. 목록을 통째로 모으지 않기 위해서다.

        리스트로 돌려주면 20만 개짜리 원천에서 커넥터가 그 목록 때문에 죽는다.
        ftplib 이 blocking 이라 디렉터리 하나씩 to_thread 로 감싼다.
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
                        # 상한이 없으면 최상위 경로 하나가 커넥터를 계속 붙잡는다.
                        if depth + 1 < max_depth:
                            pending.append((child, depth + 1))
                        continue
                    if facts.get("type") != "file":
                        # 심볼릭 링크를 따라가지 않는다. NAS 에는 상위를 가리키는
                        # 링크가 흔하고, 따라가면 중복되거나 순환에 빠진다.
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
        """접속 하나를 열어 두고 여러 파일을 읽게 한다.

        probe·walk 와 같은 이유로 ftplib 호출을 to_thread 로 감싼다.
        """
        assert isinstance(config, FtpConfig)

        def connect() -> ftplib.FTP:
            ftp = ftplib.FTP()  # noqa: S321 (고객이 지정한 원천이다)
            try:
                ftp.connect(config.host, config.port, timeout=timeout_seconds)
                ftp.login(config.username, secret or "")
                ftp.set_pasv(config.is_passive)
            except ftplib.all_errors:
                # connect() 는 됐는데 login() 이 실패하면 열린 소켓을 아무도
                # 닫지 않는다. 여기서 닫고 다시 던진다. probe() 가 `with
                # ftplib.FTP()`로 이미 피한 것과 같은 문제다.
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
    """FTP 접속 하나. `FtpDriver.open_session` 이 만들고, 여러 파일을 순서대로 옮긴다."""

    def __init__(self, ftp: ftplib.FTP) -> None:
        self._ftp = ftp

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> dict[str, object]:
        """파일 하나를 원본 이름 그대로 낸다. 팩토리를 한 번만 부른다."""
        async with open_sink(source_path.rstrip("/").rsplit("/", 1)[-1], role="primary") as sink:
            try:
                await asyncio.to_thread(self._copy_blocking, source_path, sink)
            except Exception as exc:  # noqa: BLE001 (sink.write 가 ftplib 예외가 아닌 것도 낼 수 있다)
                raise CollectFailure(collect_error_of(exc), str(exc)) from exc
        return {}

    def _copy_blocking(self, source_path: str, sink: Sink) -> None:
        """스레드에서 도는 부분. `recv` 도 `sink.write` 도 여기서 끝난다.

        **중간에 실패해도 `voidresp` 는 소켓을 닫은 뒤 반드시 한 번 부른다.**
        안 부르면 서버가 남긴 226/426 응답이 제어 채널에 그대로 남아 다음
        명령의 응답으로 잘못 읽힌다. `voidresp` 자신이 실패해도 원래
        예외를 덮지 않고 그대로 올린다. 원인은 그 예외이지 제어 채널
        응답이 아니다.
        """
        # 기본값인 ASCII 모드면 서버가 줄바꿈을 바꿔 보낸다 (pure-ftpd).
        # retrbinary 처럼 전송할 때마다 보낸다. 목록 조회가 모드를 ASCII 로 되돌린다.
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
    """MLSD 는 유형과 크기, 수정일을 구조화해서 준다. LIST 파싱은 서버마다 다르다.

    **실패를 셋으로 가른다.**

    | 무엇 | 어떻게 |
    |---|---|
    | 최상위 경로를 못 읽음 | 실패. 고객이 지목한 곳이라 빈 목록으로 답할 수 없다 |
    | 연결이 끊김 | 실패. 남은 전부를 못 읽었다는 뜻이다 |
    | 하위 폴더 하나만 못 읽음 | 건너뛰고 계속한다 (설계 ① §18 의 미정 항목) |

    `mlsd` 의 `type` 을 그대로 믿는다. 서버가 심볼릭 링크를 `dir` 로 보고하면
    따라가며, 막을 방법이 프로토콜에 없다.
    """
    try:
        return [(name, facts) for name, facts in ftp.mlsd(path) if name not in (".", "..")]
    except ftplib.all_errors as exc:
        if is_root:
            raise ScanTargetUnreadable(f"{path} 를 읽지 못했다: {exc}") from exc
        # **이 폴더 하나를 못 읽은 것과 연결이 끊긴 것은 다른 사건이다.**
        # 확인하지 않으면 둘이 같아 보이고, 그러면 끊긴 연결이 그 아래는
        # 비었다는 결과로 나간다. 20만 개가 조용히 사라지는 것이다.
        if not _still_connected(ftp):
            raise ScanSourceLost(f"{path} 를 읽던 중 연결이 끊겼다: {exc}") from exc
        # **건너뛴 것을 기록한다.** 이것이 없으면 이 스캔에 왜 그 폴더가 없는지
        # 아무도 답할 수 없다. 설계 §18 의 미정 항목이 여기 걸려 있었다.
        _log.warning("건너뛴다: %s (%s)", path, exc)
        return []


def _still_connected(ftp: ftplib.FTP) -> bool:
    """NOOP 은 아무것도 하지 말라는 명령이다. 살아 있는지만 확인하는 가장 가벼운 질문이다."""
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
    """MLSD 의 modify 는 YYYYMMDDHHMMSS(UTC) 형식이다. 읽지 못하면 **None 으로 둔다.**
    오늘 날짜로 채우면 모른다는 뜻이 방금 바뀌었다는 뜻으로 바뀌기 때문이다.
    """
    if not raw:
        return None
    try:
        return datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def _close_quietly(ftp: ftplib.FTP) -> None:
    """**닫기는 절대 예외를 내지 않는다.** `finally` 에서 새면 이미 올라가던
    진짜 예외를 덮는다. postgres.py 의 probe 가 한 라운드 전에 정한 것과 같다.
    """
    with contextlib.suppress(Exception):
        try:
            ftp.quit()
        except ftplib.all_errors:
            ftp.close()
