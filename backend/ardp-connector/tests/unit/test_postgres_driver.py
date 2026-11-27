"""PostgreSQL 유형은 파일이 아니라 테이블을 항목으로 다룬다 (spec 7장)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.drivers.base import ConnectionInfo
from src.drivers.postgres import PostgresConfig, PostgresDriver
from src.drivers.registry import get_driver


def test_registry_knows_postgres():
    assert get_driver("postgres").label == "PostgreSQL"


def test_config_defaults_match_the_mockup():
    """목업의 PostgreSQL 폼이다. Port 5432 이고 SSL 사용이 켜져 있다."""
    config = PostgresConfig(
        host="db.company.internal", database="customer_db", username="readonly_user"
    )

    assert config.port == 5432
    assert config.is_ssl is True


def test_schema_name_is_optional_and_defaults_to_public():
    """**스키마는 선택이다.** 적지 않으면 `public` 이다.

    필수로 두면 스키마 하나당 커넥션을 하나씩 등록하게 되고, 비밀번호가 바뀔 때
    몇 개를 고쳐야 하는지 모르게 된다. 필드를 두는 이유는 등록 시점의 권한 검증이
    어느 스키마를 볼지 알아야 하기 때문이고, 스캔은 지금처럼 `source_path` 로
    다른 스키마를 본다.
    """
    config = PostgresConfig(
        host="db.company.internal", database="customer_db", username="readonly_user"
    )

    assert config.schema_name == "public"


def test_config_accepts_a_schema_name():
    config = PostgresConfig(
        host="db.company.internal",
        database="customer_db",
        schema_name="sales",
        username="readonly_user",
    )

    assert config.schema_name == "sales"


def test_the_old_schema_field_name_is_still_refused():
    """이름은 `schema_name` 하나다.

    `extra="forbid"` 라서 옛 이름은 조용히 무시되지 않고 거절된다.
    """
    with pytest.raises(ValidationError):
        PostgresConfig(
            host="db.company.internal",
            database="customer_db",
            username="readonly_user",
            db_schema="public",
        )


def test_default_scan_path_is_the_schema_the_connection_names():
    """스캔이 `source_path` 를 생략하면 커넥션에 적힌 스키마를 본다."""
    config = PostgresConfig(
        host="db.company.internal",
        database="customer_db",
        schema_name="sales",
        username="readonly_user",
    )

    assert PostgresDriver().resolve_path(config, None) == "sales"


def test_config_requires_the_database():
    with pytest.raises(ValidationError):
        PostgresConfig(host="h", username="u")


def test_summarize_shows_host_and_database():
    """목업의 10.20.14.21:5432 / Database: telecom_prod 표시에 해당한다."""
    config = PostgresConfig(
        host="10.20.14.21", port=5432, database="telecom_prod", username="readonly_user"
    )

    assert PostgresDriver().summarize(config) == ConnectionInfo(
        primary="10.20.14.21:5432",
        secondary="Database: telecom_prod",
    )


def test_list_columns_use_the_table_vocabulary_and_drop_modified_at():
    """**언제나 빈 칸인 수정일 열을 아예 보여주지 않는다** (spec 7장).

    DB 에는 테이블의 마지막 변경 시각이 없다. 그 열을 남기면 화면에
    영원히 빈 칸이 하나 선다.
    """
    columns = PostgresDriver().list_columns()

    assert [c.field for c in columns] == ["name", "source_path", "item_type", "size_bytes"]
    assert [c.label for c in columns] == ["테이블명", "스키마.테이블", "종류", "크기"]
    assert "modified_at" not in [c.field for c in columns]


def test_lineage_path_prefixes_the_database_name():
    """계보의 `source.path` 에는 DB 이름이 붙는다. 같은 호스트의 다른 DB 와 구분해야 한다."""
    config = PostgresConfig(
        host="db.company.internal", database="customer_db", username="readonly_user"
    )

    assert PostgresDriver().lineage_path(config, "sales.orders") == "customer_db.sales.orders"
