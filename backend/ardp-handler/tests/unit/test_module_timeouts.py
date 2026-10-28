"""모듈별 실행 타임아웃 — 모듈 키 → 컴포넌트 키 → 전역 순으로 찾는다 (설계 0008 R4).

문서 1건(의미 분석)과 Job 전체(관계 분석)는 처리 시간이 자릿수가 다르다. 한 값으로 재면
짧은 쪽은 죽어도 늦게 알고, 긴 쪽은 정상적으로 도는 작업이 잘린다.
"""

from __future__ import annotations

from ardp_handler.settings import OrchestratorSettings
from ardp_handler.stages.table import PIPELINE, POLICY


def _settings(**keys: int) -> OrchestratorSettings:
    return OrchestratorSettings(
        pg_dsn="postgresql://unused",
        handler_callback_url="http://handler-api:3071",
        callback_secret="test",
        execute_timeout_minutes=120,
        _env_file=None,
        **keys,
    )


def test_without_keys_every_module_uses_the_global_value() -> None:
    settings = _settings()
    for stage in (*PIPELINE, POLICY):
        assert settings.timeout_for(stage.component, stage.module_nm) == 120


def test_the_component_key_covers_both_modules_of_one_container() -> None:
    settings = _settings(execute_timeout_minutes_dce=30)
    assert settings.timeout_for("dce", "semantic_analysis") == 30
    assert settings.timeout_for("dce", "relation_analysis") == 30
    assert settings.timeout_for("extractor", "main") == 120


def test_the_module_key_wins_over_the_component_key() -> None:
    settings = _settings(
        execute_timeout_minutes_dce=30, execute_timeout_minutes_dce_relation_analysis=240
    )
    assert settings.timeout_for("dce", "semantic_analysis") == 30
    assert settings.timeout_for("dce", "relation_analysis") == 240


def test_every_stage_has_a_component_key() -> None:
    """표의 `Stage.component` 마다 컴포넌트 키 필드가 있다 — 없으면 그 키는 조용히 무시된다."""
    fields = set(OrchestratorSettings.model_fields)
    for stage in (*PIPELINE, POLICY):
        assert f"execute_timeout_minutes_{stage.component}" in fields, stage.component
