import sys; sys.path.insert(0, "src")
import numpy as np
from pathlib import Path
from pipeline.docs.pdf import render_pdf
from pipeline.ocr import OcrEngine
from rapid_layout import RapidLayout, ModelType as LMT
from rapid_layout.utils.typings import RapidLayoutInput
from rapid_table import RapidTable, ModelType as TMT
from rapid_table.utils.typings import RapidTableInput

img = render_pdf(Path("data/input/2026022007343593K_02_01.pdf"), dpi=200)[0][1]
layout = RapidLayout(RapidLayoutInput(model_type=LMT.PP_DOC_LAYOUTV3))
lo = layout(img)
ocr = OcrEngine()
table = RapidTable(RapidTableInput(model_type=TMT.SLANETPLUS, use_ocr=False))

# 첫 table 영역 찾기
idx = [i for i,c in enumerate(lo.class_names) if c=="table"][0]
b = np.array(lo.boxes[idx]).astype(int)
x1,y1,x2,y2 = b[0],b[1],b[2],b[3]
crop = img[y1:y2, x1:x2]
print("table crop:", crop.shape)
res = ocr.run(crop)
print("OCR lines in table:", len(res.lines))
boxes = np.array([l.box for l in res.lines], dtype=np.float32)
texts = tuple(l.text for l in res.lines)
scores = tuple(float(l.score) for l in res.lines)
to = table(crop, [(boxes, texts, scores)])
html = to.pred_htmls[0] if to.pred_htmls else ""
print("HTML len:", len(html))
print(html[:600])

