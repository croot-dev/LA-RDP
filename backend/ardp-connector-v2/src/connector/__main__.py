"""손으로 불러 볼 자리.

python -m connector migrate    스키마를 적용하고 끝낸다
python -m connector doctor     의존하는 것에 하나씩 연결해 본다
python -m connector demo       대표 동작을 한 번 보여준다
python -m connector serve      서비스를 띄운다
"""

from __future__ import annotations

import asyncio
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import gettempdir
from urllib.parse import unquote, urlparse
from uuid import uuid4

from botocore.exceptions import ConnectionError as BotoConnectionError
from botocore.exceptions import ReadTimeoutError
from pydantic import ValidationError

from connector.config import Settings, get_settings
from connector.db import create_pool
from connector.domain import CollectRun
from connector.drivers.postgres import PostgresConfig
from connector.drivers.registry import get_driver
from connector.migrate import apply_all
from connector.repositories.health import job_connection_table_exists, ping
from connector.services.collect import transfer_one
from connector.storage import ObjectStore

#: doctor 한 줄의 상태다. 셋을 서로 다른 말로 표시하는 것이 이 명령의 전부다.
#: 연결 실패라는 한 줄로 끝내면 무엇이 문제인지 몰라 설정을 세 번 고치게 된다.
#: **미설정은 실패가 아니다.** 그 기능만 안 도는 것이고, 형제가 없어도 혼자
#: 뜬다는 것이 이 저장소의 대전제다 (설계문서 0002 4장).
_OK = "정상"
_MISSING = "미설정"
_FAILED = "실패"


@dataclass(frozen=True, slots=True)
class _Check:
    """doctor 출력 한 줄. **항목마다 따로 만든다.**"""

    name: str
    state: str
    detail: str

    def line(self) -> str:
        return f"  [{self.state}] {self.name}: {self.detail}"


async def _migrate() -> int:
    settings = get_settings()
    pool = await create_pool(settings)
    try:
        applied = await apply_all(pool)
    finally:
        await pool.close()

    if not applied:
        print("  이미 최신입니다. 적용할 마이그레이션이 없습니다.")
    for name in applied:
        print(f"  적용  {name}")
    return 0


# ── doctor ──────────────────────────────────────────────────────────
def _where(dsn: str) -> str:
    """비밀번호를 지운 접속 대상.

    doctor 출력은 그대로 붙여넣어 공유되는 자리다. 원문을 찍으면 비밀번호가
    같이 나간다.
    """
    parsed = urlparse(dsn)
    host = parsed.hostname or "?"
    port = f":{parsed.port}" if parsed.port else ""
    return f"{host}{port}{parsed.path}"


async def _check_database(settings: Settings) -> _Check:
    """우리 DB. migrate 도 serve 도 이것부터 필요하다."""
    name = "데이터베이스"
    where = _where(settings.pg_dsn)
    try:
        pool = await create_pool(settings)
    except Exception as exc:  # noqa: BLE001 (어떤 예외든 연결 실패로 본다)
        return _Check(name, _FAILED, f"{where} 에 연결하지 못했다. {type(exc).__name__}: {exc}")
    try:
        await ping(pool)
    except Exception as exc:  # noqa: BLE001
        return _Check(name, _FAILED, f"{where} 가 응답하지 않는다. {type(exc).__name__}: {exc}")
    finally:
        await pool.close()
    return _Check(name, _OK, where)


async def _check_storage(settings: Settings) -> _Check:
    """오브젝트 스토리지. **못 닿은 것과 닿았는데 거절당한 것을 가른다.**

    둘을 한 줄로 합치면 엔드포인트를 고쳐야 하는지 자격증명을 고쳐야 하는지
    모른 채 양쪽을 번갈아 고치게 된다. `services/collect.py` 의
    `_of_upload_exception` 이 재시도 여부를 가르는 기준과 같은 자리다.
    """
    name = "오브젝트 스토리지"
    store = ObjectStore(settings)
    if not store.is_configured():
        return _Check(
            name, _MISSING, "수집 API 가 503 을 냅니다. 커넥션 관리와 스캔은 그대로입니다"
        )
    if not settings.s3_filer_url:
        # 엔드포인트만 있고 filer 주소가 없으면 오케스트레이터가 준 HTTP 주소를
        # 해석할 수 없다. 접수가 503 이다.
        return _Check(name, _MISSING, "ARDP_S3_FILER_URL 이 비어 있어 수집 API 가 503 을 냅니다")

    endpoint = settings.s3_endpoint
    try:
        buckets = await store.list_buckets()
    # `except` 절은 튜플만 받는다. `X | Y` 는 isinstance 와 타입 표기의 문법이라
    # 여기 쓰면 TypeError 가 발생한다. `services/collect.py` 쪽은 isinstance 라 그 형태다.
    except (BotoConnectionError, ReadTimeoutError) as exc:
        # **`ReadTimeoutError` 는 `ConnectionError` 의 하위 클래스가 아니다.**
        # (`botocore/exceptions.py` 에서 `HTTPClientError` 쪽이다). 이름만 보고
        # 앞엣것에 들어 있다고 믿으면 스토리지가 느릴 때 아래 갈래로 떨어져
        # 자격증명을 확인하라고 표시한다. 운영자를 엉뚱한 곳으로 보내게 된다.
        # `services/collect.py` 의 `_of_upload_exception` 이 잡는 둘과 같다.
        return _Check(name, _FAILED, f"{endpoint} 에 연결하지 못했다. {type(exc).__name__}: {exc}")
    except Exception as exc:  # noqa: BLE001 (연결은 됐고 거절당했다)
        return _Check(
            name,
            _FAILED,
            f"{endpoint} 가 거절했다. 자격증명과 권한을 확인한다: {type(exc).__name__}: {exc}",
        )
    if settings.s3_bucket not in buckets:
        # 버킷이 없으면 전송이 전부 storage_failed 로 끝나고 그것은 되돌릴 수 없다.
        return _Check(
            name,
            _FAILED,
            f"{endpoint} 에 버킷 {settings.s3_bucket!r} 이 없다 (있는 것: {buckets})",
        )
    return _Check(name, _OK, f"{endpoint}, 버킷 {settings.s3_bucket}, 전체 {len(buckets)}개")


