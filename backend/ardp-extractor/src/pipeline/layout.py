"""레이아웃 분석 — RapidLayout(PP-DocLayoutV3) 래핑.

페이지 BGR 이미지에서 레이아웃 영역(표/그림/제목/본문 등)을 검출하고,
각 영역을 우리 block_type 으로 매핑한 LayoutRegion 리스트로 반환한다.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from rapid_layout import RapidLayout, ModelType
from rapid_layout.utils.typings import RapidLayoutInput

from .config import LayoutConfig
from .docmodel import BBox

# PP-DocLayoutV3 클래스 -> (block_type, role)
# role="margin" 은 머리말/꼬리말/페이지번호 등 본문 흐름에서 제외할 영역.
_CLASS_MAP: dict[str, tuple[str, str | None]] = {
    "table": ("table", None),
    "image": ("figure", None),
    "chart": ("figure", None),
    "figure": ("figure", None),
    "seal": ("figure", None),
    "doc_title": ("heading", None),
    "paragraph_title": ("heading", None),
    "figure_title": ("caption", None),
    "abstract": ("paragraph", None),
    "content": ("paragraph", None),
    "text": ("paragraph", None),
    "reference": ("paragraph", None),
    "reference_content": ("paragraph", None),
    "aside_text": ("paragraph", None),
    "vertical_text": ("paragraph", None),
    "algorithm": ("paragraph", None),
    "display_formula": ("paragraph", None),
    "inline_formula": ("paragraph", None),
    "header": ("paragraph", "margin"),
    "footer": ("paragraph", "margin"),
    "header_image": ("figure", "margin"),
    "footer_image": ("figure", "margin"),
    "number": ("paragraph", "margin"),
    "footnote": ("paragraph", "margin"),
    "formula_number": ("paragraph", "margin"),
    "vision_footnote": ("paragraph", "margin"),
}


@dataclass
class LayoutRegion:
    class_name: str
    block_type: str
    role: str | None          # 'margin' 또는 None
    bbox: BBox                # [x0, y0, x1, y1] (페이지 이미지 픽셀 좌표)
    score: float


def _map_class(class_name: str) -> tuple[str, str | None]:
    return _CLASS_MAP.get(class_name, ("paragraph", None))


class LayoutAnalyzer:
    def __init__(self, config: LayoutConfig | None = None) -> None:
        cfg = config or LayoutConfig()
        # model_dir_or_path 를 명시하면 rapid_layout 은 ModelScope 다운로드를 시도하지
        # 않고 해당 로컬 .onnx 를 그대로 사용한다(URD-OFF-001, 오프라인 보장).
        if not cfg.model_path.exists():
            raise FileNotFoundError(
                f"레이아웃 모델이 없습니다: {cfg.model_path}\n"
                "온라인 PC 에서 `python -m pipeline.convert.prepare_models` 실행 후 "
                "models/layout/ 를 내부망으로 복사하세요."
            )
        self._engine = RapidLayout(
            RapidLayoutInput(
                model_type=ModelType.PP_DOC_LAYOUTV3,
                model_dir_or_path=str(cfg.model_path),
            )
        )

    def analyze(self, image: np.ndarray) -> list[LayoutRegion]:
        out = self._engine(image)
        if not out.boxes:
            return []
        scores = out.scores or [1.0] * len(out.boxes)
        names = out.class_names or [""] * len(out.boxes)
        regions: list[LayoutRegion] = []
        for box, name, score in zip(out.boxes, names, scores):
            block_type, role = _map_class(name)
            x0, y0, x1, y1 = (float(v) for v in box[:4])
            regions.append(
                LayoutRegion(
                    class_name=name,
                    block_type=block_type,
                    role=role,
                    bbox=[x0, y0, x1, y1],
                    score=float(score),
                )
            )
        return regions
