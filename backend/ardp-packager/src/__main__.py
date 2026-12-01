"""`python -m src` 진입점. `doctor` · `demo` · `serve`를 제공한다.

`doctor`는 DB · 오케스트레이터 테이블 · S3 멀티파트에 하나씩 접속해 본다.
`demo`는 DB와 S3 없이 샘플 run으로 팩을 만들어 파일 목록을 보여준다.
"""

from __future__ import annotations

import io
import json
import tarfile
from collections.abc import Iterator
from datetime import UTC, datetime
from urllib.parse import urlparse

from pydantic import ValidationError

from .bundling.contents import JobRow, RunRow
from .bundling.workflow import Target, seal
from .console import line, run
from .db import Database
from .settings import PackagerSettings
from .storage import MemoryStorage, S3Storage

_DEMO_JOB = 81
_DEMO_RUN = "7c1e9a02-0000-4000-8000-000000000000"
_DEMO_AT = datetime(2026, 10, 13, 1, 0, tzinfo=UTC)


def doctor() -> int:
    try:
        settings = PackagerSettings()
    except ValidationError as exc:
        line("설정", f"루트 .env 를 확인한다: {exc.error_count()}개 오류", False)
        return 1

    ok = True
    dsn = urlparse(settings.pg_dsn)
    where = f"{dsn.hostname}:{dsn.port}{dsn.path}"
    try:
        missing = Database(settings.pg_dsn).missing_columns()
    except Exception as exc:  # noqa: BLE001  무엇이 안 되는지 항목별로 보여준다
        line("DB 접속", f"{where}  {type(exc).__name__}: {exc}", False)
        ok = False
    else:
        line("DB 접속", where, True)
        line(
            "오케스트레이터 테이블·컬럼",
            "누락: " + ", ".join(missing) if missing else "전부 있음",
            not missing,
        )
        ok = ok and not missing

    store = S3Storage(
        endpoint=settings.s3_endpoint,
        access_key=settings.s3_access_key,
        secret_key=settings.s3_secret_key,
        region=settings.s3_region,
    )
    probe = f"s3://{settings.s3_bucket}/_doctor/ardp-packager"
    try:
        store.abort_multipart(probe, store.start_multipart(probe))
    except Exception as exc:  # noqa: BLE001
        line("S3 멀티파트", f"{settings.s3_endpoint}  {type(exc).__name__}: {exc}", False)
        ok = False
    else:
        line("S3 멀티파트", f"{settings.s3_endpoint} 버킷 {settings.s3_bucket}", True)

    print("  설 수 있다" if ok else "  설 수 없다")
    return 0 if ok else 1


def _demo_row(
    run_id: str, component: str, module: str, folder: str, parents: tuple[str, ...]
) -> RunRow:
    return RunRow(
        run_id=run_id,
        component_nm=component,
        module_nm=module,
        status="COMPLETED",
        attempt_seq=1,
        input_uri="/upload/report.pdf",
        output_uri=f"s3://ardp/job/{_DEMO_JOB}/{folder}/{run_id}/result.json",
        component_version="demo",
        status_msg=None,
        requested_at=_DEMO_AT,
        completed_at=_DEMO_AT,
        parent_run_ids=parents,
        doc_id="raw-demo",
    )


class _DemoSource:
    rows = (
        _demo_row("raw-demo", "ardp-connector", "main", "1", ()),
        _demo_row("ext-demo", "ardp-extractor", "main", "2", ("raw-demo",)),
        _demo_row(
            "sem-demo", "ardp-domain-context-semantic", "semantic_analysis", "3", ("ext-demo",)
        ),
    )

    def job(self, job_id: int) -> JobRow:
        return JobRow("demo 보고서", {}, _DEMO_AT)

    def runs(self, job_id: int) -> Iterator[RunRow]:
        yield from self.rows

    def first_requested_at(self, run_id: str) -> datetime | None:
        return _DEMO_AT


def demo() -> int:
    store = MemoryStorage()
    for row in _DemoSource.rows:
        store.put(row.output_uri or "", f"{row.run_id} 산출물".encode())
    target = Target.of(f"s3://ardp/job/{_DEMO_JOB}/7/{_DEMO_RUN}/")
    sealed = seal(target, _DemoSource(), store, version="demo", clock=lambda: _DEMO_AT)

    with tarfile.open(fileobj=io.BytesIO(store.objects[sealed.tar_uri]), mode="r:gz") as tar:
        names = tar.getnames()
        manifest = json.load(tar.extractfile(f"{sealed.root}/manifest.json"))
    print(f"  팩          {sealed.tar_uri}")
    print(f"  문서        {sealed.documents}건, run {sealed.runs}개")
    print("  tar 안 파일:")
    for name in names:
        print(f"    {name[len(sealed.root) + 1 :]}")
    print("  components:")
    for key, value in manifest["components"].items():
        print(f"    {key:12} {value}")
    return 0


def serve() -> int:
    """HTTP 서비스 기동 (`ARDP_PACKAGER_PORT`, 기본 8104)."""
    from .service import main

    main()
    return 0


if __name__ == "__main__":
    raise SystemExit(run("ardp-packager", {"doctor": doctor, "demo": demo, "serve": serve}))
