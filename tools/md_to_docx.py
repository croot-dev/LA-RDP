"""마크다운 명세를 `.docx` 로 만든다 — **정본은 마크다운이고 docx 는 생성물이다.**

── 왜 손으로 docx 를 쓰지 않는가 ────────────────────────────────────
`.docx` 는 zip 안의 XML 이다. diff 가 안 되고, 리뷰에서 「무엇이 바뀌었는지」를
사람이 볼 수 없다. 계약 문서가 그런 상태면 「언제 이렇게 됐지?」에 답할 수 없다.

그래서 `contracts/interface.md` 를 정본으로 두고 이 스크립트가 배포본을 찍는다.
**docx 를 손으로 고치면 다음 생성 때 사라진다.**

── 왜 python-docx 를 안 쓰는가 ─────────────────────────────────────
의존성 하나를 늘리는 값이 없다. docx 는 OOXML 파트 몇 개가 든 zip 이고,
우리가 쓰는 요소(제목 · 문단 · 표 · 코드블록)는 stdlib 로 충분히 만든다.

    uv run python tools/md_to_docx.py contracts/interface.md
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

CONTENT_TYPES = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/word/document.xml"
    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
  <Override PartName="/word/styles.xml"
    ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>
</Types>"""

RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Target="word/document.xml"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/>
</Relationships>"""

DOC_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Target="styles.xml"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"/>
</Relationships>"""

# 한글이 깨지지 않도록 eastAsia 글꼴을 명시한다 — 없으면 뷰어가 임의로 고른다.
STYLES = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<w:styles xmlns:w="{W}">
  <w:docDefaults><w:rPrDefault><w:rPr>
    <w:rFonts w:ascii="Malgun Gothic" w:hAnsi="Malgun Gothic" w:eastAsia="Malgun Gothic"/>
    <w:sz w:val="20"/>
  </w:rPr></w:rPrDefault></w:docDefaults>
  <w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/>
    <w:pPr><w:spacing w:before="0" w:after="240"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="44"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading1"><w:name w:val="heading 1"/>
    <w:pPr><w:outlineLvl w:val="0"/><w:spacing w:before="360" w:after="120"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="32"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading2"><w:name w:val="heading 2"/>
    <w:pPr><w:outlineLvl w:val="1"/><w:spacing w:before="280" w:after="100"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="26"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Heading3"><w:name w:val="heading 3"/>
    <w:pPr><w:outlineLvl w:val="2"/><w:spacing w:before="220" w:after="80"/></w:pPr>
    <w:rPr><w:b/><w:sz w:val="22"/></w:rPr></w:style>
  <w:style w:type="paragraph" w:styleId="Code"><w:name w:val="Code"/>
    <w:pPr><w:shd w:val="clear" w:fill="F4F4F4"/>
      <w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/></w:pPr>
    <w:rPr><w:rFonts w:ascii="D2Coding" w:hAnsi="Consolas" w:eastAsia="D2Coding"/>
      <w:sz w:val="17"/></w:rPr></w:style>
</w:styles>"""


def _runs(text: str) -> str:
    """인라인 마크업을 run 으로 쪼갠다 — **굵게** · `코드` · [링크](경로) 만 다룬다."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # 링크는 «글자»만 남긴다
    out: list[str] = []
    for piece in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not piece:
            continue
        if piece.startswith("**") and piece.endswith("**"):
            body, props = piece[2:-2], "<w:b/>"
        elif piece.startswith("`") and piece.endswith("`"):
            body = piece[1:-1]
            props = (
                '<w:rFonts w:ascii="Consolas" w:hAnsi="Consolas"/>'
                '<w:shd w:val="clear" w:fill="EEEEEE"/>'
            )
        else:
            body, props = piece, ""
        rpr = f"<w:rPr>{props}</w:rPr>" if props else ""
        out.append(f'<w:r>{rpr}<w:t xml:space="preserve">{escape(body)}</w:t></w:r>')
    return "".join(out) or '<w:r><w:t xml:space="preserve"></w:t></w:r>'


def _para(text: str, style: str | None = None) -> str:
    ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
    return f"<w:p>{ppr}{_runs(text)}</w:p>"


