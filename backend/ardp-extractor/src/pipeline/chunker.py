"""semantic unit -> 청크. (참조 pdfCleansor/chunker.py 포팅)

각 청크는 unit_ids/block_ids/pages/bbox_refs/section_path 추적 정보를 보존한다.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List

from .docmodel import DocumentResult


def chunk_document(
    document: DocumentResult, max_chars: int = 1200, overlap_chars: int = 150
) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    for unit in document.semantic_units:
        context = "\n\n".join(unit.section_path)
        body = unit.text
        if unit.unit_type == "figure" and not body:
            body = f"[Figure asset: {unit.metadata.get('asset_path')}]"
        text = (
            f"{context}\n\n{body}".strip()
            if context and body not in unit.section_path
            else body
        )
        for part_index, part in enumerate(
            sliding_chunks(text, max_chars, overlap_chars)
        ):
            chunks.append(
                {
                    "chunk_id": f"{document.document_id}-{unit.unit_id}-c{part_index:03d}",
                    "chunk_type": f"semantic_{unit.unit_type}",
                    "document_id": document.document_id,
                    "text": part,
                    "unit_ids": [unit.unit_id],
                    "block_ids": unit.block_ids,
                    "pages": unit.pages,
                    "bbox_refs": unit.bbox_refs,
                    "section_path": unit.section_path,
                    "char_count": len(part),
                    "metadata": {
                        "source_file": document.source["filename"],
                        **unit.metadata,
                    },
                }
            )
    return chunks


def sliding_chunks(text: str, max_chars: int, overlap: int) -> Iterable[str]:
    text = text.strip()
    if not text:
        return
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            boundaries = [
                text.rfind(token, start, end)
                for token in ("\n\n", "\n", "다. ", ". ", " ")
            ]
            boundary = max(boundaries)
            if boundary > start + max_chars // 2:
                end = boundary + 1
        yield text[start:end].strip()
        if end >= len(text):
            break
        start = max(start + 1, end - overlap)
