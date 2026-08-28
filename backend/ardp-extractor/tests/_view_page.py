"""특정 페이지 표 전체 행 출력. 사용: _view_page.py <outdir> <page_no>"""
from __future__ import annotations
import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
d = Path(sys.argv[1])
pno = int(sys.argv[2])
doc = json.loads((d / "document.json").read_text(encoding="utf-8"))
p = doc["pages"][pno - 1]
tbl = next(b for b in p["blocks"] if b["block_type"] == "table")["table"]
print("cols:", tbl["columns"])
for r in tbl["rows"]:
    print("  ", [c.replace("\xa0", ".") for c in r])
