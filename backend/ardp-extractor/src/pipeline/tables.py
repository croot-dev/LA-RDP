"""표 인식 — RapidTable(SLANETPLUS)에 자체 OCR 결과를 주입해 표 HTML 생성.

핵심(검증 완료): RapidTable 은 use_ocr=True 일 때만 HTML 생성 분기에 진입하며,
ocr_results 를 함께 주면 내부 rapidocr 엔진 대신 그 결과를 사용한다.
따라서 rapidocr 미설치 환경에서도 ocr_results 주입만으로 안전하게 동작한다.
"""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser

import numpy as np
from rapid_table import RapidTable, ModelType
from rapid_table.utils.typings import RapidTableInput

from .config import TableConfig
from .docmodel import TableCell, TableData
from .ocr import OcrEngine, OcrResult


@dataclass
class _TableResult:
    html: str
    columns: list[str]
    rows: list[list[str]]


class _HtmlTableParser(HTMLParser):
    """RapidTable 이 만든 <table> HTML 을 행렬로 파싱."""

    def __init__(self) -> None:
        super().__init__()
        self.rows: list[list[str]] = []
        self._cur: list[str] | None = None
        self._buf: list[str] = []
        self._in_cell = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._cur = []
        elif tag in ("td", "th"):
            self._in_cell = True
            self._buf = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._cur is not None:
            self._cur.append("".join(self._buf).strip())
            self._in_cell = False
        elif tag == "tr" and self._cur is not None:
            self.rows.append(self._cur)
            self._cur = None

    def handle_data(self, data: str) -> None:
        if self._in_cell:
            self._buf.append(data)


def parse_table_html(html: str) -> tuple[list[str], list[list[str]]]:
    """표 HTML -> (columns, body_rows). 첫 행을 헤더로 사용."""
    parser = _HtmlTableParser()
    parser.feed(html or "")
    rows = [r for r in parser.rows if any(c for c in r)]
    if not rows:
        return [], []
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    return rows[0], rows[1:]


class TableRecognizer:
    def __init__(self, ocr: OcrEngine, config: TableConfig | None = None) -> None:
        self._ocr = ocr
        cfg = config or TableConfig()
        # model_dir_or_path 명시 → rapid_table 은 ModelScope 다운로드를 시도하지 않고
        # 로컬 slanet-plus.onnx 사용. use_ocr=True 지만 rapidocr 미설치라 내부 OCR
        # 엔진은 초기화만 건너뛴다(다운로드 없음). ocr_results 주입으로 동작(URD-OFF-001).
        if not cfg.model_path.exists():
            raise FileNotFoundError(
                f"표 모델이 없습니다: {cfg.model_path}\n"
                "온라인 PC 에서 `python -m pipeline.convert.prepare_models` 실행 후 "
                "models/table/ 를 내부망으로 복사하세요."
            )
        self._engine = RapidTable(
            RapidTableInput(
                model_type=ModelType.SLANETPLUS,
                model_dir_or_path=str(cfg.model_path),
                use_ocr=True,
            )
        )

    def recognize(self, crop: np.ndarray) -> TableData:
        """표 영역 크롭(BGR) -> TableData(columns/rows/cells/fallback_text/html)."""
        ocr_res: OcrResult = self._ocr.run(crop)
        html = ""
        if ocr_res.lines:
            boxes = np.array([ln.box for ln in ocr_res.lines], dtype=np.float32)
            texts = tuple(ln.text for ln in ocr_res.lines)
            scores = tuple(float(ln.score) for ln in ocr_res.lines)
            out = self._engine(crop, [(boxes, texts, scores)])
            html = out.pred_htmls[0] if out.pred_htmls and out.pred_htmls[0] else ""

        columns, body_rows = parse_table_html(html)
        cells = [
            TableCell(row=r_idx, col=c_idx, text=val)
            for r_idx, row in enumerate([columns, *body_rows]) if columns
            for c_idx, val in enumerate(row)
        ]
        all_rows = [columns, *body_rows] if columns else []
        fallback = "\n".join(" | ".join(row) for row in all_rows)
        return TableData(
            columns=columns,
            rows=body_rows,
            cells=cells,
            fallback_text=fallback,
            html=html,
        )
