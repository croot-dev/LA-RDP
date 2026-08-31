"""텍스트 검출 (PP-OCRv5 DB) — onnxruntime.

PaddleOCR 의 DetResizeForTest + DBPostProcess 를 충실히 재현.
"""

from __future__ import annotations

import cv2
import numpy as np
import pyclipper
from shapely.geometry import Polygon

from ..config import DetConfig
from .utils import make_session


class TextDetector:
    def __init__(self, cfg: DetConfig, num_threads: int = 0) -> None:
        self.cfg = cfg
        self.sess = make_session(str(cfg.model_path), num_threads)
        self.input_name = self.sess.get_inputs()[0].name
        self._mean = np.array(cfg.mean, dtype=np.float32).reshape(1, 1, 3)
        self._std = np.array(cfg.std, dtype=np.float32).reshape(1, 1, 3)

    # ── 전처리 ────────────────────────────────────────────────
    def _resize(self, img: np.ndarray) -> tuple[np.ndarray, float, float]:
        h, w = img.shape[:2]
        limit = self.cfg.limit_side_len
        if self.cfg.limit_type == "max":
            ratio = limit / max(h, w) if max(h, w) > limit else 1.0
        else:  # 'min'
            ratio = limit / min(h, w) if min(h, w) < limit else 1.0
        resize_h = max(int(round(h * ratio / 32) * 32), 32)
        resize_w = max(int(round(w * ratio / 32) * 32), 32)
        resized = cv2.resize(img, (resize_w, resize_h))
        return resized, resize_h / h, resize_w / w

    def _normalize(self, img: np.ndarray) -> np.ndarray:
        img = img.astype(np.float32) / 255.0
        img = (img - self._mean) / self._std
        img = img.transpose(2, 0, 1)  # HWC -> CHW
        return img[np.newaxis, ...]

    # ── DB 후처리 ────────────────────────────────────────────
    def _boxes_from_bitmap(
        self, pred: np.ndarray, bitmap: np.ndarray, dest_w: int, dest_h: int
    ) -> list[np.ndarray]:
        height, width = bitmap.shape
        contours, _ = cv2.findContours(
            (bitmap * 255).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )
        boxes: list[np.ndarray] = []
        for contour in contours[: self.cfg.max_candidates]:
            points, sside = self._get_mini_box(contour)
            if sside < self.cfg.min_size:
                continue
            points = np.array(points)
            score = self._box_score(pred, points.reshape(-1, 2))
            if score < self.cfg.box_thresh:
                continue
            box = self._unclip(points)
            if box is None:
                continue
            box, sside = self._get_mini_box(box.reshape(-1, 1, 2))
            if sside < self.cfg.min_size + 2:
                continue
            box = np.array(box)
            box[:, 0] = np.clip(np.round(box[:, 0] / width * dest_w), 0, dest_w)
            box[:, 1] = np.clip(np.round(box[:, 1] / height * dest_h), 0, dest_h)
            boxes.append(box.astype(np.int32))
        return boxes

    @staticmethod
    def _get_mini_box(contour) -> tuple[list, float]:
        bounding = cv2.minAreaRect(contour)
        pts = sorted(list(cv2.boxPoints(bounding)), key=lambda x: x[0])
        # 좌상,우상,우하,좌하 순으로 정렬
        idx1, idx2, idx3, idx4 = 0, 1, 2, 3
        if pts[1][1] > pts[0][1]:
            idx1, idx4 = 0, 1
        else:
            idx1, idx4 = 1, 0
        if pts[3][1] > pts[2][1]:
            idx2, idx3 = 2, 3
        else:
            idx2, idx3 = 3, 2
        box = [pts[idx1], pts[idx2], pts[idx3], pts[idx4]]
        return box, min(bounding[1])

    @staticmethod
    def _box_score(bitmap: np.ndarray, box: np.ndarray) -> float:
        h, w = bitmap.shape
        xmin = np.clip(np.floor(box[:, 0].min()).astype(int), 0, w - 1)
        xmax = np.clip(np.ceil(box[:, 0].max()).astype(int), 0, w - 1)
        ymin = np.clip(np.floor(box[:, 1].min()).astype(int), 0, h - 1)
        ymax = np.clip(np.ceil(box[:, 1].max()).astype(int), 0, h - 1)
        mask = np.zeros((ymax - ymin + 1, xmax - xmin + 1), dtype=np.uint8)
        pts = box.copy()
        pts[:, 0] -= xmin
        pts[:, 1] -= ymin
        cv2.fillPoly(mask, [pts.reshape(-1, 1, 2).astype(np.int32)], 1)
        region = bitmap[ymin : ymax + 1, xmin : xmax + 1]
        if region.size == 0:
            return 0.0
        return float(cv2.mean(region, mask)[0])

    def _unclip(self, box: np.ndarray):
        poly = Polygon(box)
        if poly.length < 1e-6:
            return None
        distance = poly.area * self.cfg.unclip_ratio / poly.length
        offset = pyclipper.PyclipperOffset()
        offset.AddPath(
            [tuple(p) for p in box], pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON
        )
        expanded = offset.Execute(distance)
        if not expanded:
            return None
        return np.array(expanded[0])

    # ── 공개 API ─────────────────────────────────────────────
    def detect(self, img: np.ndarray) -> list[np.ndarray]:
        """원본 이미지(BGR)에서 텍스트 박스 목록(각 4x2 int) 반환."""
        src_h, src_w = img.shape[:2]
        resized, _, _ = self._resize(img)
        inp = self._normalize(resized)
        pred = self.sess.run(None, {self.input_name: inp})[0]
        pred = pred[0, 0]  # (H, W) 확률맵
        bitmap = pred > self.cfg.thresh
        boxes = self._boxes_from_bitmap(pred, bitmap, src_w, src_h)
        return [b for b in boxes if self._valid(b)]

    @staticmethod
    def _valid(box: np.ndarray) -> bool:
        w = np.linalg.norm(box[0] - box[1])
        h = np.linalg.norm(box[0] - box[3])
        return w > 3 and h > 3