async def _check_job_connection_table(settings: Settings) -> _Check:
    """오케스트레이터의 접속 정보 사본 표. 같은 DB 의 `ardp.job_connection` 이다.

    없으면 오케스트레이터 migrate 가 안 돈 것이고, 수집 접수가 전부 503 이 된다.
    배포 전에 여기서 잡는다.
    """
    name = "오케스트레이터 job_connection"
    try:
        pool = await create_pool(settings)
    except Exception as exc:  # noqa: BLE001 (데이터베이스 항목이 이미 같은 실패를 표시한다)
        return _Check(name, _FAILED, f"DB 에 연결하지 못했다. {type(exc).__name__}: {exc}")
    try:
        found = await job_connection_table_exists(pool)
    finally:
        await pool.close()
    if not found:
        return _Check(
            name,
            _MISSING,
            "ardp.job_connection 이 없다. 오케스트레이터 migrate 가 돌기 전까지 "
            "수집 접수는 503 이다",
        )
    return _Check(name, _OK, "ardp.job_connection 을 읽을 수 있다")


def _check_temp_dir(settings: Settings) -> _Check:
    """전송 중인 파일이 놓이는 곳. **쓸 수 있는지와 남은 공간을 둘 다 본다.**

    여기가 틀리면 `tmp.open("wb")` 가 맨 `OSError` 를 내고, 그 오류는
    `UNKNOWN` 으로 분류된다. **`UNKNOWN` 은 재시도 대상이 아니다.** 우리 쪽
    설정 실수 하나로 고객 항목 10만 건이 회복 불가로 죽는다. 그것을 미리
    잡는 장치가 여기뿐이다.
    """
    name = "임시 디렉터리"
    configured = bool(settings.collect_temp_dir)
    path = Path(settings.collect_temp_dir) if configured else Path(gettempdir())
    source = "CONNECTOR_COLLECT_TEMP_DIR" if configured else "시스템 임시 디렉터리"

    probe = path / f"connector-doctor-{uuid4().hex}.tmp"
    try:
        probe.write_bytes(b"ok")
        probe.unlink()
    except OSError as exc:
        return _Check(name, _FAILED, f"{path} 에 쓸 수 없다 ({source}): {exc}")

    free_gb = shutil.disk_usage(path).free / 1024**3
    transfers = settings.collect_max_concurrent_transfers
    return _Check(
        name,
        _OK,
        f"{path} ({source}), 남은 공간 {free_gb:.1f}GB, "
        f"동시 전송 {transfers}개 × 가장 큰 파일 크기가 필요하다",
    )


async def _doctor() -> int:
    print("ardp-connector-v2 doctor")
    try:
        settings = get_settings()
    except ValidationError as exc:
        print(_Check("설정", _FAILED, f".env 를 읽지 못했다: {exc}").line())
        return 1

    checks = [
        _Check(
            "설정",
            _OK,
            f"루트 .env 와 이 폴더 .env, 포트 {settings.port}, 로그 {settings.log_level}",
        ),
        await _check_database(settings),
        await _check_storage(settings),
        await _check_job_connection_table(settings),
        _check_temp_dir(settings),
    ]
    for check in checks:
        print(check.line())

    failed = [check for check in checks if check.state == _FAILED]
    if failed:
        print(f"\n  {len(failed)}개 항목이 실패했다: {', '.join(c.name for c in failed)}")
        return 1
    print("\n  전부 통과했다. 미설정은 실패가 아니다. 그 기능만 동작하지 않는다.")
    return 0


