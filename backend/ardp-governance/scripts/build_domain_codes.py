"""분류표 3종(xlsx)으로 도메인 코드와 부모 관계 SQL을 함께 만드는 생성기.

`gov_domain.domain_cd` 는 `{접두사}-{분류코드}` 형식. 산업 `IND` · 기술 `TEC` · 기능 `BFN`,
분류코드는 분류표의 코드 그대로(앞자리 0 유지). 의미 분석 이미지(`ardp-context-engine`)가
gov.json 의 `terms[].domain_cd` 를 이 형식으로만 받고, 축 뒤의 코드를 ardp-expert-builder 의
도메인 트리와 같은 코드로 읽기 때문.

원본 xlsx는 TEST_DATA/expert에 있다. 한 번 읽고 검증한 데이터로
010_domain_classification.sql과 013_domain_metadata.sql을 함께 생성한다.
기본 출력은 schema/이며 --out-dir로 다른 디렉터리를 지정할 수 있다.

Examples:
    cd backend/ardp-governance
    uv run --no-project --with openpyxl python scripts/build_domain_codes.py \\
        --industry 산업분류_정의_20261012.xlsx \\
        --technology 기술분류표_정의_20261008.xlsx \\
        --function 업무기능분류표_정의_20261008.xlsx
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schema"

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
-- 부모 관계는 동일한 분류표로 생성한 013_domain_metadata.sql에서 적재한다.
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


def render_metadata(domains: list[Domain], sources: list[str]) -> str:
    values = ",\n".join(
        f"    ({literal(row.domain_cd)}, {literal(row.parent_cd)})"
        for row in sorted(domains, key=lambda row: row.domain_cd)
    )
    source_lines = "\n".join(f"--   {source}" for source in sources)
    return f"""-- 분류표 3종, {len(domains)}행의 부모 관계.
-- 생성물: scripts/build_domain_codes.py. 010과 함께 동일한 데이터로 생성한다.
-- 산업은 상위코드를 사용하고 분류명 경로와 대조한다.
-- 기술·업무기능은 전체 분류명 경로로 연결한다. 코드 길이·행 순서로 추론하지 않는다.
-- 원본:
{source_lines}
-- 010 이후 실행. 원본에 없는 기존 코드와 활성 상태는 보존한다.

SELECT set_config('ardp.actor', 'migration:013_domain_metadata', true);
ALTER TABLE ardp.gov_domain DROP COLUMN IF EXISTS domain_nm_en;
ALTER TABLE ardp.gov_domain ADD COLUMN IF NOT EXISTS parent_cd text;

DO $$ BEGIN
    -- 개발 중 적용한 domain_axis와 복합 FK를 정리한다. 기존 부모 관계는 보존한다.
    IF EXISTS (SELECT 1 FROM pg_attribute
               WHERE attrelid = 'ardp.gov_domain'::regclass
                 AND attname = 'domain_axis' AND NOT attisdropped) THEN
        ALTER TABLE ardp.gov_domain DROP CONSTRAINT IF EXISTS gov_domain_parent_fkey;
        ALTER TABLE ardp.gov_domain DROP CONSTRAINT IF EXISTS gov_domain_parent_check;
        ALTER TABLE ardp.gov_domain DROP CONSTRAINT IF EXISTS gov_domain_axis_code_key;
        ALTER TABLE ardp.gov_domain DROP COLUMN domain_axis;
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conrelid = 'ardp.gov_domain'::regclass
                     AND conname = 'gov_domain_parent_check') THEN
        ALTER TABLE ardp.gov_domain ADD CONSTRAINT gov_domain_parent_check
            CHECK (parent_cd IS NULL OR (parent_cd <> domain_cd AND
                (CASE WHEN strpos(domain_cd, '-') = 0 THEN ''
                      ELSE split_part(domain_cd, '-', 1) END) =
                (CASE WHEN strpos(parent_cd, '-') = 0 THEN ''
                      ELSE split_part(parent_cd, '-', 1) END)));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conrelid = 'ardp.gov_domain'::regclass
                     AND conname = 'gov_domain_parent_fkey') THEN
        ALTER TABLE ardp.gov_domain ADD CONSTRAINT gov_domain_parent_fkey
            FOREIGN KEY (parent_cd) REFERENCES ardp.gov_domain (domain_cd);
    END IF;
END $$;
CREATE INDEX IF NOT EXISTS gov_domain_parent_idx ON ardp.gov_domain (parent_cd);

CREATE TEMP TABLE domain_metadata_seed (
    domain_cd text PRIMARY KEY, parent_cd text
) ON COMMIT DROP;
INSERT INTO domain_metadata_seed VALUES
{values};

-- 010에 없는 코드가 있으면 일부만 반영하지 않고 마이그레이션을 중단한다.
DO $$ BEGIN
    IF EXISTS (
        SELECT 1 FROM domain_metadata_seed s
        LEFT JOIN ardp.gov_domain d USING (domain_cd)
        WHERE d.domain_cd IS NULL
    ) THEN
        RAISE EXCEPTION 'classification codes do not match gov_domain (regenerate 010 and 013)';
    END IF;
END $$;

UPDATE ardp.gov_domain d
   SET parent_cd = s.parent_cd
  FROM domain_metadata_seed s
 WHERE d.domain_cd = s.domain_cd
   AND d.parent_cd IS DISTINCT FROM s.parent_cd;
DROP TABLE domain_metadata_seed;

COMMENT ON COLUMN ardp.gov_domain.parent_cd IS
    '동일 분류의 상위 도메인 참조 코드. 대분류는 NULL. 코드 패턴 대신 계층 조회에 사용';
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="분류표 3종 → 도메인 코드·부모 관계 SQL")
    for name, _, label in CLASSIFICATIONS:
        parser.add_argument(f"--{name}", type=Path, required=True, help=f"{label}분류표 xlsx")
    parser.add_argument("--out-dir", type=Path, default=SCHEMA_DIR, help="SQL 출력 디렉터리")
    args = parser.parse_args(argv)

    domains, sources = read_sources(args)
    # 입력 검증과 두 SQL 렌더링을 모두 끝낸 뒤 출력한다.
    outputs = {
        "010_domain_classification.sql": render_codes(domains, sources),
        "013_domain_metadata.sql": render_metadata(domains, sources),
    }
    args.out_dir.mkdir(parents=True, exist_ok=True)
    for filename, sql in outputs.items():
        path = args.out_dir / filename
        path.write_text(sql, encoding="utf-8", newline="\n")
        print(f"{path} — {len(domains)}행", file=sys.stderr)
    for source in sources:
        print(f"  {source}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
