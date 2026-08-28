"""모든 statement 표의 제목·컬럼·행수 요약."""
from __future__ import annotations
import json, sys
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
d = Path(sys.argv[1])
doc = json.loads((d / "document.json").read_text(encoding="utf-8"))
for p in doc["pages"]:
    head = next((b for b in p["blocks"] if b["block_type"] == "heading"), None)
    tbl = next((b for b in p["blocks"] if b["block_type"] == "table"), None)
    title = head["text"] if head else "?"
    td = tbl["table"]
    print(f"p{p['page_no']}: {title}")
    print(f"    cols={td['columns']}  rows={len(td['rows'])}")
