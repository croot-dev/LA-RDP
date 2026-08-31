"""변환된 ONNX 모델의 입출력 shape 와 dict 커버리지 점검 (개발 확인용)."""

from __future__ import annotations

import string
import sys
from pathlib import Path

import onnxruntime as ort

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[3]


def main() -> None:
    for name, p in [
        ("det", ROOT / "models/onnx/det.onnx"),
        ("cls", ROOT / "models/onnx/cls.onnx"),
        ("rec", ROOT / "models/onnx/rec_korean.onnx"),
    ]:
        s = ort.InferenceSession(str(p), providers=["CPUExecutionProvider"])
        print(f"== {name} ==")
        for i in s.get_inputs():
            print("  in :", i.name, i.shape, i.type)
        for o in s.get_outputs():
            print("  out:", o.name, o.shape, o.type)

    d = (ROOT / "dicts/korean_v5_dict.txt").read_text(encoding="utf-8").splitlines()
    have_az = all(c in d for c in string.ascii_letters)
    have_dig = all(c in d for c in string.digits)
    print("dict len:", len(d), "| a-zA-Z in dict:", have_az, "| 0-9 in dict:", have_dig)


if __name__ == "__main__":
    main()
