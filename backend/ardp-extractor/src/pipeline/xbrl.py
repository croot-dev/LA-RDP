"""DART IFRS XBRL → 재무제표 본문 표 + 원천 fact 데이터 (자체 lxml 파싱).

설계 원칙: **XBRL 은 문서가 아니라 데이터다.** 표(Markdown/HTML)는 사람이 보는
파생 산출물이고, 원천은 fact 단위 구조화 데이터(`xbrl_facts.jsonl`)와 컨텍스트
(`xbrl_contexts.jsonl`)로 보존한다.

- fact↔linkbase 매칭은 prefix 가 아니라 **expanded QName `{namespace}local`** 기준.
- fact 는 concept/context(기간·entity·차원)/unit/decimals/nil/중복 메타데이터를 보존.
- 표 렌더는 statement type(기간 종류)별 context 규칙으로 본문 컬럼을 선택하고,
  선택/탈락 컨텍스트를 진단정보로 남긴다.
- 연결/별도는 context dimension(C/S 축 멤버)으로 판정하고, 문자열은 폴백.

1차 범위: 재무제표 본문(DART role 코드 D[2-6]xxxxx). 주석(D8xxxxx)은 표로 만들지
않지만 fact 는 전부 xbrl_facts.jsonl 에 보존한다.

미구현(로드맵 P7): schemaRef/import 추적, taxonomy package/cache, ixbrl,
calculation linkbase 검증. (현재는 패키지 동봉 linkbase 만 사용)
"""

from __future__ import annotations

import contextlib
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

from lxml import etree

from .docmodel import (
    DocumentResult,
    PageResult,
    PdfBlock,
    TableCell,
    TableData,
)

LINK = "http://www.xbrl.org/2003/linkbase"
XLINK = "http://www.w3.org/1999/xlink"
XBRLI = "http://www.xbrl.org/2003/instance"
XBRLDI = "http://xbrl.org/2006/xbrldi"
XSI = "http://www.w3.org/2001/XMLSchema-instance"

STD_LABEL_ROLE = "http://www.xbrl.org/2003/role/label"
CS_AXIS_LOCAL = "ConsolidatedAndSeparateFinancialStatementsAxis"
SEPARATE_LOCAL = "SeparateMember"
CONSOLIDATED_LOCAL = "ConsolidatedMember"

# 재무제표 본문 role 코드: D2xxxxx ~ D6xxxxx (주석은 D8xxxxx). 하위 role(말미 영문자) 제외.
PRIMARY_ROLE_RE = re.compile(r"role-D[2-6]\d{5}$")

# 보안: 외부 entity/네트워크 차단, 거대 트리 방지.
_PARSER = etree.XMLParser(
    resolve_entities=False, no_network=True, huge_tree=False, recover=False
)
_MAX_UNCOMPRESSED = 256 * 1024 * 1024  # zip 폭탄 방지(누적 256MB 상한)


def _parse_xml(path: Path) -> etree._ElementTree:
    return etree.parse(str(path), _PARSER)


