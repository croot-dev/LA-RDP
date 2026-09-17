"""ARDP Extractor API 인터페이스 정의서(docx)를 만든다 → contracts/ARDP_Extractor_인터페이스정의서_OAS3.0.2.docx

    cd backend/ardp-extractor
    uv run --with pyyaml python scripts/build_spec.py                       # 먼저 YAML
    uv run --with pyyaml --with python-docx python scripts/build_docx.py    # 그다음 docx

- 원본은 `contracts/extractor-openapi.yaml` 이다. 7장(인터페이스 상세) · 8장(스키마) · 부록 A 는 YAML 에서
  그대로 뽑고, 1~6 · 9~11장의 서술만 이 파일에 적는다.
- 서식은 커넥터 정의서(`ARDP_Connector_인터페이스정의서_OAS3.0.2.docx`)를 **틀로** 쓴다 — 스타일 ·
  머리글 · 바닥글 · 번호 매기기를 거기서 가져오고, 본문 서식(맑은 고딕 · 표 색 · 코드 블록)은 같은 값으로
  다시 만든다. 두 정의서가 같은 모양으로 읽히게 하려는 것이다.
- 문장 안의 `**굵게**` · `` `코드` `` 는 커넥터 정의서와 같게 굵게 · Consolas 로 바꾼다.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import docx
import yaml
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

HERE = Path(__file__).resolve().parent
COMPONENT_DIR = HERE.parent
REPO = COMPONENT_DIR.parents[1]
CONTRACTS = REPO / "contracts"
TEMPLATE = CONTRACTS / "ARDP_Connector_인터페이스정의서_OAS3.0.2.docx"
SPEC = CONTRACTS / "extractor-openapi.yaml"
OUT = CONTRACTS / "ARDP_Extractor_인터페이스정의서_OAS3.0.2.docx"
sys.path.insert(0, str(COMPONENT_DIR))

from src.version import COMPONENT_VERSION, DESIGN_DOC_ID, DESIGN_DOC_VERSION  # noqa: E402

DATE = "2026-09-17"
FONT = "맑은 고딕"
MONO = "Consolas"
NAVY, BLUE, BORDER = "1F3864", "2E5FA3", "A6B1C2"
HEAD_FILL, KEY_FILL, CODE_FILL = "DCE6F2", "F2F5FA", "F6F7F9"
PAGE_W = 9026

# ── 저수준: 런 · 문단 · 표 ────────────────────────────────────────────────────


def _el(tag: str, **attrs) -> OxmlElement:
    el = OxmlElement(tag)
    for k, v in attrs.items():
        el.set(qn(f"w:{k}"), str(v))
    return el


def _run(text: str, size: int, bold=False, color=None, mono=False) -> OxmlElement:
    r = _el("w:r")
    rpr = _el("w:rPr")
    if mono:
        rpr.append(_el("w:rFonts", ascii=MONO, hAnsi=MONO, eastAsia=FONT))
    else:
        rpr.append(_el("w:rFonts", ascii=FONT, hAnsi=FONT, eastAsia=FONT, cs=FONT))
    if bold:
        rpr.append(_el("w:b"))
        rpr.append(_el("w:bCs"))
    if color:
        rpr.append(_el("w:color", val=color))
    rpr.append(_el("w:sz", val=size))
    rpr.append(_el("w:szCs", val=size))
    r.append(rpr)
    t = _el("w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    r.append(t)
    return r


INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`)")


def _inline(p: OxmlElement, text: str, size: int, bold=False, color=None) -> None:
    """`**굵게**` · `` `코드` `` 를 런으로 나눈다."""
    for part in INLINE.split(text):
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            _inline(p, part[2:-2], size, bold=True, color=color)
        elif part.startswith("`") and part.endswith("`"):
            p.append(_run(part[1:-1], size - 1, bold=bold, color=color, mono=True))
        else:
            p.append(_run(part, size, bold=bold, color=color))


def _p(
    text="",
    *,
    size=20,
    bold=False,
    color=None,
    style=None,
    before=None,
    after=None,
    line=None,
    jc=None,
    page_break=False,
    bullet=False,
    border_bottom=None,
) -> OxmlElement:
    p = _el("w:p")
    ppr = _el("w:pPr")
    if style:
        ppr.append(_el("w:pStyle", val=style))
    if page_break:
        ppr.append(_el("w:pageBreakBefore"))
    if bullet:
        num = _el("w:numPr")
        num.append(_el("w:ilvl", val=0))
        num.append(_el("w:numId", val=2))
        ppr.append(num)
    if border_bottom:
        bdr = _el("w:pBdr")
        bdr.append(_el("w:bottom", val="single", color=border_bottom, sz=12, space=12))
        ppr.append(bdr)
    spacing = {
        k: v for k, v in (("after", after), ("before", before), ("line", line)) if v is not None
    }
    if spacing:
        ppr.append(_el("w:spacing", **spacing))
    if jc:
        ppr.append(_el("w:jc", val=jc))
    p.append(ppr)
    if text:
        _inline(p, text, size, bold=bold, color=color)
    return p


def _borders(tcpr: OxmlElement, left_color=BORDER, left_sz=4) -> None:
    b = _el("w:tcBorders")
    b.append(_el("w:top", val="single", color=BORDER, sz=4))
    b.append(_el("w:left", val="single", color=left_color, sz=left_sz))
    b.append(_el("w:bottom", val="single", color=BORDER, sz=4))
    b.append(_el("w:right", val="single", color=BORDER, sz=4))
    tcpr.append(b)


def _table(widths: list[int]) -> OxmlElement:
    tbl = _el("w:tbl")
    tpr = _el("w:tblPr")
    tpr.append(_el("w:tblW", type="dxa", w=sum(widths)))
    tb = _el("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tb.append(_el(f"w:{side}", val="single", color="auto", sz=4))
    tpr.append(tb)
    tbl.append(tpr)
    grid = _el("w:tblGrid")
    for w in widths:
        grid.append(_el("w:gridCol", w=w))
    tbl.append(grid)
    return tbl


def _cell(text: str, width: int, *, fill=None, bold=False, center=False) -> OxmlElement:
    tc = _el("w:tc")
    pr = _el("w:tcPr")
    pr.append(_el("w:tcW", type="dxa", w=width))
    _borders(pr)
    if fill:
        pr.append(_el("w:shd", fill=fill, color="auto", val="clear"))
    mar = _el("w:tcMar")
    for side, w in (("top", 60), ("left", 100), ("bottom", 60), ("right", 100)):
        mar.append(_el(f"w:{side}", type="dxa", w=w))
    pr.append(mar)
    pr.append(_el("w:vAlign", val="center"))
    tc.append(pr)
    lines = str(text).split("\n") if text not in (None, "") else [""]
    for line in lines:
        tc.append(
            _p(
                line,
                size=18,
                bold=bold,
                before=0,
                after=0,
                line=270,
                jc="center" if center else None,
            )
        )
    return tc


def _row(cells: list[OxmlElement], header=False) -> OxmlElement:
    tr = _el("w:tr")
    trpr = _el("w:trPr")
    trpr.append(_el("w:cantSplit"))
    if header:
        trpr.append(_el("w:tblHeader"))
    tr.append(trpr)
    for c in cells:
        tr.append(c)
    return tr


def grid(headers: list[str], rows: list[list], widths: list[int], center_cols=()) -> OxmlElement:
    """머리행이 있는 표 — 커넥터 정의서의 목록 · 필드 · 응답 표."""
    tbl = _table(widths)
    tbl.append(
        _row(
            [
                _cell(h, w, fill=HEAD_FILL, bold=True, center=True)
                for h, w in zip(headers, widths, strict=True)
            ],
            True,
        )
    )
    for r in rows:
        tbl.append(
            _row(
                [
                    _cell(v, w, center=i in center_cols)
                    for i, (v, w) in enumerate(zip(r, widths, strict=True))
                ]
            )
        )
    return tbl


def kv(rows: list[tuple[str, str]], widths=(2200, 6826)) -> OxmlElement:
    """왼쪽 열이 이름인 표 — 문서 정보 · 인터페이스 머리 · 요청 본문."""
    tbl = _table(list(widths))
    for k, v in rows:
        tbl.append(_row([_cell(k, widths[0], fill=KEY_FILL, bold=True), _cell(v, widths[1])]))
    return tbl


def code(text: str) -> OxmlElement:
    """코드 블록 — 한 칸 표, 왼쪽 파란 선, 회색 바탕, Consolas 8pt."""
    tbl = _table([PAGE_W])
    tr = _el("w:tr")
    tc = _el("w:tc")
    pr = _el("w:tcPr")
    pr.append(_el("w:tcW", type="dxa", w=PAGE_W))
    _borders(pr, left_color=BLUE, left_sz=18)
    pr.append(_el("w:shd", fill=CODE_FILL, color="auto", val="clear"))
    mar = _el("w:tcMar")
    for side, w in (("top", 100), ("left", 160), ("bottom", 100), ("right", 120)):
        mar.append(_el(f"w:{side}", type="dxa", w=w))
    pr.append(mar)
    tc.append(pr)
    for line in text.rstrip("\n").split("\n"):
        p = _el("w:p")
        ppr = _el("w:pPr")
        ppr.append(_el("w:spacing", after=0, before=0, line=240))
        p.append(ppr)
        p.append(_run(line if line else " ", 16, mono=True))
        tc.append(p)
    tr.append(tc)
    tbl.append(tr)
    return tbl


# ── 문서 조립 ─────────────────────────────────────────────────────────────────


class Doc:
    def __init__(self) -> None:
        self.doc = docx.Document(str(TEMPLATE))
        self.body = self.doc.element.body
        self.template_kids = list(self.body.iterchildren())
        self.sect = self.template_kids[-1]
        for kid in self.template_kids[:-1]:
            self.body.remove(kid)
        self.toc: list[tuple[int, str]] = []

    def add(self, el: OxmlElement) -> None:
        self.sect.addprevious(el)

    def h1(self, text: str) -> None:
        self.toc.append((1, text))
        self.add(_p(text, size=32, bold=True, color=NAVY, style="Heading1", page_break=True))

    def h2(self, text: str) -> None:
        self.toc.append((2, text))
        self.add(_p(text, size=26, bold=True, color=BLUE, style="Heading2", before=240, after=80))

    def h3(self, text: str) -> None:
        self.add(_p(text, size=22, bold=True, color=NAVY, style="Heading3", before=200, after=60))

    def label(self, text: str) -> None:
        self.add(_p(text, size=20, bold=True, color=NAVY, before=160, after=60))

    def text(self, text: str) -> None:
        self.add(_p(text, size=20, before=60, after=100, line=320))

    def bullets(self, items: list[str]) -> None:
        for item in items:
            self.add(
                _p(item, size=20, style="ListParagraph", bullet=True, before=30, after=30, line=300)
            )

    def markdown(self, md: str) -> None:
        """YAML description(마크다운 조금) → 문단 · 글머리표 · 소제목."""
        for block in re.split(r"\n\s*\n", md.strip()):
            lines = block.split("\n")
            if all(line.startswith("- ") for line in lines):
                self.bullets([line[2:] for line in lines])
            elif lines[0].startswith("### "):
                self.label(lines[0][4:])
                if lines[1:]:
                    self.markdown("\n".join(lines[1:]))
            elif (
                lines[0].endswith(":")
                and all(line.startswith("- ") for line in lines[1:])
                and lines[1:]
            ):
                self.text(lines[0])
                self.bullets([line[2:] for line in lines[1:]])
            else:
                self.text(" ".join(lines))

    def table(self, el: OxmlElement) -> None:
        self.add(el)

    def gap(self, after=120) -> None:
        self.add(_p(before=0, after=after))

    # 표지 · 머리글 · 목차 — 커넥터 정의서의 첫 11개 요소와 같은 모양
    def cover(self, meta: list[tuple[str, str]], history: list[list[str]]) -> None:
        self.add(_p(before=0, after=2400))
        self.add(_p("INTERFACE SPECIFICATION", size=22, bold=True, color=BLUE, after=200))
        self.add(_p("ARDP Extractor API", size=60, bold=True, color=NAVY, after=60))
        self.add(
            _p("인터페이스 정의서", size=60, bold=True, color=NAVY, after=240, border_bottom=BLUE)
        )
        self.add(
            _p(
                "OpenAPI Specification 3.0.2 기반 · ardp-extractor 컴포넌트 관점",
                size=26,
                color="555555",
                before=240,
                after=2600,
            )
        )
        self.add(kv(meta))
        self.add(_p(before=0, after=400))
        self.add(_p("개정 이력", size=30, bold=True, color=NAVY, after=160))
        self.add(
            grid(
                ["버전", "일자", "변경 내용", "작성자"],
                history,
                [1200, 1600, 4626, 1600],
                (0, 1, 3),
            )
        )
        self.add(_p(before=0, after=400))
        self.add(_p("목차", size=30, bold=True, color=NAVY, after=160))
        self._toc_anchor = _p(before=0, after=0)
        self.add(self._toc_anchor)

    def finish_toc(self) -> None:
        """목차 — 제목 목록을 문단으로 넣는다 (필드 아님).

        목차 필드는 Word 가 열 때 갱신하지만, 갱신하지 않는 뷰어(LibreOffice · 미리보기 · 변환기)는 필드 명령
        (`TOC \\o …`)을 글자로 보여 준다 — 커넥터 정의서가 그렇다. 쪽 번호는 없지만 어디서나 같게 읽힌다.
        """
        for level, title in self.toc:
            entry = _p(
                title,
                size=20 if level == 1 else 19,
                bold=level == 1,
                before=80 if level == 1 else 0,
                after=20,
                line=280,
            )
            if level == 2:
                entry.find(qn("w:pPr")).append(_el("w:ind", left=400))
            self._toc_anchor.addprevious(entry)
        self._toc_anchor.getparent().remove(self._toc_anchor)

    def header(self, text: str, right: str) -> None:
        for section in self.doc.sections:
            p = section.header.paragraphs[0]
            runs = p.runs
            runs[0].text = text
            runs[1].text = right if right.startswith("\t") else "\t" + right
            for extra in runs[2:]:
                extra._element.getparent().remove(extra._element)

    def save(self) -> None:
        props = self.doc.core_properties
        props.title = "ARDP Extractor API 인터페이스 정의서"
        props.subject = f"{DESIGN_DOC_ID} v{DESIGN_DOC_VERSION}"
        props.author = "ARDP 플랫폼팀 (AX3)"
        props.keywords = "ARDP, extractor, OpenAPI 3.0.2, interface"
        self.doc.save(str(OUT))


# ── 스키마 → 표 ───────────────────────────────────────────────────────────────


def ref_name(schema: dict) -> str | None:
    ref = schema.get("$ref")
    return ref.rsplit("/", 1)[-1] if ref else None


def type_of(schema: dict, schemas: dict) -> str:
    if name := ref_name(schema):
        return name
    t = schema.get("type", "object")
    if t == "array":
        return f"array<{type_of(schema.get('items', {}), schemas)}>"
    if fmt := schema.get("format"):
        return f"{t}({fmt})"
    return t


def constraints(schema: dict) -> str:
    parts = []
    if "enum" in schema:
        parts.append("enum: " + " | ".join(str(v) for v in schema["enum"]))
    if "default" in schema:
        parts.append(f"기본값: {json.dumps(schema['default'], ensure_ascii=False)}")
    if "minimum" in schema:
        parts.append(f"최솟값: {schema['minimum']}")
    if schema.get("nullable"):
        parts.append("nullable")
    return " · ".join(parts)


def example_of(schema: dict) -> str:
    """표 칸의 예시 — 긴 주소는 가운데를 줄인다(전문은 요청 · 응답 예시 코드 블록에 있다)."""
    if "example" not in schema:
        return ""
    ex = schema["example"]
    text = ex if isinstance(ex, str) else json.dumps(ex, ensure_ascii=False)
    return text if len(text) <= 28 else text[:16] + "…" + text[-10:]


def field_rows(schema: dict, schemas: dict) -> list[list[str]]:
    required = set(schema.get("required", []))
    rows = []
    for name, prop in schema.get("properties", {}).items():
        target = schemas.get(ref_name(prop) or "", {}) if ref_name(prop) else {}
        desc = prop.get("description") or (
            target.get("description", "") if target.get("type") != "object" else ""
        )
        rows.append(
            [
                f"`{name}`",
                type_of(prop, schemas),
                "Y" if name in required else "N",
                desc,
                constraints(prop),
                example_of(prop),
            ]
        )
    return rows


FIELD_HEAD = ["필드명", "타입", "필수", "설명", "제약 조건", "예시"]
FIELD_W = [2000, 1750, 550, 2581, 950, 1195]
RESP_HEAD = ["HTTP 상태", "설명", "Media Type", "스키마", "응답 헤더"]
RESP_W = [900, 4026, 1600, 1500, 1000]


def responses_rows(responses: dict) -> list[list[str]]:
    rows = []
    for status, resp in responses.items():
        content = resp.get("content", {})
        media = next(iter(content), "-")
        schema = content.get(media, {}).get("schema", {}) if content else {}
        rows.append(
            [
                str(status),
                resp.get("description", ""),
                media,
                ref_name(schema) or ("-" if not schema else schema.get("type", "-")),
                ", ".join(resp.get("headers", {})) or "-",
            ]
        )
    return rows


def pretty(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2)


# ── 본문 ─────────────────────────────────────────────────────────────────────


def build() -> None:
    spec = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    schemas = spec["components"]["schemas"]
    ops = [
        (path, method, op)
        for path, item in spec["paths"].items()
        for method, op in item.items()
        if isinstance(op, dict) and "x-ardp-id" in op
    ]
    ops.sort(key=lambda t: t[2]["x-ardp-id"])
    callers = {
        "orchestrator": "오케스트레이터",
        "gateway": "app-api(Swagger 취합)",
        "ops": "운영 · 모니터링",
    }

    d = Doc()
    d.header("ARDP Extractor API 인터페이스 정의서", f"{DESIGN_DOC_ID} · v{DESIGN_DOC_VERSION}")
    d.cover(
        [
            ("문서 번호", DESIGN_DOC_ID),
            ("문서 버전", f"v{DESIGN_DOC_VERSION}"),
            ("작성일", DATE),
            ("작성자", "ARDP 플랫폼팀 (AX3)"),
            ("문서 상태", f"초안 (Draft) — 샘플 구현 {COMPONENT_VERSION} 기준"),
            (
                "준거 규격",
                "OpenAPI Specification 3.0.2 · contracts/interface.md §2.2 · "
                "contracts/component-surface.md · contracts/extractor-interface.md",
            ),
        ],
        [
            [
                f"v{DESIGN_DOC_VERSION}",
                DATE,
                "초안. 추출기 인터페이스 3개 · 콜백 1개 · 콜백 status_msg 의 문서관리 정보"
                "(모듈설계문서 판 · 형식 · lineage · url · 파일 크기) · 오케스트레이터 연동 · 산출물 규격 정리",
                "ARDP 플랫폼팀 (AX3)",
            ]
        ],
    )

    # 1. 개요
    d.h1("1. 개요")
    d.h2("1.1 목적")
    d.text(
        "본 문서는 ARDP(AI Ready Data Platform) 의 추출 컴포넌트(`ardp-extractor`)가 여는 HTTP 인터페이스 규격을 "
        "정의한다. 추출기를 부르는 오케스트레이터의 개발자, 추출기를 구현 · 교체하는 쪽(외주), 그리고 산출물을 "
        "이어 받는 다음 단계(domain-agent · packager)가 같은 규격을 기준으로 개발 · 검증하는 것이 목적이다."
    )
    d.text(
        "특히 7.2 의 콜백(EX-CB-001)은 **성공코드(`status`)와 성공메시지(`status_msg`)** 의 모양을 정한다. "
        "성공메시지에는 공통 계보 정보(LINEAGE_INFO) 위에 **문서관리 정보(`document_management`)** — 모듈설계문서 "
        "판 · 형식 · lineage · url · 파일 크기 — 가 실린다. 10장은 지금 코드 기준으로 오케스트레이터가 추출기의 "
        "무엇을 어떻게 부르고 읽는지를 적는다."
    )
    d.h2("1.2 준거 규격")
    d.text(
        "본 문서의 구성과 용어는 OpenAPI Specification(OAS) 3.0.2 를 따른다. 각 장은 OAS 의 OpenAPI Object 를 "
        "구성하는 필드에 1:1 로 대응하며, 부록 A 의 OpenAPI 문서(YAML, 별도 파일 `extractor-openapi.yaml`)가 "
        "기준 원본이다. 본문의 표는 그 YAML 에서 생성했다 (`backend/ardp-extractor/scripts/build_docx.py`)."
    )
    d.text(
        "ARDP 안의 정본은 다음 순서다: `contracts/interface.md` §2.2(컴포넌트 공통 계약) → "
        "`contracts/component-surface.md`(구현자 체크리스트) → `contracts/extractor-interface.md`(추출기 명세) → "
        "추출기 코드(`backend/ardp-extractor/src/*.py`). 어긋나면 공통 계약이 이기고, 코드를 계약에 맞춘다."
    )
    d.h2("1.3 문서 구성과 OAS 객체 대응")
    d.table(
        grid(
            ["본 문서의 장", "OAS 필드", "OAS 객체", "OAS 필수", "본 문서"],
            [
                ["(문서 전체)", "openapi", "string (규격 버전)", "Y", "3.0.2"],
                ["2. API 기본 정보", "info", "Info Object", "Y", "작성"],
                ["3. 서버 정보", "servers", "[Server Object]", "N", "작성"],
                [
                    "4. 인증 및 보안",
                    "security · securitySchemes",
                    "Security Scheme Object",
                    "N",
                    "해당 없음 (사유 기재)",
                ],
                ["5. 태그", "tags", "[Tag Object]", "N", "작성"],
                ["6. 인터페이스 목록", "paths", "Paths Object", "Y", "작성"],
                [
                    "7. 인터페이스 상세",
                    "paths.{path}.{method}",
                    "Operation Object",
                    "Y",
                    "작성 (콜백 포함)",
                ],
                ["8. 공통 컴포넌트", "components", "Components Object", "N", "작성"],
                ["9. 공통 오류 코드", "(확장)", "—", "—", "작성"],
                ["10. 오케스트레이터 연동", "(확장)", "—", "—", "작성 (현재 구현 기준)"],
                ["11. 산출물 규격 (S3)", "(확장)", "—", "—", "작성"],
                ["부록 A", "(문서 전체)", "OpenAPI Object", "—", "YAML 원문"],
            ],
            [2400, 1700, 2600, 900, 1426],
            (3,),
        )
    )
    d.h2("1.4 표기 규칙")
    d.bullets(
        [
            "필수: Y 는 필수, N 은 선택. 경로(path) 파라미터는 OAS 규격에 따라 항상 필수다.",
            "위치(in): 파라미터의 전달 위치. path · query · header 중 하나.",
            "타입: OAS 데이터 타입을 type(format) 으로 적는다. 예: string(date-time), integer(int64), array<OutputFile>. "
            "스키마 이름이 적힌 것은 8장의 정의를 참조($ref)한다.",
            "호출자: 각 인터페이스의 «누가 부르는가». 오케스트레이터 · app-api · 운영 중 하나 이상. 오케스트레이터가 "
            "부르는 것은 6장 표에서 ★ 로 표시한다.",
            "근거: 상세 표의 «근거 코드»는 `backend/ardp-extractor` 기준 상대 경로다.",
            "문자 인코딩과 일시: 본문은 UTF-8, 일시는 RFC 3339(예: 2026-09-17T07:09:04Z). 서버는 UTC 로 낸다.",
            "JSON 문자열: 콜백의 `status_msg` 는 «JSON 객체를 직렬화한 문자열»이다. 본문 예시에서는 읽기 쉽게 풀어서도 보인다.",
        ]
    )
    d.h2("1.5 파이프라인에서 추출기의 자리")
    d.text(
        "ARDP 파이프라인은 6단계다: ① `ardp-connector/main`(수집) → ② **`ardp-extractor/main`(추출)** → "
        "③ `ardp-domain-agent/semantic_analysis` → ④ `ardp-domain-agent/relation_extraction` → "
        "⑤ `ardp-packager/bundling` → ⑥ `ardp-packager/publishing`. 문서 1건이 run 1건이다(`run_type = 1-file`)."
    )
    d.text(
        "추출기의 입력은 커넥터가 S3 에 옮겨 놓은 원본 파일 **하나**이고, 출력은 같은 Job 의 자기 run 자리"
        "(`s3://ardp/job/{job_id}/{component_id}/{run_id}/`)에 놓는 산출물 6종이다. 오케스트레이터는 산출물을 읽지 "
        "않는다 — 콜백의 `output_uri`(= `document.json`) 만 다음 단계의 `input_uri` 로 넘긴다. 그림 설명은 LLM 서빙"
        "(ollama)을 부른다."
    )
    d.table(
        code(
            "[connector] --콜백 output_uri(원본 파일)--> [오케스트레이터]\n"
            "[오케스트레이터] --GET /health, POST /main/execute--> [extractor]\n"
            "      ^                                                 |  S3 에서 원본 읽기 (input_uri)\n"
            "      |                                                 |  텍스트 레이어 → 블록 · 절\n"
            "      |                                                 |  그림 → [ollama] VLM 캡션 (선택)\n"
            "      |                                                 v\n"
            "      |                                     S3 output_uri 밑에 산출물 6종\n"
            "      +---- POST {callback_url} {status, status_msg{document_management, outputs, inputs, steps}} ----+\n"
            "[오케스트레이터] --input_uri = document.json--> [domain-agent] ..."
        )
    )

    # 2. 기본 정보
    info = spec["info"]
    d.h1("2. API 기본 정보 (Info Object)")
    d.h2("2.1 기본 정보")
    d.table(
        grid(
            ["항목", "OAS 필드", "필수", "값"],
            [
                ["API 명칭", "info.title", "Y", info["title"]],
                [
                    "설명",
                    "info.description",
                    "N",
                    "추출기의 HTTP 표면 — 헬스 · 추출 요청 · 결과 콜백. 전문은 부록 A",
                ],
                [
                    "API 버전",
                    "info.version",
                    "Y",
                    f"{info['version']} (= 모듈설계문서 판 `design_doc_version`. 코드 판은 /health 의 "
                    f"component_version `{COMPONENT_VERSION}`)",
                ],
                ["라이선스", "info.license.name", "N", info["license"]["name"]],
            ],
            [1500, 1900, 700, 4926],
            (2,),
        )
    )
    d.h2("2.2 담당자 (Contact Object)")
    d.table(
        kv(
            [
                ("담당 조직", info["contact"]["name"]),
                ("이메일", info["contact"]["email"]),
                (
                    "코드 위치",
                    "backend/ardp-extractor (자기 Dockerfile · 자기 uv.lock — 워크스페이스 밖)",
                ),
                (
                    "구현 주체",
                    "샘플 구현: ARDP 플랫폼팀 · 교체 예정: 외주(로렌) 이미지 — 교체돼도 본 규격을 따른다",
                ),
            ]
        )
    )
    d.h2("2.3 외부 문서 (External Documentation Object)")
    d.table(
        kv(
            [
                ("설명", spec["externalDocs"]["description"]),
                ("URL", spec["externalDocs"]["url"]),
                (
                    "함께 볼 것",
                    "contracts/interface.md §2.2 (공통 계약) · contracts/component-surface.md (구현자 체크리스트) · "
                    "infra/README.md 8절 (LLM 서빙) · docs/running.md (구동 가이드)",
                ),
            ]
        )
    )

    # 3. 서버
    d.h1("3. 서버 정보 (Server Object)")
    d.text(
        "추출기는 포트 하나(8101)로 HTTP 를 연다. 부르는 쪽에 따라 «보이는 주소»가 다르다. 7장의 모든 경로는 아래 "
        "URL 에 대한 상대 경로다."
    )
    d.table(
        grid(["URL", "설명"], [[s["url"], s["description"]] for s in spec["servers"]], [3400, 5626])
    )
    d.h2("3.1 주소를 정하는 것은 .env 다")
    d.text(
        "추출기는 자기 주소를 모른다 — 부르는 쪽이 안다. 루트 `.env` 의 세 키가 전부다. **교체 지점은 이 한 줄이다.**"
    )
    d.table(
        grid(
            ["키", "지금 값", "누가 읽나"],
            [
                [
                    "ARDP_EXTRACTOR_URL",
                    "http://extractor:8101",
                    "오케스트레이터(디스패치) · app-api(중계 · Swagger 취합)",
                ],
                [
                    "ARDP_EXTRACTOR_PREFIX",
                    "/extractor",
                    "app-api — Swagger 탭 · 중계 경로 /api/v1/extractor/*",
                ],
                [
                    "ARDP_EXTRACTOR_PORT",
                    "8101",
                    "compose 가 호스트로 내는 포트 · 추출기 자신의 수신 포트",
                ],
            ],
            [2600, 2200, 4226],
        )
    )

    # 4. 보안
    d.h1("4. 인증 및 보안 (Security Scheme Object)")
    d.h2("4.1 보안 스킴")
    d.text(
        "없다. `components.securitySchemes` 를 정의하지 않으며 전역 security 도 없다. 추출기는 compose 네트워크 · "
        "사내망 안에서만 닿는 것을 전제한다. 화면이 추출기를 직접 부르는 API 는 없다."
    )
    d.h2("4.2 그래도 지키는 것")
    d.bullets(
        [
            "S3 자격증명(`ARDP_S3_*`)은 추출기의 환경변수로만 받는다. 요청 본문 · 콜백 · 산출물 어디에도 실리지 않는다.",
            "**`input_uri` 에 적힌 것만 읽고 `output_uri` 밑에만 쓴다.** 저장소를 뒤져 «그럴듯한 이전 결과»를 찾지 않는다 — 계보가 추정이 된다.",
            "콜백 주소(`callback_url`)의 `t` 는 오케스트레이터가 만든 시도 단위 토큰이다. 추출기는 해석하지 않고 받은 그대로 부른다.",
            "로컬 경로 입출력(`ARDP_EXTRACTOR_ALLOW_LOCAL_PATHS`)은 샘플 전용 시험 손잡이이고 기본값은 false 다. 운영에서 켜지 않는다.",
            "ollama(:11434)에는 인증이 없다. 추출기는 compose 안의 주소로만 부른다 (infra/README.md 8절).",
        ]
    )

    # 5. 태그
    d.h1("5. 태그 (Tag Object)")
    d.text("인터페이스는 아래 태그 단위로 분류한다.")
    counts = {t["name"]: 0 for t in spec["tags"]}
    for _, _, op in ops:
        for t in op.get("tags", []):
            counts[t] += 1
    d.table(
        grid(
            ["태그", "설명", "인터페이스 수"],
            [[t["name"], t["description"], str(counts[t["name"]])] for t in spec["tags"]],
            [1800, 5826, 1400],
            (2,),
        )
    )

    # 6. 목록
    d.h1("6. 인터페이스 목록 (Paths Object)")
    d.text(
        "★ 표시는 오케스트레이터가 부르는 것이다(EX-IF-001 · EX-IF-002). 추출기가 «거꾸로» 부르는 것(콜백)은 "
        "EX-CB-001 로 따로 적는다. ID 는 `contracts/interface.md` §3 의 목록과 같다."
    )
    d.table(
        grid(
            ["인터페이스 ID", "Method", "Path", "인터페이스명", "호출자"],
            [
                [
                    op["x-ardp-id"] + (" ★" if "orchestrator" in op["x-ardp-caller"] else ""),
                    method.upper(),
                    path,
                    op["summary"].split(" — ")[0],
                    " · ".join(callers[c] for c in op["x-ardp-caller"]),
                ]
                for path, method, op in ops
            ],
            [1600, 900, 2000, 2526, 2000],
            (1,),
        )
    )
    d.gap()
    d.table(
        grid(
            ["인터페이스 ID", "Method", "Path", "인터페이스명", "방향"],
            [
                [
                    "EX-CB-001",
                    "POST",
                    "{callback_url}",
                    "추출 결과 콜백 (성공코드 · 성공메시지)",
                    "추출기 → 오케스트레이터",
                ]
            ],
            [1600, 900, 2000, 2526, 2000],
            (1,),
        )
    )

    # 7. 상세
    d.h1("7. 인터페이스 상세 (Operation Object)")
    for index, (path, method, op) in enumerate(ops, start=1):
        d.h2(f"7.{index} {op['x-ardp-id']} {op['summary'].split(' — ')[0]}")
        d.table(
            kv(
                [
                    ("인터페이스 ID", op["x-ardp-id"]),
                    ("요청 URL", f"{method.upper()}  {path}"),
                    ("operationId", op["operationId"]),
                    ("태그", ", ".join(op.get("tags", []))),
                    ("호출자", " · ".join(callers[c] for c in op["x-ardp-caller"])),
                    ("인증", "불필요"),
                    ("근거 코드", op["x-ardp-source"]),
                    ("사용 중단(deprecated)", "Y" if op.get("deprecated") else "N"),
                ]
            )
        )
        d.label("설명")
        d.markdown(op["description"])

        d.label("요청 파라미터 (Parameter Object)")
        params = [
            spec["components"]["parameters"][ref_name(p)] if ref_name(p) else p
            for p in op.get("parameters", [])
        ]
        if params:
            d.table(
                grid(
                    ["이름", "위치", "타입", "필수", "설명", "예시"],
                    [
                        [
                            f"`{p['name']}`",
                            p["in"],
                            type_of(p["schema"], schemas),
                            "Y" if p.get("required") else "N",
                            p.get("description", "")
                            + (
                                f" · {constraints(p['schema'])}" if constraints(p["schema"]) else ""
                            ),
                            example_of(p["schema"]),
                        ]
                        for p in params
                    ],
                    [1300, 800, 1000, 600, 4026, 1300],
                    (1, 3),
                )
            )
        else:
            d.text("해당 없음")

        d.label("요청 본문 (Request Body Object)")
        body = op.get("requestBody")
        if body:
            media, content = next(iter(body["content"].items()))
            schema_name = ref_name(content["schema"])
            d.table(
                kv(
                    [
                        ("Media Type", media),
                        ("필수", "Y" if body.get("required") else "N"),
                        ("스키마", schema_name),
                        ("설명", schemas[schema_name].get("description", "")),
                    ]
                )
            )
            d.table(grid(FIELD_HEAD, field_rows(schemas[schema_name], schemas), FIELD_W, (2,)))
            d.label("요청 예시")
            host = "extractor:8101"
            d.table(
                code(
                    f"{method.upper()} {path.replace('{module}', 'main')} HTTP/1.1\nHost: {host}\n"
                    f"Content-Type: {media}\n\n{pretty(content['example'])}"
                )
            )
        else:
            d.text("해당 없음")

        d.label("응답 (Responses Object)")
        d.table(grid(RESP_HEAD, responses_rows(op["responses"]), RESP_W, (0,)))
        for status, resp in op["responses"].items():
            ex = next(iter(resp.get("content", {}).values()), {}).get("example")
            if ex is not None and status in ("200", "202"):
                d.label(f"응답 예시 ({status})")
                d.table(code(pretty(ex)))

        for cb_name, cb in op.get("callbacks", {}).items():
            cb_path, cb_item = next(iter(cb.items()))
            cb_op = cb_item["post"]
            d.h3(cb_op["summary"])
            d.table(
                kv(
                    [
                        ("콜백 이름", cb_name),
                        ("요청 URL", f"POST  {cb_path}  (= 접수 본문의 callback_url 그대로)"),
                        (
                            "방향",
                            "추출기 → 오케스트레이터 (POST /callback/{run_id}?a=&t=, OR-IF-001)",
                        ),
                        (
                            "근거 코드",
                            "src/service.py notify() · Worker.run() · src/extract.py process() · failure_status_msg()",
                        ),
                    ]
                )
            )
            d.label("설명")
            d.markdown(cb_op["description"])
            media, content = next(iter(cb_op["requestBody"]["content"].items()))
            schema_name = ref_name(content["schema"])
            d.label("요청 본문")
            d.table(
                kv(
                    [
                        ("Media Type", media),
                        ("필수", "Y"),
                        ("스키마", schema_name),
                        ("설명", schemas[schema_name]["description"]),
                    ]
                )
            )
            d.table(grid(FIELD_HEAD, field_rows(schemas[schema_name], schemas), FIELD_W, (2,)))

            success = content["examples"]["completed"]["value"]
            failure = content["examples"]["failed"]["value"]
            d.label("성공코드 · 성공메시지 — status · status_msg 구성")
            d.text(
                "성공이면 `status` 는 **`COMPLETED`**(성공코드)이고, `status_msg`(성공메시지)는 아래 네 묶음을 담은 "
                "JSON 문자열이다. 오케스트레이터는 `status_msg` 를 해석하지 않고 `orc_run.status_msg` 에 그대로 보관하며, "
                "계보 API(`OR-IF-014`)가 `lineage_info` 로 풀어 화면에 싣고 패키저가 팩의 모듈 기록으로 옮긴다."
            )
            d.table(
                grid(
                    ["묶음", "키", "타입", "담는 것"],
                    [
                        [
                            "문서관리 정보",
                            "`document_management`",
                            "DocumentManagement",
                            "모듈설계문서 번호 · 판, 형식, url, 파일 크기, lineage — 아래 표",
                        ],
                        [
                            "산출물",
                            "`outputs[]`",
                            "array<OutputFile>",
                            "output_uri 밑에 쓴 파일 전부 — uri · name · bytes · sha256 · role · format",
                        ],
                        [
                            "입력",
                            "`inputs[]`",
                            "array<InputFile>",
                            "실제로 읽은 원본 — uri · bytes · sha256 · format",
                        ],
                        [
                            "과정",
                            "`steps[]`",
                            "array<Step>",
                            "fetch → parse → caption → export → validate 중 실제로 돈 것",
                        ],
                        [
                            "대역 표시",
                            "`stub`",
                            "boolean",
                            "샘플 구현이면 true (외주 구현은 적지 않는다)",
                        ],
                    ],
                    [1300, 2300, 2000, 3426],
                )
            )
            d.label("문서관리 정보 — status_msg.document_management")
            d.table(
                grid(
                    ["관리 항목", "키", "타입", "성공 시 값", "실패 시"],
                    [
                        [
                            "모듈설계문서 번호",
                            "`design_doc_id`",
                            "string",
                            f"`{DESIGN_DOC_ID}` — 본 문서 번호",
                            "같음",
                        ],
                        [
                            "모듈설계문서 버전",
                            "`design_doc_version`",
                            "string",
                            f"`{DESIGN_DOC_VERSION}` — 본 문서 판 (info.version)",
                            "같음",
                        ],
                        [
                            "형식",
                            "`format`",
                            "string",
                            "대표 산출물 media type — `application/json`",
                            "null",
                        ],
                        [
                            "형식 판",
                            "`record_version`",
                            "string",
                            "`document.json` 의 record_version — `2.2`",
                            "null",
                        ],
                        [
                            "url",
                            "`url`",
                            "string",
                            "대표 산출물 주소 — 콜백 `output_uri` 와 같다",
                            "null",
                        ],
                        [
                            "파일 크기",
                            "`file_size`",
                            "integer(int64)",
                            "대표 산출물 크기(bytes)",
                            "null",
                        ],
                        [
                            "lineage",
                            "`lineage`",
                            "DocumentLineage",
                            "job_id · component_id · run_id(output_uri 에서 읽음), source_uri · source_format · "
                            "source_size · source_sha256, steps, file_count · total_size",
                            "관리 ID · source_uri 만",
                        ],
                    ],
                    [1300, 2100, 1600, 2926, 1100],
                )
            )
            d.label("요청 예시 (성공)")
            abbreviated = {
                **success,
                "status_msg": success["status_msg"][:120] + " … (아래에 풀어 보기)",
            }
            d.table(code(pretty(abbreviated)))
            d.label("성공메시지 풀어 보기 — status_msg (성공)")
            d.table(code(pretty(json.loads(success["status_msg"]))))
            d.label("요청 예시 (실패)")
            d.table(code(pretty({**failure, "status_msg": json.loads(failure["status_msg"])})))
            d.text(
                "실패 예시의 `status_msg` 는 읽기 쉽게 풀어 보인 것이다 — 실제로는 JSON 문자열로 실린다."
            )
            d.label("응답 — 오케스트레이터가 준다")
            d.table(grid(RESP_HEAD, responses_rows(cb_op["responses"]), RESP_W, (0,)))

    # 8. 컴포넌트
    d.h1("8. 공통 컴포넌트 (Components Object)")
    d.text("7장의 요청 · 응답 · 콜백이 참조($ref)하는 스키마다. 부록 A 의 `components` 와 같다.")
    d.h2("8.1 스키마 (components.schemas)")
    for name, schema in schemas.items():
        short = (schema.get("description", "").split(" — ")[0].split(". ")[0])[:60]
        d.h3(f"{name}  {short}".rstrip())
        if schema.get("description"):
            d.text(schema["description"])
        if "enum" in schema:
            d.table(
                kv(
                    [
                        ("타입", schema.get("type", "string")),
                        ("허용값(enum)", " | ".join(schema["enum"])),
                        ("예시", str(schema.get("example", ""))),
                    ]
                )
            )
        elif schema.get("properties"):
            d.table(grid(FIELD_HEAD, field_rows(schema, schemas), FIELD_W, (2,)))
    d.h2("8.2 공통 파라미터 (components.parameters)")
    d.table(
        grid(
            ["컴포넌트명", "이름", "위치", "타입", "필수", "설명 / 제약 조건"],
            [
                [
                    name,
                    p["name"],
                    p["in"],
                    type_of(p["schema"], schemas),
                    "Y" if p.get("required") else "N",
                    p["description"] + " · " + constraints(p["schema"]),
                ]
                for name, p in spec["components"]["parameters"].items()
            ],
            [1300, 1100, 800, 900, 700, 4226],
            (2, 4),
        )
    )
    d.h2("8.3 공통 응답 (components.responses)")
    d.text(
        "정의하지 않는다. 접수 거절(400 · 404 · 429)은 `Refusal`, 요청 검증 오류(422)는 FastAPI 기본 "
        "`ValidationError` 를 각 operation 이 직접 참조한다."
    )

    # 9. 오류
    d.h1("9. 공통 오류 코드")
    d.text(
        "이름공간이 셋이다 — 접수 응답의 HTTP 상태(9.1) · 콜백에 대한 오케스트레이터 응답(9.2) · 콜백 "
        "`status_msg.error_code`(9.3). 섞지 않는다. 호출 시스템은 HTTP 상태로 1차 분기하고, 추출 실패의 세부는 "
        "`error_code` 로 본다. `error` 문구는 사람 읽는 사유라 예고 없이 바뀐다."
    )
    d.h2("9.1 접수 응답 (POST /main/execute)")
    d.table(
        grid(
            ["HTTP 상태", "뜻", "오케스트레이터 조치"],
            [
                [
                    "202",
                    "받았다 — 처리는 뒤에서",
                    "run → RUNNING, 콜백 대기 (ARDP_EXECUTE_TIMEOUT_MINUTES 120)",
                ],
                [
                    "400",
                    "요청 모양이 틀렸다 (output_uri 가 프리픽스 아님 · s3:// 아님)",
                    "영구 실패로 닫는다 — 다시 보내도 같다",
                ],
                ["404", "모르는 모듈", "표(stages/table.py)가 틀렸다 — 시끄럽게 드러난다"],
                ["422", "본문 필수 필드 누락 (FastAPI 검증)", "영구 실패 (계약 위반)"],
                ["429", "큐가 찼다 (Retry-After)", "실패로 안 센다 — 다음 주기에 다시"],
                ["503", "(/health) 떠 있으나 못 받는다", "그 배치를 다음 주기로 미룬다"],
                [
                    "⚠️ 200",
                    "계약 위반 — 동기로 처리했다는 뜻",
                    "배치 중단. 추출기는 절대 200 을 주지 않는다",
                ],
            ],
            [1100, 4000, 3926],
            (0,),
        )
    )
    d.h2("9.2 콜백에 대한 오케스트레이터 응답")
    d.table(
        grid(
            ["HTTP 상태", "뜻", "추출기 조치"],
            [
                ["200 {ok:true}", "받았다", "멈춘다"],
                [
                    '200 {ok:true, outcome:"already"}',
                    "이미 끝난 run · 옛 시도의 늦은 콜백",
                    "멈춘다",
                ],
                ["404", "모르는 run · 토큰 불일치", "재시도하지 않는다"],
                [
                    "422",
                    "status 어휘 · output_uri 자리가 계약과 다름",
                    "재시도하지 않는다 (코드 버그)",
                ],
                [
                    "5XX · 무응답",
                    "오케스트레이터 장애",
                    "1 · 5 · 25초 뒤 세 번 다시 → 포기. 스윕이 재제출한다",
                ],
            ],
            [2600, 3200, 3226],
        )
    )
    d.h2("9.3 추출 실패 code (ExtractErrorCode, 콜백 status_msg.error_code)")
    meaning = {
        "invalid_input": "input_uri 가 받는 모양이 아니다 (s3:// 아님 · 로컬 경로 비허용)",
        "input_not_found": "input_uri 에 파일이 없다",
        "input_unreadable": "입력을 읽지 못했다 (S3 권한 · 연결)",
        "unsupported_format": "지원하지 않는 형식 — 샘플 구현은 PDF 만",
        "corrupt_input": "PDF 로 열리지 않는다 (깨진 파일)",
        "no_text_layer": "텍스트를 한 줄도 못 읽었다 — 스캔본(OCR 필요) · 깨진 입력",
        "storage_failed": "산출물을 output_uri 에 쓰지 못했다",
        "unknown": "분류하지 못함 — error 와 추출기 로그를 본다",
    }
    retry = {"input_unreadable": "Y", "storage_failed": "Y", "unknown": "Y"}
    d.table(
        grid(
            ["code", "뜻", "재시도 의미", "그 뒤"],
            [
                [
                    f"`{c}`",
                    meaning[c],
                    retry.get(c, "N"),
                    "FAILED 콜백 → 오케스트레이터 재시도 예산"
                    if retry.get(c)
                    else "FAILED 콜백 (다시 해도 같다)",
                ]
                for c in schemas["ExtractErrorCode"]["enum"]
            ],
            [1900, 3726, 1100, 2300],
            (2,),
        )
    )
    d.text(
        "그림 캡션(ollama) 실패는 문서 실패가 아니다 — `error_code` 로 나오지 않고, 그 그림 블록의 `review` 에 "
        "`캡션 실패: <예외 이름>` 으로 남는다."
    )

    # 10. 연동
    d.h1("10. 오케스트레이터 연동 — 현재 구현 기준")
    d.text(
        "이 장은 «설계»가 아니라 지금 코드가 하는 것이다 (2026-09-17 Job 88 에서 끝까지 확인). 추출기는 DB 를 "
        "열지 않는다 — 오케스트레이터와는 HTTP 로만, 산출물은 S3 로만 만난다."
    )
    d.h2("10.1 호출 순서 — 문서 하나가 2단계를 지나는 동안")
    d.table(
        grid(
            ["#", "누가 → 누구", "무엇", "근거"],
            [
                [
                    "①",
                    "커넥터 → 오케스트레이터",
                    "CN-CB-001 콜백 — 원본을 s3://…/job/{id}/3/{run}/<원본 이름> 에 놓았다 (source_hash · size_bytes)",
                    "connector collect.py → OR-IF-001",
                ],
                [
                    "②",
                    "오케스트레이터",
                    "1단계 run COMPLETED, 같은 트랜잭션에서 2단계(extractor/main) run 을 열고 orc_run_edge 간선을 쓴다. input_uri = ① 의 output_uri",
                    "stages/external.py · transitions.py",
                ],
                [
                    "③",
                    "오케스트레이터 → 추출기",
                    "GET /health (EX-IF-001 ★) — 200 이 아니면 그 배치를 다음 주기로",
                    "adapters/component.py health()",
                ],
                [
                    "④",
                    "오케스트레이터 → 추출기",
                    "POST /main/execute (EX-IF-002 ★) run 마다 1번. parameters = job.parameters. 202 면 run RUNNING",
                    "stages/external.py run_submit()",
                ],
                [
                    "⑤",
                    "추출기 → S3",
                    "input_uri 읽기 (fetch) — 적힌 파일 하나만",
                    "src/storage.py · extract.py _read()",
                ],
                [
                    "⑥",
                    "추출기 → ollama",
                    "그림을 잘라 POST /api/chat (caption) — 설정 · parameters 가 허락할 때만",
                    "src/extract.py caption()",
                ],
                [
                    "⑦",
                    "추출기 → S3",
                    "output_uri 밑에 산출물 6종 (export · validate)",
                    "src/extract.py export() · process()",
                ],
                [
                    "⑧",
                    "추출기 → 오케스트레이터",
                    "POST {callback_url} (EX-CB-001) {status, status_msg{document_management, outputs, inputs, steps}, output_uri, component_version}",
                    "src/service.py notify() → OR-IF-001",
                ],
                [
                    "⑨",
                    "오케스트레이터",
                    "run COMPLETED, 3단계(domain-agent) run 을 연다. input_uri = ⑧ 의 output_uri(document.json)",
                    "stages/external.py",
                ],
                [
                    "⑩",
                    "포털 → 오케스트레이터",
                    "GET /jobs/{id}/lineage/components/ardp-extractor — lineage_info 로 status_msg 가 풀려 나온다",
                    "OR-IF-014",
                ],
            ],
            [500, 2000, 4326, 2200],
            (0,),
        )
    )
    d.h2("10.2 오케스트레이터가 추출기의 «것»을 쓰는 방법")
    d.table(
        grid(
            ["추출기가 만든 것", "경로", "오케스트레이터가 읽는 것", "근거"],
            [
                [
                    "GET /health 응답",
                    "HTTP ★",
                    "200 여부 · component_version(→ orc_component.version) · runs(표 대조)",
                    "component.py HealthReport",
                ],
                [
                    "POST /main/execute 202",
                    "HTTP ★",
                    "accepted · component_version",
                    "component.py execute()",
                ],
                [
                    "콜백 본문",
                    "HTTP (역방향) ★",
                    "status → run 상태, output_uri → 다음 run 의 input_uri(프리픽스 «밑» 검사), status_msg → orc_run.status_msg 그대로(계보 API 가 lineage_info 로 푼다), component_version → 시도 행",
                    "orchestrator api.py POST /callback/{run_id}",
                ],
                [
                    "status_msg.document_management",
                    "(콜백 안)",
                    "해석하지 않고 보관 — 화면(계보) · 패키저(팩 모듈 기록)가 읽는다",
                    "OR-IF-014 · packager assemble.py",
                ],
                [
                    "S3 산출물 6종",
                    "S3",
                    "오케스트레이터는 읽지 않는다. domain-agent 가 document.json 을, 패키저가 전부를(해시 대조) 읽는다",
                    "—",
                ],
            ],
            [2200, 1300, 3726, 1800],
        )
    )
    d.h2("10.3 알아 둘 것 · 제약")
    d.bullets(
        [
            "처리는 워커 하나가 순서대로 한다. 큐(`ARDP_EXTRACTOR_QUEUE_MAX`, 8)가 차면 execute 429 · health 503 이다.",
            "**CPU LLM 은 느리다.** 이 서버(Xeon E5-2630 v3, GPU 없음)에서 차트 1장 캡션이 CapRL-3B 약 42초 · "
            "qwen3-vl 4B 약 36초다(2026-09-17 측정). 캡션을 켜면 처리 시간은 그림 수에 비례한다 — `max_captions` 로 자른다.",
            "캡션 품질: CapRL 은 수치 · 연도를 지어내는 경우가 있고, qwen3-vl 은 짧고 보수적이다. 캡션은 "
            "`epistemic_status: generated` 로 원문과 구분한다.",
            "**차트 · 그림 찾기**: 벡터 차트는 Form XObject 로, 래스터 그림은 이미지 객체로 찾는다. 페이지 가장자리에 닿거나 여러 페이지에 되풀이되는 이미지(배너 · 머리글)는 장식으로 뺀다. 표는 찾지 않는다 — 외주 구현의 레이아웃 모델 영역이다.",
            "콜백이 120분(`ARDP_EXECUTE_TIMEOUT_MINUTES`) 안에 오지 않으면 오케스트레이터 스윕이 같은 output_uri 로 재제출한다 — 덮어써도 안전하다.",
            "`document_management.lineage` 의 관리 ID 는 output_uri 모양(`job/{job_id}/{component_id}/{run_id}/`)에서 읽은 것이다. 모양이 다르면 null 이다 — 지어내지 않는다.",
            "connector `source_hash` · extractor `inputs[].sha256` · `document.source.sha256` 은 같아야 한다. 2026-09-17 FTP ASCII 전송으로 원본이 깨졌을 때 이 대조가 없어 블록 0개 문서가 지나갔다 — 지금은 `no_text_layer` 로 실패한다.",
        ]
    )
    d.h2("10.4 관련 설정 키 (.env)")
    d.table(
        grid(
            ["키", "기본/현재", "뜻"],
            [
                [
                    "ARDP_EXTRACTOR_URL",
                    "http://extractor:8101",
                    "오케스트레이터 · app-api 가 부르는 주소 — 교체 지점",
                ],
                ["ARDP_EXTRACTOR_PREFIX", "/extractor", "app-api 중계 · Swagger 경로"],
                ["ARDP_EXTRACTOR_PORT", "8101", "수신 포트"],
                ["ARDP_EXTRACTOR_QUEUE_MAX", "8", "대기열 길이 — 차면 429 · 503"],
                ["ARDP_EXTRACTOR_ALLOW_LOCAL_PATHS", "false", "샘플 전용 — 로컬 경로 입출력"],
                [
                    "ARDP_S3_ENDPOINT · ACCESS_KEY · SECRET_KEY · REGION",
                    "seaweedfs:8333",
                    "입력을 읽고 산출물을 쓰는 곳",
                ],
                [
                    "ARDP_OLLAMA_URL",
                    "http://ollama:11434",
                    "LLM 서빙 — 비우면 캡션을 만들지 않는다",
                ],
                [
                    "ARDP_OLLAMA_MODEL_CAPTION",
                    "hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M",
                    "캡션 모델 태그 (qwen3-vl:4b-instruct-q4_K_M 권장 검토)",
                ],
                [
                    "ARDP_ORCHESTRATOR_CALLBACK_URL",
                    "http://orchestrator-api:3071",
                    "콜백 주소의 앞부분(오케스트레이터가 만든다)",
                ],
                ["ARDP_EXECUTE_TIMEOUT_MINUTES", "120", "콜백이 없으면 스윕이 재제출하는 시각"],
            ],
            [3200, 2600, 3226],
        )
    )

    # 11. 산출물
    d.h1("11. 산출물 규격 (S3)")
    d.text(
        "`output_uri` 밑의 파일 이름은 **고정**이다 — 다음 단계와 패키저가 이름으로 찾는다. 모양의 기준은 외주 "
        "산출물(`tools/samples/extractor/*`, record_version 2.x)이다. 상세 필드는 `contracts/extractor-interface.md` §5."
    )
    d.h2("11.1 파일 6종")
    d.table(
        grid(
            ["파일", "필수", "role", "format", "내용"],
            [
                [
                    "`document.json`",
                    "Y",
                    "primary",
                    "application/json",
                    "문서 한 건의 구조 — source(sha256) · pages · sections · summary. record_version 2.2",
                ],
                [
                    "`blocks.jsonl`",
                    "Y",
                    "artifact",
                    "application/x-ndjson",
                    "블록 한 줄 하나 — type · text · page · bbox · epistemic_status · source · confidence · review",
                ],
                [
                    "`extracted.md`",
                    "Y",
                    "artifact",
                    "text/markdown",
                    "사람이 읽는 Markdown (파생물)",
                ],
                ["`plan.json`", "N", "artifact", "application/json", "페이지별 처리 계획"],
                [
                    "`validation_report.json`",
                    "Y",
                    "report",
                    "application/json",
                    "블록별 green · yellow · red 판정과 합계",
                ],
                [
                    "`구성명세.json`",
                    "Y",
                    "spec",
                    "application/json",
                    "처리 기록(pipeline_version · models · warnings) · 파일 목록과 해시",
                ],
            ],
            [2000, 600, 1000, 1800, 3626],
            (1,),
        )
    )
    d.h2("11.2 문서관리 정보와 산출물의 대응")
    d.table(
        grid(
            ["status_msg 의 값", "같아야 하는 곳"],
            [
                ["`document_management.url`", "콜백 `output_uri` · `outputs[role=primary].uri`"],
                [
                    "`document_management.file_size`",
                    "`outputs[role=primary].bytes` · S3 의 document.json 크기",
                ],
                [
                    "`document_management.format` · `record_version`",
                    "`outputs[role=primary].format` · document.json 의 `record_version`",
                ],
                [
                    "`document_management.lineage.source_sha256`",
                    "`inputs[0].sha256` · document.json `source.sha256`(접두사 없이) · connector 콜백 `source_hash`",
                ],
                [
                    "`document_management.lineage.file_count` · `total_size`",
                    "`outputs[]` 의 수 · bytes 합",
                ],
                [
                    "`document_management.design_doc_version`",
                    "본 문서 판(info.version) — 코드 `src/version.py` DESIGN_DOC_VERSION",
                ],
            ],
            [3600, 5426],
        )
    )

    # 부록 A
    d.h1("부록 A. OpenAPI 문서 원문 (YAML)")
    d.text(
        "본 인터페이스의 기준 원본인 OpenAPI 3.0.2 문서다. 별도 제공되는 `extractor-openapi.yaml` 과 같으며 "
        "Swagger UI 등 OAS 3.0 호환 도구에서 그대로 쓸 수 있다. `x-ardp-*` 확장 키는 도구가 무시한다."
    )
    d.table(code(SPEC.read_text(encoding="utf-8")))

    d.finish_toc()
    d.save()
    print(f"썼다 {OUT}")


if __name__ == "__main__":
    build()
