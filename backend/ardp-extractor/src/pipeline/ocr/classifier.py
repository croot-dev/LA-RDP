"""텍스트라인 방향 분류 (0도/180도) — onnxruntime.

세로로 뒤집힌 줄을 바로잡아 인식 정확도를 높인다.
"""

from __future__ import annotations

import cv2
import numpy as np

from ..config import ClsConfig
from .utils import make_session


class TextClassifier:
    def __init__(self, cfg: ClsConfig, num_threads: int = 0) -> None:
        self.cfg = cfg
        self.sess = make_session(str(cfg.model_path), num_threads)
        self.input_name = self.sess.get_inputs()[0].name

    def _resize_norm(self, img: np.ndarray) -> np.ndarray:
        c, h, w = self.cfg.image_shape
        ratio = img.shape[1] / float(img.shape[0])
        resize_w = min(int(np.ceil(h * ratio)), w)
        resized = cv2.resize(img, (resize_w, h)).astype(np.float32)
        resized = resized.transpose(2, 0, 1) / 255.0
        resized -= 0.5
        resized /= 0.5
        padded = np.zeros((c, h, w), dtype=np.float32)
        padded[:, :, :resize_w] = resized
        return padded

    def __call__(self, crops: list[np.ndarray]) -> list[np.ndarray]:
        """180도로 판정된 크롭은 뒤집어서 반환 (입력 리스트 순서 유지)."""
        out = list(crops)
        n = len(crops)
        for start in range(0, n, self.cfg.batch_num):
            batch = crops[start : start + self.cfg.batch_num]
            inp = np.stack([self._resize_norm(c) for c in batch])
            probs = self.sess.run(None, {self.input_name: inp})[0]
            for i, prob in enumerate(probs):
                label = int(np.argmax(prob))
                score = float(prob[label])
                if self.cfg.label_list[label] == "180" and score >= self.cfg.thresh:
                    out[start + i] = cv2.rotate(batch[i], cv2.ROTATE_180)
        return out
