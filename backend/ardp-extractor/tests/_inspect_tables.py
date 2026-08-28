"""파싱 산출물의 표 HTML 주입 결과 점검용 임시 스크립트."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

d = Path(sys.argv[1])
doc = json.loads((d / "document.json").read_text(encoding="utf-8"))
tables = [b for p in doc["pages"] for b in p["blocks"] if b["block_type"] == "table"]
filled = [t for t in tables if t["table"]["html"]]
empty = [t for t in tables if not t["table"]["html"]]

print(f"total tables: {len(tables)}  with_html: {len(filled)}  empty: {len(empty)}")
print(f"empty block_ids: {[t['block_id'] for t in empty]}")

for i, t in enumerate(filled[:3]):
    td = t["table"]
    print(f"\n===== table#{i} {t['block_id']} (p{t['page_no']}) =====")
    print(f"columns ({len(td['columns'])}): {td['columns']}")
    print(f"rows: {len(td['rows'])}")
    for r in td["rows"][:6]:
        print("   ", r)
