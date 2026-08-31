"""문서 -> 텍스트/구조 파이프라인.

- process(): 페이지 전체 OCR -> 라인 텍스트 (하위호환)
- parse():   layout-aware 파싱 -> document.json/md, chunks.jsonl, validation.json, assets/
"""

from __future__ import annotations

import hashlib
import re
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from .assets import save_crop
from .chunker import chunk_document
from .config import PipelineConfig
from .docmodel import DocumentResult, PageResult, PdfBlock, TextSpan
from .docs import load_document
from .docs.pdf import render_pdf
from .export import export_document
from .semantic import build_semantic_units
from .validator import validate_document

if TYPE_CHECKING:  # OCR 런타임(onnxruntime)은 XBRL 경로에 불필요 → import 도 lazy
    from .ocr import OcrEngine

SCHEMA_VERSION = "pipeline-parse-result-v1"


@dataclass
class PageOutput:
    name: str
    source: str                 # 'ocr' | 'native'
    text: str
    lines: list[dict] = field(default_factory=list)


@dataclass
class DocumentOutput:
    file: str
    pages: list[PageOutput]

    @property
    def full_text(self) -> str:
        return "\n\n".join(
            f"===== {p.name} ({p.source}) =====\n{p.text}" for p in self.pages
        )

    def to_dict(self) -> dict:
        return {"file": self.file, "pages": [asdict(p) for p in self.pages]}


@dataclass
class ParseOutput:
    document: DocumentResult
    chunks: list[dict]
    validation: dict
    output_dir: Path


def _slugify(stem: str) -> str:
    slug = re.sub(r"[^0-9A-Za-z가-힣]+", "-", stem).strip("-")
    return slug or "document"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    import json

    with path.open("w", encoding="utf-8") as fp:
        for row in rows:
            fp.write(json.dumps(row, ensure_ascii=False) + "\n")


