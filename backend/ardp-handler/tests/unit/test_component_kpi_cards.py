"""컴포넌트 KPI 카드 — 집계 행에서 카드를 만드는 규칙 (DB 없이).

① 카드는 컨테이너 하나에 한 장이다 — 의미 분석 · 관계 분석은 `dce` 한 장
② 카드마다 지표가 적어도 하나 있다
③ 못 센 것은 `None` 이다. 0 으로 그리지 않는다
④ run 이 한 건도 없어도 카드는 넷 다 나온다
"""

from __future__ import annotations

from ardp_handler.stages import kpi
from ardp_handler.stages.table import PIPELINE

CONNECTOR = ("ardp-connector", "main")
EXTRACTOR = ("ardp-extractor", "main")
SEMANTIC = ("ardp-domain-context-semantic", "semantic_analysis")
RELATION = ("ardp-domain-context-relation", "relation_analysis")
BUNDLING = ("ardp-packager", "bundling")
PUBLISHING = ("ardp-packager", "publishing")


def _values(card: kpi.Card) -> dict[str, float | None]:
    return {item.key: item.value for item in card.kpis}


def _cards(stats, **kwargs) -> dict[str, kpi.Card]:
    return {card.component: card for card in kpi.cards(stats, **kwargs)}


def test_one_card_per_container_in_pipeline_order() -> None:
    made = kpi.cards({})
    assert [card.component for card in made] == ["connector", "extractor", "dce", "packager"]
    assert {card.component for card in made} == {stage.component for stage in PIPELINE}
    dce = made[2]
    assert dce.component_nms == (SEMANTIC[0], RELATION[0])


def test_every_card_has_at_least_one_kpi_even_without_runs() -> None:
    for card in kpi.cards({}):
        assert card.kpis, f"{card.component} 카드에 지표가 없다"
        assert (card.completed, card.failed, card.running, card.waiting) == (0, 0, 0, 0)
        counts = [item for item in card.kpis if item.unit == kpi.COUNT and item.value == 0]
        assert counts, f"{card.component} — run 이 없으면 건수는 0 이어야 한다"


def test_connector_and_extractor_read_what_the_callback_carried() -> None:
    made = _cards(
        {
            CONNECTOR: {"completed": 4, "failed": 1, "size_bytes": 2048.0},
            EXTRACTOR: {
                "completed": 3,
                "failed": 1,
                "running": 2,
                "waiting": 5,
                "file_count": 81.0,
                "total_size": 4096.0,
                "avg_seconds": 12.5,
            },
        }
    )
    assert _values(made["connector"]) == {
        "documents_collected": 4,
        "collect_failed": 1,
        "bytes_collected": 2048,
        "success_rate": 80.0,
    }
    extractor = made["extractor"]
    assert (extractor.running, extractor.waiting) == (2, 5)
    assert _values(extractor) == {
        "documents_extracted": 3,
        "extract_failed": 1,
        "files_produced": 81,
        "bytes_produced": 4096,
        "avg_seconds": 12.5,
        "success_rate": 75.0,
    }


def test_dce_merges_two_modules_into_one_card() -> None:
    dce = _cards(
        {
            SEMANTIC: {"completed": 4, "failed": 0, "claims": 10.0, "terms": 40.0, "running": 1},
            RELATION: {"completed": 1, "failed": 1, "pairs_total": 6.0, "pairs_judged": 5.0},
        }
    )["dce"]
    assert (dce.completed, dce.failed, dce.running) == (5, 1, 1)
    values = _values(dce)
    assert values["documents_analyzed"] == 4, (
        "문서 수는 의미 분석 run 수다 — 관계 분석을 더하지 않는다"
    )
    assert values["claims_per_document"] == 2.5
    assert (values["relation_pairs"], values["relation_pairs_judged"]) == (6, 5)
    assert values["success_rate"] == 100.0


def test_what_could_not_be_counted_is_none_not_zero() -> None:
    made = _cards(
        {
            CONNECTOR: {"completed": 2, "failed": 0, "size_bytes": None},
            SEMANTIC: {"completed": 2, "failed": 0, "claims": None},
        }
    )
    assert _values(made["connector"])["bytes_collected"] is None
    dce = _values(made["dce"])
    assert dce["claims"] is None and dce["claims_per_document"] is None
    assert _values(made["extractor"])["success_rate"] is None, "끝난 run 이 없으면 비율도 없다"


def test_packager_reads_the_last_sealed_pack() -> None:
    last_pack = {
        "outputs": [
            {"name": "manifest.json", "role": "artifact", "bytes": 10},
            {"name": "3.tar.gz", "role": "primary", "bytes": 9786879},
        ],
        "inputs": [{"uri": "s3://ardp/job/3/", "documents": 7, "runs": 6}],
    }
    values = _values(
        _cards(
            {
                BUNDLING: {"completed": 3, "failed": 0},
                PUBLISHING: {"completed": 2, "failed": 1},
            },
            last_pack=last_pack,
        )["packager"]
    )
    assert values == {
        "packs_sealed": 3,
        "packs_published": 2,
        "publish_failed": 1,
        "delivery_success_rate": 66.7,
        "last_pack_bytes": 9786879,
        "last_pack_documents": 7,
    }


def test_a_pack_callback_of_another_shape_gives_none() -> None:
    for info in (None, {}, {"outputs": "x", "inputs": []}, {"outputs": [{"role": "primary"}]}):
        values = _values(_cards({}, last_pack=info)["packager"])
        assert values["last_pack_bytes"] is None and values["last_pack_documents"] is None
    truthy = {"outputs": [{"role": "primary", "bytes": True}], "inputs": [{"documents": True}]}
    values = _values(_cards({}, last_pack=truthy)["packager"])
    assert values["last_pack_bytes"] is None, "JSON 의 true 를 1 로 셌다"
