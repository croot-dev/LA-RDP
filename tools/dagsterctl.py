#!/usr/bin/env python3
"""`dagsterctl` — Dagster 를 **GraphQL 하나로** 조작한다.

    python tools/dagsterctl.py ls                # 로케이션 · 잡 · 센서 · 스케줄
    python tools/dagsterctl.py run ingest        # 잡 실행 → runId
    python tools/dagsterctl.py runs --limit 20   # 최근 런
    python tools/dagsterctl.py status <runId>    # 런 하나
    python tools/dagsterctl.py cancel <runId>
    python tools/dagsterctl.py sensor on  poll_sensor
    python tools/dagsterctl.py sensor off poll_sensor
    python tools/dagsterctl.py probe             # 이 서버의 뮤테이션 인자 이름
    python tools/dagsterctl.py raw query.graphql # 임의 쿼리

── 왜 `backend/` 밖에 있는가 ───────────────────────────────────────
규칙 3 은 「엔진을 아는 곳은 배선뿐」이고, `tests/architecture/test_03` 은
`backend/` 안에서 `dagster*` import 를 찾는다. **조작면은 엔진을 안다** —
그래서 백엔드 «밖»에 둔다. 여기가 `ardp-app-api` 로 들어가는 순간 규칙 3 은
문장으로만 남는다 (화면이 Job 을 만들고 보는 길은 `/jobs/definitions/*` 이지
Dagster 의 GraphQL 이 아니다).

── 왜 `dagster_graphql` 클라이언트를 안 쓰는가 ─────────────────────
표준 라이브러리만 쓴다. 운영 손잡이가 특정 파이썬 환경(어느 venv 에 dagster 가
깔렸는가)에 묶이면, 정작 급할 때 「그 환경이 아니라 못 부른다」가 된다.
HTTP 한 번이면 되는 일이다.

── 스키마는 Dagster 버전에 묶인다 ──────────────────────────────────
`stopSensor` 처럼 버전에 따라 인자가 달라지는 것이 있다. 그래서 이 파일이
**introspection 으로 실제 인자를 확인하고 맞춘다** (`probe` 가 그것을 보여준다).
버전이 올라 깨져도 고칠 곳은 이 파일 하나다.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

#: 설정의 소스는 루트 `.env` 하나다 (규칙 2). 여기서는 이미 export 된 값만 읽고,
#: 없으면 `--url` 을 요구한다 — 주소를 코드에 박으면 그것이 두 번째 정본이 된다.
DEFAULT_URL = os.environ.get("ARDP_ORCHESTRATOR_URL", "http://localhost:3070").rstrip("/")

TIMEOUT_S = 15.0


class GraphQLError(RuntimeError):
    """서버가 `errors` 를 돌려줬거나 payload 가 실패 타입이다."""


# ── 전송 ─────────────────────────────────────────────────────────────


def call(url: str, query: str, variables: dict | None = None) -> dict:
    """POST /graphql 한 번. **에러를 삼키지 않는다.**"""
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    request = urllib.request.Request(
        f"{url}/graphql",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:
            payload = json.loads(response.read())
    except urllib.error.URLError as exc:
        #: 「지금 없다」와 「있는데 깨졌다」는 다른 사건이다 (ADR 0011).
        raise GraphQLError(
            f"{url}/graphql 에 닿지 못했다 — {exc}. `make ui` 가 떠 있는가?"
        ) from exc

    if payload.get("errors"):
        raise GraphQLError(json.dumps(payload["errors"], ensure_ascii=False, indent=2))
    return payload["data"]


def unwrap(node: dict, expected: str) -> dict:
    """Dagster 의 union 응답을 «성공만» 통과시킨다.

    `__typename` 을 확인하지 않으면 `PythonError` 가 빈 결과처럼 보인다 —
    「아무것도 없다」와 「물어보다 깨졌다」가 섞이는 자리다.
    """
    kind = node.get("__typename")
    if kind != expected:
        raise GraphQLError(
            f"{expected} 가 아니라 {kind} 를 받았다:\n"
            + json.dumps(node, ensure_ascii=False, indent=2)
        )
    return node


# ── 조회 ─────────────────────────────────────────────────────────────

REPOSITORIES = """
query {
  repositoriesOrError {
    __typename
    ... on RepositoryConnection {
      nodes {
        name
        location { name }
        jobs { name }
        sensors { name id sensorState { id selectorId status } }
        schedules { name id scheduleState { id selectorId status } }
      }
    }
    ... on PythonError { message stack }
  }
}
"""


def repositories(url: str) -> list[dict]:
    data = call(url, REPOSITORIES)
    return unwrap(data["repositoriesOrError"], "RepositoryConnection")["nodes"]


def locate(url: str, job_name: str) -> dict:
    """잡 이름 → selector. **어느 로케이션인지 사람이 외우지 않는다.**"""
    for repo in repositories(url):
        if any(job["name"] == job_name for job in repo["jobs"]):
            return {
                "repositoryLocationName": repo["location"]["name"],
                "repositoryName": repo["name"],
                "jobName": job_name,
            }
    known = sorted(j["name"] for repo in repositories(url) for j in repo["jobs"])
    raise SystemExit(f"그런 잡이 없다: {job_name!r} — 있는 것: {known or '(없음)'}")


def find_sensor(url: str, name: str) -> tuple[dict, dict]:
    for repo in repositories(url):
        for sensor in repo["sensors"]:
            if sensor["name"] == name:
                selector = {
                    "repositoryLocationName": repo["location"]["name"],
                    "repositoryName": repo["name"],
                    "sensorName": name,
                }
                return selector, sensor
    raise SystemExit(f"그런 센서가 없다: {name!r}")


# ── 명령 ─────────────────────────────────────────────────────────────


def cmd_ls(url: str, _: argparse.Namespace) -> int:
    nodes = repositories(url)
    if not nodes:
        print("  로케이션이 없다 — 코드가 로드되지 않았다")
        return 1
    for repo in nodes:
        print(f"  {repo['location']['name']} · {repo['name']}")
        print(f"    잡     {', '.join(j['name'] for j in repo['jobs']) or '(없음)'}")
        sensors = [f"{s['name']}[{s['sensorState']['status']}]" for s in repo["sensors"]]
        print(f"    센서   {', '.join(sensors) or '(없음)'}")
        schedules = [f"{s['name']}[{s['scheduleState']['status']}]" for s in repo["schedules"]]
        print(f"    스케줄 {', '.join(schedules) or '(없음)'}")
    #: **빈 목록은 실패가 아니라 사실이다.** 지금 `definitions.py` 는 배선이
    #: 비어 있고(drift O-1), 그것이 정상 상태다.
    return 0


LAUNCH = """
mutation($params: ExecutionParams!) {
  launchRun(executionParams: $params) {
    __typename
    ... on LaunchRunSuccess { run { runId status jobName } }
    ... on RunConfigValidationInvalid { errors { message } }
    ... on PythonError { message stack }
  }
}
"""


def cmd_run(url: str, args: argparse.Namespace) -> int:
    params = {
        "selector": locate(url, args.job),
        "mode": "default",
        "runConfigData": json.loads(args.config) if args.config else {},
        "executionMetadata": {"tags": [{"key": "dagster/launched_by", "value": "dagsterctl"}]},
    }
    run = unwrap(call(url, LAUNCH, {"params": params})["launchRun"], "LaunchRunSuccess")["run"]
    print(f"  {run['jobName']}  {run['runId']}  {run['status']}")
    print(f"  UI  {url}/runs/{run['runId']}")
    return 0


RUNS = """
query($limit: Int!) {
  runsOrError(limit: $limit) {
    __typename
    ... on Runs { results { runId status jobName startTime endTime } }
    ... on PythonError { message stack }
  }
}
"""


def cmd_runs(url: str, args: argparse.Namespace) -> int:
    runs = unwrap(call(url, RUNS, {"limit": args.limit})["runsOrError"], "Runs")["results"]
    if not runs:
        print("  런이 없다")
        return 0
    for run in runs:
        print(f"  {run['status']:<10} {run['jobName']:<20} {run['runId']}")
    return 0


RUN = """
query($runId: ID!) {
  runOrError(runId: $runId) {
    __typename
    ... on Run {
      runId status jobName startTime endTime
      stats { __typename ... on RunStatsSnapshot { stepsSucceeded stepsFailed } }
      eventConnection(limit: 20) {
        events {
          __typename
          ... on MessageEvent { message level timestamp }
        }
      }
    }
    ... on RunNotFoundError { message }
    ... on PythonError { message stack }
  }
}
"""


def cmd_status(url: str, args: argparse.Namespace) -> int:
    run = unwrap(call(url, RUN, {"runId": args.run_id})["runOrError"], "Run")
    print(f"  {run['jobName']}  {run['status']}")
    for event in run["eventConnection"]["events"]:
        message = event.get("message")
        if message:
            print(f"    {event.get('level', ''):<8} {message}")
    return 0


TERMINATE = """
mutation($runId: String!) {
  terminateRun(runId: $runId) {
    __typename
    ... on TerminateRunSuccess { run { runId status } }
    ... on TerminateRunFailure { message }
    ... on RunNotFoundError { message }
    ... on PythonError { message stack }
  }
}
"""


def cmd_cancel(url: str, args: argparse.Namespace) -> int:
    run = unwrap(
        call(url, TERMINATE, {"runId": args.run_id})["terminateRun"], "TerminateRunSuccess"
    )
    print(f"  {run['run']['runId']}  {run['run']['status']}")
    return 0


START_SENSOR = """
mutation($selector: SensorSelector!) {
  startSensor(sensorSelector: $selector) {
    __typename
    ... on Sensor { name sensorState { status } }
    ... on SensorNotFoundError { message }
    ... on UnauthorizedError { message }
    ... on PythonError { message stack }
  }
}
"""


def cmd_sensor(url: str, args: argparse.Namespace) -> int:
    selector, sensor = find_sensor(url, args.name)
    if args.action == "on":
        result = unwrap(call(url, START_SENSOR, {"selector": selector})["startSensor"], "Sensor")
        print(f"  {result['name']}  {result['sensorState']['status']}")
        return 0
    return _stop_sensor(url, selector, sensor)


def _stop_sensor(url: str, selector: dict, sensor: dict) -> int:
    """`stopSensor` 는 **버전마다 인자가 다르다.** 실제 스키마를 보고 맞춘다.

    1.9 대에는 `jobOriginId` · `jobSelectorId` 를 받고, 최신 대에서는
    `sensorSelector` 를 받는다. 어느 쪽인지 introspection 으로 확인한다 —
    추측해서 한쪽만 적어 두면 업그레이드 날 조용히 깨진다.
    """
    argnames = mutation_args(url, "stopSensor")
    if "sensorSelector" in argnames:
        query = """
