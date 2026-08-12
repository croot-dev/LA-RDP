"""`ardp-engine` — 네이티브 아티팩트의 유일한 진입점.

**하나의 바이너리, 여러 서브커맨드.** 두 개를 따로 컴파일하지 않는다.

    ardp-engine serve      REST API
    ardp-engine run        파이프라인 1회 — 워크플로우 엔진 «없이»
    ardp-engine doctor     조립 상태 (빌드 검증에 쓰인다)
    ardp-engine lineage    산출물 → 원본 역추적
    ardp-engine migrate    스키마 마이그레이션

`run` 이 존재하는 이유는 편의가 아니다. **엔진 종속을 구조적으로 불가능하게 만드는
장치이며, 동시에 오케스트레이터가 K8s Job 으로 띄우는 대상이다.**
워크플로우 자산은 이 바이너리를 «부를» 뿐 파이프라인을 직접 실행하지 않는다.
그래서 바이너리 안에 워크플로우 엔진이 들어가지 않는다.

`lineage` 는 데모용이 아니다. 「원본까지 돌아갈 수 있어?」가 제품의 주장이라면
그 주장을 **커맨드 하나로 증명할 수 있어야** 한다. 증명할 수 없는 주장은 주장이다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any

from ardp.autoconfigure import bootstrap


def _use_utf8_output() -> None:
    """**출력 인코딩을 터미널에 맡기지 않는다.**

    윈도우에서 파이썬의 stdout 은 콘솔 코드페이지(한국어 환경이면 cp949)를 따른다.
    Git Bash·mintty 는 UTF-8 을 기대하므로 한글이 깨지고, cp949 에 없는 문자
    (em-dash 같은 것)를 만나면 **출력 도중에 UnicodeEncodeError 로 죽는다.**

    사용자에게 보여 줄 내용을 만들어 놓고 «인쇄하다가» 죽는 것은 최악의 실패다.
    작업은 이미 끝났는데 결과를 못 보고, 종료 코드는 실패로 남는다.

    errors="replace" 를 같이 주는 이유: 어떤 터미널을 쓰든 «죽지는 않게» 한다.
    글자가 깨지는 것과 명령이 실패하는 것은 심각도가 다르다.
    """
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")


def _doctor(ctx) -> int:
    product = ctx.product
    print(f"profile={ctx.env.profile}  config={ctx.env.config_dir}")
    print(f"product={product.name}:{product.version}  customer={product.customer}")
    print(f"engine_digest={ctx.env.get('app.engine_digest')}")
    endpoint = ctx.env.get("observability.endpoint") or "-"
    mark = "on " if ctx.observability else "off"
    print(f"observability={mark} endpoint={endpoint}")
    for group in ("components", "stores"):
        for name, props in ctx.env.sub(group).items():
            bean = ctx.beans.get(name)
            mark = "ok " if bean is not None else "MISS"
            print(f"  {mark} {group[:4]:5s} {name:14s} {props.get('binding')}")
    return 0


def _run(ctx, step: str | None, run_id: str | None, partition: str | None) -> int:
    from ardp.core.contract import StepName
    from ardp.core.pipeline import execute, new_run_id, plan_request, run

    if step:
        # 오케스트레이터가 K8s Job 으로 부를 때의 형태. 단계 하나만 돈다.
        request = plan_request(ctx, StepName.parse(step), run_id or new_run_id(), partition)
        manifest = execute(ctx, request)
        print(
            json.dumps(
                {
                    "step": manifest.step,
                    "records": manifest.record_count,
                    "uri": manifest.artifact_uri,
                },
                ensure_ascii=False,
            )
        )
        return 0

    result = run(ctx, run_id=run_id, partition=partition)
    for manifest in result.manifests:
        print(f"  {manifest.step:18s} {manifest.record_count:6d}건  {manifest.message}")
    print(f"run_id={result.run_id}")
    print(f"datapack={result.datapack_uri}")
    return 0


def _lineage(ctx, uri: str | None, run_id: str | None, partition: str | None) -> int:
    """팩 하나를 열어 **출력에서 원본까지** 접어 보인다."""
    from ardp.core.contract import DataPackManifest, from_dict
    from ardp.core.pipeline.artifacts import ArtifactStore

    store = ArtifactStore(ctx.get("object"))
    object_store = ctx.get("object")
    if uri is None:
        manifest = store.get_manifest(run_id or "", partition, "package")
        if manifest is None:
            print("팩을 찾지 못했다 — --uri 또는 --run-id 를 준다", file=sys.stderr)
            return 1
        uri = manifest.outputs[0].uri

    document = json.loads(object_store.get_bytes(object_store.key_for(uri)).decode("utf-8"))
    pack = from_dict(DataPackManifest, document["manifest"])

    print(f"pack={pack.pack_id}  product={pack.product}:{pack.product_version}")
    print(f"classification={pack.governance.classification if pack.governance else '?'}")
    print("\n원본 (provenance)")
    for record in pack.provenance:
        print(f"  {record.source_id:34s} {record.source_hash[:19]}…  {record.producer}")
    print("\n계보 (lineage) — 출력에서 입력으로 접는다")
    for edge in pack.lineage:
        print(
            f"  {edge.step:18s} {len(edge.input_digests)}입력 → "
            f"{len(edge.output_digests)}출력  {edge.operation_id}"
        )
    print("\n실행 (execution)")
    for record in pack.execution:
        print(
            f"  {record.step:18s} v{record.operation_version}  engine={record.engine_digest}"
            f"  model={record.model_version or '-'}  prompt={record.prompt_version or '-'}"
        )
    return 0


def _serve(ctx, host: str, port: int) -> int:
    import uvicorn
    from ardp.app.api.main import create_app

    uvicorn.run(create_app(ctx), host=host, port=port)
    return 0


def _migrate(ctx) -> int:
    ctx.get("relational").init()
    ctx.get("vector").build_indexes()
    print("migrate: ok")
    return 0


def main() -> int:
    _use_utf8_output()
    return _guarded(_dispatch)


def _guarded(run: Any) -> int:
    """**`| head` 로 잘라도 트레이스백을 뱉지 않는다.**

    출력을 파이프로 자르는 것은 정상적인 사용이다. 그때 파이썬은 BrokenPipeError 를
    올리는데, 그것을 그대로 두면 «명령이 실패한 것»처럼 보인다. 실제로는 성공했다.
    """
    try:
        return run()
    except BrokenPipeError:
        # stdout 을 devnull 로 돌린다 — 인터프리터 종료 시 flush 가 한 번 더 터진다.
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except KeyboardInterrupt:
        print("중단됨", file=sys.stderr)
        return 130


def _dispatch() -> int:

    parser = argparse.ArgumentParser(prog="ardp-engine")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("doctor", help="지금 어떤 구현이 조립됐는지 한 화면")
    serve = sub.add_parser("serve", help="REST API 기동")
    serve.add_argument("--host", default="0.0.0.0")
    serve.add_argument("--port", type=int, default=8000)

    run_cmd = sub.add_parser("run", help="파이프라인 실행 (엔진 없이)")
    run_cmd.add_argument("--step", help="한 단계만 실행 — 오케스트레이터가 이 형태로 부른다")
    run_cmd.add_argument("--run-id", dest="run_id")
    run_cmd.add_argument("--partition")

    lineage = sub.add_parser("lineage", help="산출물 → 원본 역추적")
    lineage.add_argument("--uri", help="DataPack URI")
    lineage.add_argument("--run-id", dest="run_id")
    lineage.add_argument("--partition")

    sub.add_parser("migrate", help="스키마 마이그레이션")

    args = parser.parse_args()
    ctx = bootstrap()

    if args.cmd == "doctor":
        return _doctor(ctx)
    if args.cmd == "run":
        return _run(ctx, args.step, args.run_id, args.partition)
    if args.cmd == "lineage":
        return _lineage(ctx, args.uri, args.run_id, args.partition)
    if args.cmd == "serve":
        return _serve(ctx, args.host, args.port)
    if args.cmd == "migrate":
        return _migrate(ctx)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
