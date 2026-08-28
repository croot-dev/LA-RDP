"""의미 추적 레이어 — fact/chunk → claim(추적 단위) 정규화 (Phase A: XBRL 결정적 경로).

원칙(CTO 합의):
- chunk=검색 단위, claim=추적 단위. claim 은 출처·표현과 무관하게 같은 의미를
  가리키는 **claim_group_key** 로 묶인다 → 시간 버전·충돌은 적재(store) 레이어에서 계산.
- per-document 산출물은 결정적인 것만: claims/evidence/entities. version/conflict/topic 은
  cross-document 상태이므로 여기서 만들지 않는다.

claim_group_key 규칙(v1): sha256(canonical_json(components)). components 는 시계열
매칭이 가능하도록 **택소노미 버전 비의존**으로 정규화한다.
- predicate: expanded namespace 의 연도(택소노미 버전)를 제거한 안정 패밀리+localname
- period:   키는 날짜기반(instant=YYYY-MM-DD, duration=START..END). fiscal 라벨은 메타.
- dimension: 연결/별도 shorthand + 기타 축 정렬 결합.
"""

from __future__ import annotations

import datetime as _dt
import hashlib
import json
from typing import Optional

from .xbrl import CS_AXIS_LOCAL, CONSOLIDATED_LOCAL, SEPARATE_LOCAL, _local

CLAIM_GROUP_KEY_VERSION = "v1"

# source_type 별 기본 신뢰도(원천성). 같은 claim_group 에서 canonical 선택 기준.
DEFAULT_SOURCE_PRIORITY = {
    "xbrl": 100, "disclosure": 95, "exchange": 90, "ir": 80,
    "analyst_report": 60, "news": 40, "blog": 10,
}


# --------------------------------------------------------------------------- #
# 정규화
# --------------------------------------------------------------------------- #
def normalize_predicate(concept_expanded: str, concept_prefixed: str,
                        concept_local: str) -> str:
    """택소노미 버전(연도)을 제거한 안정 predicate. 시계열 매칭의 핵심."""
    ns = ""
    if concept_expanded.startswith("{"):
        ns = concept_expanded[1:concept_expanded.index("}")]
    if "xbrl.ifrs.org" in ns or "/ifrs-full" in ns:
        family = "ifrs-full"
    elif "/dart-gcd" in ns:
        family = "dart-gcd"
    elif "dart.fss.or.kr" in ns:
        family = "dart"
    elif "entity" in ns:
        family = "ext"
    else:
        family = concept_prefixed.split(":", 1)[0] if ":" in concept_prefixed else "x"
    return f"{family}:{concept_local}"


def _q(month: int) -> Optional[int]:
    return {3: 1, 6: 2, 9: 3, 12: 4}.get(month)


def normalize_period(ptype: str, start: Optional[str],
                     end: Optional[str]) -> tuple[str, Optional[str]]:
    """(canonical_key, fiscal_label). 키는 날짜기반(모호성 회피), fiscal 은 사람용."""
    if ptype == "instant" and end:
        y, m = int(end[:4]), int(end[5:7])
        fiscal = f"{y}Q{_q(m)}" if _q(m) and end[8:10] in ("31", "30") else None
        return end, fiscal
    if ptype == "duration" and start and end:
        fiscal = None
        try:
            d0 = _dt.date.fromisoformat(start)
            d1 = _dt.date.fromisoformat(end)
            months = round((d1 - d0).days / 30.4)
            ey, em = d1.year, d1.month
            if months >= 11:
                fiscal = f"{ey}FY"
            elif months <= 4 and _q(em):
                fiscal = f"{ey}Q{_q(em)}"             # 3개월
            elif _q(em):
                fiscal = f"{ey}Q{_q(em)}-cum"          # 누적(반기/3분기 등)
        except ValueError:
            pass
        return f"{start}..{end}", fiscal
    return ptype, None


def normalize_dimension(explicit: dict, typed: dict) -> tuple[str, Optional[str]]:
    """(dimension_key, cs) — cs=consolidated/separate. 그 외 축은 정렬 결합."""
    cs: Optional[str] = None
    parts: list[str] = []
    for ax, m in explicit.items():
        axl, ml = _local(ax), _local(m)
        if axl == CS_AXIS_LOCAL:
            cs = {CONSOLIDATED_LOCAL: "consolidated",
                  SEPARATE_LOCAL: "separate"}.get(ml, ml)
        else:
            parts.append(f"{axl}={ml}")
    for ax, v in typed.items():
        parts.append(f"{_local(ax)}~{v}")
    ordered = ([cs] if cs else []) + sorted(parts)
    return ("&".join(ordered) if ordered else "none"), cs


