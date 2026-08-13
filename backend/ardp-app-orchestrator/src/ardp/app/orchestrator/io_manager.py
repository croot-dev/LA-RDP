"""IOManager — 자산·op 사이를 건너는 «봉투»만 나른다.

── 봉투가 무엇인가 ──────────────────────────────────────────────────
자산 A 가 값을 돌려주고 자산 B 가 그것을 입력으로 받으면, 둘은 다른 프로세스
(운영에서는 다른 파드)에서 돈다. 그래서 A 의 반환값을 어딘가 «놓아두고» B 가
«집어와야» 한다. 그 놓아두는 한 덩어리가 봉투다.

봉투에 든 것은 **데이터가 아니라 `StepManifest`** — 「어디에 있는지 + 어떻게
만들어졌는지」다. 실제 산출물(수백 MB)은 담당 컴포넌트가 이미 오브젝트 스토리지에
써 두었고, 봉투는 그 주소를 적은 쪽지다. 그래서 크기 상한이 있다.

── 왜 오브젝트 스토리지가 아니라 여기(dagster DB)인가 ───────────────
**봉투는 기록이 아니라 운반 수단이다.**

권위 있는 기록은 이미 따로 있다 — 단계가 끝날 때 컴포넌트가
`runs/<run_id>/<partition>/<step>/manifest.json` 에 같은 내용을 쓴다
(`ArtifactStore.put_manifest`). 그것이 digest 로 검증되고 계보의 근거가 된다.

봉투를 오브젝트 스토리지에 또 쓰면 **같은 내용이 두 곳에 쌓인다.** 예전 주석이
「Dagster 스토리지를 쓰면 같은 데이터가 두 곳에 생긴다」고 경계한 바로 그 일이,
방향만 반대로 일어나고 있었다.

운반 수단은 운반하는 쪽의 저장소에 둔다. 그래서 얻는 것이 하나 더 있다 —
**오케스트레이터가 오브젝트 스토리지를 아예 모른다.** S3 클라이언트 구현은
`ardp-connector` 안에 한 벌로 남고, 이 이미지는 그것을 import 하지 않는다
(`test_06` · 모듈별 런타임 환경).

── 기본 IOManager 를 반드시 덮는 이유 ──────────────────────────────
`fs_io_manager` 는 반환값을 로컬 디스크에 피클로 쓴다. `K8sRunLauncher` 를 쓰면
각 단계가 다른 파드에서 돌기 때문에 앞 단계가 쓴 로컬 파일을 뒤 단계가 읽을 수 없다.
로컬에서는 되고 운영에서만 깨지는 전형적인 함정이다.

── 타입 왕복 (이전 구조의 버그) ─────────────────────────────────────
예전에는 `asdict()` 로 쓰고 `json.loads()` 로 읽어 **dict 를 돌려줬다.** 받는 쪽
op 의 입력 선언은 `StepManifest` 였으므로, 봉투를 건넌 값은 선언된 타입이 아니었다.
파드를 나누는 순간에만 드러나는 어긋남이다. 지금은 계약이 소유한 코덱
(`ardp.core.contract.codec`) 한 벌로 양방향을 처리한다.
"""

# `from __future__ import annotations` 를 쓰지 않는다 — ResourceDependency 선언이
# 문자열이 되면 리소스 주입이 «조용히» 이루어지지 않는다.
import json
from typing import Any

import dagster as dg
from ardp.app.orchestrator.handoff import HandoffStore
from ardp.core.contract import StepManifest, from_dict, to_dict

#: 봉투 상한. 매니페스트 하나면 충분하다. 넘는다면 실제 데이터를 태우려는 것이다.
MAX_ENVELOPE_BYTES = 16 * 1024


class EnvelopeTooLarge(RuntimeError):
    """봉투에 데이터를 태우려 한 것이다. artifact_uri 로 가리켜야 한다."""


class PointerIOManager(dg.ConfigurableIOManager):
    """봉투를 `dagster` DB 에 둔다. **오브젝트 스토리지를 만지지 않는다.**

    `handoff` 는 **설정만** 갖는다 — 접속 주소와 상한. 실제 읽고 쓰는 일은
    `HandoffStore` 가 하고, 그 안에도 SQL 세 줄뿐이다.
    """

    dsn: str = ""

    @property
    def _store(self) -> HandoffStore:
        return HandoffStore.shared(self.dsn or None)

    def _key(self, context) -> tuple[str, str]:
        """자산 «사이»만이 아니라 `graph_asset` 안의 op 사이도 이 봉투로 건넌다.

        그래서 키를 `asset_key` 로 만들 수 없다 — 중간 op 의 출력에는 자산 키가 없다.
        `step_key`/`name` 은 어느 쪽에서나 있고 한 런 안에서 유일하다.
        """
        return context.run_id, f"{context.step_key}.{context.name}"

    def handle_output(self, context: dg.OutputContext, obj: Any) -> None:
        body = json.dumps(to_dict(obj), ensure_ascii=False).encode("utf-8")

        if len(body) > MAX_ENVELOPE_BYTES:
            raise EnvelopeTooLarge(
                f"{context.asset_key}: 봉투가 {len(body)}바이트다 (상한 {MAX_ENVELOPE_BYTES}). "
                "자산은 데이터가 아니라 StepManifest 를 돌려준다"
            )

        run_id, slot = self._key(context)
        self._store.put(run_id, slot, body)
        context.add_output_metadata(
            {
                "handoff_bytes": len(body),
                "artifact_uri": getattr(obj, "artifact_uri", None) or "",
                "records": getattr(obj, "record_count", 0),
            }
        )

    def load_input(self, context: dg.InputContext) -> StepManifest:
        """**선언된 타입 그대로** 돌려준다. dict 를 돌려주면 봉투가 계약을 깬다."""
        run_id, slot = self._key(context.upstream_output)
        raw = self._store.get(run_id, slot)
        return from_dict(StepManifest, json.loads(raw.decode("utf-8")))