# ── demo ────────────────────────────────────────────────────────────
def _self_as_source(settings: Settings) -> tuple[PostgresConfig, str | None]:
    """**우리 DB 를 원천으로 삼는다.**

    demo 는 밖에서 준비할 것이 없어야 한다. 고객 FTP 를 요구하면 아무도 못
    돌리고, 못 돌리는 demo 는 없는 것과 같다. 우리 DB 는 doctor 가 이미
    닿는 것을 확인한 자리라 여기서 실패하면 원인이 분명하다.
    """
    parsed = urlparse(settings.pg_dsn)
    config = PostgresConfig(
        host=parsed.hostname or "127.0.0.1",
        port=parsed.port or 5432,
        database=parsed.path.lstrip("/") or "postgres",
        username=unquote(parsed.username or ""),
        # 로컬 컨테이너와 개발서버 둘 다 SSL 을 안 쓴다. demo 가 붙는 곳은
        # 우리가 아는 그 DB 하나뿐이라 여기서 정한다.
        is_ssl=False,
    )
    return config, unquote(parsed.password) if parsed.password else None


async def _demo_transfer(
    settings: Settings, config: PostgresConfig, secret: str | None, source_path: str
) -> None:
    """항목 하나를 실제로 옮긴다. 눈으로 보고 맞다·틀리다를 말할 수 있게."""
    store = ObjectStore(settings)
    buckets = await store.list_buckets()
    if settings.s3_bucket not in buckets:
        print(f"  버킷 {settings.s3_bucket!r} 이 없다. 만들고 다시 실행한다")
        return

    driver = get_driver("postgres")
    # 오케스트레이터가 주는 것과 같은 모양의 프리픽스다. 파일 이름은 드라이버가 정한다.
    run = CollectRun(
        run_id=str(uuid4()),
        job_connection_id=0,
        source_path=source_path,
        output_prefix=f"s3://{settings.s3_bucket}/demo/{uuid4()}/",
        retry_count=0,
    )
    output_uri = run.output_prefix + driver.output_name(source_path)
    temp_dir = Path(settings.collect_temp_dir) if settings.collect_temp_dir else Path(gettempdir())
    async with driver.open_session(
        config, secret, timeout_seconds=settings.source_timeout_seconds
    ) as session:
        size_bytes, source_hash = await transfer_one(
            session, store, run, output_uri=output_uri, temp_dir=temp_dir
        )
    print(f"  옮겼다  {output_uri}")
    print(f"          {size_bytes}바이트 · {source_hash}")


async def _demo() -> int:
    """대표 동작을 한 번 실행한다. 연결 테스트, 목록 조회, 수집 한 건이다."""
    print("ardp-connector-v2 demo: 우리 DB 를 원천으로 삼아 한 바퀴 실행한다")
    settings = get_settings()
    config, secret = _self_as_source(settings)
    driver = get_driver("postgres")

    probe = await driver.probe(
        config, secret, path="ardp", timeout_seconds=settings.source_timeout_seconds
    )
    print(f"\n1) 연결 테스트  connected={probe.connected} code={probe.code}")
    print(f"   {probe.detail}")
    if not probe.connected:
        print("\n  원천에 못 붙었다. `python -m connector doctor` 를 먼저 본다")
        return 1

    print("\n2) 목록 (ardp 스키마)")
    items = []
    async for item in driver.walk(
        config, secret, path="ardp", max_depth=1, timeout_seconds=settings.source_timeout_seconds
    ):
        items.append(item)
        if len(items) <= 5:
            print(f"   {item.source_path}  {item.item_type}  {item.size_bytes}바이트")
    print(f"   ... 모두 {len(items)}개")

    print("\n3) 수집 한 건")
    if not ObjectStore(settings).is_configured():
        print("  ARDP_S3_ENDPOINT 가 비어 있어 건너뛴다. 옮길 곳이 없다")
        return 0
    # **아무 테이블이나 고르지 않는다.** `ardp.connections` 에는 고객 자격증명이
    # 평문으로 들어 있고(설계문서 0001 8장), demo 한 번이 그것을 오브젝트
    # 스토리지로 내보내면 되돌릴 수 없다. `schema_migrations` 는 우리가 만든
    # 마이그레이션 파일 이름만 담는다.
    target = next((item for item in items if item.name == "schema_migrations"), None)
    if target is None:
        print("  ardp.schema_migrations 가 없다. `python -m connector migrate` 를 먼저 실행한다")
        return 0
    await _demo_transfer(settings, config, secret, target.source_path)
    return 0


def _serve() -> int:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "connector.api.app:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 (컨테이너 안이다)
        port=settings.port,
        log_level=settings.log_level.lower(),
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows 콘솔은 기본이 cp949 라 한국어 출력이 깨진다.
    # 컨테이너(UTF-8)에서는 아무 일도 안 일어난다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:] if argv is None else argv
    command = args[0] if args else ""

    if command == "migrate":
        return asyncio.run(_migrate())
    if command == "doctor":
        return asyncio.run(_doctor())
    if command == "demo":
        return asyncio.run(_demo())
    if command == "serve":
        return _serve()

    print("사용법: python -m connector {migrate|doctor|demo|serve}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
