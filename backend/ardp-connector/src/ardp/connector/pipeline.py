"""파이프라인이 부르는 인바운드 어댑터 — `ConnectorPort` 구현.

컴포넌트 API(`api.py`)와 **같은 `DataConnectorService` 를 부른다.** 인바운드가 둘일
뿐 로직은 한 벌이다. 그래서 오케스트레이터가 단계로 부르든 화면이 파일 하나를
부르든 결과가 같다 — 로직이 두 벌이 되는 순간 둘은 갈린다.

── 이 파일이 `ardp.core.pipeline` 을 import 해도 되는 이유 ─────────
금지된 것은 «오케스트레이터»가 파이프라인을 import 하는 것이다 (규칙 7).
커넥터는 담당 컴포넌트이고, 단계를 «실행하는» 쪽이다. 단계 실행의 골격
(`StepExecution` — 연산 신원 · 아티팩트 쓰기 · 매니페스트 보관)을 여기서 다시
구현하면 컴포넌트마다 계보의 모양이 달라진다.

── 왜 `documents.jsonl` 이 포인터인가 ──────────────────────────────
예전에는 `SourceDocument.text` 에 원문이 통째로 들어갔다. seed 의 마크다운은
되지만 화면 목업의 512MB 압축 파일은 안 된다. 지금은 원본이 오브젝트 스토리지에
놓이고 레코드에는 `object_key` 와 `source_hash` 만 남는다.

`source_hash` 를 수집 순간에 만드는 것이 중요하다 — 원본을 손에 쥔 그때만
정직하게 계산할 수 있고, DataPack 의 provenance 는 그 값을 뿌리로 삼는다.
"""

from __future__ import annotations

from typing import Any

from ardp.connector.domain import CollectState
from ardp.connector.service import DataConnectorService
from ardp.core.context import Context
from ardp.core.contract import StepManifest, StepRequest
from ardp.core.domain import SourceDocument
from ardp.core.pipeline import execute

#: 원천 축이 가리키는 것. 파티션이 `날짜|spec_id` 이므로 여기 오는 값이 spec id 다.
#: 예전에는 «커넥터 이름»이었다 — 원천이 코드가 아니라 고객 등록물이 되면서 바뀌었다.
SOURCE_AXIS = "spec_id"


class SpecConnector:
    """`ConnectorPort`. **확정된 spec 을 수집 단위로 삼는다.**

    「무엇을 수집할지」는 이미 사람이 정했다 (연결 → 스캔 → 선택 → 확정).
    파이프라인이 다시 고르지 않는다 — 고르면 화면에서 확정한 것과 달라질 수 있고,
    그 차이는 산출물을 열어 봐야 안다.
    """

    name = "spec"

    def __init__(self, service: DataConnectorService) -> None:
        self._service = service

    def list_sources(self) -> list[str]:
        """센서가 파티션을 등록할 때 묻는다. 확정된 것만 원천이다."""
        return [spec.id for spec in self._service.list_specs(applied_only=True)]

    def discover(self) -> list[dict[str, Any]]:
        """무엇을 수집할 «예정»인가. 수집하지 않는다."""
        found: list[dict[str, Any]] = []
        for spec in self._service.list_specs(applied_only=True):
            found.extend(
                {"source": spec.id, "path": target.file.path, "size": target.file.size_bytes}
                for target in self._service.targets_of(spec.id)
            )
        return found

    def ingest(self, specs: list[Any] | None = None) -> list[SourceDocument]:
        """확정된 파일을 오브젝트 스토리지로 옮기고 **포인터 레코드**를 돌려준다.

        이미 수집된 파일은 다시 옮기지 않는다. 재실행이 원본 복사를 반복하면
        시간도 비용도 파일 수에 비례해 늘고, 그 사실은 큰 원천에서만 아프다.
        """
        wanted = [str(s) for s in (specs or self.list_sources())]
        documents: list[SourceDocument] = []
        for spec_id in wanted:
            spec = self._service.get_spec_or_fail(spec_id)
            for target in self._service.targets_of(spec_id):
                row = (
                    target
                    if target.collect_state is CollectState.COLLECTED and target.object_key
                    else self._service.collect_file(spec_id, target.id)
                )
                documents.append(_document_of(row, spec_id, spec.name))
        return documents


def _document_of(row: Any, spec_id: str, spec_name: str) -> SourceDocument:
    """수집된 파일 하나 → `SourceDocument`. **본문은 담지 않는다.**"""
    return SourceDocument(
        source_id=f"{spec_id}/{row.file.path}",
        source_uri=row.object_key,
        source_hash=row.source_hash,
        collected_at=row.collected_at,
        producer=SpecConnector.name,
        media_type=_media_type_of(row.file.ext),
        byte_size=row.file.size_bytes,
        object_key=row.object_key,
        labels={"source": spec_id, "spec": spec_name, "ext": row.file.ext},
    )


#: 확장자 → 미디어 타입. 파싱은 외주 컨테이너의 일이므로 여기서는 «무엇인지»만 말한다.
_MEDIA_TYPES = {
    "pdf": "application/pdf",
    "csv": "text/csv",
    "json": "application/json",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "txt": "text/plain",
    "md": "text/markdown",
    "html": "text/html",
}


def _media_type_of(ext: str) -> str:
    return _MEDIA_TYPES.get(ext.lower(), "application/octet-stream")


def build_context(
    service: DataConnectorService, objects: Any, engine_digest: str = "unset"
) -> Context:
    """단계 실행에 쓸 등록부. **커넥터가 담당하는 것만 들어간다.**

    파싱·임베딩 컴포넌트를 여기 넣지 않는다. 그것들은 자기 단계를 자기가 실행하고,
    이 컨텍스트에 있으면 커넥터가 남의 단계도 돌 수 있게 된다.
    """
    return Context(
        beans={"object": objects, "connector": SpecConnector(service)},
        env={"app.engine_digest": engine_digest},
    ).bind()


def run_step(context: Context, request: StepRequest) -> StepManifest:
    """디스패처가 보낸 단계를 실행한다. 골격은 `ardp.core.pipeline` 것을 그대로 쓴다."""
    return execute(context, request)


__all__ = ["SOURCE_AXIS", "SpecConnector", "build_context", "run_step"]
