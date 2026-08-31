"""블록 -> semantic unit 변환. (참조 pdfCleansor/semantic.py 포팅)

heading 은 section_path 를 갱신하고, 연속 paragraph 는 병합 규칙에 따라 합친다.
metadata.role == 'margin' 블록(머리말/꼬리말/페이지번호)은 unit 으로 만들지 않는다.
"""

from __future__ import annotations

import re
from typing import List, Optional

from .docmodel import PageResult, PdfBlock, SemanticUnit

TERMINAL_RE = re.compile(r"[.!?。！？]|(?:다|음|함|됨)\.$")


def build_semantic_units(pages: List[PageResult]) -> List[SemanticUnit]:
    units: List[SemanticUnit] = []
    section_path: List[str] = []
    for page in pages:
        for block in page.blocks:
            if block.metadata.get("role") == "margin":
                continue
            text = (block.text or "").strip()
            if block.block_type == "heading" and text:
                section_path = [text]
            unit_type = _unit_type(block)
            if (
                unit_type == "paragraph"
                and units
                and units[-1].unit_type == "paragraph"
                and _can_merge(units[-1], block)
            ):
                _merge(units[-1], block)
                continue
            units.append(
                SemanticUnit(
                    unit_id=f"unit-{len(units):05d}",
                    unit_type=unit_type,
                    text=text,
                    pages=[block.page_no],
                    block_ids=[block.block_id],
                    bbox_refs=_bbox_refs(block),
                    title=text if unit_type == "section" else None,
                    section_path=list(section_path),
                    metadata={
                        "source": block.source,
                        "confidence": block.confidence,
                        "asset_path": block.asset_path,
                        "table": _table_summary(block),
                    },
                )
            )
    return units


def _unit_type(block: PdfBlock) -> str:
    return {
        "heading": "section",
        "table": "table",
        "figure": "figure",
        "caption": "caption",
        "list": "list",
    }.get(block.block_type, "paragraph")


def _can_merge(previous: SemanticUnit, block: PdfBlock) -> bool:
    if not block.text or not previous.text:
        return False
    if block.page_no - previous.pages[-1] > 1:
        return False
    if TERMINAL_RE.search(previous.text.rstrip()):
        return False
    return len(previous.text) < 1800


def _merge(unit: SemanticUnit, block: PdfBlock) -> None:
    unit.text = f"{unit.text} {block.text}".strip()
    if block.page_no not in unit.pages:
        unit.pages.append(block.page_no)
    unit.block_ids.append(block.block_id)
    unit.bbox_refs.extend(_bbox_refs(block))


def _bbox_refs(block: PdfBlock) -> List[dict]:
    if not block.bbox:
        return []
    return [{"page_no": block.page_no, "bbox": block.bbox}]


def _table_summary(block: PdfBlock) -> Optional[dict]:
    if not block.table:
        return None
    return {
        "columns": block.table.columns,
        "rows": block.table.rows,
    }
