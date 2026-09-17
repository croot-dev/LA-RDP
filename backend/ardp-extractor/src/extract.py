"""처리 본체 — 원본 PDF 1건 → 산출물 6종 + LINEAGE_INFO. HTTP 를 모른다.

    fetch     input_uri 를 읽는다
    parse     pypdfium2 텍스트 레이어 → 줄 → 블록 (OCR · 레이아웃 모델 없음)
    caption   그림을 잘라 ollama VLM 에 설명을 묻는다 (ARDP_OLLAMA_URL 이 있을 때만)
    export    plan.json · blocks.jsonl · document.json · extracted.md
    validate  validation_report.json · 구성명세.json

**품질은 목표가 아니다** — 외주 이미지가 오면 컴포넌트째 교체한다. 지키는 것은 «모양»이다:
산출물 이름 · 필드 · 계보 (contracts/extractor-interface.md §4 · §5).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import re
import shutil
import tempfile
import urllib.request
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c

from .settings import ExtractorSettings
from .storage import Storage
from .version import COMPONENT_VERSION, DESIGN_DOC_ID, DESIGN_DOC_VERSION, PIPELINE_VERSION

log = logging.getLogger("extractor.extract")

SPEC_FILE = "구성명세.json"
GREEN_MIN, YELLOW_MIN = 0.85, 0.5

#: 산출물 이름 → LINEAGE_INFO 의 role (component-surface.md §4.1). primary 는 정확히 하나.
ROLES = {
    "plan.json": "artifact",
    "blocks.jsonl": "artifact",
    "validation_report.json": "report",
    "extracted.md": "artifact",
    "document.json": "primary",
    SPEC_FILE: "spec",
}
#: 구성명세.json 의 files[].role · authoritative — 외주 산출물(record 2.0)의 어휘 그대로.
MANIFEST_ROLES = {
    "plan.json": ("plan", False),
    "blocks.jsonl": ("blocks", True),
    "validation_report.json": ("validation", False),
    "extracted.md": ("markdown", False),
    "document.json": ("document", True),
}


#: 산출물 · 입력의 형식(media type) — status_msg 의 format 으로 나간다.
MEDIA_TYPES = {
    ".json": "application/json",
    ".jsonl": "application/x-ndjson",
    ".md": "text/markdown",
    ".pdf": "application/pdf",
}
#: document.json 의 record_version — 대표 산출물의 스키마 판.
DOCUMENT_RECORD_VERSION = "2.2"

#: 실패 콜백 status_msg.error_code 의 어휘 (정의서 9.3).
ERROR_CODES = (
    "invalid_input",  # input_uri 가 받는 모양이 아니다 (s3:// · 로컬 허용 여부)
    "input_not_found",  # input_uri 에 파일이 없다
    "input_unreadable",  # 읽을 수 없다 (S3 권한 · 연결)
    "unsupported_format",  # PDF 가 아니다
    "corrupt_input",  # PDF 로 열리지 않는다 (깨진 파일)
    "no_text_layer",  # 텍스트를 한 줄도 못 읽었다 (스캔본 — OCR 필요)
    "storage_failed",  # 산출물을 output_uri 에 쓰지 못했다
    "unknown",
)


class ExtractFailure(Exception):
    """분류된 실패 — code 가 콜백 status_msg.error_code 가 된다."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code if code in ERROR_CODES else "unknown"


def media_type(name: str) -> str:
    return MEDIA_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


def run_identity(output_uri: str) -> dict:
    """`s3://버킷/job/{job_id}/{component_id}/{run_id}/` 에서 관리 ID 를 읽는다. 모양이 다르면 null.

    본문에 ID 가 없으므로(interface.md §2.2) 주소 모양이 유일한 출처다 — 추정하지 않고 읽기만 한다.
    """
    match = re.match(r"^s3://[^/]+/job/(\d+)/(\d+)/([^/]+)/$", output_uri)
    if not match:
        return {"job_id": None, "component_id": None, "run_id": None}
    return {"job_id": int(match[1]), "component_id": int(match[2]), "run_id": match[3]}


