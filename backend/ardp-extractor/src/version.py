"""버전 — 계보의 협상 조건. 콜백 · `/health` 의 `component_version` 으로 나간다."""

from __future__ import annotations

COMPONENT = "ardp-extractor"

#: 파이프라인(알고리즘)의 판 — 구성명세.json 의 processing.pipeline_version.
PIPELINE_VERSION = "extract-sample-0.1.0"

#: `stub+` 로 시작한다 — 진짜(외주) 구현이 아니라는 것을 숨기지 않는다.
#: `tools/lineage_check.py` 가 이 접두사로 «대역»을 표시한다.
COMPONENT_VERSION = f"stub+{PIPELINE_VERSION}"

#: 모듈 설계 문서 — 이 코드가 따르는 인터페이스 정의서의 번호와 판.
#: 콜백 status_msg 의 document_management 로 나간다 — 산출물이 «어느 규격»으로 만들어졌는지.
#: 정의서(contracts/ARDP_Extractor_인터페이스정의서_OAS3.0.2.docx · extractor-openapi.yaml)의
#: 판을 올리면 여기도 같이 올린다.
DESIGN_DOC_ID = "IF-EX-SPEC-001"
DESIGN_DOC_VERSION = "0.1.0"

__all__ = [
    "COMPONENT",
    "COMPONENT_VERSION",
    "DESIGN_DOC_ID",
    "DESIGN_DOC_VERSION",
    "PIPELINE_VERSION",
]
