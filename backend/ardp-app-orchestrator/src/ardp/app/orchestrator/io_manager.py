"""IOManager — 자산 사이를 건너는 «봉투»만 나른다.

── 왜 필요한가 (없으면 운영에서 깨진다) ────────────────────────────────
Dagster 의 기본 IOManager(`fs_io_manager`)는 반환값을 로컬 디스크에 피클로 쓴다.
`K8sRunLauncher` 를 쓰면 각 단계가 «다른 파드»에서 돌기 때문에, 앞 단계가 쓴
로컬 파일을 뒤 단계가 읽을 수 없다. 로컬에서는 되고 운영에서만 깨지는 전형적인 함정이다.

── 무엇을 나르는가 ──────────────────────────────────────────────────
**데이터가 아니라 «어디에 있는지 + 어떻게 만들어졌는지»만 나른다** — `StepManifest`.

실제 산출물은 엔진이 `ObjectStorePort` 에 이미 써 두었다. Dagster 는 그것을 다시
옮기지 않는다. 옮기기 시작하면

  · 같은 데이터가 두 곳(우리 저장소 + Dagster 스토리지)에 생기고
  · 엔진을 바꿀 때 Dagster 스토리지에 남은 것이 발목을 잡고
  · 대용량이 오케스트레이터 파드의 메모리를 지나간다

그래서 봉투에 크기 상한을 두고, 넘으면 «조용히 느려지는» 대신 «시끄럽게 실패»시킨다.

── 타입 왕복 (이전 구조의 버그) ─────────────────────────────────────
예전에는 `asdict()` 로 쓰고 `json.loads()` 로 읽어 **dict 를 돌려줬다.** 받는 쪽
op 의 입력 선언은 `StepResult` 였으므로, 봉투를 건넌 값은 선언된 타입이 아니었다.
파드를 나누는 순간에만 드러나는 종류의 어긋남이다. 지금은 계약이 소유한 코덱
(`ardp.core.contract.codec`) 한 벌로 양방향을 처리한다 — 나가는 모양과 들어오는
모양이 같은 코드에서 나온다.
"""

# `from __future__ import annotations` 를 쓰지 않는다 — ResourceDependency 선언이
# 문자열이 되면 리소스 주입이 «조용히» 이루어지지 않는다.
import json
from typing import Any

import dagster as dg
from ardp.app.orchestrator.resources import ArdpResource
from ardp.core.contract import StepManifest, from_dict, to_dict

#: 봉투 상한. 매니페스트 하나면 충분하다. 넘는다면 실제 데이터를 태우려는 것이다.
MAX_ENVELOPE_BYTES = 16 * 1024


class EnvelopeTooLarge(RuntimeError):
    """봉투에 데이터를 태우려 한 것이다. artifact_uri 로 가리켜야 한다."""


class PointerIOManager(dg.ConfigurableIOManager):
    """`ObjectStorePort` 에 위임한다. 두 번째 스토리지 추상화를 만들지 않는다.

    `ardp` 리소스를 **명시적으로 의존 선언**한다. 예전에는 `context.resources.ardp`
    를 그냥 읽었는데, Dagster 는 선언되지 않은 리소스를 IOManager 에 넣어 주지 않는다 —
    로컬 fake 테스트로는 안 잡히고 실제 런에서만 터지는 종류의 누락이었다.
    """

    ardp: dg.ResourceDependency[ArdpResource]
    prefix: str = "dagster/handoff"

    def _key(self, context) -> str:
        """자산 «사이»만이 아니라 `graph_asset` 안의 op 사이도 이 봉투로 건넌다.

        그래서 키를 `asset_key` 로 만들 수 없다 — 중간 op 의 출력에는 자산 키가 없다.
        `step_key`/`name` 은 어느 쪽에서나 있고 한 런 안에서 유일하다.
        """
        return f"{self.prefix}/{context.run_id}/{context.step_key}.{context.name}.json"

    def handle_output(self, context: dg.OutputContext, obj: Any) -> None:
        body = json.dumps(to_dict(obj), ensure_ascii=False).encode("utf-8")

        if len(body) > MAX_ENVELOPE_BYTES:
            raise EnvelopeTooLarge(
                f"{context.asset_key}: 봉투가 {len(body)}바이트다 (상한 {MAX_ENVELOPE_BYTES}). "
                "자산은 데이터가 아니라 StepManifest 를 돌려준다"
            )

        self.ardp.object_store.put_bytes(self._key(context), body)
        context.add_output_metadata(
            {
                "handoff_bytes": len(body),
                "artifact_uri": getattr(obj, "artifact_uri", None) or "",
                "records": getattr(obj, "record_count", 0),
            }
        )

    def load_input(self, context: dg.InputContext) -> StepManifest:
        """**선언된 타입 그대로** 돌려준다. dict 를 돌려주면 봉투가 계약을 깬다."""
        raw = self.ardp.object_store.get_bytes(self._key(context.upstream_output))
        return from_dict(StepManifest, json.loads(raw.decode("utf-8")))
