"""목적지 접속 정보 복사본을 FTP 설정으로 해석하는지 확인한다."""

from __future__ import annotations

import pytest
from ardp_packager.publishing.destination import UnsupportedDestination, ftp_target

CONFIG = {"host": "ftp.example", "port": 2121, "base_path": "/incoming/data/", "username": "u"}


def test_ftp_config_is_read_with_defaults() -> None:
    target = ftp_target("ftp", {"host": "h", "base_path": "/in", "username": "u"}, "pw")

    assert (target.host, target.port, target.base_path, target.username) == ("h", 21, "/in", "u")
    assert target.password == "pw" and target.is_passive is True


def test_display_never_shows_the_password() -> None:
    target = ftp_target("ftp", CONFIG, "s3cret-pw")

    assert target.display == "ftp://ftp.example:2121/incoming/data"
    assert "s3cret-pw" not in repr(target)


def test_a_missing_secret_is_an_empty_password() -> None:
    assert ftp_target("ftp", CONFIG, None).password == ""


def test_non_ftp_destination_is_refused() -> None:
    with pytest.raises(UnsupportedDestination, match="postgres"):
        ftp_target("postgres", CONFIG, "pw")


def test_missing_fields_are_named() -> None:
    with pytest.raises(UnsupportedDestination, match="base_path, username"):
        ftp_target("ftp", {"host": "h"}, "pw")


def test_display_normalizes_a_relative_base_path() -> None:
    target = ftp_target("ftp", {"host": "h", "base_path": "incoming/data/", "username": "u"}, None)

    assert target.display == "ftp://h:21/incoming/data"
