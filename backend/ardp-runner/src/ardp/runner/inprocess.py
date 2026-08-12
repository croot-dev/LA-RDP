"""runner.inprocess — JobRunnerPort 의 한 구현. **같은 프로세스에서 엔진을 부른다.**

`autoconfigure` 가 이 모듈의 «유일한 공개 진입점»이다.

── inprocess 와 k8s 가 «같은 계약»이어야 하는 이유 ───────────────────
자산 코드는 어느 쪽이 붙었는지 몰라야 한다. 알게 되면 로컬에서 되고 운영에서
깨지는 코드가 생기고, 그 차이는 배포 후에야 드러난다.

    inprocess  ardp.core.pipeline.execute(ctx, request)          로컬 개발
    k8s        ardp-engine run --step … 을 Job 으로 띄운다        개발서버 · 운영

둘 다 `submit(StepRequest) -> StepManifest` 하나로 끝난다. 그래서 러너를 바꾸는
것은 설정 한 줄이지 코드 변경이 아니다.

── 파이프라인을 import 해도 되는가 ─────────────────────────────────
된다. 금지된 것은 «오케스트레이터»가 파이프라인을 import 하는 것이다 (규칙 7).
러너는 엔진 쪽 컴포넌트이고 엔진 바이너리 안에서 컴파일된다.
"""

from __future__ import annotations

from typing import Any

from ardp.autoconfigure import conditional_on_property
from ardp.core.contract import StepManifest, StepRequest
from ardp.core.pipeline import execute
from ardp.core.pipeline.artifacts import ArtifactStore


class InProcessRunner:
    """엔진 코드를 직접 부른다. 큐도 파드도 없다 — 그래서 스택트레이스가 그대로 보인다."""

    name = "inprocess"

    def __init__(self, watermark_key: str) -> None:
        self._ctx: Any = None
        self._watermark_key = watermark_key
        self._last: StepManifest | None = None

    def bind(self, context: Any) -> None:
        self._ctx = context

    # ── 실행 ─────────────────────────────────────────────────────────
    def submit(self, request: StepRequest) -> StepManifest:
        if self._ctx is None:
            raise RunnerNotBound("컨텍스트가 연결되지 않았다 — bind(context) 가 호출되지 않았다")
        self._last = execute(self._ctx, request)
        return self._last

    def status(self, external_id: str) -> dict[str, Any]:
        run_id, _, step = external_id.partition(":")
        manifest = self.manifest(run_id, step)
        return {
            "external_id": external_id,
            "state": manifest.status if manifest else "unknown",
            "record_count": manifest.record_count if manifest else 0,
        }

    def manifest(self, run_id: str, step: str, partition: str | None = None) -> StepManifest | None:
        return self._store().get_manifest(run_id, partition, step)

    # ── 리포트 — 자산 체크가 «묻는» 것 ───────────────────────────────
    def last_report(self) -> dict[str, Any]:
        """판정 자료이지 데이터 계약이 아니다. 그래서 dict 로 둔다.

        `bypassed_ports` 는 «구현이 아직 없는 포트»를 드러낸다. 스캐폴드 어댑터가
        섞인 채로 production_ready 라고 말하지 않기 위해서다.
        """
        extractor = self._ctx.beans.get("extractor") if self._ctx else None
        bypassed = sorted(
            component
            for component, bean in (self._ctx.beans if self._ctx else {}).items()
            if getattr(bean, "is_stub", False)
        )
        return {
            "production_ready": not bypassed,
            "bypassed_ports": bypassed,
            "embedding": dict(getattr(extractor, "embedding_contract", {}) or {}),
            "last_step": self._last.step if self._last else None,
            "last_run_id": self._last.run_id if self._last else None,
        }

    # ── 센서용 조회 ──────────────────────────────────────────────────
    def list_sources(self) -> list[str]:
        return list(self._ctx.beans["connector"].list_sources()) if self._ctx else []

    def pending_partitions(self, since: str) -> list[tuple[str, str]]:
        """«아직 돌지 않은» 날짜 × 원천. 오케스트레이터는 묻기만 한다."""
        if self._ctx is None:
            return []
        watermark = str(self._ctx.env.get(self._watermark_key, "")) or since
        return [
            (f"{watermark}|{source}", watermark)
            for source in self.list_sources()
            if watermark > since
        ]

    def _store(self) -> ArtifactStore:
        return ArtifactStore(self._ctx.beans["object"])


class RunnerNotBound(RuntimeError):
    """2단계 조립이 끝나기 전에 실행을 시도했다."""


@conditional_on_property("components.runner.binding", having_value="inprocess")
def autoconfigure(props: dict[str, Any]) -> InProcessRunner:
    """조건을 만족할 때만 호출된다. props 는 이 컴포넌트의 설정 서브트리다."""
    return InProcessRunner(watermark_key=str(props.get("watermark_key", "pipeline.watermark")))
