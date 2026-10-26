"""분류표 해석과 코드 SQL·산업 예외 Map의 동시 생성 및 계층 규칙을 검증한다."""

import importlib
from pathlib import Path

import pytest

HEADER = ["분류단계", "코드", "대분류", "중분류", "소분류", "정의"]


@pytest.fixture
def generator(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("build_domain_codes")


def test_explicit_parent_preserves_zeroes_and_irregular_codes(generator):
    rows = [
        ["제목"],
        [*HEADER, "상위코드", "영문명"],
        ["소분류", "arbitrary", "산업", "농업", "작물", "설명", "01", "Crops"],
        ["중분류", "01", "산업", "농업", None, "설명", "A", "Agriculture"],
        ["대분류", "A", "산업", None, None, "설명", None, "Industry"],
    ]
    by_code = {d.domain_cd: d for d in generator.parse_rows(rows, "IND", "industry.xlsx")}
    assert by_code["IND-01"].parent_cd == "IND-A"
    assert by_code["IND-arbitrary"].parent_cd == "IND-01"
    assert by_code["IND-A"].parent_cd is None
    assert by_code["IND-01"].domain_nm == "농업"


@pytest.mark.parametrize("prefix", ["TEC", "BFN"])
def test_name_paths_resolve_unordered_rows_and_repeated_names(generator, prefix):
    rows = [
        HEADER,
        ["소분류", "X", "기계", "공통", "가공", "기계 가공"],
        ["중분류", "odd", "기계", "공통", None, None],
        ["중분류", "0201", "전기", "공통", None, "전기 공통"],
        ["대분류", "02", "전기", None, None, None],
        ["대분류", "A", "기계", None, None, None],
        ["소분류", "020101", "전기", "공통", "가공", "전기 가공"],
        [],
    ]
    by_code = {d.domain_cd: d for d in generator.parse_rows(rows, prefix, "source.xlsx")}
    assert len(by_code) == 6
    assert by_code[f"{prefix}-odd"].parent_cd == f"{prefix}-A"
    assert by_code[f"{prefix}-X"].parent_cd == f"{prefix}-odd"
    assert by_code[f"{prefix}-020101"].parent_cd == f"{prefix}-0201"
    assert by_code[f"{prefix}-odd"].description == "공통"


def test_headers_can_move_and_definition_keeps_newlines(generator):
    rows = [
        [None, "분류표 제목"],
        [None, "분류코드", "정의 설명", "중분류", "대분류", " 분류단계 "],
        [None, "1", "첫 줄\n둘째 줄", None, "기계", "대분류"],
        [None, "1001", None, "가공", "기계", "중분류"],
    ]
    root, child = generator.parse_rows(rows, "TEC", "technology.xlsx")
    assert root.description == "첫 줄\n둘째 줄"
    assert child.parent_cd == "TEC-1"
    assert child.domain_nm == child.description == "가공"


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "머리글"),
        ([HEADER], "빈 분류표"),
        ([["분류단계", "대분류", "정의"]], "코드/분류코드"),
        ([["분류단계", "코드", "대분류"]], "정의"),
        ([["분류단계", "코드", "대분류", "소분류", "정의"]], "단계 열"),
        ([HEADER, ["잘못된 단계", "01"]], "분류단계"),
        ([HEADER, ["대분류", None, "산업"]], "코드"),
        ([HEADER, ["대분류", "A"]], "분류명 경로가 비어"),
        ([HEADER, ["중분류", "01", None, "농업"]], "분류명 경로가 비어"),
        ([HEADER, ["대분류", "A", "산업", "농업"]], "하위의 분류명"),
        ([HEADER, ["대분류", "A", "산업"], ["대분류", "A", "기술"]], "코드 중복"),
        ([HEADER, ["대분류", "A", "산업"], ["대분류", "B", "산업"]], "경로 중복"),
        ([HEADER, ["중분류", "01", "산업", "농업"]], "없는 부모"),
    ],
    ids=[
        "no-header",
        "empty",
        "no-code-column",
        "no-description-column",
        "missing-level-column",
        "unknown-level",
        "missing-code",
        "missing-name",
        "missing-ancestor-name",
        "unexpected-child-name",
        "duplicate-code",
        "ambiguous-path",
        "missing-parent",
    ],
)
def test_invalid_rows_are_rejected(generator, rows, message):
    with pytest.raises(ValueError, match=message):
        generator.parse_rows(rows, "IND", "invalid.xlsx")


