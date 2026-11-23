"""코드에서 아키텍처 모델을 «생성»한다 — docs/architecture/generated/*.c4 · api.md

    uv run python tools/arch_from_code.py            # 생성 (파일을 쓴다)
    uv run python tools/arch_from_code.py --check    # 생성 결과와 디스크가 같은가 (CI · test_20)

LikeC4 는 코드를 읽지 않는다. 그래서 «우리가» 코드를 읽어 `.c4` 를 쓴다. 그러면
「코드가 바뀌면 모델이 바뀌고, 모델이 바뀌면 그림이 바뀐다」가 성립하고, 사람이 손으로
고칠 것은 «뜻»(설명 · 소유)뿐이다 — 그것은 `docs/architecture/meaning.toml` 에 있다.

무엇을 어디서 읽나 (전부 코드 · 설정의 «정본»이다. 손으로 적은 표를 읽지 않는다)

| 생성물 | 원천 |
|---|---|
| generated/components.c4 | COMPONENT_NAMES · pyproject · 라우트 · .env.example · compose |
| generated/gateway.c4 | gateway/config.py _COMPONENT_FIELDS · ARDP_*_PREFIX |
| generated/pipeline.c4 | stages/table.py PIPELINE (execute · callback · health) |
| generated/ownership.c4 | backend/*/schema 의 CREATE TABLE |
| generated/deployment.c4 | docker-compose.yml · .env.example |
| generated/api.md | 라우트 데코레이터 · contracts/*.openapi.json |

읽는 방법이 «가정»인 것은 여기 적어 둔다 — 가정이 틀리면 그림이 자신 있게 틀린다.
- 라우트는 `@app.get("…")` · `@router.post("…")` 데코레이터로 센다. 같은 파일의
  `APIRouter(prefix="…")` 를 앞에 붙인다. `include_router(…, prefix=)` 는 안 따라간다
- HTTP 표면이 «없다»(#missing) = 라우트 데코레이터가 0개이고 compose 에도 없다
- «안 떠 있다»(#notRunning) = 표면은 있는데 compose 서비스가 없다
- «대역이 받는다»(#stubbed) = .env 의 ARDP_<이름>_URL 이 meaning.toml [stub] 의 포트
  (tools/fake_processor.py)를 가리킨다 — 진짜가 아니라 가짜가 호출을 받는 상태.
  앞의 둘과 겹칠 수 있다 (예: extractor 는 안 떠 있고 + 대역이 받는다)
- 표의 접두사는 CREATE TABLE 의 이름에서 첫 `_` 앞을 잡는다. orchestrator 는 001 이
  옛 이름으로 만들고 006 이 `orc_` 로 바꾸므로 접두사를 meaning.toml 이 말한다

의존성 없음 — 표준 라이브러리만 쓴다 (루트 venv 에 pyyaml 이 없다 → compose 는 정규식).
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from dataclasses import dataclass, field
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from urllib.parse import urlsplit

REPO = Path(__file__).resolve().parents[1]
ARCH = REPO / "docs" / "architecture"
OUT = ARCH / "generated"
MEANING = ARCH / "meaning.toml"
BACKEND = REPO / "backend"
COMPOSE = REPO / "docker-compose.yml"
ENV_EXAMPLE = REPO / ".env.example"
GATEWAY_CONFIG = BACKEND / "ardp-app-api" / "src" / "gateway" / "config.py"
ORCHESTRATOR_SRC = BACKEND / "ardp-handler" / "src"
CONTRACTS = REPO / "contracts"

HEADER = (
    "// 생성물 — 손으로 고치지 않는다."
    " `uv run python tools/arch_from_code.py` 가 코드에서 다시 쓴다.\n"
)

_ROUTE = re.compile(r'@(\w+)\.(get|post|put|patch|delete)\(\s*f?["\']([^"\']+)["\']', re.S)
_ROUTER_PREFIX = re.compile(r'APIRouter\((?:[^)]*?)prefix\s*=\s*["\']([^"\']+)["\']', re.S)
_CREATE_TABLE = re.compile(r"CREATE TABLE\s+(?:IF NOT EXISTS\s+)?ardp\.([a-z_]+)", re.I)


# ── 원천 읽기 ─────────────────────────────────────────────────────────


def env_example() -> dict[str, str]:
    out: dict[str, str] = {}
    for line in ENV_EXAMPLE.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            out[key.strip()] = value.strip()
    return out


def load_table():
    """오케스트레이터의 표를 «import» 해서 읽는다 — 정규식으로 흉내 내지 않는다."""
    alias = "ardp_handler_arch"
    spec = spec_from_file_location(
        alias, ORCHESTRATOR_SRC / "__init__.py", submodule_search_locations=[str(ORCHESTRATOR_SRC)]
    )
    assert spec and spec.loader
    package = module_from_spec(spec)
    sys.modules[alias] = package
    spec.loader.exec_module(package)
    import importlib

    return importlib.import_module(f"{alias}.stages.table")


def pyproject(component_dir: Path) -> dict:
    path = component_dir / "pyproject.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def routes_of(src: Path) -> list[tuple[str, str]]:
    """`(METHOD, path)` — 파일별 APIRouter prefix 를 앞에 붙인다."""
    found: list[tuple[str, str]] = []
    if not src.is_dir():
        return found
    for path in sorted(src.rglob("*.py")):
        if "test" in path.parts:
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        prefix = _ROUTER_PREFIX.search(text)
        base = prefix.group(1) if prefix else ""
        for _, method, route in _ROUTE.findall(text):
            found.append((method.upper(), base + route))
    return found


@dataclass
class Service:
    name: str
    image: str = ""
    ports: list[str] = field(default_factory=list)
    depends_on: list[str] = field(default_factory=list)


def compose_services() -> dict[str, Service]:
    """docker-compose.yml 의 services. 정규식이다 — 2칸 들여쓰기 키가 서비스다."""
    text = COMPOSE.read_text(encoding="utf-8")
    block = re.split(r"^services:\s*$", text, maxsplit=1, flags=re.M)[1]
    block = re.split(r"^\S", block, maxsplit=1, flags=re.M)[0]
    services: dict[str, Service] = {}
    current: Service | None = None
    section = ""
    for line in block.splitlines():
        head = re.match(r"^  ([a-z][a-z0-9-]*):\s*$", line)
        if head:
            current = Service(head.group(1))
            services[current.name] = current
            section = ""
            continue
        if current is None:
            continue
        key = re.match(r"^    ([a-z_]+):\s*(.*)$", line)
        if key:
            section, value = key.group(1), key.group(2).strip()
            if section == "image":
                current.image = value
            continue
        item = re.match(r"^      - (.*)$", line)
        if item and section == "ports":
            current.ports.append(item.group(1).strip().strip("\"'"))
        elif item and section == "depends_on":
            current.depends_on.append(item.group(1).strip())
        elif section == "depends_on":
            dep = re.match(r"^      ([a-z][a-z0-9-]*):\s*$", line)
            if dep:
                current.depends_on.append(dep.group(1))
    return services


def published_port(service: Service) -> str | None:
    """`${ARDP_API_PORT:-8000}:8000` → 8000 (컨테이너 쪽). 없으면 None."""
    for spec in service.ports:
        inner = spec.rsplit(":", 1)[-1]
        if inner.isdigit():
            return inner
    return None


def gateway_fields() -> list[tuple[str, str, str]]:
    source = GATEWAY_CONFIG.read_text(encoding="utf-8")
    block = source.split("_COMPONENT_FIELDS", 1)[1]
    #: 이름은 하이픈을 쓴다 (`domain-context`) — 빼면 그 줄이 말없이 빠진다.
    fields = re.findall(r'\(\s*"([a-z_-]+)",\s*"([a-z_]+)",\s*"([a-z_]+)"\s*\)', block)
    assert fields, "gateway/config.py 의 _COMPONENT_FIELDS 를 못 읽었다"
    return fields


def tables_of(component_dir: Path) -> list[str]:
    schema = component_dir / "schema"
    names: set[str] = set()
    for sql in sorted(schema.rglob("*.sql")) if schema.is_dir() else []:
        names |= set(_CREATE_TABLE.findall(sql.read_text(encoding="utf-8", errors="ignore")))
    return sorted(names)


# ── 모델 만들기 ───────────────────────────────────────────────────────


@dataclass
class Element:
    name: str  # 컴포넌트 이름 (제목)
    id: str  # 모델 id (ardp.<id>)
    kind: str
    owner: str
    description: str
    url_key: str | None
    url_value: str | None  # .env.example 의 그 값
    stub_ports: tuple[str, ...]  # meaning.toml [stub].ports — 대역(fake_processor)의 포트
    framework: str
    port: str | None
    routes: list[tuple[str, str]]
    deployed_as: str | None  # compose 서비스 이름
    source: str | None
    processes: list[Element] = field(default_factory=list)

    @property
    def missing(self) -> bool:
        """HTTP 표면이 없다 — 라우트도 없고, 프로세스도 없고, compose 에도 없다."""
        return not self.routes and not self.processes and self.deployed_as is None

    @property
    def not_running(self) -> bool:
        """표면은 있는데 compose 에 없다."""
        return not self.missing and self.deployed_as is None and not self.processes

    @property
    def stubbed(self) -> bool:
        """.env 의 URL 이 대역(fake_processor)을 가리킨다 — 호출은 가지만 진짜가 받지 않는다."""
        if not self.url_value:
            return False
        port = str(urlsplit(self.url_value).port or "")
        return port in self.stub_ports

    @property
    def tags(self) -> list[str]:
        tags = [self.owner]
        if self.missing:
            tags.append("missing")
        elif self.not_running:
            tags.append("notRunning")
        if self.stubbed:
            tags.append("stubbed")
        return tags

    @property
    def technology(self) -> str:
        port = f":{self.port}" if self.port else ""
        stub = f" · 지금은 대역 :{urlsplit(self.url_value).port} 가 받는다" if self.stubbed else ""
        if self.missing:
            return (f"({port} 예정)" if port else "(표면 없음)") + stub
        if self.processes:
            return " + ".join(dict.fromkeys(p.framework for p in self.processes))
        return f"{self.framework} · {port}".rstrip(" ·") + stub


def build(meaning: dict) -> dict:
    env = env_example()
    table = load_table()
    services = compose_services()
    #: 인프라 서비스(postgres · seaweedfs · …)는 같은 파일에 있지만 컴포넌트가 아니다.
    #: 무엇이 인프라인지는 meaning.toml 의 [compose.infra] 가 말한다.
    infra: dict[str, str] = meaning.get("compose", {}).get("infra", {})
    infra_services = {n: s for n, s in services.items() if n in infra}
    running_services = {
        n: s for n, s in services.items() if not n.endswith("-migrate") and n not in infra
    }

    #: compose 서비스 → 컴포넌트 이름. 규칙은 「서비스 이름 = 컴포넌트 이름 - `ardp-`」이고
    #: 예외는 meaning.toml 이 말한다 (frontend → portal, orchestrator-* → 프로세스).
    exceptions: dict[str, str] = meaning.get("compose", {}).get("services", {})

    def deployed_as(component_nm: str) -> str | None:
        short = component_nm.removeprefix("ardp-")
        for svc in running_services:
            if exceptions.get(svc, svc) == short:
                return svc
        return None

    stub_ports = tuple(str(x) for x in meaning.get("stub", {}).get("ports", []))
    #: `.env` 키 어간은 표의 `Stage.component` 다 — 오케스트레이터가 그 이름으로 주소를 찾는다.
    #: 표에 없는 컴포넌트만 이름에서 만든다.
    stems = {
        s.component_nm: s.component.upper()
        for s in (*table.PIPELINE, *table.SIDE_STAGES)
        if s.component
    }
    elements: list[Element] = []
    for component_nm in table.COMPONENT_NAMES:
        info = meaning["elements"][component_nm]
        #: 폴더 · compose 서비스는 컨테이너 단위 — 카탈로그 둘이 컨테이너 하나일 수 있다.
        container = table.container_of(component_nm)
        component_dir = BACKEND / container
        project = pyproject(component_dir)
        deps = " ".join(project.get("project", {}).get("dependencies", []))
        framework = "FastAPI" if "fastapi" in deps else info.get("framework", "")
        upper = (
            info.get("env_stem")
            or stems.get(component_nm)
            or (component_nm.removeprefix("ardp-").replace("-", "_").upper())
        )
        url_key = f"ARDP_{upper}_URL" if f"ARDP_{upper}_URL" in env else None
        svc = deployed_as(container)
        port = published_port(running_services[svc]) if svc else None
        if port is None and f"ARDP_{upper}_PORT" in env:
            port = env[f"ARDP_{upper}_PORT"]  # 자기 포트 — 대역 URL 의 포트가 아니다
        if port is None and url_key:
            url_port = str(urlsplit(env[url_key]).port or "")
            port = url_port if url_port and url_port not in stub_ports else None
        el = Element(
            name=component_nm,
            id=info["id"],
            kind=info.get("kind", "container"),
            owner=info["owner"],
            description=info["description"].strip(),
            url_key=url_key,
            url_value=env.get(url_key) if url_key else None,
            stub_ports=stub_ports,
            framework=framework,
            port=port,
            routes=routes_of(component_dir / "src"),
            deployed_as=svc,
            source=f"backend/{container}" if component_dir.is_dir() else None,
        )
        for proc_id, proc in info.get("processes", {}).items():
            p_svc = next((s for s, c in exceptions.items() if c == f"{el.id}.{proc_id}"), None)
            p_port = published_port(running_services[p_svc]) if p_svc in running_services else None
            if p_port is None and proc.get("url_key") in env:
                p_port = str(urlsplit(env[proc["url_key"]]).port or "") or None
            el.processes.append(
                Element(
                    name=proc["title"],
                    id=proc_id,
                    kind="component",
                    owner=el.owner,
                    description=proc["description"].strip(),
                    url_key=proc.get("url_key"),
                    url_value=env.get(proc.get("url_key") or ""),
                    stub_ports=stub_ports,
                    framework=proc.get("framework", framework),
                    port=p_port,
                    routes=routes_of(component_dir / "src") if proc.get("serves_http") else [],
                    deployed_as=p_svc,
                    source=el.source,
                )
            )
        elements.append(el)

    portal_info = meaning["portal"]
    portal_svc = next((s for s, c in exceptions.items() if c == "portal"), None)
    portal = Element(
        name=portal_info["title"],
        id="portal",
        kind="browser",
        owner=portal_info["owner"],
        description=portal_info["description"].strip(),
        url_key=None,
        url_value=None,
        stub_ports=stub_ports,
        framework=portal_info["framework"],
        port=published_port(running_services[portal_svc]) if portal_svc else None,
        routes=[],  # 화면은 라우트 셈의 대상이 아니다. compose 에 있으면 «있는» 것이다
        deployed_as=portal_svc,
        source=portal_info["source"],
    )

    pg = urlsplit(env["ARDP_PG_DSN"])
    s3 = urlsplit(env["ARDP_S3_ENDPOINT"])
    stores = meaning["datastores"]
    return {
        "env": env,
        "table": table,
        "services": running_services,
        "infra_services": infra_services,
        "elements": elements,
        "portal": portal,
        "postgres": {"port": pg.port, "db": pg.path.lstrip("/"), **stores["postgres"]},
        "s3": {"port": s3.port, **stores["s3"]},
        "gateway": gateway_fields(),
        "meaning": meaning,
    }


# ── 렌더 ─────────────────────────────────────────────────────────────


def q(text: str) -> str:
    """LikeC4 문자열 — 작은따옴표 하나로 감싼다. 안의 따옴표는 바꾼다."""
    return "'" + text.replace("'", "’") + "'"


def render_element(el: Element, indent: str) -> str:
    lines = [f"{indent}{el.id} = {el.kind} {q(el.name)} {{"]
    lines.append(f"{indent}  {' '.join('#' + t for t in el.tags)}")
    lines.append(f"{indent}  technology {q(el.technology)}")
    lines.append(f"{indent}  description {q(el.description)}")
    meta = {
        "source": el.source or "(코드 없음)",
        "url_key": el.url_key or "-",
        "port": el.port or "-",
        "routes": str(len(el.routes)) if el.routes else "-",
        "compose": el.deployed_as or "-",
    }
    lines.append(f"{indent}  metadata {{")
    for k, v in meta.items():
        lines.append(f"{indent}    {k} {q(v)}")
    lines.append(f"{indent}  }}")
    for proc in el.processes:
        lines.append(render_element(proc, indent + "  "))
    lines.append(f"{indent}}}")
    return "\n".join(lines)


def render_components(m: dict) -> str:
    out = [
        HEADER,
        "// 요소 — 컴포넌트 지도. 이름 = 컴포넌트 이름 (CLAUDE.md 1장). 설명 · 소유는 meaning.toml",
    ]
    out.append("model {")
    out.append(
        f"  ardp = system {q(m['meaning']['system']['title'])}"
        f" {q(m['meaning']['system']['description'])} {{"
    )
    out.append(render_element(m["portal"], "    "))
    for el in m["elements"]:
        out.append(render_element(el, "    "))
    pg, s3 = m["postgres"], m["s3"]
    out.append(f"    postgres = datastore {q(pg['title'])} {{")
    out.append(f"      technology {q(pg['technology'] + ' · :' + str(pg['port']))}")
    out.append(f"      description {q(pg['description'])}")
    out.append(f"      metadata {{ url_key 'ARDP_PG_DSN' db {q(pg['db'])} }}")
    out.append("    }")
    out.append(f"    s3 = datastore {q(s3['title'])} {{")
    out.append(f"      technology {q(s3['technology'] + ' · :' + str(s3['port']))}")
    out.append(f"      description {q(s3['description'])}")
    out.append("      metadata { url_key 'ARDP_S3_ENDPOINT' }")
    out.append("    }")
    out.append("  }")
    out.append("}")
    return "\n".join(out) + "\n"


def _gateway_targets(m: dict, name: str) -> list[Element]:
    """라우팅표 한 줄(`connector` · `domain-context` …)이 중계하는 요소.

    라우팅표 한 줄 = 컨테이너 하나. 카탈로그 요소 둘을 맡는 컨테이너(domain-context)면 둘 다.
    """

    def stem(text: str) -> str:
        return text.removeprefix("ardp-").removeprefix("app-").replace("-", "_")

    container_of = m["table"].container_of
    targets = [el for el in m["elements"] if stem(container_of(el.name)) == stem(name)]
    assert targets, f"라우팅표의 {name} 에 해당하는 요소가 없다"
    return targets


def render_gateway(m: dict) -> str:
    out = [
        HEADER,
        "// 화면 경로 — app-api 의 라우팅표 (gateway/config.py) × .env.example 의 ARDP_*_PREFIX",
    ]
    out.append("model {")
    portal_rel = m["meaning"]["portal"]["calls"]
    out.append(
        f"  ardp.portal -> ardp.appApi {q(portal_rel['label'])}"
        f" {{ technology {q(portal_rel['technology'])} }}"
    )
    for name, url_field, prefix_field in m["gateway"]:
        prefix = m["env"].get("ARDP_" + prefix_field.upper(), "")
        for el in _gateway_targets(m, name):
            target = f"ardp.{el.id}" + (".api" if el.processes else "")
            label = f"{prefix}/*" + (" → 502 (표면 없음)" if el.missing else "")
            out.append(
                f"  ardp.appApi -[gateway]-> {target} {q(label)}"
                f" {{ technology {q('ARDP_' + url_field.upper())} }}"
            )
    out.append("}")
    return "\n".join(out) + "\n"


def render_pipeline(m: dict) -> str:
    table = m["table"]
    by_name = {el.name: el for el in m["elements"]}
    stages = table.PIPELINE
    order = " → ".join(f"{s.component_nm.removeprefix('ardp-')}/{s.module_nm}" for s in stages)
    out = [HEADER, f"// 실행 경로 — stages/table.py 의 PIPELINE {len(stages)}단계: {order}"]
    out.append("model {")
    #: 사슬 밖 단계(판 스냅샷 · 제안 가져오기)도 execute · 콜백은 같다 — 빼면 그림이 거짓.
    sent = (*stages, *table.SIDE_STAGES)
    seen: list[str] = []
    for stage in sent:
        if stage.component_nm in seen:
            continue
        seen.append(stage.component_nm)
        el = by_name[stage.component_nm]
        modules = [s.module_nm for s in sent if s.component_nm == stage.component_nm]
        label = "POST " + " · ".join(f"/{mod}/execute" for mod in modules)
        env_key = f"ARDP_{stage.component.upper()}_URL"
        out.append(
            f"  ardp.orchestrator.ui -[execute]-> ardp.{el.id} {q(label)}"
            f" {{ technology {q(env_key)} }}"
        )
    out.append("")
    for name in seen:
        out.append(
            f"  ardp.{by_name[name].id} -[callback]-> ardp.orchestrator.api"
            " 'POST /callback/{run_id}?a=&t='"
        )
    out.append("")
    for name in seen:
        out.append(
            f"  ardp.orchestrator.ui -[reads]-> ardp.{by_name[name].id}"
            " 'GET /health — 보내기 «전» 1회'"
        )
    out.append("}")
    return "\n".join(out) + "\n"


def render_ownership(m: dict) -> str:
    out = [HEADER, "// 표 소유 — backend/*/schema 의 CREATE TABLE 을 센다. 접두사는 meaning.toml"]
    out.append("model {")
    for el in m["elements"]:
        if not el.source:
            continue
        tables = tables_of(BACKEND / el.name)
        if not tables:
            continue
        prefix = m["meaning"]["elements"][el.name].get("table_prefix", "")
        note = m["meaning"]["elements"][el.name].get("tables_note", "")
        label = f"{prefix}* {len(tables)}표" + (f" ({note})" if note else "")
        out.append(f"  ardp.{el.id} -[owns]-> ardp.postgres {q(label)}")
    out.append("}")
    return "\n".join(out) + "\n"


def render_deployment(m: dict) -> str:
    dep = m["meaning"]["deployment"]
    out = [
        HEADER,
        "// 배포 — docker-compose.yml 의 서비스가 인스턴스다. 없는 것은 .env 가 가리키는 «예정»",
    ]
    out.append("deployment {")
    out.append(f"  dev = host {q(dep['host'])} {{")
    ports = ", ".join(f"{name}:{published_port(svc) or '-'}" for name, svc in m["services"].items())
    infra_ports = ", ".join(
        f"{name}:{published_port(svc) or '-'}" for name, svc in m["infra_services"].items()
    )
    out.append(f"    appCompose = compose {q(dep['app_compose'])} {{")
    out.append(f"      description {q('앱 ' + ports + ' · 인프라 ' + infra_ports)}")
    instances: list[tuple[str, str]] = []
    if m["portal"].deployed_as:
        instances.append((m["portal"].deployed_as, "ardp.portal"))
    for el in m["elements"]:
        if el.deployed_as:
            instances.append((el.deployed_as, f"ardp.{el.id}"))
        for proc in el.processes:
            if proc.deployed_as:
                instances.append((proc.deployed_as, f"ardp.{el.id}.{proc.id}"))
    #: 서비스 하나가 요소 둘을 맡으면(domain-context) 서비스 이름이 겹친다 — 그때는 요소 id.
    shared = {svc for svc, _ in instances if sum(s == svc for s, _ in instances) > 1}
    for svc, ref in sorted(instances, key=lambda x: list(m["services"]).index(x[0])):
        name = ref.rsplit(".", 1)[-1] if svc in shared else svc.replace("-", "_")
        out.append(f"      {name} = instanceOf {ref}")
    # 인프라 — 같은 파일의 서비스. 요소가 있는 것만 인스턴스가 되고 나머지는 설명에 남는다
    infra_map: dict[str, str] = m["meaning"].get("compose", {}).get("infra", {})
    for svc in m["infra_services"]:
        ref = infra_map.get(svc)
        if ref:
            out.append(f"      {svc.replace('-', '_')} = instanceOf ardp.{ref}")
    out.append("    }")
    pending = [el for el in m["elements"] if el.url_key and not el.deployed_as and not el.processes]
    if pending:
        keys = " · ".join(f"{el.url_key} :{el.port}" for el in pending)
        out.append(f"    hostProcesses = process {q(dep['host_processes'])} {{")
        out.append(f"      description {q(keys)}")
        for el in pending:
            out.append(f"      {el.id} = instanceOf ardp.{el.id}")
        out.append("    }")
    out.append("  }")
    out.append("}")
    return "\n".join(out) + "\n"


def render_api_md(m: dict) -> str:
    out = [
        "<!-- 생성물 — 손으로 고치지 않는다."
        " tools/arch_from_code.py 가 라우트 데코레이터에서 다시 쓴다 -->"
    ]
    out.append("# HTTP 표면 — 코드가 «지금» 여는 것\n")
    out.append("라우트 데코레이터(`@app.get` · `@router.post` …)를 센 것이다. 스키마는 컴포넌트의")
    out.append("`/openapi.json` 과 `contracts/` 가 정본이고, 여기는 「무엇이 있나」의 목차다.\n")
    api_prefix = "/api/v1"
    out.append(f"## ardp-app-api — 유일한 문 (`{api_prefix}`)\n")
    out.append("| 경로 | 뜻 |\n|---|---|")
    out.append(f"| `GET {api_prefix}/health` | 자기 자신만 말한다 |")
    for name, url_field, prefix_field in m["gateway"]:
        targets = _gateway_targets(m, name)
        container = m["table"].container_of(targets[0].name)
        prefix = m["env"].get("ARDP_" + prefix_field.upper(), "")
        missing = all(el.missing for el in targets)
        note = "502 — 표면 없음" if missing else f"→ `{container}` (`ARDP_{url_field.upper()}`)"
        out.append(f"| `* {api_prefix}{prefix}/{{rest}}` | 중계 {note} |")
    out.append("| `GET /docs` · `/docs/specs/{component}` | Swagger 취합 |\n")
    for el in m["elements"]:
        routes = el.routes
        if not routes or el.name == "ardp-app-api":
            continue  # app-api 의 표면은 위의 중계표가 말한다
        #: 프로세스가 갈린 컴포넌트는 HTTP 를 «듣는» 프로세스의 주소 키를 쓴다.
        surface = next((p for p in el.processes if p.routes), el)
        port = f" (:{surface.port})" if surface.port else ""
        out.append(f"## {el.name} — `{surface.url_key or '-'}`{port}\n")
        out.append("| 메서드 | 경로 |\n|---|---|")
        for method, path in sorted(set(routes), key=lambda r: (r[1], r[0])):
            out.append(f"| `{method}` | `{path}` |")
        out.append("")
    specs = sorted(p.relative_to(REPO).as_posix() for p in CONTRACTS.rglob("*openapi.json"))
    if specs:
        out.append("## 스키마 정본\n")
        for spec in specs:
            out.append(f"- `{spec}`")
        out.append("")
    return "\n".join(out) + "\n"


def render_all() -> dict[Path, str]:
    meaning = tomllib.loads(MEANING.read_text(encoding="utf-8"))
    m = build(meaning)
    return {
        OUT / "components.c4": render_components(m),
        OUT / "gateway.c4": render_gateway(m),
        OUT / "pipeline.c4": render_pipeline(m),
        OUT / "ownership.c4": render_ownership(m),
        OUT / "deployment.c4": render_deployment(m),
        OUT / "api.md": render_api_md(m),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="디스크와 같은지만 본다 (쓰지 않는다)")
    args = parser.parse_args(argv)
    rendered = render_all()
    stale = [
        path.relative_to(REPO).as_posix()
        for path, text in rendered.items()
        if not path.is_file() or path.read_text(encoding="utf-8") != text
    ]
    if args.check:
        if stale:
            print("생성물이 코드와 다르다 — `uv run python tools/arch_from_code.py` 를 돌린다:")
            for name in stale:
                print(f"  {name}")
            return 1
        print(f"아키텍처 생성물 {len(rendered)}개가 코드와 같다")
        return 0
    OUT.mkdir(parents=True, exist_ok=True)
    for path, text in rendered.items():
        path.write_text(text, encoding="utf-8")
    print(f"{OUT.relative_to(REPO)} — {len(rendered)}개 생성 ({len(stale)}개 바뀜)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