def _code_block(lines: list[str]) -> str:
    return "".join(
        f'<w:p><w:pPr><w:pStyle w:val="Code"/></w:pPr>'
        f'<w:r><w:t xml:space="preserve">{escape(line) or " "}</w:t></w:r></w:p>'
        for line in lines
    )


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _table(rows: list[str]) -> str:
    """마크다운 표 → w:tbl. 첫 줄은 머리행, 둘째 줄(구분선)은 버린다."""
    header, body = _cells(rows[0]), [_cells(r) for r in rows[2:]]
    width = max([len(header)] + [len(r) for r in body])

    def cell(text: str, *, bold: bool) -> str:
        para = _para(f"**{text}**" if bold and text else text)
        return (
            '<w:tc><w:tcPr><w:tcW w:w="0" w:type="auto"/>'
            '<w:shd w:val="clear" w:fill="{}"/></w:tcPr>{}</w:tc>'
        ).format("EFEFEF" if bold else "FFFFFF", para)

    def row(values: list[str], *, bold: bool) -> str:
        padded = values + [""] * (width - len(values))
        return "<w:tr>" + "".join(cell(v, bold=bold) for v in padded) + "</w:tr>"

    borders = "".join(
        f'<w:{side} w:val="single" w:sz="4" w:color="BBBBBB"/>'
        for side in ("top", "left", "bottom", "right", "insideH", "insideV")
    )
    return (
        f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/>'
        f"<w:tblBorders>{borders}</w:tblBorders></w:tblPr>"
        + row(header, bold=True)
        + "".join(row(r, bold=False) for r in body)
        + "</w:tbl><w:p/>"
    )


def convert(markdown: str) -> str:
    lines = markdown.splitlines()
    body: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]

        if line.startswith("```"):  # 코드블록
            i += 1
            block: list[str] = []
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i])
                i += 1
            body.append(_code_block(block))
            i += 1
            continue

        if (
            line.lstrip().startswith("|")
            and i + 1 < len(lines)
            and set(lines[i + 1].replace("|", "").replace(" ", "")) <= {"-", ":"}
            and lines[i + 1].strip()
        ):  # 표 (구분선이 있어야 표다)
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            body.append(_table(rows))
            continue

        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            text = line[level:].strip()
            style = {1: "Title", 2: "Heading1", 3: "Heading2"}.get(level, "Heading3")
            body.append(_para(text, style))
        elif line.strip() in ("---", "***"):
            body.append(
                "<w:p><w:pPr><w:pBdr>"
                '<w:bottom w:val="single" w:sz="6" w:color="CCCCCC"/>'
                "</w:pBdr></w:pPr></w:p>"
            )
        elif re.match(r"^\s*[-*]\s+", line):
            body.append(_para("• " + re.sub(r"^\s*[-*]\s+", "", line)))
        elif re.match(r"^\s*\d+\.\s+", line):
            body.append(_para(line.strip()))
        elif line.startswith(">"):
            body.append(_para(line.lstrip("> ").rstrip()))
        elif line.strip():
            body.append(_para(line.strip()))
        else:
            body.append("<w:p/>")
        i += 1

    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:document xmlns:w="{W}"><w:body>' + "".join(body) + "</w:body></w:document>"
    )


def write_docx(md_path: Path, docx_path: Path) -> None:
    document = convert(md_path.read_text("utf-8"))
    #: 고정 타임스탬프. 내용이 같으면 바이트도 같아야 「바뀌었나」를 판별할 수 있다.
    stamp = (2026, 1, 1, 0, 0, 0)
    with zipfile.ZipFile(docx_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in (
            ("[Content_Types].xml", CONTENT_TYPES),
            ("_rels/.rels", RELS),
            ("word/_rels/document.xml.rels", DOC_RELS),
            ("word/styles.xml", STYLES),
            ("word/document.xml", document),
        ):
            info = zipfile.ZipInfo(name, date_time=stamp)
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data.encode("utf-8"))


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: python tools/md_to_docx.py <markdown> [output.docx]")
        return 2
    md = Path(sys.argv[1])
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else md.with_suffix(".docx")
    write_docx(md, out)
    print(f"  {md} → {out}  ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
