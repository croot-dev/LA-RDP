"""드라이버가 선언하는 것은 폼 스키마와 목록 컬럼이다 (spec 9장).

화면은 둘 다 서버 선언에서 그린다. 프론트에 폼 9벌 + 표 9벌을 손으로 박으면
그것이 곧 두 벌 관리이고, 한쪽만 고쳐지는 사고가 난다.
"""

from __future__ import annotations

import pytest
from pydantic import BaseModel, ValidationError

from src.drivers.base import ConnectionInfo, Driver
from src.drivers.ftp import FtpConfig, FtpDriver
from src.drivers.registry import REGISTRY, get_driver
from src.errors import UnknownConnectionType

#: scan_items 가 실제로 갖는 컬럼. 컬럼 선언이 이 밖을 가리키면 화면이 빈 칸을 그린다.
ITEM_FIELDS = {"source_path", "name", "item_type", "size_bytes", "modified_at", "is_archive"}


def test_registry_is_not_empty():
    """빈 집합 위에서 통과하는 검사를 만들지 않는다."""
    assert len(REGISTRY) >= 1


def test_get_driver_finds_ftp():
    driver = get_driver("ftp")

    assert driver.connection_type == "ftp"
    assert driver.label == "FTP"


def test_get_driver_refuses_an_unknown_type():
    """모르는 유형은 조용히 넘어가지 않는다."""
    with pytest.raises(UnknownConnectionType):
        get_driver("carrier-pigeon")


def test_ftp_config_requires_host_and_credentials():
    with pytest.raises(ValidationError):
        FtpConfig(port=21)


def test_ftp_config_defaults_to_port_21_and_passive():
    """목업의 FTP 폼이 그런 형태다. Port 21 이고 Passive Mode 가 켜져 있다."""
    config = FtpConfig(host="ftp.company.internal", base_path="/incoming", username="data_user")

    assert config.port == 21
    assert config.is_passive is True


def test_ftp_summarize_makes_the_two_lines_the_list_shows():
    """목록의 두 줄은 서버가 만든다. 유형을 아는 곳이 서버뿐이기 때문이다."""
    config = FtpConfig(
        host="ftp.product.local", port=22, base_path="/daily/products", username="data_user"
    )

    assert FtpDriver().summarize(config) == ConnectionInfo(
        primary="ftp.product.local:22",
        secondary="Path: /daily/products",
    )


def test_ftp_list_columns_name_the_file_vocabulary():
    """FTP 는 파일명 · 경로 · 형식 · 크기 · 수정일로 컬럼을 구성한다 (spec 7장)."""
    columns = FtpDriver().list_columns()

    assert [c.field for c in columns] == [
        "name",
        "source_path",
        "item_type",
        "size_bytes",
        "modified_at",
    ]
    assert [c.label for c in columns] == ["파일명", "경로", "형식", "크기", "수정일"]
    assert [c.type for c in columns] == ["text", "text", "text", "bytes", "datetime"]


def test_every_declared_column_points_at_a_real_field():
    """컬럼 선언이 scan_items 에 없는 필드를 가리키면 화면이 빈 칸을 그린다."""
    for driver in REGISTRY.values():
        for column in driver.list_columns():
            assert column.field in ITEM_FIELDS, f"{driver.connection_type}: {column.field}"


def test_config_model_refuses_a_credential_field():
    """**자격증명은 이 모델에 들어올 수조차 없다.**

    조용히 무시하면 값을 넘기지 않은 것과 넘겼는데 사라진 것을 구분할 수 없다.
    """
    with pytest.raises(ValidationError):
        FtpConfig(host="h", base_path="/p", username="u", password="hunter2")  # noqa: S106 (거절되는지 확인하려고 일부러 넣는다)


def test_config_model_refuses_a_typo():
    """`hostname` 은 `host` 의 오타다. 조용히 무시하면 왜 접속되지 않는지 헤매게 된다.

    **필수 필드를 전부 채운 뒤에** 오타를 더한다. 하나라도 빠뜨리면
    필수 필드 없음으로 실패해서 `extra="forbid"` 를 지워도 통과한다.
    그러면 이 검사는 아무것도 증명하지 않는다.
    """
    with pytest.raises(ValidationError):
        FtpConfig(host="h", base_path="/p", username="u", hostname="h")


def test_ftp_resolve_path_uses_base_path_when_omitted():
    config = FtpConfig(host="h", base_path="/download", username="u")

    assert FtpDriver().resolve_path(config, None) == "/download"


def test_ftp_resolve_path_composes_under_base_path():
    """요청 경로는 base_path 를 대체하지 않고 그 아래에 이어 붙는다."""
    config = FtpConfig(host="h", base_path="/download", username="u")

    assert FtpDriver().resolve_path(config, "/upload") == "/download/upload"


def test_ftp_resolve_path_avoids_a_duplicate_slash():
    config = FtpConfig(host="h", base_path="/download/", username="u")

    assert FtpDriver().resolve_path(config, "/upload") == "/download/upload"


def test_a_valid_config_still_dumps_without_any_secret():
    """정상 경로는 그대로 동작한다. dump 에 자격증명이 들어갈 자리가 없다."""
    dumped = FtpConfig(host="h", base_path="/p", username="u").model_dump()

    assert set(dumped) == {"host", "port", "base_path", "username", "is_passive"}


def test_every_registered_driver_satisfies_the_contract():
    """**새 유형을 더할 때 이 검사가 공짜로 돈다.**

    `runtime_checkable` 은 메서드든 속성이든 이름이 있는지만 확인한다.
    시그니처와 타입은 보지 않으며, 그것은 mypy 의 몫이다.
    그래도 `list_columns` 를 `list_column` 으로 오타 내거나,
    `config_model` 을 빠뜨리는 부류는 여기서 걸린다.
    """
    assert REGISTRY, "레지스트리가 비어 있다"

    for connection_type, driver in REGISTRY.items():
        assert isinstance(driver, Driver), connection_type
        assert driver.connection_type == connection_type, "레지스트리 키와 드라이버가 어긋난다"
        assert issubclass(driver.config_model, BaseModel), connection_type


def test_ftp_output_name_keeps_the_original_file_name():
    """FTP 는 원본 이름 그대로다. extractor 가 확장자로 무엇인지 판단한다."""
    assert FtpDriver().output_name("/upload/reports/2026/a.pdf") == "a.pdf"


def test_postgres_output_name_keeps_the_schema_and_adds_csv():
    """스키마를 남겨야 다른 스키마의 같은 이름 테이블이 같은 자리에 덮어쓰지 않는다."""
    from src.drivers.postgres import PostgresDriver

    assert PostgresDriver().output_name("ardp.con_scan_items") == "ardp.con_scan_items.csv"


async def test_the_types_without_choices_return_an_empty_list():
    """빈 목록은 이 칸을 직접 입력한다는 뜻이다. 두 유형의 동작이 지금과 같아야 한다."""
    for connection_type in ("ftp", "postgres"):
        driver = get_driver(connection_type)

        assert await driver.options({}, None, field_name="project") == []
