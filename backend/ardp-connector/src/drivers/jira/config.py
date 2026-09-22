"""JIRA 접속 설정과 스캔 항목을 만드는 순수 함수다."""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.drivers.base import ScannedItem

#: 프로젝트 키는 JQL 에 따옴표 없이 들어간다. 키 문자만 받는다.
PROJECT_KEY = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def parsed_at(raw: str | None) -> datetime | None:
    """`2020-02-13T13:12:43.000+0900` 형식이다. 읽지 못하면 None 이다."""
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except ValueError:
        return None


def item_of(issue: dict[str, Any]) -> ScannedItem:
    """이슈 하나를 항목 하나로 만든다. `source_path` 는 스캔 안에서 유일한 이슈 키다."""
    fields = issue.get("fields") or {}
    attachments = fields.get("attachment") or []
    return ScannedItem(
        source_path=issue["key"],
        name=fields.get("summary") or issue["key"],
        item_type=(fields.get("issuetype") or {}).get("name") or "",
        #: 첨부 크기의 합이다. 첨부가 없으면 모르는 것이 아니라 실제로 0 이다.
        size_bytes=sum(int(entry.get("size") or 0) for entry in attachments),
        modified_at=parsed_at(fields.get("updated")),
        is_archive=False,
    )


class JiraConnectConfig(BaseModel):
    """서버에 붙는 데까지 필요한 값이다. 프로젝트와 상태를 요구하지 않는다.

    선택 목록을 받는 시점에는 프로젝트가 아직 정해지지 않았다. 그래서 `extra` 를
    무시로 둔다. 뒤에 더 붙은 키가 있어도 접속에는 상관이 없다.
    """

    model_config = ConfigDict(extra="ignore")

    host: str = Field(min_length=1, description="예: jira.company.internal (호스트명만)")
    port: int = Field(default=443, ge=1, le=65535)
    #: 컨텍스트 경로를 별도 필드로 받는다. host 에 붙이면 어디까지가 호스트인지
    #: 서버마다 달라지고, 이것이 틀리면 모든 요청이 404 가 된다.
    context_path: str = Field(
        default="",
        description='브라우저 주소가 …/jira/secure/Dashboard.jspa 면 "/jira" 입니다',
    )
    username: str = Field(min_length=1, description="예: docbot")
    is_ssl: bool = Field(default=True, description="https 로 접속합니다")
    #: `is_ssl` 과 다른 것이다. 이쪽은 암호화 여부가 아니라 인증서를 믿을지다.
    verify_ssl: bool = Field(
        default=True, description="서버 인증서를 검증합니다. 체인이 불완전한 서버는 끕니다"
    )

    @field_validator("host")
    @classmethod
    def _host_is_not_a_url(cls, value: str) -> str:
        """호스트명만 받는다. 브라우저 주소를 통째로 붙여넣는 것이 가장 흔한 실수다.

        알아서 분리하지 않는다. 그러면 넣은 값과 저장된 값이 달라지고
        `extra="forbid"` 로 지켜 온 기준과 어긋난다.
        """
        if "://" in value or "/" in value:
            raise ValueError(
                "host 에는 호스트명만 넣는다. https:// 는 is_ssl 로, "
                "/jira 는 context_path 로 나눈다"
            )
        return value

    @field_validator("context_path")
    @classmethod
    def _context_path_starts_with_a_slash(cls, value: str) -> str:
        """비어 있거나 슬래시로 시작한다. 둘을 이어 붙일 때 경계가 하나여야 한다."""
        if not value:
            return value
        return "/" + value.strip("/")


class JiraProbeConfig(JiraConnectConfig):
    """등록 전 연결 테스트가 받는 설정이다. 프로젝트가 없으면 로그인까지만 확인한다.

    프로젝트를 주면 등록과 같은 검사를 한다. 필드 모양은 `JiraConfig` 와 같다.
    """

    model_config = ConfigDict(extra="forbid")

    project: str | None = Field(default=None, min_length=1, description="예: XM")
    statuses: list[str] = Field(
        default_factory=list,
        description="수집할 이슈 상태입니다. 비우면 모든 상태입니다",
    )

    @field_validator("project")
    @classmethod
    def _project_is_a_key(cls, value: str | None) -> str | None:
        """JQL 에 따옴표 없이 들어가므로 키 문자만 받는다."""
        if value is not None and not PROJECT_KEY.fullmatch(value):
            raise ValueError("프로젝트 키는 영문자로 시작하는 영숫자와 밑줄이다")
        return value

    @field_validator("statuses")
    @classmethod
    def _statuses_are_quotable(cls, value: list[str]) -> list[str]:
        """JQL 에 큰따옴표로 감싸 넣으므로 따옴표가 든 이름과 빈 값을 거절한다."""
        bad = [name for name in value if '"' in name or not name.strip()]
        if bad:
            raise ValueError(f"상태 이름에 큰따옴표나 빈 값을 넣을 수 없다: {bad}")
        return value


class JiraConfig(JiraProbeConfig):
    """JIRA 원천에 붙는 데 필요한 접속 정보입니다.

    비밀번호는 이 안에 넣지 않습니다. 요청 본문의 `secret` 으로 따로 보내세요.
    이 서버는 6.4.9 라 API 토큰이 없고 아이디와 비밀번호를 씁니다.
    """

    #: 필수다. 커넥션 하나가 프로젝트 하나를 본다. 비울 수 있게 두면 등록 시점에
    #: 검증할 대상이 없어지고, 접속은 되는데 스캔하면 아무것도 나오지 않는다.
    project: str = Field(min_length=1, description="예: XM")


def base_url_of(config: JiraConnectConfig) -> str:
    """접속 주소를 조립한다. 하드코딩된 주소를 두지 않는다."""
    scheme = "https" if config.is_ssl else "http"
    return f"{scheme}://{config.host}:{config.port}{config.context_path}"


def jql_of(project: str, statuses: Sequence[str]) -> str:
    """프로젝트와 상태로 JQL 을 만든다. 상태 이름에 공백이 있어 큰따옴표로 감싼다."""
    clause = f"project = {project}"
    if statuses:
        joined = ", ".join(f'"{name}"' for name in statuses)
        clause += f" AND status IN ({joined})"
    return clause + " ORDER BY created ASC"
