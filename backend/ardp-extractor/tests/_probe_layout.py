import sys; sys.path.insert(0, "src")
from pipeline.docs.pdf import render_pdf
from pathlib import Path
pages = render_pdf(Path("data/input/2026022007343593K_02_01.pdf"), dpi=200)
img = pages[0][1]
print("page1 shape:", img.shape)
from rapid_layout import RapidLayout, ModelType
from rapid_layout.utils.typings import RapidLayoutInput
eng = RapidLayout(RapidLayoutInput(model_type=ModelType.PP_DOC_LAYOUTV3))
out = eng(img)
print("regions:", len(out.boxes))
from collections import Counter
print("classes:", Counter(out.class_names))