def failure_status_msg(job: Job, exc: BaseException) -> str:
    """실패 콜백의 status_msg — {error_code, error, document_management}."""
    code = exc.code if isinstance(exc, ExtractFailure) else "unknown"
    return json.dumps(
        {
            "error_code": code,
            "error": str(exc) or type(exc).__name__,
            "document_management": {
                "design_doc_id": DESIGN_DOC_ID,
                "design_doc_version": DESIGN_DOC_VERSION,
                "format": None,
                "record_version": None,
                "url": None,
                "file_size": None,
                "lineage": {**run_identity(job.output_uri), "source_uri": job.input_uri},
            },
        },
        ensure_ascii=False,
    )


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class Job:
    """`POST /{module}/execute` 1건. job_id · run_id 는 없다 — 신원은 주소에 있다."""

    module: str
    input_uri: str
    output_uri: str
    callback_url: str
    parameters: dict


@dataclass
class Step:
    """LINEAGE_INFO 의 steps[] 한 칸 — 실제로 돈 것만 적는다."""

    name: str
    tool: str
    inputs: list[str]
    outputs: list[str] = field(default_factory=list)
    models: list[str] = field(default_factory=list)
    parameters: dict = field(default_factory=dict)
    started_at: str = field(default_factory=now)
    ended_at: str | None = None

    def end(self, outputs: list[str]) -> Step:
        self.ended_at = now()
        self.outputs = outputs
        return self

    def as_dict(self) -> dict:
        body = {k: v for k, v in self.__dict__.items() if v not in ([], {}, None)}
        body.setdefault("inputs", [])
        return body


def review(confidence: float, generated: bool = False) -> dict:
    if generated:
        return {"status": "yellow", "reason": "VLM 이 만든 설명이다 — 원문이 아니다"}
    if confidence >= GREEN_MIN:
        return {"status": "green"}
    if confidence >= YELLOW_MIN:
        return {"status": "yellow", "reason": f"신뢰도가 green 경계({GREEN_MIN}) 미만이다"}
    return {"status": "red", "reason": f"신뢰도가 yellow 경계({YELLOW_MIN}) 미만이다"}


# ── parse ──────────────────────────────────────────────────────────────────────


#: 그림 후보의 크기 — 이보다 작으면 로고 · 아이콘, 페이지의 이 비율보다 크면 배경이다.
FIGURE_MIN_W, FIGURE_MIN_H, FIGURE_MAX_PAGE_RATIO = 60.0, 40.0, 0.5


def find_figures(pdf: pdfium.PdfDocument) -> dict[int, list[dict]]:
    """페이지마다 그림 영역 — 차트(Form XObject)와 그림(이미지 객체).

    - **차트**: 벡터로 그린 차트는 보통 Form XObject 한 덩어리로 들어 있다 (엑셀 · 파워포인트
      차트를 PDF 로 내보낸 모양). 2026-09-17 증권 리포트 샘플의 차트 6개가 전부 이 모양이고
      bbox 가 외주 산출물과 같다.
    - **그림**: 래스터 이미지. 다만 **장식은 뺀다** — 페이지 가장자리에 닿는 것(머리 배너 ·
      블리드)과 여러 페이지에 같은 자리로 되풀이되는 것(머리글 · 바닥글 이미지).
    - 표는 선(path)으로 그려져 여기 안 잡힌다 — 표 인식은 이 샘플 구현의 범위 밖이다.

    좌표는 PDF point, 원점은 왼쪽 위 (`bbox_space = pdf_points`).
    """
    found: dict[int, list[dict]] = {}
    image_places: dict[tuple, int] = {}
    for index in range(len(pdf)):
        page = pdf[index]
        width, height = page.get_size()
        items = []
        for obj in page.get_objects(
            filter=(pdfium_c.FPDF_PAGEOBJ_FORM, pdfium_c.FPDF_PAGEOBJ_IMAGE), max_depth=1
        ):
            left, bottom, right, top = obj.get_pos()
            w, h = right - left, top - bottom
            if (
                w < FIGURE_MIN_W
                or h < FIGURE_MIN_H
                or w * h > width * height * FIGURE_MAX_PAGE_RATIO
            ):
                continue
            kind = "chart" if obj.type == pdfium_c.FPDF_PAGEOBJ_FORM else "figure"
            bbox = [left, height - top, right, height - bottom]
            if kind == "figure":
                touches_edge = (
                    bbox[0] <= 2 or bbox[1] <= 2 or bbox[2] >= width - 2 or bbox[3] >= height - 2
                )
                if touches_edge:
                    continue
                place = tuple(round(v) for v in bbox)
                image_places[place] = image_places.get(place, 0) + 1
            items.append(
                {
                    "kind": kind,
                    "bbox": bbox,
                    "crop": (left, bottom, width - right, height - top),
                }
            )
        found[index] = items
    repeated = {place for place, n in image_places.items() if n > 1}
    for index, items in found.items():
        found[index] = [
            it
            for it in items
            if not (it["kind"] == "figure" and tuple(round(v) for v in it["bbox"]) in repeated)
        ]
    return found


