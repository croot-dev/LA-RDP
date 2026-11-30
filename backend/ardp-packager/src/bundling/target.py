"""봉인 대상. 요청의 `output_uri`에서 job · component · run을 읽고 팩 이름을 정한다."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

_RUN_PREFIX = re.compile(
    r"^s3://[^/]+/job/(?P<job>\d+)/(?P<component>\d+)/(?P<run>[0-9a-f-]{36})/$"
)
#: 팩 파일 이름의 시각대. 한국은 서머타임이 없어 고정 오프셋으로 충분하다.
_KST = timezone(timedelta(hours=9), "KST")


@dataclass(frozen=True)
class Target:
    """`output_uri`에서 읽은 봉인 대상. 요청 본문에 job_id · run_id가 없어 경로에서 읽는다."""

    job_id: int
    component_id: int
    run_id: str
    prefix: str

    @classmethod
    def of(cls, output_uri: str) -> Target:
        m = _RUN_PREFIX.match(output_uri)
        if not m:
            raise ValueError(
                "output_uri 가 run 프리픽스 모양(s3://…/job/{job}/{component}/{run}/)이 "
                f"아니다: {output_uri!r}"
            )
        return cls(int(m["job"]), int(m["component"]), m["run"], output_uri)

    def pack_name(self, requested_at: datetime) -> str:
        """팩 파일 이름(확장자 제외)이자 tar 안 최상위 폴더 이름.

        목적지 폴더에서 언제 만든 팩인지 보이게 시각을 붙인다. 같은 Job의 팩을 한곳에 풀어도
        폴더가 겹치지 않는다.
        """
        return f"{self.job_id}_{requested_at.astimezone(_KST):%Y%m%d%H%M%S}"

    @property
    def job_prefix(self) -> str:
        return self.prefix.split("/job/", 1)[0] + f"/job/{self.job_id}/"


__all__ = ["Target"]