def claim_group_key(components: dict) -> str:
    payload = json.dumps(components, sort_keys=True, ensure_ascii=False,
                         separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# source_meta 입력 계약
# --------------------------------------------------------------------------- #
def normalize_source_meta(raw: Optional[dict], *, default_source_type: str,
                          collected_at: str) -> dict:
    raw = raw or {}
    stype = raw.get("source_type") or default_source_type
    prio = raw.get("source_priority")
    return {
        "source_site": raw.get("source_site")
        or ("DART" if stype == "xbrl" else "unknown"),
        "source_url": raw.get("source_url"),
        "canonical_url": raw.get("canonical_url"),
        "source_type": stype,
        "document_type": raw.get("document_type"),
        "published_at": raw.get("published_at"),               # 없으면 null (degrade)
        "collected_at": raw.get("collected_at") or collected_at,
        "language": raw.get("language") or "ko",
        "source_priority": prio if prio is not None
        else DEFAULT_SOURCE_PRIORITY.get(stype, 0),
        "retrieval_id": raw.get("retrieval_id"),
        "entity_hints": raw.get("entity_hints") or [],
    }


# --------------------------------------------------------------------------- #
# 빌더 (facts.jsonl rows → claims/evidence)
# --------------------------------------------------------------------------- #
def build_claims(
    facts: list[dict],
    *,
    document_id: str,
    entity_id: str,
    source_meta: dict,
    status: str = "official",
) -> tuple[list[dict], list[dict]]:
    """숫자형 fact → claim + evidence. 비수치/ nil 은 Phase A 에서 제외."""
    claims: list[dict] = []
    evidence: list[dict] = []
    for i, f in enumerate(facts):
        if f.get("nil") or f.get("value_numeric") is None:
            continue
        if not f.get("canonical", True):
            continue  # 중복 fact 는 canonical 하나만 claim 화
        predicate = normalize_predicate(
            f["concept_expanded"], f["concept_prefixed"], f["concept_local"])
        period_key, fiscal = normalize_period(
            f["period_type"], f.get("period_start"), f.get("period_end"))
        dim_key, _cs = normalize_dimension(
            f.get("explicit_dimensions", {}), f.get("typed_dimensions", {}))
        unit = f.get("unit") or "none"
        components = {
            "entity_id": entity_id, "predicate": predicate,
            "period": period_key, "dimension": dim_key, "unit": unit,
        }
        key = claim_group_key(components)
        label = "|".join([entity_id, predicate, period_key, dim_key, unit])
        claim_id = f"{document_id}-claim-{i:06d}"
        claims.append({
            "claim_id": claim_id,
            "claim_group_key": key,
            "claim_group_key_version": CLAIM_GROUP_KEY_VERSION,
            "claim_group_label": label,
            "claim_group_components": components,
            "entity_id": entity_id,
            "predicate": predicate,
            "predicate_label": f.get("label_ko"),
            "value_raw": f.get("value_raw"),
            "value_numeric": f.get("value_numeric"),
            "unit": f.get("unit"),
            "period": {
                "type": f["period_type"],
                "start": f.get("period_start"),
                "end": f.get("period_end"),
                "fiscal": fiscal,
            },
            "dimensions": f.get("explicit_dimensions", {}),
            "typed_dimensions": f.get("typed_dimensions", {}),
            "status": status,
            "source_type": source_meta["source_type"],
            "source_site": source_meta["source_site"],
            "source_priority": source_meta["source_priority"],
            "published_at": source_meta["published_at"],
            "collected_at": source_meta["collected_at"],
            "provenance": {
                "document_id": document_id,
                "fact_id": f.get("fact_id"),
                "chunk_id": None,
            },
            "extraction_method": "xbrl_rule",
            "confidence": 1.0,
        })
        evidence.append({
            "evidence_id": f"{document_id}-ev-{i:06d}",
            "claim_id": claim_id,
            "document_id": document_id,
            "fact_id": f.get("fact_id"),
            "chunk_id": None,
            "evidence_type": "xbrl_fact",
            "section": (f.get("primary_statements") or [None])[0],
            "page_no": None,
            "text_span": None,
            "evidence_text": f"{predicate} = {f.get('value_raw')} {f.get('unit') or ''}".strip(),
            "confidence": 1.0,
        })
    return claims, evidence


def build_entities(*, entity_id: str, source_meta: dict,
                   xbrl_identifier: str = "", xbrl_scheme: str = "") -> list[dict]:
    hints = {h.get("entity_id"): h for h in source_meta.get("entity_hints", [])}
    hint = hints.get(entity_id) or (next(iter(hints.values()), {}) if hints else {})
    name = hint.get("name")
    return [{
        "entity_id": entity_id,
        "entity_type": hint.get("entity_type", "company"),
        "name": name,
        "normalized_name": (name or "").replace(" ", "") or None,
        "external_ids": {
            "ticker": hint.get("ticker"),
            "dart_corp_code": hint.get("dart_corp_code"),
            "lei": hint.get("lei"),
            "xbrl_identifier": xbrl_identifier or None,
            "xbrl_scheme": xbrl_scheme or None,
        },
        "source": "xbrl+source_meta",
    }]
