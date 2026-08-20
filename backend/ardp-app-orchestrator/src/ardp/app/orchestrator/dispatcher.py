"""`StepDispatcherPort` 의 HTTP 구현 — **단계를 담당 컴포넌트에 보낸다.**

ADR 0004 의 「교체 단위는 파이썬 모듈이 아니라 컨테이너다」가 여기서 실현된다.
컴포넌트를 바꾸는 것은 `.env` 의 주소 한 줄이지 코드 변경이 아니다.

── 담당표를 «선언»으로 두는 이유 ───────────────────────────────────
`if step == COLLECT: … elif …` 로 쓰면 담당이 코드 흐름에 숨는다. 표로 두면
「이 단계는 누가 하나」가 한 화면에서 읽히고, **아직 담당이 없는 자리도 같이 보인다.**
빈 자리를 감추면 그것은 「구현됐는데 안 도는 것」처럼 보인다.

── 오케스트레이터 안에 있어도 되는 이유 ────────────────────────────
`httpx` 만 쓴다. `ardp.core.pipeline` 도 형제 컴포넌트도 import 하지 않으므로
컴파일되지 않은 이 이미지로 엔진 소스가 새지 않는다 (test_09).

예전 `ardp-runner` 는 그렇지 않았다 — `inprocess` 구현이 파이프라인을 직접 불렀고,
그래서 «엔진 쪽» 컴포넌트여야 했다. 담당을 «찾아 보내는» 일만 남으면 그 제약이 없다.
"""

from __future__ import annotations

from typing import Any

import httpx
from ardp.app.orchestrator.ports import StepNotDispatchable
from ardp.core.contract import StepManifest, StepName, StepRequest, from_dict, to_dict
from pydantic_settings import BaseSettings, SettingsConfigDict


class DispatchSettings(BaseSettings):
    """담당 컴포넌트의 주소. 소스는 루트 `.env` 하나다 (ADR 0004).

    지금 주소가 있는 것은 DataConnector 하나뿐이다. 나머지는 외주 컨테이너가
    붙을 때 키가 는다 — 없는 키를 미리 선언해 두면 「설정했는데 안 된다」와
    「아직 없다」가 구분되지 않는다.
    """

    model_config = SettingsConfigDict(env_prefix="ARDP_", env_file=".env", extra="ignore")

    #: **기본값을 두지 않는다** — 코드에 박힌 주소가 되고, 「교체 = `.env` 한 줄」이
    #: 거짓이 된다. 더 나쁜 것은 키를 빠뜨려도 조용히 뜨는 것이다 (규칙 2).
    connector_url: str
    outsourced_timeout_s: float = 60.0


#: 단계 → 담당 컴포넌트. **빈 자리는 «아직 없다»를 뜻한다.**
#: 외주 컨테이너가 붙으면 그 줄만 채워진다.
COMPONENT_OF: dict[StepName, str] = {
    StepName.COLLECT: "connector",
    StepName.PARSE: "",
    StepName.CHUNK: "",
    StepName.EMBED: "",
    StepName.ANALYZE_SEMANTICS: "",
    StepName.ANALYZE_RELATIONS: "",
    StepName.GOVERN: "",
    StepName.PACKAGE: "",
    StepName.PUBLISH: "",
}

#: 컴포넌트 → (주소 설정 필드, 단계를 받는 경로).
#: 경로가 컴포넌트마다 다른 이유: 컴포넌트는 «자기 도메인의 말»로 API 를 연다.
#: 파이프라인의 어휘로 맞추라고 요구하면 컴포넌트가 파이프라인을 알게 된다.
ENDPOINT_OF: dict[str, tuple[str, str]] = {
    "connector": ("connector_url", "/data-connector/step"),
}


class HttpStepDispatcher:
    """`StepDispatcherPort`. 요청을 옮기기만 한다 — 판단은 담당 컴포넌트가 한다."""

    name = "http"

    def __init__(self, settings: DispatchSettings | None = None) -> None:
        self._settings = settings or DispatchSettings()

    def endpoint_for(self, step: StepName) -> str:
        """담당이 없으면 **여기서 멈춘다.** 어느 단계가 왜 못 도는지 말한다."""
        component = COMPONENT_OF.get(step, "")
        if not component:
            raise StepNotDispatchable(
                f"{step.value}: 담당 컴포넌트가 없다 — 외주 컨테이너가 붙으면 "
                "dispatcher.COMPONENT_OF 의 그 줄을 채운다"
            )
        field, path = ENDPOINT_OF[component]
        base = str(getattr(self._settings, field, "")).rstrip("/")
        if not base:
            raise StepNotDispatchable(
                f"{step.value}: {component} 의 주소가 비어 있다 — "
                f"`.env` 의 ARDP_{field.upper()} 를 확인한다"
            )
        return f"{base}{path}"

    def submit(self, request: StepRequest) -> StepManifest:
        url = self.endpoint_for(StepName.parse(request.step))
        with httpx.Client(timeout=self._settings.outsourced_timeout_s) as client:
            response = client.post(url, json=to_dict(request))
        if response.status_code >= 400:
            # 담당 컴포넌트의 «말»을 그대로 올린다. 여기서 다시 쓰면 원인이 흐려진다.
            raise StepNotDispatchable(
                f"{request.step}: {url} 이 {response.status_code} 로 답했다 — {_detail(response)}"
            )
        return from_dict(StepManifest, response.json())


class ComponentQuery:
    """컴포넌트에 **묻기만** 한다. 실행은 디스패처의 일이다.

    센서가 「어떤 원천이 있는가」를 알아야 파티션을 등록할 수 있다. 그 사실을
    아는 것은 DataConnector 이고(고객이 등록하고 확정한 것), 오케스트레이터는
    스스로 탐색하지 않는다 — 탐색하면 화면에서 확정한 것과 달라질 수 있다.
    """

    def __init__(self, settings: DispatchSettings | None = None) -> None:
        self._settings = settings or DispatchSettings()

    def applied_specs(self) -> list[str]:
        """확정된 수집 정의의 id. **확정되지 않은 것은 원천이 아니다.**"""
        base = self._settings.connector_url.rstrip("/")
        with httpx.Client(timeout=self._settings.outsourced_timeout_s) as client:
            response = client.get(f"{base}/data-connector/specs", params={"state": "applied"})
        response.raise_for_status()
        rows = response.json()
        return [str(row["id"]) for row in rows] if isinstance(rows, list) else []


def _detail(response: httpx.Response) -> str:
    try:
        body: Any = response.json()
    except ValueError:
        return response.text[:200]
    return str(body.get("detail", body))[:200] if isinstance(body, dict) else str(body)[:200]


__all__ = [
    "COMPONENT_OF",
    "ENDPOINT_OF",
    "ComponentQuery",
    "DispatchSettings",
    "HttpStepDispatcher",
]
