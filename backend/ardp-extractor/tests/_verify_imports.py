import numpy; print("numpy", numpy.__version__)
import paddle; print("paddle OK", paddle.__version__)
from rapid_layout import RapidLayout; print("rapid_layout OK")
from rapid_table import RapidTable; print("rapid_table OK")
import sys; sys.path.insert(0, "src")
import cv2
from pipeline.ocr import OcrEngine
img = cv2.imread("data/input/sample_synth.png")
r = OcrEngine().run(img)
print("OCR lines:", len(r.lines), "| sample:", r.lines[0].text if r.lines else "-")
