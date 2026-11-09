"""후보 선택지의 유형별 Job 연결과 상위 도메인 검색을 검증한다."""

import pytest
from ardp_governance import candidate_queries
from ardp_governance.domain_scope import DomainHierarchy, build_hierarchy
from psycopg.rows import dict_row


def test_domain_options_include_all_registered_ancestors():
    tree = build_hierarchy(
        [
            "TEC-1",
            "TEC-1001",
            "TEC-100101",
            "TEC-100102",
            "BFN-01",
            "BFN-0101",
            "BFN-010101",
            "IND-A",
            "IND-01",
            "IND-011",
            "IND-0111",
            "IND-01110",
        ]
    )
    assert tree.with_ancestors(["TEC-100101", "BFN-010101", "IND-01110"]) == sorted(
        [
            "TEC-1",
            "TEC-1001",
            "TEC-100101",
            "BFN-01",
            "BFN-0101",
            "BFN-010101",
            "IND-A",
            "IND-01",
            "IND-011",
            "IND-0111",
            "IND-01110",
        ]
    )


def test_domain_options_preserve_unknown_codes_and_do_not_skip_missing_parents():
    tree = build_hierarchy(["TEC-1", "TEC-100101"])
    assert tree.with_ancestors(["TEC-100101", "CUSTOM", "CUSTOM"]) == ["CUSTOM", "TEC-100101"]
    assert tree.with_ancestors([]) == []
    assert tree.with_ancestors(["TEC-1"]) == ["TEC-1"]


def test_domain_ancestor_walk_stops_on_cycles():
    tree = DomainHierarchy(parents={"a": "b", "b": "a"}, children={})
    assert tree.with_ancestors(["a"]) == ["a", "b"]


@pytest.fixture
def candidates_db(domain_db):
    conn, domain_table = domain_db
    conn.row_factory = dict_row
    namespace = domain_table.split(".")[0]
    # 본 테이블/뷰를 건드리지 않고 후보 뷰의 조회 계약을 별도 스키마에 구성한다.
    conn.execute(
        f"CREATE TABLE {namespace}.candidate (candidate_type text, subject_id bigint, "
        "domain_cd text, origin text, status text, target_term_id bigint, "
        "discovered_text text DEFAULT 'candidate', proposal_detail text)"
    )
    conn.execute(f"CREATE TABLE {namespace}.gov_term (term_id bigint, term_nm text, status text)")
    conn.execute(
        f"CREATE TABLE {namespace}.gov_change_log "
        "(table_nm text, row_pk text, action text, changed_at timestamptz)"
    )
    conn.execute(
        f"CREATE TABLE {namespace}.gov_evidence "
        "(term_id bigint, expression_id bigint, rule_id bigint, ref_id text)"
    )
    with conn.cursor() as cur:
        cur.executemany(
            f"INSERT INTO {domain_table} (domain_cd, domain_nm, description) VALUES (%s, %s, '')",
            [
                (code, code)
                for code in [
                    "TEC-1",
                    "TEC-1001",
                    "TEC-100101",
                    "TEC-100102",
                    "BFN-01",
                    "BFN-0101",
                    "BFN-010101",
                ]
            ],
        )
        cur.executemany(
            f"INSERT INTO {namespace}.candidate "
            "(candidate_type, subject_id, domain_cd, origin, status) VALUES (%s, %s, %s, %s, %s)",
            [
                ("TERM", 1, "TEC-100101", "AGENT", "CANDIDATE"),
                ("EXPRESSION", 1, "TEC-100101", "AGENT", "ACTIVE"),
                ("RULE", 1, "BFN-010101", "AGENT", "REJECTED"),
                ("TERM", 2, "TEC-100102", "HUMAN", "CANDIDATE"),
            ],
        )
        cur.executemany(
            f"INSERT INTO {namespace}.gov_evidence VALUES (%s, %s, %s, %s)",
            [
                (1, None, None, "s3://bucket/job/9/doc/a"),
                (1, None, None, "s3://bucket/job/9/doc/b"),
                (None, 1, None, "s3://bucket/job/20/doc/a"),
                (None, None, 1, "s3://bucket/job/100/doc/a"),
                (2, None, None, "s3://bucket/job/777/doc/a"),
                (None, 2, None, "s3://bucket/job/888/doc/a"),
                (1, None, None, "s3://bucket/job/0/doc/a"),
                (1, None, None, "s3://bucket/doc/a"),
            ],
        )

    class ScopedConnection:
        def execute(self, sql, params=None):
            return conn.execute(sql.replace("ardp.", f"{namespace}."), params)

    return ScopedConnection()


def listing(conn, **overrides):
    return candidate_queries.list_candidates(
        conn,
        **{
            "status": "CANDIDATE",
            "candidate_type": None,
            "domain_cd": "",
            "q": "",
            "page": 1,
            "size": 10,
            **overrides,
        },
    )


def test_job_options_keep_all_types_and_statuses_without_cross_type_id_matches(candidates_db):
    result = listing(candidates_db)
    assert result["job_ids"] == ["100", "20", "9"]
    assert result["counts"] == {"CANDIDATE": 1, "ACTIVE": 1, "REJECTED": 1, "INACTIVE": 0}
    assert result["items"][0]["job_ids"] == ["9"]


@pytest.mark.parametrize("domain", ["TEC-1", "TEC-1001", "TEC-100101"])
def test_each_domain_depth_finds_descendant_candidates(candidates_db, domain):
    result = listing(candidates_db, domain_cd=domain)
    assert result["total"] == 1
    assert result["items"][0]["domain_cd"] == "TEC-100101"
    assert result["domain_cds"] == [
        "BFN-01",
        "BFN-0101",
        "BFN-010101",
        "TEC-1",
        "TEC-1001",
        "TEC-100101",
    ]


@pytest.mark.parametrize(
    "filters",
    [
        {"candidate_type": "RULE", "status": "REJECTED"},
        {"job_id": 9, "size": 1},
        {"q": "no-matches"},
        {"page": 2, "size": 1},
        {"domain_cd": "TEC-100102"},
    ],
)
def test_options_do_not_shrink_with_filters_or_pagination(candidates_db, filters):
    unfiltered = listing(candidates_db)
    filtered = listing(candidates_db, **filters)
    assert filtered["job_ids"] == unfiltered["job_ids"]
    assert filtered["domain_cds"] == unfiltered["domain_cds"]
