"""PostgreSQL 유형은 파일이 아니라 테이블을 항목으로 다룬다 (spec 7장)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from connector.drivers.base import ConnectionInfo
from connector.drivers.postgres import PostgresConfig, PostgresDriver
from connector.drivers.registry import get_driver


def test_registry_knows_postgres():
    assert get_driver("postgres").label == "PostgreSQL"


def test_config_defaults_match_the_mockup():
    """목업의 PostgreSQL 폼이다. Port 5432 이고 SSL 사용이 켜져 있다."""
    config = PostgresConfig(
        host="db.company.internal", database="customer_db", username="readonly_user"
    )

    assert config.port == 5432
    assert config.is_ssl is True


def test_config_has_no_schema_field():
    """**스키마는 커넥션의 정보가 아니다.**

    이 DB 에 이 계정으로 접속한다는 것과 그 안의 어느 스키마를 볼지는
    다른 질문이다. 뒤엣것은 스캔할 때마다 달라지므로 스캔 요청의
    `source_path` 로 받는다. 커넥션에 넣으면 스키마 하나당 커넥션을 하나씩
    등록하게 되고, 비밀번호가 바뀔 때 몇 개를 고쳐야 하는지 모르게 된다.

    `extra="forbid"` 라서 예전 필드를 보내면 조용히 무시되지 않고 거절된다.
    """
    with pytest.raises(ValidationError):
        PostgresConfig(
            host="db.company.internal",
            database="customer_db",
            username="readonly_user",
            db_schema="public",
        )


def test_default_scan_path_is_the_public_schema():
    """스캔이 `source_path` 를 생략하면 `public` 을 본다."""
    config = PostgresConfig(
        host="db.company.internal", database="customer_db", username="readonly_user"
    )

    assert PostgresDriver().resolve_path(config, None) == "public"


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
