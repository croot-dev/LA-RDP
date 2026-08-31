"""문서 파싱 결과 데이터 모델.

참조 앱(pdfCleansor)의 출력 계약과 키 호환을 유지한다. 단, 우리는 레이아웃+OCR
기반이므로 TextSpan 은 폰트 정보 대신 OCR 점수를 보존하고, TableData 에는
RapidTable HTML 을 추가한다.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

BBox = List[float]  # [x0, y0, x1, y1]


@dataclass
class TextSpan:
    text: str
    bbox: BBox
    score: float


@dataclass
class TableCell:
    row: int
    col: int
    text: str
    bbox: Optional[BBox] = None


@dataclass
class TableData:
    columns: List[str]
    rows: List[List[str]]
    cells: List[TableCell]
    fallback_text: str
    html: str = ""


@dataclass
class PdfBlock:
    block_id: str
    page_no: int
    block_type: str                 # heading | paragraph | table | figure | ...
    text: Optional[str]
    bbox: Optional[BBox]
    source: str                     # 'ocr' | 'layout_table' | 'layout_figure'
    confidence: Optional[float]
    spans: List[TextSpan] = field(default_factory=list)
    table: Optional[TableData] = None
    asset_path: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PageResult:
    page_no: int
    width: float
    height: float
    page_type: str                  # text | table | figure | mixed | scanned
    selected_extractors: List[str]
    blocks: List[PdfBlock]
    diagnostics: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)


@dataclass
class SemanticUnit:
    unit_id: str
    unit_type: str
    text: str
    pages: List[int]
    block_ids: List[str]
    bbox_refs: List[Dict[str, Any]]
    title: Optional[str] = None
    section_path: List[str] = field(default_factory=list)
    parent_unit_id: Optional[str] = None
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DocumentResult:
    schema_version: str
    document_id: str
    source: Dict[str, Any]
    preflight: Dict[str, Any]
    pages: List[PageResult]
    semantic_units: List[SemanticUnit]
    quality: Dict[str, Any]
    metadata: Dict[str, Any] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