class DocumentPipeline:
    def __init__(self, cfg: PipelineConfig | None = None) -> None:
        self.cfg = cfg or PipelineConfig()
        self._engine = None      # lazy: XBRL 경로는 OCR 모델 불필요
        self._layout = None      # lazy (무거운 모델)
        self._table = None

    @property
    def engine(self) -> "OcrEngine":
        """OCR 엔진 lazy 생성 — PDF/이미지/Office 경로에서만 초기화.

        import 자체도 여기서 — XBRL 전용 환경은 onnxruntime/OCR·layout 모델 불필요.
        """
        if self._engine is None:
            from .ocr import OcrEngine
            self._engine = OcrEngine(self.cfg)
        return self._engine

    # ----- 하위호환: 전체-페이지 OCR -----
    def process(self, path: str | Path) -> DocumentOutput:
        path = Path(path)
        pages = load_document(path, self.cfg)
        mode = self.cfg.ocr_mode
        outputs: list[PageOutput] = []
        for page in pages:
            if page.image is None:
                # Office 네이티브 텍스트 페이지 (이미지 없음)
                outputs.append(
                    PageOutput(name=page.name, source="native", text=page.native_text)
                )
                continue
            # PDF 텍스트 레이어 fast-path (URD-OCR-001): born-digital 이면 OCR 생략
            native = page.native_text
            use_text = mode == "off" or (mode == "auto" and _text_ok(native, self.cfg))
            if mode != "force" and use_text:
                outputs.append(
                    PageOutput(name=page.name, source="text_layer", text=native)
                )
                continue
            result = self.engine.run(page.image)
            outputs.append(
                PageOutput(
                    name=page.name,
                    source="ocr",
                    text=result.text,
                    lines=[
                        {"text": ln.text, "score": round(ln.score, 4), "box": ln.box}
                        for ln in result.lines
                    ],
                )
            )
        return DocumentOutput(file=str(path), pages=outputs)

    # ----- layout-aware 파싱 -----
    def _ensure_layout_models(self) -> None:
        if self._layout is None:
            from .layout import LayoutAnalyzer
            from .tables import TableRecognizer

            self._layout = LayoutAnalyzer(self.cfg.layout)
            self._table = TableRecognizer(self.engine, self.cfg.table)

    def parse(
        self,
        path: str | Path,
        output_dir: str | Path,
        chunk_size: int = 1200,
        chunk_overlap: int = 150,
        source_meta: "str | Path | dict | None" = None,
    ) -> ParseOutput:
        from .xbrl import is_xbrl_input

        path = Path(path)

        # XBRL 입력(.xbrl 파일 / 패키지 디렉터리 / zip) → 구조화 재무제표 경로
        if is_xbrl_input(path):
            return self._parse_xbrl(
                path, output_dir, chunk_size, chunk_overlap, source_meta)

        if path.suffix.lower() != ".pdf":
            raise ValueError(f"parse() 는 PDF 또는 XBRL 만 지원합니다: {path.suffix}")

        self._ensure_layout_models()
        sha = _sha256(path)
        document_id = f"{_slugify(path.stem)}-{sha[:12]}"
        out_root = Path(output_dir) / document_id

        rendered = render_pdf(path, self.cfg.pdf_render_dpi)
        total = len(rendered)
        # 텍스트 레이어 fast-path: force 가 아니면 위치기반 추출기 준비 (URD-OCR-001)
        text_layer = None
        if self.cfg.ocr_mode != "force":
            from .docs.pdf import PdfTextExtractor
            text_layer = PdfTextExtractor(path, self.cfg.pdf_render_dpi)
        pages: list[PageResult] = []
        try:
            for page_index, (_, image, native) in enumerate(rendered, 1):
                page = self._parse_page(
                    image, page_index, native, out_root, text_layer)
                pages.append(page)
                n_tab = sum(b.block_type == "table" for b in page.blocks)
                n_fig = sum(b.block_type == "figure" for b in page.blocks)
                print(
                    f"  [page {page_index}/{total}] blocks={len(page.blocks)} "
                    f"tables={n_tab} figures={n_fig}",
                    file=sys.stderr, flush=True,
                )
        finally:
            if text_layer is not None:
                text_layer.close()

        document = DocumentResult(
            schema_version=SCHEMA_VERSION,
            document_id=document_id,
            source={"filename": path.name, "path": str(path), "sha256": sha},
            preflight={
                "page_count": len(rendered),
                "sha256": sha,
                "renderer": "pypdfium2",
                "dpi": self.cfg.pdf_render_dpi,
            },
            pages=pages,
            semantic_units=build_semantic_units(pages),
            quality=_quality(pages),
            metadata={"engine": "pp-ocrv5-onnx", "layout": "pp-doclayoutv3"},
        )
        chunks = chunk_document(document, chunk_size, chunk_overlap)
        validation = validate_document(document, chunks)
        export_document(document, chunks, validation, out_root)
        return ParseOutput(document, chunks, validation, out_root)

    def _parse_xbrl(
        self,
        src: Path,
        output_dir: str | Path,
        chunk_size: int,
        chunk_overlap: int,
        source_meta: "str | Path | dict | None" = None,
    ) -> ParseOutput:
        """XBRL 패키지(.xbrl/디렉터리/zip) → 재무제표 본문 표 + 원천 fact + claim 추적층.

        per-document 산출물(결정적): document.json/md, chunks, validation,
        xbrl_facts/xbrl_contexts, **claims/evidence_links/entities**, source_meta.normalized,
        manifest. 시간 버전·충돌·topic 은 cross-document 상태이므로 적재(store) 레이어 몫.
        """
        import datetime as _dt

        from lxml import etree

        from .claims import (build_claims, build_entities, normalize_source_meta)
        from .xbrl import XbrlStatements, find_instance, materialize_package

        src = Path(src)
        label = src.name if src.is_dir() else src.stem
        raw_meta = self._load_source_meta(source_meta)
        collected_at = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
        meta = normalize_source_meta(
            raw_meta, default_source_type="xbrl", collected_at=collected_at)

        with materialize_package(src) as pkg_dir:
            instance = find_instance(pkg_dir)
            if instance is None:
                raise ValueError(f"XBRL instance(.xbrl)를 찾을 수 없습니다: {src}")
            try:
                stmt = XbrlStatements(instance)   # 패키지 전체를 메모리로 eager load
            except etree.XMLSyntaxError as e:
                raise ValueError(f"XBRL 파싱 실패({instance.name}): {e}") from e
            sha = _sha256(instance)

        document_id = f"{_slugify(label)}-{sha[:12]}"
        out_root = Path(output_dir) / document_id
        source = {"filename": src.name, "path": str(src), "sha256": sha,
                  "published_at": meta["published_at"],
                  "collected_at": meta["collected_at"],
                  "source_site": meta["source_site"], "source_url": meta["source_url"]}

        document = stmt.to_document(document_id, source)
        chunks = chunk_document(document, chunk_size, chunk_overlap)
        validation = validate_document(document, chunks)
        validation["xbrl"] = stmt.xbrl_report(rendered_statement_count=len(document.pages))
        export_document(document, chunks, validation, out_root)

        # 원천 데이터 (표는 파생물)
        facts = stmt.emit_facts(source_file=instance.name)
        _write_jsonl(out_root / "xbrl_facts.jsonl", facts)
        _write_jsonl(out_root / "xbrl_contexts.jsonl", stmt.emit_contexts())

        # 의미 추적층 (claim/evidence/entity) — XBRL fact 의 결정적 매핑
        ident, scheme = stmt.primary_entity()
        entity_id = self._resolve_entity_id(meta, ident)
        claims, evidence = build_claims(
            facts, document_id=document_id, entity_id=entity_id, source_meta=meta)
        entities = build_entities(
            entity_id=entity_id, source_meta=meta,
            xbrl_identifier=ident, xbrl_scheme=scheme)
        _write_jsonl(out_root / "claims.jsonl", claims)
        _write_jsonl(out_root / "evidence_links.jsonl", evidence)
        _write_jsonl(out_root / "entities.jsonl", entities)

        import json
        (out_root / "source_meta.normalized.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self._write_manifest(out_root, document_id, src, sha, meta, extra={
            "xbrl_facts": "xbrl_facts.jsonl", "xbrl_contexts": "xbrl_contexts.jsonl",
            "claims": "claims.jsonl", "evidence_links": "evidence_links.jsonl",
            "entities": "entities.jsonl",
            "source_meta": "source_meta.normalized.json",
        })

        print(
            f"  XBRL: 본문 {len(document.pages)}개 / facts {len(facts)} / "
            f"claims {len(claims)} (entity {entity_id}) -> {out_root}",
            file=sys.stderr, flush=True,
        )
        return ParseOutput(document, chunks, validation, out_root)

    @staticmethod
    def _load_source_meta(source_meta) -> dict | None:
        import json

        if source_meta is None:
            return None
        if isinstance(source_meta, dict):
            return source_meta
        p = Path(source_meta)
        if not p.is_file():
            raise ValueError(f"source-meta 파일을 찾을 수 없습니다: {p}")
        return json.loads(p.read_text(encoding="utf-8"))

    @staticmethod
    def _resolve_entity_id(meta: dict, xbrl_identifier: str) -> str:
        hints = meta.get("entity_hints") or []
        if hints and hints[0].get("entity_id"):
            return hints[0]["entity_id"]
        return f"corp_{xbrl_identifier}" if xbrl_identifier else "entity_unknown"

    @staticmethod
    def _write_manifest(out_root: Path, document_id: str, src: Path, sha: str,
                        meta: dict, extra: dict) -> None:
        import json

        outputs = {
            "document": "document.json", "markdown": "document.md",
            "chunks": "chunks.jsonl", "validation": "validation.json", **extra,
        }
        manifest = {
            "document_id": document_id,
            "pipeline_version": "0.1.0",
            "schema_version": "semantic-output-v1",
            "claim_group_key_version": "v1",
            "created_at": meta["collected_at"],
            "input": {"path": str(src), "sha256": sha},
            "source": {k: meta[k] for k in
                       ("source_site", "source_url", "source_type",
                        "document_type", "published_at", "collected_at",
                        "source_priority")},
            "outputs": outputs,
        }
        (out_root / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _parse_page(
        self,
        image: np.ndarray,
        page_no: int,
        native: str,
        out_root: Path,
        text_layer: "object | None" = None,
    ) -> PageResult:
        h, w = image.shape[:2]
        regions = self._layout.analyze(image)
        regions.sort(key=lambda r: (round(r.bbox[1] / 10), r.bbox[0]))

        blocks: list[PdfBlock] = []
        extractors: set[str] = {"layout"}
        img_idx = table_idx = 0

        if not regions:
            # 레이아웃 미검출 -> 텍스트 레이어 우선, 없으면 페이지 전체 OCR
            tl_text = _page_text_layer(text_layer, page_no - 1, self.cfg)
            if tl_text is not None:
                extractors.add("text_layer")
                blocks.append(
                    PdfBlock(
                        block_id="", page_no=page_no, block_type="paragraph",
                        text=tl_text, bbox=[0.0, 0.0, float(w), float(h)],
                        source="pdf_text", confidence=None, spans=[],
                    )
                )
            else:
                res = self.engine.run(image)
                extractors.add("ocr")
                blocks.append(
                    PdfBlock(
                        block_id="", page_no=page_no, block_type="paragraph",
                        text=res.text, bbox=[0.0, 0.0, float(w), float(h)],
                        source="ocr", confidence=_mean_score(res),
                        spans=_spans(res, 0.0, 0.0),
                    )
                )
        for region in regions:
            if region.block_type == "table":
                table_idx += 1
                extractors.add("table")
                crop = image[
                    int(region.bbox[1]):int(region.bbox[3]),
                    int(region.bbox[0]):int(region.bbox[2]),
                ]
                table = self._table.recognize(crop)
                asset = save_crop(image, region.bbox, out_root, page_no, table_idx, "table")
                blocks.append(
                    PdfBlock(
                        block_id="", page_no=page_no, block_type="table",
                        text=table.fallback_text, bbox=region.bbox,
                        source="layout_table", confidence=round(region.score, 4),
                        table=table, asset_path=asset,
                        metadata={"class_name": region.class_name},
                    )
                )
            elif region.block_type == "figure":
                img_idx += 1
                extractors.add("figure")
                asset = save_crop(image, region.bbox, out_root, page_no, img_idx, "img")
                blocks.append(
                    PdfBlock(
                        block_id="", page_no=page_no, block_type="figure",
                        text=None, bbox=region.bbox,
                        source="layout_figure", confidence=round(region.score, 4),
                        asset_path=asset,
                        metadata={"class_name": region.class_name, "role": region.role},
                    )
                )
            else:  # heading / paragraph
                tl_text = _region_text_layer(
                    text_layer, page_no - 1, region.bbox, self.cfg)
                if tl_text is not None:
                    extractors.add("text_layer")
                    blocks.append(
                        PdfBlock(
                            block_id="", page_no=page_no,
                            block_type=region.block_type,
                            text=tl_text, bbox=region.bbox,
                            source="pdf_text", confidence=None, spans=[],
                            metadata={"class_name": region.class_name,
                                      "role": region.role},
                        )
                    )
                else:
                    extractors.add("ocr")
                    crop = image[
                        int(region.bbox[1]):int(region.bbox[3]),
                        int(region.bbox[0]):int(region.bbox[2]),
                    ]
                    res = self.engine.run(crop) if crop.size else None
                    text = res.text if res else ""
                    blocks.append(
                        PdfBlock(
                            block_id="", page_no=page_no,
                            block_type=region.block_type,
                            text=text, bbox=region.bbox,
                            source="ocr",
                            confidence=_mean_score(res) if res else None,
                            spans=_spans(res, region.bbox[0], region.bbox[1])
                            if res else [],
                            metadata={"class_name": region.class_name,
                                      "role": region.role},
                        )
                    )

        for index, block in enumerate(blocks):
            block.block_id = f"p{page_no:04d}-b{index:03d}"

        return PageResult(
            page_no=page_no, width=float(w), height=float(h),
            page_type=_page_type(blocks),
            selected_extractors=sorted(extractors),
            blocks=blocks,
            diagnostics={"region_count": len(regions), "native_text_len": len(native)},
        )


def _text_ok(native: str, cfg) -> bool:
    """페이지 텍스트 레이어가 채택 기준을 만족하는지 (process 용)."""
    from .docs.pdf import text_layer_quality
    return text_layer_quality(
        native, cfg.text_layer_min_chars, cfg.text_layer_max_garbage)


def _page_text_layer(text_layer, page_idx0: int, cfg):
    """레이아웃 미검출 페이지: 텍스트 레이어 전체를 쓸 만하면 반환, 아니면 None."""
    if text_layer is None:
        return None
    from .docs.pdf import text_layer_quality
    cand = text_layer.page_text(page_idx0)
    if cfg.ocr_mode == "off":
        return cand
    if text_layer_quality(cand, cfg.text_layer_min_chars, cfg.text_layer_max_garbage):
        return cand
    return None


def _region_text_layer(text_layer, page_idx0: int, bbox, cfg):
    """텍스트 영역: 위치기반 추출이 쓸 만하면 반환, 아니면 None(→OCR 폴백)."""
    if text_layer is None:
        return None
    from .docs.pdf import text_layer_quality
    cand = text_layer.region_text(page_idx0, bbox)
    if cfg.ocr_mode == "off":
        return cand
    if text_layer_quality(cand, 1, cfg.text_layer_max_garbage):
        return cand
    return None


def _spans(res, ox: float, oy: float) -> list[TextSpan]:
    spans: list[TextSpan] = []
    for ln in res.lines:
        b = np.array(ln.box, dtype=float)
        bbox = [
            float(b[:, 0].min()) + ox, float(b[:, 1].min()) + oy,
            float(b[:, 0].max()) + ox, float(b[:, 1].max()) + oy,
        ]
        spans.append(TextSpan(text=ln.text, bbox=bbox, score=round(float(ln.score), 4)))
    return spans


def _mean_score(res) -> float | None:
    if res is None or not res.lines:
        return None
    return round(sum(ln.score for ln in res.lines) / len(res.lines), 4)


def _page_type(blocks: list[PdfBlock]) -> str:
    types = {b.block_type for b in blocks}
    if not types:
        return "scanned"
    if "table" in types and len(types) > 1:
        return "mixed"
    if types == {"table"}:
        return "table"
    if types <= {"figure"}:
        return "figure"
    if len(types) > 1:
        return "mixed"
    return next(iter(types))


def _quality(pages: list[PageResult]) -> dict:
    scores = [
        b.confidence
        for p in pages for b in p.blocks
        if b.confidence is not None and b.source == "ocr"
    ]
    block_count = sum(len(p.blocks) for p in pages)
    ocr_blocks = sum(b.source == "ocr" for p in pages for b in p.blocks)
    return {
        "block_count": block_count,
        "ocr_block_ratio": round(ocr_blocks / block_count, 4) if block_count else 0.0,
        "mean_ocr_confidence": round(sum(scores) / len(scores), 4) if scores else None,
    }
