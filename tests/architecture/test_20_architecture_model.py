"""규칙 — **아키텍처 모델(`docs/architecture/*.c4`)은 코드와 같은 것을 말한다.**

그림을 손으로 다시 그리지 않으려면 모델이 현실과 어긋날 때 «여기서» 깨져야 한다.

두 겹이다. ⓪ `docs/architecture/generated/*.c4` 는 `tools/arch_from_code.py` 가 코드에서
«생성»한다 — 디스크의 생성물이 지금 코드로 다시 생성한 것과 다르면 실패 (Node 없이 돈다).
①~③ 은 생성된 모델을 LikeC4 가 읽어 낸 JSON 을 코드와 «다시» 대조한다 — 생성기 자체가
틀렸을 때 잡는 그물이다.
모델은 `likec4 export json` 이 내놓은 `docs/architecture/.export/model.json` 으로 읽는다
(`make arch-model`). 그 파일이 없으면 실패가 아니라 **skip** 이다 — Node 가 없는
환경(CI 의 architecture 잡)에서 이 검사 때문에 파일을 지우게 만들지 않는다.

무엇을 맞추나 — 셋 다 «코드에서» 읽어 모델과 대조한다. 손으로 적은 표는 없다.

1. app-api 의 라우팅표(`gateway/config.py` 의 `_COMPONENT_FIELDS`)
   ↔ 모델의 `gateway` 관계 (technology 에 `ARDP_<이름>_URL` 을 적는다)
2. 오케스트레이터의 파이프라인 표(`stages/table.py` 의 `PIPELINE`)
   ↔ 모델의 `execute` 관계 (orchestrator → 그 컴포넌트)
3. 개발서버 compose(`docker-compose.yml` 의 services)
   ↔ 모델의 배포 인스턴스 (`generated/deployment.c4` 의 appCompose)

세 곳 중 하나가 바뀌고 모델이 안 따라오면 그 자리가 이름으로 나온다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MODEL_JSON = REPO / "docs" / "architecture" / ".export" / "model.json"
GENERATOR = REPO / "tools" / "arch_from_code.py"
GATEWAY_CONFIG = REPO / "backend" / "ardp-app-api" / "src" / "gateway" / "config.py"
PIPELINE_TABLE = REPO / "backend" / "ardp-app-orchestrator" / "src" / "stages" / "table.py"
COMPOSE = REPO / "docker-compose.yml"

#: compose 서비스 이름 → 모델 요소 id. 이름이 «계산되지 않는» 둘만 적는다.
#: 오케스트레이터는 프로세스가 둘이라 서비스가 갈리고, 포털은 compose 가 `frontend` 라 부른다.
#: 나머지는 서비스 이름에 `ardp-` 를 붙이면 컴포넌트 제목(title)이다.
COMPOSE_TO_ELEMENT = {
    "frontend": "ardp.portal",
    "orchestrator-api": "ardp.orchestrator.api",
    "orchestrator-ui": "ardp.orchestrator.ui",
}


def _model() -> dict:
    if not MODEL_JSON.is_file():
        rel = MODEL_JSON.relative_to(REPO)
        pytest.skip(f"{rel} 가 없다 — `make arch-model` 이 만든다 (Node 필요)")
    return json.loads(MODEL_JSON.read_text(encoding="utf-8"))


def _by_title(model: dict) -> dict[str, str]:
    """컴포넌트 이름(title) → 요소 id. 이름이 컴포넌트 이름과 같다는 1장 규칙을 그대로 쓴다."""
    return {el["title"]: el_id for el_id, el in model["elements"].items()}


def _relations(model: dict, kind: str) -> list[dict]:
    return [r for r in model["relations"].values() if r.get("kind") == kind]


# ── 0. 생성물 ↔ 코드 — Node 없이 돈다 ────────────────────────────────


def test_generated_model_files_are_up_to_date() -> None:
    """`generated/` 는 코드에서 나온다. 코드가 바뀌었는데 다시 안 만들었으면 실패."""
    import sys
    from importlib.util import module_from_spec, spec_from_file_location

    spec = spec_from_file_location("arch_from_code", GENERATOR)
    assert spec and spec.loader
    generator = module_from_spec(spec)
    #: dataclass 가 자기 모듈을 sys.modules 에서 찾는다 — 등록 없이 exec 하면 None 을 본다.
    sys.modules["arch_from_code"] = generator
    spec.loader.exec_module(generator)

    stale = [
        path.relative_to(REPO).as_posix()
        for path, text in generator.render_all().items()
        if not path.is_file() or path.read_text(encoding="utf-8") != text
    ]
    assert not stale, (
        "아키텍처 생성물이 코드와 다르다 — "
        "`uv run python tools/arch_from_code.py` 를 돌리고 커밋한다:\n  " + "\n  ".join(stale)
    )


# ── 1. app-api 라우팅표 ↔ gateway 관계 ────────────────────────────────


def _gateway_env_keys_in_code() -> set[str]:
    """`_COMPONENT_FIELDS = (("connector", "connector_url", "connector_prefix"), …)` 의 url 필드."""
    source = GATEWAY_CONFIG.read_text(encoding="utf-8")
    block = source.split("_COMPONENT_FIELDS", 1)[1]
    fields = re.findall(r'\(\s*"([a-z_-]+)",\s*"([a-z_]+)",\s*"([a-z_]+)"\s*\)', block)
    assert fields, "gateway/config.py 에서 _COMPONENT_FIELDS 를 못 읽었다 — 검사가 낡았다"
    return {"ARDP_" + url_field.upper() for _, url_field, _ in fields}


def test_gateway_relations_match_the_app_api_routing_table() -> None:
    model = _model()
    in_code = _gateway_env_keys_in_code()
    in_model = {r.get("technology", "") for r in _relations(model, "gateway")}
    assert in_model == in_code, (
        "app-api 라우팅표와 모델의 gateway 관계가 다르다.\n"
        f"  코드에만: {sorted(in_code - in_model)}\n"
        f"  모델에만: {sorted(in_model - in_code)}\n"
        "gateway 관계의 technology 에 그 컴포넌트의 ARDP_<이름>_URL 을 적는다 (relations.c4)"
    )


def test_every_gateway_relation_starts_at_app_api() -> None:
    model = _model()
    sources = {r["source"]["model"] for r in _relations(model, "gateway")}
    assert sources == {"ardp.appApi"}, f"gateway 는 app-api 만 낸다. 지금: {sorted(sources)}"


# ── 2. 파이프라인 표 ↔ execute 관계 ───────────────────────────────────


def _pipeline_components_in_code() -> set[str]:
    source = PIPELINE_TABLE.read_text(encoding="utf-8")
    block = source.split("PIPELINE:", 1)[1]
    names = re.findall(r'Stage\(\s*\d+,\s*"([a-z-]+)"', block)
    assert names, "stages/table.py 에서 PIPELINE 을 못 읽었다 — 검사가 낡았다"
    return set(names)


def test_execute_relations_match_the_pipeline_table() -> None:
    model = _model()
    titles = _by_title(model)
    in_code = _pipeline_components_in_code()
    targets = {r["target"]["model"] for r in _relations(model, "execute")}
    in_model = {title for title, el_id in titles.items() if el_id in targets}
    assert in_model == in_code, (
        "파이프라인 표와 모델의 execute 관계가 다르다.\n"
        f"  표에만: {sorted(in_code - in_model)}\n"
        f"  모델에만: {sorted(in_model - in_code)}"
    )


def test_every_executed_component_calls_back() -> None:
    """execute 를 받는 컴포넌트는 콜백을 «낸다» — 계약 §2.2. 한쪽만 그리면 그림이 거짓이다."""
    model = _model()
    executed = {r["target"]["model"] for r in _relations(model, "execute")}
    calling_back = {r["source"]["model"] for r in _relations(model, "callback")}
    assert executed == calling_back, (
        f"execute 만 있고 callback 이 없다: {sorted(executed - calling_back)} / "
        f"callback 만 있다: {sorted(calling_back - executed)}"
    )


# ── 3. compose ↔ 배포 인스턴스 ─────────────────────────────────────────


def _compose_services() -> set[str]:
    """`services:` 블록의 2칸 들여쓰기 키. `*-migrate` 는 한 번 돌고 끝나므로 «뜨는 것»이 아니다."""
    text = COMPOSE.read_text(encoding="utf-8")
    services_block = re.split(r"^services:\s*$", text, maxsplit=1, flags=re.M)[1]
    services_block = re.split(r"^\S", services_block, maxsplit=1, flags=re.M)[0]
    names = set(re.findall(r"^  ([a-z][a-z0-9-]*):\s*$", services_block, flags=re.M))
    assert names, "docker-compose.yml 에서 services 를 못 읽었다"
    return {n for n in names if not n.endswith("-migrate")}


def _containers_in_code() -> dict[str, str]:
    """카탈로그 이름 → 컨테이너 이름 (`stages/table.py` 의 `CONTAINER_OF`).

    서비스 하나가 요소 둘을 맡는 자리.
    """
    source = PIPELINE_TABLE.read_text(encoding="utf-8")
    block = source.split("CONTAINER_OF: dict", 1)[1].split("}", 1)[0]
    pairs = dict(re.findall(r'"([a-z-]+)":\s*"([a-z-]+)"', block))
    assert pairs, "stages/table.py 에서 CONTAINER_OF 를 못 읽었다 — 검사가 낡았다"
    return pairs


def _infra_services() -> dict[str, str]:
    """같은 compose 파일의 인프라 서비스 → 모델 요소 id ("" = 요소 없음). meaning.toml 이 정본이다."""
    import tomllib

    meaning = tomllib.loads((REPO / "docs" / "architecture" / "meaning.toml").read_text(encoding="utf-8"))
    return meaning.get("compose", {}).get("infra", {})


def test_dev_compose_services_are_deployed_in_the_model() -> None:
    model = _model()
    titles = _by_title(model)
    instances = {
        inst["element"]
        for inst_id, inst in model["deployments"]["elements"].items()
        if inst_id.startswith("dev.appCompose.") and "element" in inst
    }
    infra = _infra_services()
    unknown_infra = set(infra) - _compose_services()
    assert not unknown_infra, f"meaning.toml 의 [compose.infra] 에 있는데 compose 에 없는 서비스: {sorted(unknown_infra)}"
    shared = _containers_in_code()

    def elements_of(service: str) -> set[str | None]:
        if service in COMPOSE_TO_ELEMENT:
            return {COMPOSE_TO_ELEMENT[service]}
        members = {titles.get(t) for t, c in shared.items() if c == f"ardp-{service}"}
        return members or {titles.get(service) or titles.get(f"ardp-{service}")}

    expected = set().union(*(elements_of(s) for s in _compose_services() - set(infra))) | {
        f"ardp.{ref}" for ref in infra.values() if ref
    }
    assert None not in expected, (
        f"compose 서비스 중 모델에 «요소 자체»가 없는 것이 있다: {sorted(_compose_services())}"
    )
    assert instances == expected, (
        "docker-compose.yml 과 generated/deployment.c4 의 appCompose 가 다르다.\n"
        f"  compose 에만: {sorted(expected - instances)}\n"
        f"  모델에만: {sorted(instances - expected)}"
    )


def test_missing_surfaces_are_not_marked_as_running() -> None:
    """#missing(표면 없음)인 것이 compose 에 «떠 있다»고 그려져 있으면 둘 중 하나가 거짓이다."""
    model = _model()
    missing = {el_id for el_id, el in model["elements"].items() if "missing" in el.get("tags", [])}
    running = {
        inst["element"]
        for inst_id, inst in model["deployments"]["elements"].items()
        if inst_id.startswith("dev.appCompose.") and "element" in inst
    }
    assert not (missing & running), f"표면이 없는데 떠 있다고 그렸다: {sorted(missing & running)}"
