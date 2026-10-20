"""분류표 3종(xlsx)으로 `schema/010_domain_classification.sql` 을 만드는 생성기.

`gov_domain.domain_cd` 는 `{축}-{분류코드}` 형식. 축은 산업 `IND` · 기술 `TEC` · 기능 `BFN`,
분류코드는 분류표의 코드 그대로(앞자리 0 유지). 의미 분석 이미지(`ardp-context-engine`)가
gov.json 의 `terms[].domain_cd` 를 이 형식으로만 받고, 축 뒤의 코드를 ardp-expert-builder 의
도메인 트리와 같은 코드로 읽기 때문.

원본 xlsx 는 저장소 밖에 있으므로 생성한 SQL 을 커밋. 분류표가 바뀌면 다시 생성.

Examples:
    cd backend/ardp-governance
    uv run --no-project --with openpyxl python scripts/build_domain_codes.py \\
        --industry 산업분류표_정의_20261012.xlsx \\
        --technology 기술분류표_정의_20261008.xlsx \\
        --function 기능분류표_정의_20261008.xlsx
"""

from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path

import openpyxl

#: 축 약어. 이미지의 축 이름은 industry · technology · business_function.
AXES = (("industry", "IND", "산업"), ("technology", "TEC", "기술"), ("function", "BFN", "기능"))

OUT = Path(__file__).resolve().parent.parent / "schema" / "010_domain_classification.sql"


@dataclass(frozen=True)
class Domain:
    """`gov_domain` 한 행."""

    domain_cd: str
    domain_nm: str
    description: str


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def read_sheet(path: Path, prefix: str) -> list[Domain]:
    """분류표 첫 시트의 분류 행.

    표마다 머리말 줄 수와 열 순서가 달라 열을 이름으로 찾음. 머리글 행은 `분류단계` 가 있는
    첫 행, 이름은 `분류단계` 값과 같은 이름의 열(예: `소분류` 행이면 `소분류` 열),
    설명은 이름에 `정의` 가 든 첫 열. 설명이 빈 행은 이름으로 대체(`description` NOT NULL).

    Raises:
        ValueError: 머리글을 못 찾거나 같은 코드가 두 번 나올 때.
    """
    sheet = openpyxl.load_workbook(path, read_only=True, data_only=True).worksheets[0]
    rows = list(sheet.iter_rows(values_only=True))
    header_at = next((i for i, r in enumerate(rows) if "분류단계" in [_text(c) for c in r]), None)
    if header_at is None:
        raise ValueError(f"{path.name}: `분류단계` 머리글 행이 없다")
    header = [_text(c) for c in rows[header_at]]
    level_col = header.index("분류단계")
    code_col = header.index("코드") if "코드" in header else header.index("분류코드")
    desc_col = next(i for i, h in enumerate(header) if "정의" in h)

    found: dict[str, Domain] = {}
    for row in rows[header_at + 1 :]:
        cells = [_text(c) for c in row]
        code, level = cells[code_col], cells[level_col]
        if not code or level not in header:
            continue
        name = cells[header.index(level)]
        domain_cd = f"{prefix}-{code}"
        if domain_cd in found:
            raise ValueError(f"{path.name}: 코드 중복 {domain_cd}")
        found[domain_cd] = Domain(domain_cd, name, cells[desc_col] or name)
    return list(found.values())


def _literal(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def render(domains: list[Domain], sources: list[str]) -> str:
    """마이그레이션 SQL. 다시 돌려도 바뀐 행만 갱신(governance `migrate` 는 매번 전부 재실행)."""
    values = ",\n".join(
        f"    ({_literal(d.domain_cd)}, {_literal(d.domain_nm)}, {_literal(d.description)})"
        for d in domains
    )
    source_lines = "\n".join(f"--   {s}" for s in sources)
    return f"""-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 도메인 코드표를 분류표 3종으로 채운다  (2026-10-20)
-- ══════════════════════════════════════════════════════════════════════
-- 생성물 — 손으로 고치지 않는다. `scripts/build_domain_codes.py` 가 분류표에서 다시 쓴다.
--
-- domain_cd = {{축}}-{{분류코드}}. 축은 산업 IND · 기술 TEC · 기능 BFN, 분류코드는 분류표 그대로.
-- 의미 분석 이미지(ardp-context-engine)가 gov.json 의 terms[].domain_cd 를 이 형식으로만 받는다.
-- 축 뒤의 코드는 ardp-expert-builder 의 도메인 트리와 같은 코드다.
--
-- 원본 ({len(domains)}행):
{source_lines}
--
-- `migrate` 는 이 파일을 매번 다시 돌린다 — 이름 · 설명이 바뀐 행만 UPDATE 해서 변경 이력이
-- 배포마다 쌓이지 않게 한다. 분류표에서 빠진 코드는 지우지 않는다 (용어가 가리킬 곳을 잃는다).

SELECT set_config('ardp.actor', 'migration:010_domain_classification', true);

INSERT INTO ardp.gov_domain (domain_cd, domain_nm, description) VALUES
{values}
ON CONFLICT (domain_cd) DO UPDATE
   SET domain_nm   = EXCLUDED.domain_nm,
       description = EXCLUDED.description
 WHERE (ardp.gov_domain.domain_nm, ardp.gov_domain.description)
       IS DISTINCT FROM (EXCLUDED.domain_nm, EXCLUDED.description);
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="분류표 3종 → 010_domain_classification.sql")
    for name, _, label in AXES:
        parser.add_argument(f"--{name}", type=Path, required=True, help=f"{label}분류표 xlsx")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args(argv)

    domains: list[Domain] = []
    sources: list[str] = []
    for name, prefix, label in AXES:
        path: Path = getattr(args, name)
        rows = read_sheet(path, prefix)
        domains += rows
        sources.append(f"{prefix} {label}  {path.name}  {len(rows)}행")
    args.out.write_text(render(domains, sources), encoding="utf-8", newline="\n")
    print(f"{args.out} — {len(domains)}행", file=sys.stderr)
    for line in sources:
        print(f"  {line}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
