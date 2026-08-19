"""저장소 — 산출물이 «실제로» 놓이는 곳.

── 관계형·벡터·그래프 포트가 여기 없는 이유 ────────────────────────
셋 다 있었다. ADR 0004 로 `ardp-store-relational` · `-vector` · `-graph` 가
사라지면서 구현이 0개가 됐고, 아무도 부르지 않는 계약만 남아 있었다.

**아무도 부르지 않는 계약을 core 에 남기면 「구현이 어딘가 있겠지」로 읽힌다**
(ADR 0005 §2). 저장소는 개발 서버의 기성 제품이고 접속 정보는 `.env` 가 갖는다 —
포트로 표현할 «교체 가능성»이 애초에 없다. 두 번째 구현이 실제로 생기면
그때 되살리는 편이 싸다.
"""

from __future__ import annotations

from typing import Protocol


class ObjectStorePort(Protocol):
    """계약의 `ArtifactRef.uri` 가 가리키는 곳.

    `put_bytes` / `get_bytes` 는 기본 버킷에 키로만 접근한다. 오케스트레이터의
    핸드오프 봉투와 엔진의 산출물이 같은 문을 쓰게 해서, 저장소 추상화가
    두 벌이 되는 것을 막는다. 봉투는 «포인터»이지 데이터가 아니다 —
    상한은 io_manager.py 가 강제한다.
    """

    name: str

    def put(self, bucket: str, key: str, data: bytes) -> str: ...
    def get(self, uri: str) -> bytes: ...

    def put_bytes(self, key: str, data: bytes) -> str: ...
    def get_bytes(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def uri_for(self, key: str) -> str: ...
    def key_for(self, uri: str) -> str: ...
