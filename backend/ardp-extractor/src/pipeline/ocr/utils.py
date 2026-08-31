"""OCR 공통 이미지 유틸 (회전 박스 크롭, 박스 정렬, onnxruntime 세션 생성)."""

from __future__ import annotations

import cv2
import numpy as np
import onnxruntime as ort


def make_session(model_path: str, num_threads: int = 0) -> ort.InferenceSession:
    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    if num_threads and num_threads > 0:
        so.intra_op_num_threads = num_threads
    return ort.InferenceSession(
        model_path, sess_options=so, providers=["CPUExecutionProvider"]
    )


def get_rotate_crop_image(img: np.ndarray, points: np.ndarray) -> np.ndarray:
    """4점 박스를 원근변환으로 잘라 정렬된 직사각형 이미지로 반환.

    PaddleOCR get_rotate_crop_image 와 동일한 로직.
    """
    points = points.astype(np.float32)
    img_crop_width = int(
        max(
            np.linalg.norm(points[0] - points[1]),
            np.linalg.norm(points[2] - points[3]),
        )
    )
    img_crop_height = int(
        max(
            np.linalg.norm(points[0] - points[3]),
            np.linalg.norm(points[1] - points[2]),
        )
    )
    pts_std = np.float32(
        [
            [0, 0],
            [img_crop_width, 0],
            [img_crop_width, img_crop_height],
            [0, img_crop_height],
        ]
    )
    M = cv2.getPerspectiveTransform(points, pts_std)
    dst = cv2.warpPerspective(
        img,
        M,
        (img_crop_width, img_crop_height),
        borderMode=cv2.BORDER_REPLICATE,
        flags=cv2.INTER_CUBIC,
    )
    h, w = dst.shape[0:2]
    # 세로로 긴 박스는 90도 회전해 가로 방향으로 정렬
    if h * 1.0 / max(w, 1) >= 1.5:
        dst = np.rot90(dst)
    return dst


def sort_boxes(boxes: list[np.ndarray]) -> list[np.ndarray]:
    """위→아래, 왼→오 순으로 텍스트 박스 정렬 (읽기 순서)."""

    def key(b: np.ndarray) -> tuple[float, float]:
        return (b[:, 1].min(), b[:, 0].min())

    boxes = sorted(boxes, key=key)
    # 같은 줄(세로 위치 비슷) 내에서는 좌→우 재정렬
    for i in range(len(boxes) - 1):
        for j in range(i, -1, -1):
            if (
                abs(boxes[j + 1][:, 1].min() - boxes[j][:, 1].min()) < 10
                and boxes[j + 1][:, 0].min() < boxes[j][:, 0].min()
            ):
                boxes[j], boxes[j + 1] = boxes[j + 1], boxes[j]
            else:
                break
    return boxes