def parse_pdf(path: Path, parameters: dict) -> tuple[list[dict], list[dict], int]:
    """텍스트 조각을 줄로, 줄을 블록으로 묶는다. 차트 · 그림 자리는 chart · figure 블록.

    차트 영역 안의 글자(축 · 범례 라벨)는 문단으로 흩지 않고 그 차트 블록의 text 로 모은다.
    반환: (블록, 그림 후보[블록 · 렌더용 crop], 페이지 수)
    """
    gap_ratio = float(parameters.get("line_gap_ratio", 1.2))
    pdf = pdfium.PdfDocument(str(path))
    regions_by_page = find_figures(pdf)
    blocks: list[dict] = []
    figures: list[dict] = []
    for index in range(len(pdf)):
        page = pdf[index]
        width, height = page.get_size()
        textpage = page.get_textpage()
        regions = regions_by_page[index]
        region_text: list[list[str]] = [[] for _ in regions]
        rects = []
        for i in range(textpage.count_rects()):
            left, bottom, right, top = textpage.get_rect(i)
            text = textpage.get_text_bounded(left, bottom, right, top).strip()
            if not text:
                continue
            box = [left, height - top, right, height - bottom, text]
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            inside = next(
                (
                    k
                    for k, r in enumerate(regions)
                    if r["kind"] == "chart"
                    and r["bbox"][0] <= cx <= r["bbox"][2]
                    and r["bbox"][1] <= cy <= r["bbox"][3]
                ),
                None,
            )
            if inside is None:
                rects.append(box)
            else:
                region_text[inside].append(text)

        # ① 글자 조각 → 줄: 세로 가운데가 같고 가로로 붙은 것끼리.
        rects.sort(key=lambda r: (r[0], r[1]))
        rows: list[list] = []
        for rect in rects:
            mid = (rect[1] + rect[3]) / 2
            for row in rows:
                if abs((row[1] + row[3]) / 2 - mid) <= 3 and -2 <= rect[0] - row[2] <= 12:
                    row[2], row[1], row[3] = rect[2], min(row[1], rect[1]), max(row[3], rect[3])
                    row[4] += " " + rect[4]
                    break
            else:
                rows.append(list(rect))
        rows.sort(key=lambda r: (round(r[1]), r[0]))
        sizes = sorted(r[3] - r[1] for r in rows) or [10.0]
        body_size = sizes[len(sizes) // 2]
        gap = body_size * gap_ratio

        # ② 줄 → 블록: 글자 크기가 같고, 세로 간격이 좁고, 가로로 겹치는 줄끼리.
        groups: list[list] = []
        for row in rows:
            row_height = row[3] - row[1]
            for group in reversed(groups[-6:]):
                same_size = abs(row_height - group[6]) <= body_size * 0.3
                close = 0 <= row[1] - group[3] <= gap
                overlaps = row[0] < group[2] and row[2] > group[0]
                if same_size and close and overlaps:
                    group[0], group[2] = min(group[0], row[0]), max(group[2], row[2])
                    group[3] = row[3]
                    group[4] += " " + row[4]
                    group[5] += 1
                    break
            else:
                groups.append([*row, 1, row_height])

        for x0, y0, x1, y1, raw, count, _ in groups:
            text = re.sub(r"\s+", " ", raw).strip()
            if not re.search(r"[0-9A-Za-z가-힣]", text):
                continue  # 떨어진 구두점 조각
            kind = _kind_of(text, count, y0, y1, height, body_size)
            confidence = 0.9 if kind == "paragraph" else 0.6
            block = {
                "block_id": f"block-{len(blocks) + 1:04d}",
                "type": kind,
                "text": text,
                "page": index + 1,
                "bbox": [round(v, 1) for v in (x0, y0, x1, y1)],
                "epistemic_status": "extracted",
                "source": {"parser": "pdfium-text-layer", "model": None},
                "confidence": confidence,
                "review": review(confidence),
            }
            if kind == "heading":
                block["level"] = 1 if len(text) > 20 else 2
            blocks.append(block)

        for region, texts in zip(regions, region_text, strict=True):
            chart = region["kind"] == "chart"
            label = re.sub(r"\s+", " ", " ".join(texts)).strip()
            block = {
                "block_id": f"block-{len(blocks) + 1:04d}",
                "type": region["kind"],
                "text": label,
                "page": index + 1,
                "bbox": [round(v, 1) for v in region["bbox"]],
                "epistemic_status": "extracted",
                "source": {
                    "parser": "pdfium-form-object" if chart else "pdfium-image-object",
                    "model": None,
                },
                "confidence": 0.7,
                "review": {
                    "status": "yellow",
                    "reason": "차트 — 축 · 범례 글자만 있다" if chart else "그림 — 글자가 없다",
                },
            }
            blocks.append(block)
            figures.append({"block": block, "crop": region["crop"]})
    return blocks, figures, len(pdf)


def _kind_of(text: str, lines: int, y0: float, y1: float, height: float, body: float) -> str:
    if re.fullmatch(r"\d{1,3}", text) and (y0 > height - 60 or y1 < 60):
        return "page_number"
    if y1 < 45:
        return "header"
    if y0 > height - 40:
        return "footer"
    if lines == 1 and (y1 - y0) >= body * 1.4 and len(text) <= 40:
        return "heading"
    return "paragraph"


#: 캡션 질문 — 차트는 무엇 · 기간 · 추세를 묻는다.
#: 수치를 지어내지 않게 «읽히는 것만» 이라고 못 박는다.
PROMPTS = {
    "chart": "이 차트를 한국어 한두 문장으로 설명해줘. 무엇을 나타내는지, "
    "기간과 전체 추세를 포함하고 이미지에서 읽히지 않는 수치는 쓰지 마.",
    "figure": "이 이미지를 한국어 한두 문장으로 설명해줘.",
}


# ── caption ────────────────────────────────────────────────────────────────────


def caption(
    path: Path, figures: list[dict], blocks: list[dict], limit: int, settings: ExtractorSettings
) -> list[str]:
    """그림을 잘라 ollama 에 묻고 caption 블록(generated)을 더한다. 실제로 쓴 모델 목록을 돌려준다.

    CPU 서빙이라 한 장에 20~40초 — `limit` 으로 자른다. 실패해도 문서 처리는 계속한다
    (설명은 부가물이다). 실패 사유는 그 그림 블록의 review 에 남긴다.
    """
    url, model = settings.ollama_url.rstrip("/"), settings.ollama_model_caption
    pdf = pdfium.PdfDocument(str(path))
    used = False
    for fig in figures[:limit]:
        block = fig["block"]
        image = pdf[block["page"] - 1].render(scale=2, crop=fig["crop"]).to_pil()
        buf = io.BytesIO()
        image.save(buf, format="PNG")
        body = {
            "model": model,
            "stream": False,
            "options": {"temperature": 0, "num_ctx": 4096},
            "messages": [
                {
                    "role": "user",
                    "content": PROMPTS[block["type"]],
                    "images": [base64.b64encode(buf.getvalue()).decode()],
                }
            ],
        }
        request = urllib.request.Request(
            url + "/api/chat", json.dumps(body).encode(), {"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                text = json.load(response)["message"]["content"].strip()
        except Exception as exc:  # noqa: BLE001 — 캡션 실패는 문서 실패가 아니다
            log.warning("캡션 실패 %s: %s", block["block_id"], exc)
            block["review"] = {"status": "yellow", "reason": f"캡션 실패: {type(exc).__name__}"}
            continue
        used = True
        blocks.append(
            {
                "block_id": f"block-{len(blocks) + 1:04d}",
                "type": "caption",
                "text": text,
                "page": block["page"],
                "bbox": block["bbox"],
                "epistemic_status": "generated",
                "source": {"parser": f"vlm-caption/{PIPELINE_VERSION}", "model": model},
                "confidence": 0.6,
                "review": review(0.6, generated=True),
                "parent_id": block["block_id"],
            }
        )
    return [model] if used else []


# ── export ─────────────────────────────────────────────────────────────────────


def sections_of(blocks: list[dict]) -> list[dict]:
    body = [b for b in blocks if b["type"] not in ("header", "footer", "page_number")]
    sections: list[dict] = []
    for block in body:
        if block["type"] == "heading" or not sections:
            sections.append({"title": block["text"] or "(제목 없음)", "blocks": []})
        sections[-1]["blocks"].append(block)
    return sections


def export(
    document_id: str,
    source: dict,
    blocks: list[dict],
    page_count: int,
    started_at: str,
    models: list[str],
    parameters: dict,
) -> dict[str, bytes]:
    """산출물 6종 — 이름 → 바이트. 구성명세.json 은 나머지 다섯의 해시를 담으므로 마지막."""
    sections = sections_of(blocks)
    plan = {
        "record_version": "2.0",
        "document_id": document_id,
        "created_at": started_at,
        "input": {
            "file": source["file"],
            "format": "pdf",
            "bytes": source["bytes"],
            "page_count": page_count,
            "encrypted": False,
        },
        "structure": {"strategy": "text_layer", "fallbacks": [], "converted_via": None},
        "parameters": parameters,
        "units": [
            {
                "page": p,
                "mode": "direct",
                "reason": "텍스트 레이어만 읽는다",
                "tasks": ["text_layer"],
            }
            for p in range(1, page_count + 1)
        ],
    }

    def paragraphs(section: dict) -> list[dict]:
        return [b for b in section["blocks"] if b["type"] == "paragraph"]

    document = {
        "record_version": "2.2",
        "document_id": document_id,
        "safe_prefix": document_id,
        "source": {"file": source["file"], "format": "pdf", "sha256": source["sha256"]},
        "status": "success",
        "pages": {"count": page_count, "bbox_space": "pdf_points"},
        "sections": [
            {
                "section_id": f"sec-{i:04d}",
                "title": s["title"],
                "block_range": [s["blocks"][0]["block_id"], s["blocks"][-1]["block_id"]],
                "intent": {"status": "no_signal", "label": None, "signals": [], "hypothesis": None},
            }
            for i, s in enumerate(sections)
        ],
        "summary": [
            {
                "section_id": f"sec-{i:04d}",
                "lines": [b["text"][:200] for b in paragraphs(s)][:2] or [s["title"]],
                "method": "extractive",
                "evidence_block_ids": [b["block_id"] for b in paragraphs(s)][:2],
                "truncated": False,
                "used_generated": False,
            }
            for i, s in enumerate(sections)
        ],
    }
    markdown: list[str] = []
    for s in sections:
        markdown.append(f"## {s['title']}\n")
        markdown.extend(
            b["text"] + "\n" for b in s["blocks"] if b["type"] in ("paragraph", "caption")
        )
        markdown.append("\n")
    counts = {"green": 0, "yellow": 0, "red": 0}
    for b in blocks:
        counts[b["review"]["status"]] += 1
    validation = {
        "record_version": "2.0",
        "document_id": document_id,
        "derived_from": "blocks.jsonl",
        "render": {"file": source["file"], "is_original": True, "bbox_space": "pdf_points"},
        "thresholds": {"green_min": GREEN_MIN, "yellow_min": YELLOW_MIN},
        "totals": {"blocks": len(blocks), **counts},
        "items": [
            {
                "block_id": b["block_id"],
                "status": b["review"]["status"],
                "reason": b["review"].get("reason"),
                "confidence": b["confidence"],
                "locator": {"kind": "page_bbox", "page": b["page"], "bbox": b["bbox"]},
            }
            for b in blocks
        ],
        "truncated": False,
    }

    def dump(obj: object) -> bytes:
        return json.dumps(obj, ensure_ascii=False, indent=2).encode()

    files = {
        "plan.json": dump(plan),
        "blocks.jsonl": "".join(json.dumps(b, ensure_ascii=False) + "\n" for b in blocks).encode(),
        "validation_report.json": dump(validation),
        "extracted.md": "\n".join(markdown).encode(),
        "document.json": dump(document),
    }
    manifest = {
        "record_version": "2.0",
        "document_id": document_id,
        "created_at": now(),
        "processing": {
            "pipeline_version": PIPELINE_VERSION,
            "started_at": started_at,
            "ended_at": now(),
            "parameters": parameters,
            "models": models,
            "warnings": [{"message": "샘플 구현 — OCR · 레이아웃 · 의도 분류를 하지 않는다"}],
            "routing": [
                {"page": p, "planned": "direct", "actual": "direct"}
                for p in range(1, page_count + 1)
            ],
        },
        "files": [
            {
                "name": name,
                "role": MANIFEST_ROLES[name][0],
                "authoritative": MANIFEST_ROLES[name][1],
                "sha256": sha256(data),
                "bytes": len(data),
            }
            for name, data in files.items()
        ]
        + [
            {
                "name": SPEC_FILE,
                "role": "manifest",
                "authoritative": False,
                "sha256": None,
                "bytes": None,
            }
        ],
    }
    files[SPEC_FILE] = dump(manifest)
    return files


# ── 작업 1건 ───────────────────────────────────────────────────────────────────


def process(job: Job, storage: Storage, settings: ExtractorSettings) -> dict:
    """처리하고 «성공» 콜백 본문을 돌려준다. 실패는 ExtractFailure — 워커가 FAILED 로 바꾼다."""
    started_at = now()
    tool = f"ardp-extractor/{PIPELINE_VERSION}"
    workspace = Path(tempfile.mkdtemp(prefix="ardp-extract-"))
    try:
        fetch = Step("fetch", tool, [job.input_uri])
        name = job.input_uri.rstrip("/").rsplit("/", 1)[-1]
        if not name.lower().endswith(".pdf"):
            raise ExtractFailure("unsupported_format", f"PDF 만 받는다: {name}")
        data = _read(storage, job.input_uri)
        local = workspace / name
        local.write_bytes(data)
        source = {"file": name, "bytes": len(data), "sha256": sha256(data)}
        steps = [fetch.end([name])]

        parse = Step(
            "parse",
            f"pypdfium2/{pdfium.V_PYPDFIUM2}",
            [name],
            parameters={"line_gap_ratio": job.parameters.get("line_gap_ratio", 1.2)},
        )
        try:
            blocks, figures, page_count = parse_pdf(local, job.parameters)
        except pdfium.PdfiumError as exc:
            raise ExtractFailure("corrupt_input", f"PDF 로 열리지 않는다: {exc}") from exc
        if not any(b["type"] != "figure" for b in blocks):
            #: 부분 성공은 실패다 (extractor-interface.md §4.1) — 스캔본이거나 입력이 깨졌다.
            raise ExtractFailure(
                "no_text_layer",
                f"텍스트를 한 줄도 못 읽었다 ({page_count}쪽) — 스캔본이거나 깨진 입력",
            )
        steps.append(parse.end(["blocks.jsonl"]))

        limit = int(job.parameters.get("max_captions", 2))
        use_llm = bool(job.parameters.get("use_llm", True))
        models: list[str] = []
        if settings.ollama_url and use_llm and limit > 0 and figures:
            step = Step(
                "caption",
                "ollama/api-chat",
                ["blocks.jsonl"],
                models=[settings.ollama_model_caption],
                parameters={"max_captions": limit, "figures": len(figures)},
            )
            models = caption(local, figures, blocks, limit, settings)
            steps.append(step.end(["blocks.jsonl"]))

        export_step = Step("export", tool, ["blocks.jsonl"])
        files = export(
            Path(name).stem, source, blocks, page_count, started_at, models, job.parameters
        )
        steps.append(
            export_step.end(["plan.json", "blocks.jsonl", "extracted.md", "document.json"])
        )
        steps.append(
            Step("validate", tool, ["blocks.jsonl"], started_at=export_step.ended_at or now()).end(
                ["validation_report.json", SPEC_FILE]
            )
        )

        outputs = []
        for fname, payload in files.items():
            try:
                uri = storage.write(job.output_uri, fname, payload)
            except Exception as exc:  # noqa: BLE001
                raise ExtractFailure("storage_failed", f"{fname} 을 쓰지 못했다: {exc}") from exc
            outputs.append(
                {
                    "uri": uri,
                    "name": fname,
                    "bytes": len(payload),
                    "sha256": "sha256:" + sha256(payload),
                    "role": ROLES[fname],
                    "format": media_type(fname),
                }
            )
        primary = next(o for o in outputs if o["role"] == "primary")
        source_hash = "sha256:" + source["sha256"]
        info = {
            #: 문서관리 정보 — 이 산출물이 «어느 규격 · 어떤 형식 · 어디서 · 얼마나 · 무엇으로부터».
            "document_management": {
                "design_doc_id": DESIGN_DOC_ID,
                "design_doc_version": DESIGN_DOC_VERSION,
                "format": primary["format"],
                "record_version": DOCUMENT_RECORD_VERSION,
                "url": primary["uri"],
                "file_size": primary["bytes"],
                "lineage": {
                    **run_identity(job.output_uri),
                    "source_uri": job.input_uri,
                    "source_format": media_type(name),
                    "source_size": source["bytes"],
                    "source_sha256": source_hash,
                    "steps": [s.name for s in steps],
                    "file_count": len(outputs),
                    "total_size": sum(o["bytes"] for o in outputs),
                },
            },
            "outputs": outputs,
            "inputs": [
                {
                    "uri": job.input_uri,
                    "bytes": source["bytes"],
                    "sha256": source_hash,
                    "format": media_type(name),
                }
            ],
            "steps": [s.as_dict() for s in steps],
            #: 대역 표시 — 외주 이미지로 교체되면 사라진다 (component-surface.md §4.1).
            "stub": True,
        }
        log.info(
            "완료 %s → %s (블록 %d, 캡션 %s)", name, job.output_uri, len(blocks), models or "없음"
        )
        return {
            "status": "COMPLETED",
            "status_msg": json.dumps(info, ensure_ascii=False),
            "output_uri": primary["uri"],
            "component_version": COMPONENT_VERSION,
        }
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def _read(storage: Storage, uri: str) -> bytes:
    try:
        return storage.read(uri)
    except FileNotFoundError as exc:
        raise ExtractFailure("input_not_found", f"입력이 없다: {uri}") from exc
    except ValueError as exc:
        raise ExtractFailure("invalid_input", str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 — boto3 ClientError 등
        code = getattr(exc, "response", {}).get("Error", {}).get("Code", "")
        if code in ("NoSuchKey", "404", "NotFound"):
            raise ExtractFailure("input_not_found", f"입력이 없다: {uri}") from exc
        raise ExtractFailure("input_unreadable", f"입력을 읽지 못했다: {uri} — {exc}") from exc


__all__ = [
    "ERROR_CODES",
    "ExtractFailure",
    "Job",
    "ROLES",
    "SPEC_FILE",
    "export",
    "failure_status_msg",
    "parse_pdf",
    "process",
]