# --------------------------------------------------------------------------- #
# 입력 판별 / zip 안전 처리
# --------------------------------------------------------------------------- #
def _zip_has_xbrl(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return any(n.lower().endswith(".xbrl") for n in z.namelist())
    except (zipfile.BadZipFile, OSError):
        return False


def find_instance(path: str | Path) -> Optional[Path]:
    """디렉터리/.xbrl 에서 instance(.xbrl) 경로 반환.

    디렉터리는 최상위 → (없으면) 하위까지(rglob) 탐색하고, 여러 개면 가장 큰
    파일(보고서 본체일 확률)을 택한다. (압축 해제본을 상위 폴더째 넘기는 경우 대응)
    """
    path = Path(path)
    if path.is_file() and path.suffix.lower() == ".xbrl":
        return path
    if path.is_dir():
        cands = sorted(path.glob("*.xbrl")) or sorted(path.rglob("*.xbrl"))
        if not cands:
            return None
        return max(cands, key=lambda p: p.stat().st_size)
    return None


def is_xbrl_input(path: str | Path) -> bool:
    path = Path(path)
    if path.is_file():
        ext = path.suffix.lower()
        if ext == ".xbrl":
            return True
        if ext == ".zip":
            return _zip_has_xbrl(path)
        return False
    if path.is_dir():
        return find_instance(path) is not None
    return False


def _safe_extract(zip_path: Path, dest: Path) -> None:
    """zip-slip 방지(경로 포함관계 엄밀 검사) + 비대 압축 해제 상한."""
    dest = dest.resolve()
    total = 0
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if target != dest and dest not in target.parents:
                raise ValueError(f"안전하지 않은 zip 경로(zip-slip): {info.filename}")
            total += info.file_size
            if total > _MAX_UNCOMPRESSED:
                raise ValueError("압축 해제 용량 상한 초과(zip bomb 의심)")
        z.extractall(dest)


@contextlib.contextmanager
def materialize_package(path: str | Path) -> Iterator[Path]:
    """입력을 '패키지 디렉터리'로 materialize. zip 은 임시 디렉터리에 안전 추출."""
    path = Path(path)
    if path.is_dir():
        yield path
        return
    ext = path.suffix.lower()
    if ext == ".xbrl":
        yield path.parent
        return
    if ext == ".zip":
        tmp = Path(tempfile.mkdtemp(prefix="xbrl_pkg_"))
        try:
            _safe_extract(path, tmp)
            inst = find_instance(tmp)
            if inst is None:
                raise ValueError("zip 안에 .xbrl instance 가 없습니다.")
            yield inst.parent
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return
    raise ValueError(f"지원하지 않는 XBRL 입력: {path}")


# --------------------------------------------------------------------------- #
# 데이터 모델
# --------------------------------------------------------------------------- #
@dataclass
class _Period:
    kind: str            # 'instant' | 'duration' | 'forever'
    start: str = ""
    end: str = ""

    @property
    def sig(self) -> tuple:
        return (self.kind, self.start, self.end)

    def label(self) -> str:
        if self.kind == "instant":
            return self.end.replace("-", ".")
        if self.kind == "forever":
            return "전기간"
        return f"{self.start.replace('-', '.')}~{self.end.replace('-', '.')}"


@dataclass
class _Context:
    period: _Period
    entity_id: str = ""
    entity_scheme: str = ""
    explicit: tuple[tuple[str, str], ...] = ()   # ((axis_expanded, member_expanded), ...)
    typed: tuple[tuple[str, str], ...] = ()       # ((axis_expanded, inner_text), ...)

    def explicit_locals(self) -> list[tuple[str, str]]:
        return [(_local(ax), _local(m)) for ax, m in self.explicit]

    @property
    def signature(self) -> str:
        ex = ";".join(f"{a}={m}" for a, m in sorted(self.explicit))
        ty = ";".join(f"{a}={v}" for a, v in sorted(self.typed))
        return f"{self.period.sig}|{ex}|{ty}"


@dataclass
class Fact:
    concept_expanded: str   # {ns}local
    concept_prefixed: str   # pre:local
    concept_local: str
    context_ref: str
    unit_ref: str
    value_raw: Optional[str]
    nil: bool
    decimals: Optional[str]
    precision: Optional[str]
    index: int = 0          # 문서 내 등장 순서 (안정 fact_id 용)
    dup_count: int = 1
    dup_conflict: bool = False
    canonical: bool = True


def _local(qname: str) -> str:
    """'{ns}Local' 또는 'pre:Local' → 'Local'."""
    if qname.startswith("{"):
        return qname.rsplit("}", 1)[-1]
    return qname.rsplit(":", 1)[-1]


# --------------------------------------------------------------------------- #
# 파서
# --------------------------------------------------------------------------- #
class XbrlStatements:
    """XBRL 패키지를 로드하고 재무제표 본문 표 + 원천 fact/context 를 산출한다."""

    def __init__(self, instance_path: str | Path) -> None:
        self.instance_path = Path(instance_path)
        self.dir = self.instance_path.parent
        self._unresolved_locators: set[str] = set()
        self._dropped_contexts: list[dict] = []
        self._load()

    # ----- 파일 탐색 -----
    def _siblings(self, pattern: str) -> list[Path]:
        return sorted(self.dir.glob(pattern))

    def _load(self) -> None:
        itree = _parse_xml(self.instance_path)
        self.iroot = itree.getroot()

        # prefix→namespace 통합 맵 (instance + 모든 xsd/linkbase). expanded QName 매칭용.
        self._prefix_ns: dict[str, str] = {}
        roots = [self.iroot]
        for pat in ("*.xsd", "*_pre.xml", "*_lab-ko.xml", "*_lab-en.xml"):
            for p in self._siblings(pat):
                roots.append(_parse_xml(p).getroot())
        for root in roots:
            for pre, ns in root.nsmap.items():
                if pre and pre not in self._prefix_ns:
                    self._prefix_ns[pre] = ns
        self._prefixes_sorted = sorted(self._prefix_ns, key=len, reverse=True)

        self.units = self._parse_units()
        self.contexts = self._parse_contexts()
        self.facts = self._index_facts()           # concept_expanded → [Fact] (+중복 주석)
        self.labels_ko = self._parse_labels("*_lab-ko.xml")
        self.labels_en = self._parse_labels("*_lab-en.xml")
        self.role_defs = self._parse_role_defs()
        self.pres = self._parse_presentation()
        self.concept_roles = self._index_concept_roles()

    # ----- QName 헬퍼 -----
    def _expand_tag(self, elem) -> tuple[str, str, str]:
        qn = etree.QName(elem.tag)
        expanded = f"{{{qn.namespace}}}{qn.localname}"
        prefix = next((p for p, ns in self._prefix_ns.items() if ns == qn.namespace), "")
        prefixed = f"{prefix}:{qn.localname}" if prefix else qn.localname
        return expanded, prefixed, qn.localname

    def _expand_elemid(self, elemid: str) -> str:
        """linkbase href elementID('pre_Local') → expanded '{ns}local'. 실패 시 기록."""
        for pre in self._prefixes_sorted:
            head = pre + "_"
            if elemid.startswith(head):
                return f"{{{self._prefix_ns[pre]}}}{elemid[len(head):]}"
        self._unresolved_locators.add(elemid)
        return elemid

    def _expand_qname(self, qname: str) -> str:
        if ":" in qname:
            pre, local = qname.split(":", 1)
            ns = self._prefix_ns.get(pre)
            if ns:
                return f"{{{ns}}}{local}"
        return qname

    # ----- 파싱 -----
    def _parse_units(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for u in self.iroot.findall(f"{{{XBRLI}}}unit"):
            uid = u.get("id")
            div = u.find(f"{{{XBRLI}}}divide")
            if div is not None:
                num = [_local(m.text or "") for m
                       in div.findall(f".//{{{XBRLI}}}unitNumerator//{{{XBRLI}}}measure")]
                den = [_local(m.text or "") for m
                       in div.findall(f".//{{{XBRLI}}}unitDenominator//{{{XBRLI}}}measure")]
                out[uid] = f"{'*'.join(num)}/{'*'.join(den)}"
            else:
                out[uid] = "*".join(
                    _local(m.text or "") for m in u.findall(f".//{{{XBRLI}}}measure")
                )
        return out

    def _parse_contexts(self) -> dict[str, _Context]:
        out: dict[str, _Context] = {}
        for c in self.iroot.findall(f"{{{XBRLI}}}context"):
            per = c.find(f"{{{XBRLI}}}period")
            if per.find(f"{{{XBRLI}}}forever") is not None:
                period = _Period("forever")
            elif per.find(f"{{{XBRLI}}}instant") is not None:
                period = _Period("instant", end=per.findtext(f"{{{XBRLI}}}instant") or "")
            else:
                period = _Period(
                    "duration",
                    start=per.findtext(f"{{{XBRLI}}}startDate") or "",
                    end=per.findtext(f"{{{XBRLI}}}endDate") or "",
                )
            ident = c.find(f"{{{XBRLI}}}entity/{{{XBRLI}}}identifier")
            explicit = tuple(
                (self._expand_qname(m.get("dimension")),
                 self._expand_qname((m.text or "").strip()))
                for m in c.findall(f".//{{{XBRLDI}}}explicitMember")
            )
            typed = tuple(
                (self._expand_qname(m.get("dimension")),
                 " ".join(m.itertext()).strip())
                for m in c.findall(f".//{{{XBRLDI}}}typedMember")
            )
            out[c.get("id")] = _Context(
                period=period,
                entity_id=(ident.text or "").strip() if ident is not None else "",
                entity_scheme=ident.get("scheme", "") if ident is not None else "",
                explicit=explicit, typed=typed,
            )
        return out

    def _index_facts(self) -> dict[str, list[Fact]]:
        out: dict[str, list[Fact]] = {}
        groups: dict[tuple, list[Fact]] = {}
        idx = 0
        for f in self.iroot:
            ctx = f.get("contextRef")
            if ctx is None:
                continue
            expanded, prefixed, local = self._expand_tag(f)
            nil = f.get(f"{{{XSI}}}nil") == "true"
            fact = Fact(
                concept_expanded=expanded, concept_prefixed=prefixed,
                concept_local=local, context_ref=ctx,
                unit_ref=f.get("unitRef") or "",
                value_raw=None if nil else (f.text or "").strip(),
                nil=nil, decimals=f.get("decimals"), precision=f.get("precision"),
                index=idx,
            )
            idx += 1
            out.setdefault(expanded, []).append(fact)
            groups.setdefault((expanded, ctx, fact.unit_ref), []).append(fact)

        # 중복 분석: count / 값 충돌 / canonical 지정
        for grp in groups.values():
            if len(grp) < 2:
                continue
            values = {f.value_raw for f in grp if not f.nil and f.value_raw is not None}
            conflict = len(values) > 1
            canon = next((f for f in grp if not f.nil), grp[0])
            for f in grp:
                f.dup_count = len(grp)
                f.dup_conflict = conflict
                f.canonical = f is canon
        return out

    def _parse_labels(self, pattern: str) -> dict[tuple[str, str], str]:
        out: dict[tuple[str, str], str] = {}
        for lab in self._siblings(pattern):
            root = _parse_xml(lab).getroot()
            loc_to_concept = {
                loc.get(f"{{{XLINK}}}label"): self._expand_elemid(
                    loc.get(f"{{{XLINK}}}href").rsplit("#", 1)[-1])
                for loc in root.findall(f".//{{{LINK}}}loc")
            }
            res = {
                l.get(f"{{{XLINK}}}label"): (l.get(f"{{{XLINK}}}role", ""), l.text or "")
                for l in root.findall(f".//{{{LINK}}}label")
            }
            for arc in root.findall(f".//{{{LINK}}}labelArc"):
                concept = loc_to_concept.get(arc.get(f"{{{XLINK}}}from"))
                role, text = res.get(arc.get(f"{{{XLINK}}}to"), ("", ""))
                if concept and text:
                    out[(concept, role)] = text
        return out

    def has_label(self, concept: str) -> bool:
        return (any(c == concept for c, _ in self.labels_ko)
                or any(c == concept for c, _ in self.labels_en))

    def label_for(self, concept: str, preferred: str = "") -> str:
        for labels in (self.labels_ko, self.labels_en):
            if preferred and (concept, preferred) in labels:
                return labels[(concept, preferred)]
            if (concept, STD_LABEL_ROLE) in labels:
                return labels[(concept, STD_LABEL_ROLE)]
        for labels in (self.labels_ko, self.labels_en):
            for (c, _role), text in labels.items():
                if c == concept:
                    return text
        return _local(concept)

    def _parse_role_defs(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for xsd in self._siblings("*.xsd"):
            root = _parse_xml(xsd).getroot()
            for rt in root.findall(f".//{{{LINK}}}roleType"):
                out[rt.get("roleURI")] = rt.findtext(f"{{{LINK}}}definition") or ""
        return out

    def _parse_presentation(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for pre in self._siblings("*_pre.xml"):
            root = _parse_xml(pre).getroot()
            for pl in root.findall(f".//{{{LINK}}}presentationLink"):
                role = pl.get(f"{{{XLINK}}}role", "")
                loc_concept = {
                    loc.get(f"{{{XLINK}}}label"): self._expand_elemid(
                        loc.get(f"{{{XLINK}}}href").rsplit("#", 1)[-1])
                    for loc in pl.findall(f"{{{LINK}}}loc")
                }
                children: dict[str, list[tuple[float, str, str]]] = {}
                child_set: set[str] = set()
                for arc in pl.findall(f"{{{LINK}}}presentationArc"):
                    parent = loc_concept[arc.get(f"{{{XLINK}}}from")]
                    child = loc_concept[arc.get(f"{{{XLINK}}}to")]
                    children.setdefault(parent, []).append(
                        (float(arc.get("order", "0")), child,
                         arc.get("preferredLabel", ""))
                    )
                    child_set.add(child)
                nodes = set(loc_concept.values())
                entry = out.setdefault(
                    role, {"children": {}, "roots": [], "nodes": set()})
                for k, v in children.items():
                    entry["children"].setdefault(k, []).extend(v)
                entry["nodes"].update(nodes)
                entry["_child_set"] = entry.get("_child_set", set()) | child_set
        for role, entry in out.items():
            entry["roots"] = [n for n in entry["nodes"]
                              if n not in entry.get("_child_set", set())]
        return out

    def _index_concept_roles(self) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for role, tree in self.pres.items():
            for concept in tree["nodes"]:
                out.setdefault(concept, []).append(role)
        return out

    # ----- 본문 role 선택 -----
    def primary_roles(self) -> list[str]:
        roles = [r for r in self.pres if PRIMARY_ROLE_RE.search(r)]
        return sorted(roles, key=lambda r: PRIMARY_ROLE_RE.search(r).group())

    def role_title(self, role: str) -> str:
        ko = self.role_defs.get(role, role).split("|", 1)[0].strip()
        return re.sub(r"^\[D\d{6}[a-z]?\]\s*", "", ko)

    def _role_member(self, role: str) -> Optional[str]:
        counts: dict[str, int] = {}
        for concept in self.pres[role]["nodes"]:
            for fact in self.facts.get(concept, []):
                ctx = self.contexts.get(fact.context_ref)
                if not ctx:
                    continue
                for ax, m in ctx.explicit_locals():
                    if ax == CS_AXIS_LOCAL:
                        counts[m] = counts.get(m, 0) + 1
        if counts:
            return max(counts, key=counts.get)
        defn = self.role_defs.get(role, "")
        if "별도" in defn:
            return SEPARATE_LOCAL
        if "연결" in defn:
            return CONSOLIDATED_LOCAL
        return None

    def _is_primary_ctx(self, ctx: _Context, member: Optional[str]) -> bool:
        cs = None
        for ax, m in ctx.explicit_locals():
            if ax == CS_AXIS_LOCAL:
                cs = m
            else:
                return False
        return (cs is None) or (member is None) or (cs == member)

    def _columns(self, role: str) -> tuple[list[tuple[_Period, str]], dict]:
        member = self._role_member(role)
        fill: dict[str, int] = {}
        kinds: dict[str, int] = {}
        for concept in self.pres[role]["nodes"]:
            for fact in self.facts.get(concept, []):
                ctx = self.contexts.get(fact.context_ref)
                if not (fact.value_raw and ctx and self._is_primary_ctx(ctx, member)):
                    continue
                fill[fact.context_ref] = fill.get(fact.context_ref, 0) + 1
                kinds[ctx.period.kind] = kinds.get(ctx.period.kind, 0) + 1
        diag = {"role_uri": role, "candidate_contexts": sorted(fill),
                "selected_contexts": [], "dropped_contexts": []}
        if not fill:
            return [], diag

        main_kind = max(kinds, key=kinds.get)   # statement type: 지배적 기간 종류만
        by_sig: dict[tuple, tuple[str, int]] = {}
        for cid, cnt in fill.items():
            ctx = self.contexts[cid]
            if ctx.period.kind != main_kind:
                diag["dropped_contexts"].append(
                    {"context_ref": cid, "reason": "non_dominant_period_kind"})
                continue
            sig = ctx.period.sig
            if sig not in by_sig or cnt > by_sig[sig][1]:
                by_sig[sig] = (cid, cnt)
        if not by_sig:
            return [], diag
        max_fill = max(c for _, c in by_sig.values())
        # 작은 statement(최대 fill<5)는 1개만 있어도 유지 — 최소 fixture/간략 공시 보호
        threshold = 1 if max_fill < 5 else max(2, int(0.2 * max_fill))
        kept: list[tuple[_Period, str]] = []
        for _sig, (cid, cnt) in by_sig.items():
            if cnt >= threshold:
                kept.append((self.contexts[cid].period, cid))
            else:
                diag["dropped_contexts"].append(
                    {"context_ref": cid, "reason": "below_fill_threshold",
                     "fill": cnt, "threshold": threshold})
        kept.sort(key=lambda pc: pc[0].start)
        kept.sort(key=lambda pc: pc[0].end, reverse=True)
        diag["selected_contexts"] = [cid for _p, cid in kept]
        return kept, diag

    # ----- 표 렌더 -----
    def _value(self, concept: str, cid: str) -> str:
        for fact in self.facts.get(concept, []):
            if fact.context_ref == cid and fact.value_raw:
                return fact.value_raw
        return ""

    def _subtree_has_value(self, role: str, node: str, ctx_ids: list[str]) -> bool:
        if any(self._value(node, cid) for cid in ctx_ids):
            return True
        return any(
            self._subtree_has_value(role, child, ctx_ids)
            for _o, child, _p in self.pres[role]["children"].get(node, [])
        )

    def render_role(self, role: str) -> tuple[Optional[TableData], dict]:
        cols, diag = self._columns(role)
        if not cols:
            return None, diag
        ctx_ids = [cid for _p, cid in cols]
        columns = ["과목"] + [p.label() for p, _cid in cols]
        rows: list[list[str]] = []
        cells: list[TableCell] = []

        def walk(node: str, depth: int, pref: str) -> None:
            if not self._subtree_has_value(role, node, ctx_ids):
                return
            label = (" " * (depth * 2)) + self.label_for(node, pref)
            row = [label] + [_fmt(self._value(node, cid)) for cid in ctx_ids]
            r_idx = len(rows)
            rows.append(row)
            cells.extend(TableCell(row=r_idx, col=c, text=v) for c, v in enumerate(row))
            for _o, child, cpref in sorted(self.pres[role]["children"].get(node, [])):
                walk(child, depth + 1, cpref)

        for root in self.pres[role]["roots"]:
            walk(root, 0, "")
        if not rows:
            return None, diag
        table = TableData(
            columns=columns, rows=rows, cells=cells,
            fallback_text="\n".join(" | ".join(r) for r in [columns, *rows]),
            html=_to_html(columns, rows),
        )
        return table, diag

    # ----- 원천 산출: facts / contexts -----
    def emit_facts(self, source_file: str) -> list[dict]:
        primary_titles = {r: self.role_title(r) for r in self.primary_roles()}
        out: list[dict] = []
        for concept, facts in self.facts.items():
            roles = self.concept_roles.get(concept, [])
            primary = [primary_titles[r] for r in roles if r in primary_titles]
            label = self.label_for(concept)
            for fact in facts:
                ctx = self.contexts.get(fact.context_ref)
                period = ctx.period if ctx else _Period("")
                out.append({
                    "fact_id": f"fact-{fact.index:06d}",
                    "concept_prefixed": fact.concept_prefixed,
                    "concept_expanded": fact.concept_expanded,
                    "concept_local": fact.concept_local,
                    "label_ko": label,
                    "roles": roles,
                    "primary_statements": primary,
                    "context_ref": fact.context_ref,
                    "period_type": period.kind,
                    "period_start": period.start or None,
                    "period_end": period.end or None,
                    "explicit_dimensions": {ax: m for ax, m in (ctx.explicit if ctx else ())},
                    "typed_dimensions": {ax: v for ax, v in (ctx.typed if ctx else ())},
                    "unit": self.units.get(fact.unit_ref, fact.unit_ref) or None,
                    "decimals": fact.decimals,
                    "precision": fact.precision,
                    "nil": fact.nil,
                    "value_raw": fact.value_raw,
                    "value_numeric": _numeric(fact.value_raw),
                    "duplicate": fact.dup_count > 1,
                    "duplicate_count": fact.dup_count,
                    "duplicate_conflict": fact.dup_conflict,
                    "canonical": fact.canonical,
                    "source_file": source_file,
                })
        return out

    def primary_entity(self) -> tuple[str, str]:
        """대표 entity (식별자, scheme) — 가장 많이 쓰인 context entity."""
        counts: dict[tuple[str, str], int] = {}
        for ctx in self.contexts.values():
            if ctx.entity_id:
                k = (ctx.entity_id, ctx.entity_scheme)
                counts[k] = counts.get(k, 0) + 1
        if not counts:
            return "", ""
        return max(counts, key=counts.get)

    def emit_contexts(self) -> list[dict]:
        out: list[dict] = []
        for cid, ctx in self.contexts.items():
            out.append({
                "context_ref": cid,
                "entity_identifier": ctx.entity_id or None,
                "entity_scheme": ctx.entity_scheme or None,
                "period_type": ctx.period.kind,
                "period_start": ctx.period.start or None,
                "period_end": ctx.period.end or None,
                "explicit_dimensions": {ax: m for ax, m in ctx.explicit},
                "typed_dimensions": {ax: v for ax, v in ctx.typed},
                "signature": ctx.signature,
            })
        return out

    # ----- XBRL 전용 검증 리포트 -----
    def xbrl_report(self, rendered_statement_count: int) -> dict:
        all_facts = [f for fs in self.facts.values() for f in fs]
        groups: dict[tuple, list[Fact]] = {}
        for f in all_facts:
            groups.setdefault((f.concept_expanded, f.context_ref, f.unit_ref), []).append(f)
        dup_groups = [g for g in groups.values() if len(g) > 1]
        dup_fact_count = sum(len(g) for g in dup_groups)         # 중복에 연루된 fact 수
        conflict_groups = sum(                                    # 값이 충돌하는 중복 그룹 수
            1 for g in dup_groups
            if len({f.value_raw for f in g if not f.nil and f.value_raw is not None}) > 1
        )
        primary_concepts = {
            c for r in self.primary_roles() for c in self.pres[r]["nodes"]
        }
        missing = sum(1 for c in primary_concepts if not self.has_label(c))
        return {
            "xbrl_valid": not self._unresolved_locators,
            "fact_count": len(all_facts),
            "context_count": len(self.contexts),
            "unit_count": len(self.units),
            "primary_role_count": len(self.primary_roles()),
            "rendered_statement_count": rendered_statement_count,
            "duplicate_fact_count": dup_fact_count,
            "duplicate_group_count": len(dup_groups),
            "duplicate_conflict_count": conflict_groups,
            "missing_label_count": missing,
            "unresolved_locator_count": len(self._unresolved_locators),
            "dropped_context_count": len(self._dropped_contexts),
        }

    # ----- DocumentResult 조립 -----
    def to_document(self, document_id: str, source: dict) -> DocumentResult:
        from .semantic import build_semantic_units

        self._dropped_contexts = []
        pages: list[PageResult] = []
        for page_no, role in enumerate(self.primary_roles(), 1):
            table, diag = self.render_role(role)
            self._dropped_contexts.extend(diag.get("dropped_contexts", []))
            if table is None:
                continue
            title = self.role_title(role)
            pages.append(PageResult(
                page_no=page_no, width=0.0, height=0.0, page_type="table",
                selected_extractors=["xbrl"],
                blocks=[
                    PdfBlock(
                        block_id=f"p{page_no:04d}-b000", page_no=page_no,
                        block_type="heading", text=title, bbox=None,
                        source="xbrl", confidence=None,
                        metadata={"role": "statement", "role_uri": role},
                    ),
                    PdfBlock(
                        block_id=f"p{page_no:04d}-b001", page_no=page_no,
                        block_type="table", text=table.fallback_text, bbox=None,
                        source="xbrl_table", confidence=None, table=table,
                        metadata={"role_uri": role, "statement_title": title},
                    ),
                ],
                diagnostics={"role_uri": role, "columns": table.columns,
                             "context_selection": diag},
            ))

        fact_count = sum(len(v) for v in self.facts.values())
        return DocumentResult(
            schema_version="pipeline-parse-result-v1",
            document_id=document_id,
            source=source,
            preflight={
                "page_count": len(pages),
                "sha256": source.get("sha256", ""),
                "renderer": "xbrl-lxml",
                "instance": self.instance_path.name,
                "context_count": len(self.contexts),
                "fact_count": fact_count,
            },
            pages=pages,
            semantic_units=build_semantic_units(pages),
            quality={
                "block_count": sum(len(p.blocks) for p in pages),
                "statement_count": len(pages),
                "fact_count": fact_count,
                "ocr_block_ratio": 0.0,
                "mean_ocr_confidence": None,
            },
            metadata={"engine": "xbrl", "scope": "primary-statements",
                      "taxonomy": "dart-ifrs"},
        )


# --------------------------------------------------------------------------- #
# 포매팅
# --------------------------------------------------------------------------- #
def _numeric(value: Optional[str]):
    if value is None or value == "":
        return None
    try:
        return int(value)
    except ValueError:
        try:
            return float(value)
        except ValueError:
            return None


def _fmt(value: str) -> str:
    if not value:
        return ""
    num = _numeric(value)
    if isinstance(num, int):
        return f"{num:,}"
    if isinstance(num, float):
        return f"{num:,.4f}".rstrip("0").rstrip(".")
    return value


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _to_html(columns: list[str], rows: list[list[str]]) -> str:
    parts = ["<table>", "<tr>", *[f"<th>{_esc(c)}</th>" for c in columns], "</tr>"]
    for row in rows:
        parts.append("<tr>")
        parts += [f"<td>{_esc(c)}</td>" for c in row]
        parts.append("</tr>")
    parts.append("</table>")
    return "".join(parts)
