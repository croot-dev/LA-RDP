"""분류표 3종(xlsx)으로 도메인 코드 SQL과 산업 예외 Map을 만드는 생성기.

`gov_domain.domain_cd` 는 `{접두사}-{분류코드}` 형식. 산업 `IND` · 기술 `TEC` · 기능 `BFN`,
분류코드는 분류표의 코드 그대로(앞자리 0 유지). 의미 분석 이미지(`ardp-context-engine`)가
gov.json 의 `terms[].domain_cd` 를 이 형식으로만 받고, 축 뒤의 코드를 ardp-expert-builder 의
도메인 트리와 같은 코드로 읽기 때문.

원본 xlsx는 TEST_DATA/expert에 있다. 한 번 읽고 검증한 데이터로
010_domain_classification.sql과 src/industry_parents.py를 함께 생성한다.
--out-dir는 SQL 디렉터리, --map-out은 산업 예외 Map의 출력 파일이다.

Examples:
    cd backend/ardp-governance
    uv run --no-project --with openpyxl python scripts/build_domain_codes.py \\
        --industry 산업분류_정의_20261012.xlsx \\
        --technology 기술분류표_정의_20261008.xlsx \\
        --function 업무기능분류표_정의_20261008.xlsx
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from importlib import import_module
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

COMPONENT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_DIR = COMPONENT_DIR / "schema"
SRC_DIR = COMPONENT_DIR / "src"

# 소스 루트 이름 src는 컴포넌트마다 같으므로 이 생성기만의 별칭으로 연다.
_PACKAGE = "_domain_codegen"
_spec = spec_from_file_location(
    _PACKAGE, SRC_DIR / "__init__.py", submodule_search_locations=[str(SRC_DIR)]
)
assert _spec and _spec.loader
_package = module_from_spec(_spec)
sys.modules[_PACKAGE] = _package
_spec.loader.exec_module(_package)
parent_of = import_module(f"{_PACKAGE}.domain_scope").parent_of

CLASSIFICATIONS = (
    ("industry", "IND", "산업"),
    ("technology", "TEC", "기술"),
    ("function", "BFN", "업무기능"),
)
LEVELS = ("대분류", "중분류", "소분류", "세분류", "세세분류")


@dataclass(frozen=True)
class Domain:
    """코드·이름·설명·부모 관계를 담은 도메인 한 행. 참조 코드는 접두사를 포함한다."""

    domain_cd: str
    domain_nm: str
    description: str
    parent_cd: str | None


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def parse_rows(rows: Iterable[Sequence[object]], prefix: str, source: str) -> list[Domain]:
    """머리글 이후의 모든 분류 행을 검증한다. 잘못된 행을 조용히 건너뛰지 않는다."""
    numbered_rows = enumerate(([_text(c) for c in row] for row in rows), start=1)
    header = next((row for _, row in numbered_rows if "분류단계" in row), None)
    if header is None:
        raise ValueError(f"{source}: `분류단계` 머리글 행이 없다")

    def column(label: str, names: list[str]) -> int:
        indexes = [i for i, name in enumerate(header) if name in names]
        if len(indexes) != 1:
            raise ValueError(f"{source}: `{label}` 열이 없거나 중복된다")
        return indexes[0]

    level_col = column("분류단계", ["분류단계"])
    code_col = column("코드/분류코드", ["코드", "분류코드"])
    desc_col = column("정의", [name for name in header if "정의" in name])
    levels = [level for level in LEVELS if level in header]
    if not levels or tuple(levels) != LEVELS[: len(levels)]:
        raise ValueError(f"{source}: 분류 단계 열이 누락되었다")
    level_cols = [column(level, [level]) for level in levels]
    parent_col = column("상위코드", ["상위코드"]) if "상위코드" in header else None

    # 전체 경로를 키로 삼아 다른 대분류 아래에 같은 이름이 있어도 구분한다.
    by_path: dict[tuple[str, ...], str] = {}
    records: dict[str, tuple[int, tuple[str, ...], str, str | None]] = {}
    for row_number, cells in numbered_rows:
        if not any(cells):
            continue
        cells += [""] * (len(header) - len(cells))
        code, level = cells[code_col], cells[level_col]
        location = f"{source}:{row_number}행"
        if not code or level not in levels:
            raise ValueError(
                f"{location}: 코드 또는 분류단계가 올바르지 않다 ({code!r}, {level!r})"
            )
        depth = levels.index(level)
        names = tuple(cells[c] for c in level_cols[: depth + 1])
        if not all(names):
            raise ValueError(f"{location}: 분류명 경로가 비어 있다 ({code})")
        if any(cells[c] for c in level_cols[depth + 1 :]):
            raise ValueError(f"{location}: 분류단계보다 하위의 분류명이 있다 ({code})")
        if code in records:
            raise ValueError(f"{location}: 코드 중복 {prefix}-{code}")
        if names in by_path:
            raise ValueError(f"{location}: 분류명 경로 중복 {names}")
        parent = (cells[parent_col] or None) if parent_col is not None else None
        by_path[names] = code
        records[code] = (row_number, names, cells[desc_col] or names[-1], parent)

    if not records:
        raise ValueError(f"{source}: 빈 분류표")

    domains = []
    for code, (row_number, names, description, explicit_parent) in records.items():
        parent = None
        if len(names) > 1:
            parent = by_path.get(names[:-1])
            if parent is None:
                raise ValueError(f"{source}:{row_number}행: 없는 부모 분류 {names[:-1]}")
        if parent_col is not None:
            if explicit_parent != parent:
                raise ValueError(
                    f"{source}:{row_number}행: 상위코드와 분류명 경로 불일치 "
                    f"({code}: {explicit_parent!r} != {parent!r})"
                )
            parent = explicit_parent
        # 부모 경로의 길이가 정확히 한 단계 짧으므로 자기 참조·순환도 허용되지 않는다.
        domains.append(
            Domain(
                f"{prefix}-{code}", names[-1], description, f"{prefix}-{parent}" if parent else None
            )
        )
    return domains


def read_sheet(path: Path, prefix: str) -> list[Domain]:
    """첫 시트를 읽고 닫는다. 문자 코드와 숫자 셀의 0 채움 표시를 보존한다."""
    import openpyxl

    def value(cell) -> str:
        raw = cell.value
        if cell.data_type in {"f", "e"}:
            raise ValueError(
                f"{path.name}:{cell.coordinate}: 수식·오류 대신 확정된 값을 입력해야 한다"
            )
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            if int(raw) == raw:
                text = str(int(raw))
                if cell.number_format and set(cell.number_format) == {"0"}:
                    return text.zfill(len(cell.number_format))
                return text
        return _text(raw)

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=False)
    try:
        rows = ([value(cell) for cell in row] for row in workbook.worksheets[0].iter_rows())
        return parse_rows(rows, prefix, path.name)
    finally:
        workbook.close()


def read_sources(args: argparse.Namespace) -> tuple[list[Domain], list[str]]:
    domains: list[Domain] = []
    sources: list[str] = []
    for name, prefix, label in CLASSIFICATIONS:
        path = getattr(args, name)
        rows = read_sheet(path, prefix)
        domains.extend(rows)
        sources.append(f"{prefix} {label}  {path.name}  {len(rows)}행")
    return domains, sources


def literal(value: str | None) -> str:
    """줄바꿈도 이스케이프해 SQL은 한 행으로, 실제 설명의 공백·개행은 그대로 보존한다."""
    if value is None:
        return "NULL"
    escaped = value.replace("\\", "\\\\").replace("'", "''")
    escaped = escaped.replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
    return "E'" + escaped + "'"


def render_codes(domains: list[Domain], sources: list[str]) -> str:
    """마이그레이션 SQL. 다시 돌려도 바뀐 행만 갱신(governance `migrate` 는 매번 전부 재실행)."""
    values = ",\n".join(
        f"    ({literal(d.domain_cd)}, {literal(d.domain_nm)}, {literal(d.description)})"
        for d in domains
    )
    source_lines = "\n".join(f"--   {s}" for s in sources)
    return f"""-- ══════════════════════════════════════════════════════════════════════
