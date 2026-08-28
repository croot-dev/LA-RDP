"""텍스트 인식 (PP-OCRv5 CRNN/CTC) — onnxruntime.

모델 출력 클래스 = ['blank'] + dict(11945) + [' ']  (= 11947).
CTCLabelDecode 와 동일한 greedy 디코딩.
"""

from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np

from ..config import RecConfig
from .utils import make_session


class TextRecognizer:
    def __init__(self, cfg: RecConfig, num_threads: int = 0) -> None:
        self.cfg = cfg
        self.sess = make_session(str(cfg.model_path), num_threads)
        self.input_name = self.sess.get_inputs()[0].name
        self.charset = self._load_charset(cfg.dict_path, cfg.use_space_char)

    @staticmethod
    def _load_charset(dict_path: Path, use_space_char: bool) -> list[str]:
        chars = dict_path.read_text(encoding="utf-8").splitlines()
        # PaddleOCR 관례: blank 를 맨 앞, space 를 맨 뒤에 추가
        charset = ["blank"] + chars
        if use_space_char:
            charset = charset + [" "]
        return charset

    def _resize_norm(self, img: np.ndarray, max_wh_ratio: float) -> np.ndarray:
        c, h, _ = self.cfg.image_shape
        target_w = int(h * max_wh_ratio)
        ratio = img.shape[1] / float(img.shape[0])
        resize_w = min(int(math.ceil(h * ratio)), target_w)
        resize_w = max(resize_w, 1)
        resized = cv2.resize(img, (resize_w, h)).astype(np.float32)
        resized = resized.transpose(2, 0, 1) / 255.0
        resized -= 0.5
        resized /= 0.5
        padded = np.zeros((c, h, target_w), dtype=np.float32)
        padded[:, :, :resize_w] = resized
        return padded

    def _ctc_decode(self, preds: np.ndarray) -> tuple[str, float]:
        idxs = preds.argmax(axis=1)
        probs = preds.max(axis=1)
        chars: list[str] = []
        sel_probs: list[float] = []
        prev = -1
        for t, idx in enumerate(idxs):
            if idx == 0 or idx == prev:  # blank 또는 직전과 동일 -> 스킵
                prev = idx
                continue
            chars.append(self.charset[idx])
            sel_probs.append(float(probs[t]))
            prev = idx
        text = "".join(chars)
        score = float(np.mean(sel_probs)) if sel_probs else 0.0
        return text, score

    def __call__(self, crops: list[np.ndarray]) -> list[tuple[str, float]]:
        """크롭(BGR) 리스트 -> (텍스트, 신뢰도) 리스트. 입력 순서 유지."""
        results: list[tuple[str, float]] = [("", 0.0)] * len(crops)
        # 가로세로비 기준 정렬해 배치 패딩 낭비를 줄임
        ratios = [c.shape[1] / float(c.shape[0]) for c in crops]
        order = np.argsort(ratios)
        _, h, base_w = self.cfg.image_shape
        for start in range(0, len(crops), self.cfg.batch_num):
            batch_idx = order[start : start + self.cfg.batch_num]
            max_wh_ratio = base_w / h
            for i in batch_idx:
                max_wh_ratio = max(max_wh_ratio, ratios[i])
            inp = np.stack(
                [self._resize_norm(crops[i], max_wh_ratio) for i in batch_idx]
            )
            preds = self.sess.run(None, {self.input_name: inp})[0]
            for k, i in enumerate(batch_idx):
                results[i] = self._ctc_decode(preds[k])
        return results