mutation($selector: SensorSelector!) {
  stopSensor(sensorSelector: $selector) {
    __typename
    ... on StopSensorMutationResult { sensorState { status } }
    ... on PythonError { message stack }
  }
}
"""
        variables: dict = {"selector": selector}
    else:
        query = """
mutation($originId: String!, $selectorId: String!) {
  stopSensor(jobOriginId: $originId, jobSelectorId: $selectorId) {
    __typename
    ... on StopSensorMutationResult { sensorState { status } }
    ... on PythonError { message stack }
  }
}
"""
        variables = {
            "originId": sensor["sensorState"]["id"],
            "selectorId": sensor["sensorState"]["selectorId"],
        }
    result = unwrap(call(url, query, variables)["stopSensor"], "StopSensorMutationResult")
    print(f"  {selector['sensorName']}  {result['sensorState']['status']}")
    return 0


# ── introspection ────────────────────────────────────────────────────

MUTATION_FIELDS = """
query {
  __schema {
    mutationType { fields { name args { name type { name kind } } } }
  }
}
"""


def mutation_args(url: str, field: str) -> set[str]:
    fields = call(url, MUTATION_FIELDS)["__schema"]["mutationType"]["fields"]
    for entry in fields:
        if entry["name"] == field:
            return {arg["name"] for arg in entry["args"]}
    raise SystemExit(f"이 서버에 {field} 뮤테이션이 없다 — Dagster 버전을 확인한다")


def cmd_probe(url: str, _: argparse.Namespace) -> int:
    """**이 서버가 실제로 무엇을 받는가.** 문서가 아니라 서버에 묻는다."""
    fields = call(url, MUTATION_FIELDS)["__schema"]["mutationType"]["fields"]
    watched = {"launchRun", "startSensor", "stopSensor", "terminateRun", "deletePipelineRun"}
    for entry in sorted(fields, key=lambda f: f["name"]):
        if entry["name"] in watched:
            print(f"  {entry['name']}({', '.join(a['name'] for a in entry['args'])})")
    return 0


def cmd_raw(url: str, args: argparse.Namespace) -> int:
    query = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
    variables = json.loads(args.variables) if args.variables else {}
    print(json.dumps(call(url, query, variables), ensure_ascii=False, indent=2))
    return 0


# ── 진입 ─────────────────────────────────────────────────────────────


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dagsterctl", description=__doc__.splitlines()[0])
    parser.add_argument("--url", default=DEFAULT_URL, help=f"기본값 {DEFAULT_URL}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("ls", help="로케이션 · 잡 · 센서 · 스케줄").set_defaults(fn=cmd_ls)
    sub.add_parser("probe", help="이 서버의 뮤테이션 인자 이름").set_defaults(fn=cmd_probe)

    run = sub.add_parser("run", help="잡 실행")
    run.add_argument("job")
    run.add_argument("--config", help="runConfigData (JSON 문자열)")
    run.set_defaults(fn=cmd_run)

    runs = sub.add_parser("runs", help="최근 런")
    runs.add_argument("--limit", type=int, default=10)
    runs.set_defaults(fn=cmd_runs)

    status = sub.add_parser("status", help="런 하나 + 마지막 이벤트")
    status.add_argument("run_id")
    status.set_defaults(fn=cmd_status)

    cancel = sub.add_parser("cancel", help="런 중단")
    cancel.add_argument("run_id")
    cancel.set_defaults(fn=cmd_cancel)

    sensor = sub.add_parser("sensor", help="센서 on/off")
    sensor.add_argument("action", choices=["on", "off"])
    sensor.add_argument("name")
    sensor.set_defaults(fn=cmd_sensor)

    raw = sub.add_parser("raw", help="임의 쿼리 (파일 또는 -)")
    raw.add_argument("file")
    raw.add_argument("--variables", help="JSON 문자열")
    raw.set_defaults(fn=cmd_raw)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args.url.rstrip("/"), args))
    except GraphQLError as exc:
        print(f"  ─ {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