-- ardp-governance — 도메인 코드표를 분류표 3종으로 채운다
-- ══════════════════════════════════════════════════════════════════════
-- 생성물 — 손으로 고치지 않는다. `scripts/build_domain_codes.py` 가 분류표에서 다시 쓴다.
--
-- domain_cd = {{접두사}}-{{분류코드}}. 산업 IND · 기술 TEC · 기능 BFN, 분류코드는 분류표 그대로.
-- 의미 분석 이미지(ardp-context-engine)가 gov.json 의 terms[].domain_cd 를 이 형식으로만 받는다.
-- 접두사 뒤의 코드는 ardp-expert-builder 의 도메인 트리와 같은 코드다.
-- 부모 관계는 domain_scope.py의 코드 규칙과 industry_parents.py의 산업 예외 Map으로 계산한다.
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


def industry_parent_map(domains: list[Domain]) -> dict[str, str]:
    """산업 숫자 2자리 → 영문 대분류만 추출하고 전체 원본 계층을 계산 규칙과 대조한다."""
    parents: dict[str, str] = {}
    for row in domains:
        if re.fullmatch(r"IND-[0-9]{2}", row.domain_cd):
            if not row.parent_cd or not re.fullmatch(r"IND-[A-Z]", row.parent_cd):
                raise ValueError(f"{row.domain_cd}: 산업 중분류의 부모는 영문 대분류여야 한다")
            parents[row.domain_cd[4:]] = row.parent_cd[4:]
    for row in domains:
        derived = parent_of(row.domain_cd, industry_parents=parents)
        if derived != row.parent_cd:
            raise ValueError(
                f"{row.domain_cd}: 코드 규칙과 원본 부모 불일치 ({derived!r} != {row.parent_cd!r})"
            )
    return dict(sorted(parents.items()))


def render_industry_parents(parents: dict[str, str]) -> str:
    entries = "\n".join(f'    "{code}": "{parent}",' for code, parent in parents.items())
    return (
        '"""산업 중분류 → 대분류. scripts/build_domain_codes.py 생성물; 직접 수정하지 않는다."""\n'
        "\nIND_DIVISION_PARENT: dict[str, str] = {\n" + entries + "\n}\n"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="분류표 3종 → 도메인 코드 SQL·산업 예외 Map")
    for name, _, label in CLASSIFICATIONS:
        parser.add_argument(f"--{name}", type=Path, required=True, help=f"{label}분류표 xlsx")
    parser.add_argument("--out-dir", type=Path, default=SCHEMA_DIR, help="SQL 출력 디렉터리")
    parser.add_argument(
        "--map-out",
        type=Path,
        default=SRC_DIR / "industry_parents.py",
        help="산업 예외 Map Python 파일",
    )
    args = parser.parse_args(argv)

    domains, sources = read_sources(args)
    # 모든 입력·계층을 검증하고 두 산출물을 렌더링한 뒤에만 파일을 쓴다.
    parents = industry_parent_map(domains)
    outputs = {
        args.out_dir / "010_domain_classification.sql": render_codes(domains, sources),
        args.map_out: render_industry_parents(parents),
    }
    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
        print(path, file=sys.stderr)
    for source in sources:
        print(f"  {source}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
