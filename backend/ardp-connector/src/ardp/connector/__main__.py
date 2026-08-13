"""DataConnector 의 진입점 — **컴포지션 루트.**

조립은 «여기서만» 한다. `service` 는 포트만 알고, 어댑터는 자기 일만 안다.
둘을 이어 붙이는 곳이 하나여야 「이 환경에서 무엇이 꽂혔나」를 한 파일에서 읽는다.

    python -m ardp.connector serve     컴포넌트 API 기동
    python -m ardp.connector doctor    설 수 있는지 확인하고 끝

── `doctor` 가 있는 이유 ───────────────────────────────────────────
「import 된다」와 「뜬다」는 다른 문장이다. 계약 테스트는 앞엣것까지만 본다.
설정을 읽고 Postgres·오브젝트 스토리지에 «실제로» 닿는지는 컨테이너 안에서
한 번 돌려 봐야 알 수 있고, 그것을 배포 «전에» 하려면 명령이 필요하다.

    docker run … doctor    → 나가는 코드가 0 이면 이 컴포넌트는 설 수 있다
"""

from __future__ import annotations

from ardp.connector.adapters.filesystem import FilesystemScanner
from ardp.connector.adapters.postgres import PostgresSpecStore
from ardp.connector.adapters.seaweed import S3ObjectStore
from ardp.connector.api import create_app
from ardp.connector.domain import Connection
from ardp.connector.pipeline import build_context, run_step
from ardp.connector.service import DataConnectorService
from ardp.connector.settings import ConnectorSettings, DatabaseSettings, S3Settings
from ardp.core.cli import line, run
from ardp.core.contract import StepManifest, StepRequest, from_dict, to_dict


def build_service(objects: S3ObjectStore | None = None) -> DataConnectorService:
    """포트 셋에 어댑터 셋을 꽂는다. **이 함수가 조립의 전부다.**"""
    store = PostgresSpecStore(DatabaseSettings().pg_dsn)
    store.ensure_schema()
    return DataConnectorService(
        store=store,
        scanner=FilesystemScanner(ConnectorSettings()),
        objects=objects or S3ObjectStore(S3Settings()),
    )


def build_step_runner(service: DataConnectorService, objects: S3ObjectStore):
    """디스패처가 보낸 `StepRequest` 를 실행하는 클로저.

    계약 ↔ JSON 변환을 «여기 한 곳»에서 한다. 라우트가 그것을 알면 API 모듈이
    파이프라인 계약을 알게 되고, 인바운드 어댑터가 두께를 갖기 시작한다.
    """
    context = build_context(service, objects)

    def dispatch(payload: dict) -> dict:
        manifest: StepManifest = run_step(context, from_dict(StepRequest, payload))
        return to_dict(manifest)

    return dispatch


def doctor() -> int:
    """의존하는 것들에 하나씩 닿아 본다. **어느 것이 안 되는지 말한다.**

    「연결 실패」 하나로 끝내지 않는 이유: 셋 중 무엇이 문제인지 모르면
    설정을 세 번 고쳐 보게 된다.
    """
    ok = True

    roots = ConnectorSettings().allowed_roots()
    line(
        "허용 루트",
        ", ".join(roots) or "없음 — ARDP_CONNECTOR_ALLOWED_ROOTS 가 비었다",
        bool(roots),
    )
    ok = ok and bool(roots)

    try:
        store = PostgresSpecStore(DatabaseSettings().pg_dsn)
        store.ensure_schema()
        store.close()
        line("Postgres", "스키마 준비됨", True)
    except Exception as exc:  # noqa: BLE001 — 무엇이든 «못 닿았다»로 보고한다
        line("Postgres", f"{type(exc).__name__}: {exc}", False)
        ok = False

    try:
        objects = S3ObjectStore(S3Settings())
        objects.ensure_bucket()
        line("오브젝트 스토리지", objects.uri_for(""), True)
    except Exception as exc:  # noqa: BLE001
        line("오브젝트 스토리지", f"{type(exc).__name__}: {exc}", False)
        ok = False

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def serve() -> int:
    import uvicorn

    objects = S3ObjectStore(S3Settings())
    objects.ensure_bucket()
    service = build_service(objects)
    app = create_app(service, step_runner=build_step_runner(service, objects))

    settings = ConnectorSettings()
    uvicorn.run(app, host="0.0.0.0", port=settings.connector_port)  # noqa: S104
    return 0


def demo() -> int:
    """허용 루트를 «실제로» 훑어 보여준다. 스캐너가 도는지 눈으로 확인하는 자리."""
    settings = ConnectorSettings()
    roots = settings.allowed_roots()
    if not roots:
        print("  허용 루트가 없다 — ARDP_CONNECTOR_ALLOWED_ROOTS 를 설정한다")
        return 1

    scanner = FilesystemScanner(settings)
    connection = Connection(id="_demo", name="demo", root_path=roots[0])
    check = scanner.check(connection)
    print(f"  원천  {roots[0]}  ({'닿는다' if check.ok else check.message})")
    if not check.ok:
        return 1

    unreadable: list[str] = []
    total = 0
    for scanned in scanner.scan(connection, unreadable=unreadable):
        total += scanned.size_bytes
        print(f"    {scanned.path:52} {scanned.size_bytes:>10,} B  {scanned.ext or '-'}")
    print(f"  ─ {total:,} B · 읽지 못한 항목 {len(unreadable)}건")
    return 0


def main(argv: list[str] | None = None) -> int:
    return run("ardp-connector", {"serve": serve, "doctor": doctor, "demo": demo}, argv)


if __name__ == "__main__":
    raise SystemExit(main())
