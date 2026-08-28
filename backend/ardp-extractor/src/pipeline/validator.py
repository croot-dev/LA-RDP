"""검증 리포트 생성. (참조 pdfCleansor/validator.py 포팅)

페이지/블록/유닛/청크 수와 표·그림·에셋 카운트, 누락 검증 결과를 담는다.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .docmodel import DocumentResult


def validate_document(
    document: DocumentResult, chunks: List[Dict[str, Any]]
) -> Dict[str, Any]:
    errors: List[str] = []
    warnings: List[str] = []
    if len(document.pages) != document.preflight.get("page_count"):
        errors.append("Parsed page count does not match preflight page count.")
    block_ids = [block.block_id for page in document.pages for block in page.blocks]
    if len(block_ids) != len(set(block_ids)):
        errors.append("Duplicate block IDs detected.")
    if any(block.bbox is None for page in document.pages for block in page.blocks):
        warnings.append("Some blocks have no bbox.")
    warnings.extend(
        warning for page in document.pages for warning in page.warnings
    )
    if not document.semantic_units:
        errors.append("No semantic units were produced.")
    if not chunks:
        errors.append("No chunks were produced.")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "metrics": {
            "page_count": len(document.pages),
            "block_count": len(block_ids),
            "semantic_unit_count": len(document.semantic_units),
            "chunk_count": len(chunks),
            "table_count": sum(
                block.block_type == "table"
                for page in document.pages
                for block in page.blocks
            ),
            "figure_count": sum(
                block.block_type == "figure"
                for page in document.pages
                for block in page.blocks
            ),
            "asset_count": sum(
                bool(block.asset_path)
                for page in document.pages
                for block in page.blocks
            ),
        },
    }
