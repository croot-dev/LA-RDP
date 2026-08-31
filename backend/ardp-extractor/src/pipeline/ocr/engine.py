"""OCR 엔진 — 검출 -> (방향분류) -> 인식 오케스트레이션."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ..config import PipelineConfig
from .classifier import TextClassifier
from .detector import TextDetector
from .recognizer import TextRecognizer
from .utils import get_rotate_crop_image, sort_boxes


@dataclass
class OcrLine:
    text: str
    score: float
    box: list[list[int]]  # 4x2 좌표


@dataclass
class OcrResult:
    lines: list[OcrLine]

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


class OcrEngine:
    def __init__(self, cfg: PipelineConfig | None = None) -> None:
        self.cfg = cfg or PipelineConfig()
        nt = self.cfg.num_threads
        self.detector = TextDetector(self.cfg.det, nt)
        self.recognizer = TextRecognizer(self.cfg.rec, nt)
        self.classifier = (
            TextClassifier(self.cfg.cls, nt) if self.cfg.use_cls else None
        )

    def run(self, image: np.ndarray) -> OcrResult:
        """단일 이미지(BGR ndarray)에 대해 OCR 수행."""
        boxes = self.detector.detect(image)
        if not boxes:
            return OcrResult(lines=[])
        boxes = sort_boxes(boxes)

        crops = [get_rotate_crop_image(image, b.astype(np.float32)) for b in boxes]
        if self.classifier is not None:
            crops = self.classifier(crops)

        recognized = self.recognizer(crops)

        lines: list[OcrLine] = []
        for box, (text, score) in zip(boxes, recognized):
            if not text or score < self.cfg.rec.drop_score:
                continue
            lines.append(OcrLine(text=text, score=score, box=box.tolist()))
        return OcrResult(lines=lines)
