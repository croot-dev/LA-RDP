"""접속 정보의 모양을 드라이버가 정한다. 등록 폼이 이 선언으로 그려진다."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.drivers.jira import (
    JiraConfig,
    JiraConnectConfig,
    JiraDriver,
    JiraProbeConfig,
    base_url_of,
)

#: scan_items 가 실제로 갖는 컬럼이다. 컬럼 선언이 이 밖을 가리키면 화면이 빈 칸을 그린다.
ITEM_FIELDS = {"source_path", "name", "item_type", "size_bytes", "modified_at", "is_archive"}


def _config(**overrides) -> JiraConfig:
    values = {
        "host": "jira.company.internal",
        "context_path": "/jira",
        "username": "docbot",
        "project": "XM",
    }
    values.update(overrides)
    return JiraConfig.model_validate(values)


def test_the_host_refuses_a_whole_browser_address():
    """브라우저 주소를 통째로 붙여넣는 것이 가장 흔한 실수다. 조용히 고치지 않는다."""
    with pytest.raises(ValidationError):
        _config(host="https://jira.company.internal/jira")


def test_the_host_refuses_a_path():
    with pytest.raises(ValidationError):
        _config(host="jira.company.internal/jira")


def test_the_project_is_required():
    """커넥션 하나가 프로젝트 하나를 본다. 비우면 등록 시점에 검증할 대상이 없다."""
    with pytest.raises(ValidationError):
        JiraConfig.model_validate({"host": "jira.company.internal", "username": "docbot"})


def test_the_project_refuses_characters_that_break_jql():
    """프로젝트 키는 JQL 에 따옴표 없이 들어간다."""
    with pytest.raises(ValidationError):
        _config(project='XM" OR "1"="1')


def test_the_statuses_refuse_a_double_quote():
    """상태 이름은 JQL 에 큰따옴표로 감싸 넣는다."""
    with pytest.raises(ValidationError):
        _config(statuses=['Closed" OR "1"="1'])


def test_the_statuses_default_to_every_status():
    assert _config().statuses == []


def test_an_unknown_field_is_refused():
    """값을 넘기지 않은 것과 넘겼는데 무시된 것을 구분할 수 있어야 한다."""
    with pytest.raises(ValidationError):
        _config(api_token="secret")  # noqa: S106 (거절되는지 확인하려고 일부러 넣는다)


def test_the_connect_config_does_not_need_a_project():
    """선택 목록을 받는 시점에는 프로젝트가 아직 없다."""
    connect = JiraConnectConfig.model_validate(
        {"host": "jira.company.internal", "username": "docbot", "project": "XM"}
    )

    assert connect.host == "jira.company.internal"


def test_the_base_url_joins_the_scheme_port_and_context_path():
    assert base_url_of(_config()) == "https://jira.company.internal:443/jira"


def test_the_base_url_drops_the_scheme_when_ssl_is_off():
    assert base_url_of(_config(is_ssl=False, port=8080)) == "http://jira.company.internal:8080/jira"


def test_the_list_columns_point_at_real_item_fields():
    for column in JiraDriver().list_columns():
        assert column.field in ITEM_FIELDS, column.field


def test_the_summary_shows_the_project_and_the_chosen_statuses():
    info = JiraDriver().summarize(_config(statuses=["Resolved", "Closed"]))

    assert info.primary == "jira.company.internal:443/jira"
    assert "XM" in info.secondary
    assert "Resolved, Closed" in info.secondary


def test_the_summary_says_every_status_when_none_are_chosen():
    assert "전체" in JiraDriver().summarize(_config()).secondary


def test_the_path_falls_back_to_the_connection_project():
    driver = JiraDriver()

    assert driver.resolve_path(_config(), None) == "XM"
    assert driver.resolve_path(_config(), "TWA") == "TWA"


def test_this_type_is_read_only():
    """이슈를 수집해 오기만 한다. 목적지가 될 수 없다."""
    assert JiraDriver().supported_directions == frozenset({"source"})


def test_the_probe_config_does_not_need_a_project():
    """등록 전 연결 테스트는 로그인만 확인할 수 있어야 한다."""
    probe = JiraProbeConfig.model_validate({"host": "jira.company.internal", "username": "docbot"})

    assert probe.project is None


def test_the_probe_config_still_checks_a_given_project():
    with pytest.raises(ValidationError):
        JiraProbeConfig.model_validate(
            {"host": "jira.company.internal", "username": "docbot", "project": 'XM"'}
        )


def test_the_probe_config_refuses_an_unknown_field():
    with pytest.raises(ValidationError):
        JiraProbeConfig.model_validate(
            {"host": "jira.company.internal", "username": "docbot", "api_token": "x"}
        )
