"""산출물 기록 — document.json / document.md / chunks.jsonl / validation.json.

(참조 pdfCleansor/exporter.py 포팅. assets/ 는 파이프라인이 미리 기록한다.)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from .docmodel import DocumentResult, PdfBlock


def export_document(
    document: DocumentResult,
    chunks: List[Dict[str, Any]],
    validation: Dict[str, Any],
    output_dir: Path,
) -> Dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    paths = {
        "json": output_dir / "document.json",
        "markdown": output_dir / "document.md",
        "chunks": output_dir / "chunks.jsonl",
        "validation": output_dir / "validation.json",
        "assets": output_dir / "assets",
    }
    _write_json(paths["json"], document.to_dict())
    paths["markdown"].write_text(to_markdown(document), encoding="utf-8")
    with paths["chunks"].open("w", encoding="utf-8") as stream:
        for chunk in chunks:
            stream.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    _write_json(paths["validation"], validation)
    return paths


def to_markdown(document: DocumentResult) -> str:
    lines = [
        f"# {document.source['filename']}",
        "",
        f"- Document ID: `{document.document_id}`",
        f"- Pages: {len(document.pages)}",
        f"- SHA-256: `{document.source.get('sha256', '')}`",
        "",
    ]
    for unit in document.semantic_units:
        if unit.unit_type == "section":
            lines.extend([f"## {unit.title or unit.text}", ""])
        elif unit.unit_type == "table":
            lines.extend(_table_markdown(document, unit.block_ids[0]))
        elif unit.unit_type == "figure":
            asset = unit.metadata.get("asset_path")
            caption = unit.metadata.get("caption") or "Figure"
            if asset:
                lines.extend([f"![{caption}]({asset})", ""])
        elif unit.text:
            lines.extend([unit.text, ""])
    return "\n".join(lines).strip() + "\n"


def _table_markdown(document: DocumentResult, block_id: str) -> List[str]:
    block = _find_block(document, block_id)
    if not block or not block.table:
        return []
    columns = block.table.columns
    if not columns:
        return ["```text", block.table.fallback_text, "```", ""]
    lines = [
        "| " + " | ".join(columns) + " |",
        "| " + " | ".join("---" for _ in columns) + " |",
    ]
    width = len(columns)
    for row in block.table.rows:
        padded = row + [""] * (width - len(row))
        lines.append("| " + " | ".join(padded[:width]) + " |")
    return lines + [""]


def _find_block(document: DocumentResult, block_id: str) -> PdfBlock | None:
    for page in document.pages:
        for block in page.blocks:
            if block.block_id == block_id:
                return block
    return None


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
