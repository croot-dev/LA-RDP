"""FTP 드라이버.

sftp 는 **별개 유형**이다 — 목업의 TYPE 뱃지에 FTP 와 SFTP 가 따로 있다.
여기에 섞지 않는다.
"""

from __future__ import annotations

import asyncio
import contextlib
import ftplib
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field

from connector.drivers.base import Column, ConnectionInfo, ProbeResult, ScannedItem, Session, Sink
from connector.enums import CollectErrorCode, ProbeCode
from connector.errors import CollectFailure, ScanSourceLost, ScanTargetUnreadable

#: 압축은 「한 파일」이 아니라 「담긴 것들」이 대상이다. 스캔은 다 담고 표시만 해 둔다.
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


# 목업의 FTP 폼 그대로다 (spec 16장). 비밀번호는 **여기 없다** — secret 컬럼에
# 따로 산다. 그래서 이 모델을 그대로 응답에 실어도 자격증명이 안 샌다.
class FtpConfig(BaseModel):
    """FTP 원천에 붙는 데 필요한 접속 정보입니다.

    비밀번호는 이 안에 넣지 않습니다. 요청 본문의 `secret` 으로 따로 보내세요.
    """

    #: 모르는 필드를 **거절한다.** 기본값(ignore)이면 자격증명을 실수로 넘겨도
    #: 조용히 사라져서 「안 넘어갔다」와 「넘겼는데 무시됐다」를 구분할 수 없다.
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

    def resolve_path(self, config: BaseModel, path: str | None) -> str:
        """`path` 를 `base_path` 아래로 합성한다 — 대체가 아니다.

        디렉터리 경계 하나만 남기고 양쪽의 슬래시를 정리한다. 예)
        base_path="/download/", path="/upload" → "/download/upload".
        """
        assert isinstance(config, FtpConfig)
        if path is None:
            return config.base_path
        return f"{config.base_path.rstrip('/')}/{path.strip('/')}"

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """ftplib 는 **blocking 이다** — to_thread 로 감싸지 않으면 FTP 하나가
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
        """**단계마다 따로 잡는다** — 그것이 `code` 를 가르는 유일한 근거다.

        FTP 는 예외 «종류»로 인증 실패와 경로 없음을 못 나눈다. 둘 다 `error_perm`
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
            with ftplib.FTP() as ftp:  # noqa: S321 — 고객이 지정한 원천이다
                try:
                    ftp.connect(config.host, config.port, timeout=timeout_seconds)
                except TimeoutError as exc:
                    # TimeoutError 는 OSError 의 하위라 아래 all_errors 에도 걸린다.
                    # 먼저 잡아야 「없다」와 「느리다」가 갈린다.
                    return failed(ProbeCode.TIMEOUT, exc)
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.UNREACHABLE, exc)

                try:
                    ftp.login(config.username, secret or "")
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.AUTH_FAILED, exc)

                ftp.set_pasv(config.is_passive)

                try:
                    # 「붙는가」와 「이 경로가 되는가」는 다른 질문이다. CWD 가 뒤엣것에 답한다.
                    #
                    # **여기서 목록을 읽지 않는다.** 예전에는 NLST 로 그 디렉터리의
                    # 이름을 전부 받아 개수를 세었다. 항목이 수백만 개인 원천에서는
                    # 연결 테스트 버튼 한 번이 그 전부를 전송받는다. postgres 쪽은
                    # count(*) 한 행이라 항목 수와 무관한데 FTP 만 원천 크기에
                    # 비례하는 비대칭이었다.
                    #
                    # **대가가 있다** — passive 모드가 방화벽에 막힌 경우를 여기서
                    # 못 잡는다. 데이터 커넥션은 NLST 같은 전송 명령에서만 열리고
                    # CWD 는 제어 커넥션만 쓰기 때문이다. 그런 원천은 연결 테스트가
                    # 초록인 채로 스캔에서 처음 실패한다. 알고 고른 것이다
                    # (docs/STATUS.md 「알려진 것 중 안 고친 것」).
                    ftp.cwd(target)
                except ftplib.all_errors as exc:
                    return failed(ProbeCode.PATH_NOT_FOUND, exc)
        except ftplib.all_errors as exc:
            # 위 셋 밖에서 깨진 것 — 대개 with 를 빠져나가며 QUIT 이 실패한 경우다.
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
        """제너레이터다 — 목록을 통째로 모으지 않는다.

        리스트로 돌려주면 20만 개짜리 원천에서 커넥터가 그 목록 때문에 죽는다.
        ftplib 이 blocking 이라 «디렉터리 한 개씩» to_thread 로 감싼다.
        """
        assert isinstance(config, FtpConfig)

        def connect() -> ftplib.FTP:
            ftp = ftplib.FTP()  # noqa: S321 — 고객이 지정한 원천이다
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
                        # 상한이 없으면 「/」 하나가 커넥터를 붙잡는다.
                        if depth + 1 < max_depth:
                            pending.append((child, depth + 1))
                        continue
                    if facts.get("type") != "file":
                        # 심볼릭 링크를 «따라가지 않는다» — NAS 에는 상위를 가리키는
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
            ftp = ftplib.FTP()  # noqa: S321 — 고객이 지정한 원천이다
            try:
                ftp.connect(config.host, config.port, timeout=timeout_seconds)
                ftp.login(config.username, secret or "")
                ftp.set_pasv(config.is_passive)
            except ftplib.all_errors:
                # connect() 는 됐는데 login() 이 실패하면 열린 소켓을 아무도
                # 안 닫는다 — 여기서 닫고 다시 던진다. probe() 가 `with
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

    async def copy_to(self, source_path: str, sink: Sink) -> None:
        """`transfercmd` 로 소켓을 얻어 청크 단위로 읽어 sink 에 쓴다.

        `recv` 와 `sink.write` 는 둘 다 blocking 이라 스레드 하나 안에서
        끝낸다 — 청크마다 스레드를 오가면 왕복이 청크 수만큼 늘어난다.
        **다 쓴 뒤(또는 중간에 실패해도) `voidresp` 로 전송 종료 응답을
        받아야 한다** — 안 받으면 서버가 보낸 226/426 응답이 소켓에 그대로
        남아, 같은 접속에서 다음 파일을 요청할 때 그 응답이 먼저 걸려 나와
        명령이 어긋난다. `sink.write` 가 디스크 부족으로 `OSError(errno=28)`
        를 내면 `collect_error_of` 가 그것을 일시적 오류(`DISK_FULL`)로
        분류하고, 워커가 같은 세션으로 다음 항목을 시도할 수 있다 — 그래서
        실패한 전송 뒤에도 세션을 다음 명령이 걸리지 않는 상태로 남긴다.
        """
        try:
            await asyncio.to_thread(self._copy_blocking, source_path, sink)
        except Exception as exc:  # noqa: BLE001 — sink.write 가 ftplib 예외가 아닌 것도 낼 수 있다
            raise CollectFailure(collect_error_of(exc), str(exc)) from exc

    def _copy_blocking(self, source_path: str, sink: Sink) -> None:
        """스레드에서 도는 부분. `recv` 도 `sink.write` 도 여기서 끝난다.

        **중간에 실패해도 `voidresp` 는 소켓을 닫은 뒤 꼭 한 번 부른다** —
        안 부르면 서버가 남긴 226/426 응답이 제어 채널에 그대로 남아 다음
        명령의 응답으로 잘못 읽힌다. `voidresp` 자신이 실패해도 원래
        예외를 덮지 않고 그대로 올린다 — 원인은 그 예외이지 제어 채널
        응답이 아니다.
        """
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
    """MLSD 는 유형·크기·수정일을 «구조화해서» 준다. LIST 파싱은 서버마다 다르다.

    **실패는 세 가지이고 셋 다 다르게 끝난다.**

    뿌리를 못 읽으면 실패다 — 고객이 「여기를 훑어라」고 지목한 곳이다.
    빈 목록을 「0개였다」로 돌려주면 경로 오타나 권한 누락이 화면에
    「그 폴더는 비었습니다」로 보인다.

    연결이 죽었으면 실패다 — 남은 전부를 못 읽었다는 뜻이다.

    살아 있는데 이 폴더 하나만 못 읽으면 건너뛴다. NAS 에서 하위 폴더 권한
    누락은 흔하고, 그것 하나로 20만 개짜리 스캔을 죽이는 것은 과하다.
    **다만 그렇게 건너뛴 스캔을 「완료」로 보고해도 되는지는 아직 안 풀렸다** —
    설계 §18 의 미정 항목이다. 여기서 조용히 정하지 않는다.

    **`mlsd` 가 말하는 `type` 을 믿는다.** 서버가 심볼릭 링크를 `dir` 로
    보고하면 우리는 따라간다 — 막을 방법이 프로토콜에 없다.
    """
    try:
        return [(name, facts) for name, facts in ftp.mlsd(path) if name not in (".", "..")]
    except ftplib.all_errors as exc:
        if is_root:
            raise ScanTargetUnreadable(f"{path} 를 읽지 못했다: {exc}") from exc
        # **「이 폴더 하나」와 「연결이 죽었다」는 다른 사건이다.**
        # 물어보지 않으면 둘이 같아 보이고, 그러면 끊긴 연결이 「그 아래는
        # 비었습니다」로 나간다 — 20만 개가 조용히 사라진다.
        if not _still_connected(ftp):
            raise ScanSourceLost(f"{path} 를 읽던 중 연결이 끊겼다: {exc}") from exc
        # **건너뛴 것을 남긴다.** 이것이 없으면 「이 스캔에 왜 그 폴더가 없나」에
        # 아무도 답할 수 없다 — 설계 §18 의 미정 항목이 여기 걸려 있었다.
        _log.warning("건너뛴다: %s (%s)", path, exc)
        return []


def _still_connected(ftp: ftplib.FTP) -> bool:
    """NOOP 은 「아무것도 하지 마라」다 — 살아 있는지만 묻는 가장 싼 질문이다."""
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
    """MLSD 의 modify 는 YYYYMMDDHHMMSS(UTC)다. 못 읽으면 **None 으로 둔다** —
    오늘로 채우면 「모른다」가 「방금 바뀌었다」가 된다.
    """
    if not raw:
        return None
    try:
        return datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def _close_quietly(ftp: ftplib.FTP) -> None:
    """**닫기는 절대 예외를 내지 않는다.** `finally` 에서 새면 이미 올라가던
    진짜 예외를 덮는다 — postgres.py 의 probe 가 한 라운드 전에 정한 것과 같다.
    """
    with contextlib.suppress(Exception):
        try:
            ftp.quit()
        except ftplib.all_errors:
            ftp.close()
