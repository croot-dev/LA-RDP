"""제안 가져오기는 의미 분석의 candidates.json 이 «자기 run 폴더»에 놓인 뒤에 나간다 (GV-IF-002).

governance 는 다른 컴포넌트의 경로를 뒤지지 않는다. 오케스트레이터가 의미 분석 산출물 옆의
묶음을 `{가져오기 run 폴더}/candidates/{document_id}.json` 으로 서버 쪽 복사하고, 보낼
`documents[].uri` 를 그 사본으로 바꾼다.

    묶음 있음   → 복사 · 사본 주소로 보낸다
    묶음 없음   → 그 문서는 뺀다 (낼 제안이 없었다)
    복사 실패   → Transient (선점만 풀고 다음 주기에 다시)
"""

from __future__ import annotations

import pytest
from ardp_handler.adapters.component import Transient
from ardp_handler.stages import external

OUT = "s3://ardp/job/24/7/0193a5c1-proposals/"
SEMANTIC = "s3://ardp/job/24/5/"


class Store:
    def __init__(self, present: set[str], *, broken: bool = False) -> None:
        self.present = present
        self.broken = broken
        self.copied: list[tuple[str, str]] = []

    def exists(self, bucket: str, key: str) -> bool:
        return f"s3://{bucket}/{key}" in self.present

    def copy(self, source_uri: str, target_uri: str) -> None:
        if self.broken:
            raise OSError("S3 가 응답하지 않는다")
        self.copied.append((source_uri, target_uri))


def test_bundles_are_copied_into_the_import_run_folder() -> None:
    store = Store({SEMANTIC + "r1/candidates.json", SEMANTIC + "r2/candidates.json"})

    sent = external._deliver_candidates(
        store,
        OUT,
        [
            {"document_id": "d1", "uri": SEMANTIC + "r1/"},
            {"document_id": "d2", "uri": SEMANTIC + "r2/semantic.json"},
        ],
    )

    assert store.copied == [
        (SEMANTIC + "r1/candidates.json", OUT + "candidates/d1.json"),
        (SEMANTIC + "r2/candidates.json", OUT + "candidates/d2.json"),
    ], "폴더면 그 밑, 파일이면 같은 폴더의 candidates.json 을 옮긴다"
    assert sent == [
        {"document_id": "d1", "uri": OUT + "candidates/d1.json"},
        {"document_id": "d2", "uri": OUT + "candidates/d2.json"},
    ], "governance 에는 자기 run 폴더 안의 사본만 알려 준다"


def test_a_document_without_a_bundle_is_left_out() -> None:
    store = Store({SEMANTIC + "r1/candidates.json"})

    sent = external._deliver_candidates(
        store,
        OUT,
        [
            {"document_id": "d1", "uri": SEMANTIC + "r1/"},
            {"document_id": "d2", "uri": SEMANTIC + "r2/"},
        ],
    )

    assert [d["document_id"] for d in sent] == ["d1"]
    assert len(store.copied) == 1


def test_a_copy_failure_is_transient() -> None:
    store = Store({SEMANTIC + "r1/candidates.json"}, broken=True)

    with pytest.raises(Transient):
        external._deliver_candidates(store, OUT, [{"document_id": "d1", "uri": SEMANTIC + "r1/"}])