@pytest.mark.parametrize("parent", [None, "missing", "01", "B", "TEC-A"])
def test_explicit_parent_must_match_full_name_path(generator, parent):
    rows = [
        [*HEADER, "상위코드"],
        ["대분류", "A", "산업", None, None, None, None],
        ["대분류", "B", "다른 산업", None, None, None, None],
        ["중분류", "01", "산업", "농업", None, None, parent],
    ]
    with pytest.raises(ValueError, match="상위코드와 분류명 경로 불일치"):
        generator.parse_rows(rows, "IND", "invalid.xlsx")


def test_root_cannot_have_parent(generator):
    with pytest.raises(ValueError, match="상위코드와 분류명 경로 불일치"):
        generator.parse_rows(
            [[*HEADER, "상위코드"], ["대분류", "A", "산업", None, None, None, "A"]],
            "IND",
            "invalid.xlsx",
        )


def test_sql_literals_preserve_quotes_backslashes_and_null(generator):
    assert generator.literal("Farmer's \\ tools") == "E'Farmer''s \\\\ tools'"
    assert generator.literal("첫 줄 \r\n둘째 줄\t끝") == "E'첫 줄 \\r\\n둘째 줄\\t끝'"
    assert generator.literal(None) == "NULL"


def test_command_reads_each_workbook_once_and_generates_codes_and_map(
    generator, monkeypatch, tmp_path
):
    inputs = []

    def read_sheet(path, prefix):
        inputs.append((path.name, prefix))
        root, child = {"IND": ("A", "01"), "TEC": ("1", "1001"), "BFN": ("01", "0101")}[prefix]
        return generator.parse_rows(
            [HEADER, ["대분류", root, "분류"], ["중분류", child, "분류", "하위"]],
            prefix,
            path.name,
        )

    monkeypatch.setattr(generator, "read_sheet", read_sheet)
    output_dir = tmp_path / "schema"
    map_path = tmp_path / "src/industry_parents.py"
    args = [
        "--industry",
        "industry.xlsx",
        "--technology",
        "technology.xlsx",
        "--function",
        "function.xlsx",
        "--out-dir",
        str(output_dir),
        "--map-out",
        str(map_path),
    ]
    assert generator.main(args) == 0
    assert inputs == [
        ("industry.xlsx", "IND"),
        ("technology.xlsx", "TEC"),
        ("function.xlsx", "BFN"),
    ]
    code_path = output_dir / "010_domain_classification.sql"
    codes = code_path.read_text(encoding="utf-8")
    mapping = map_path.read_text(encoding="utf-8")
    for code in ("IND-01", "TEC-1001", "BFN-0101"):
        assert f"(E'{code}', E'하위', E'하위')" in codes
    assert '"01": "A"' in mapping
    assert "parent_cd" not in codes
    assert list(output_dir.iterdir()) == [code_path]

    def invalid_sheet(path, prefix):
        if prefix == "BFN":
            raise ValueError("invalid source")
        return read_sheet(path, prefix)

    monkeypatch.setattr(generator, "read_sheet", invalid_sheet)
    with pytest.raises(ValueError, match="invalid source"):
        generator.main(args)
    assert code_path.read_text(encoding="utf-8") == codes
    assert map_path.read_text(encoding="utf-8") == mapping


@pytest.mark.parametrize(
    ("code", "parent"),
    [
        ("TEC-1001", "TEC-2"),
        ("TEC-odd", "TEC-1"),
        ("BFN-010101", "BFN-02"),
        ("IND-011", "IND-02"),
        ("IND-01", "IND-99"),
    ],
)
def test_generation_rejects_parents_that_disagree_with_code_rules(generator, code, parent):
    with pytest.raises(ValueError):
        generator.industry_parent_map([generator.Domain(code, "name", "", parent)])


def test_industry_map_uses_source_relations_instead_of_previous_mapping(generator):
    rows = [
        generator.Domain("IND-Z", "section", "", None),
        generator.Domain("IND-04", "division", "", "IND-Z"),
        generator.Domain("IND-041", "group", "", "IND-04"),
    ]
    assert generator.industry_parent_map(rows) == {"04": "Z"}
