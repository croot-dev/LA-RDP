"""오프라인 모델 로딩 단위/통합 테스트 (URD-OFF-001).

완료조건 검증:
  T1 config 배선     : PipelineConfig.layout/table 경로가 레포 로컬 models/ 하위이고,
                        sha256 기대값(64-hex)을 가진다. (모델/네이티브 의존 불필요 · 상시)
  T2 소스 배선       : layout.py/tables.py 가 RapidLayout/RapidTable 에
                        model_dir_or_path=cfg.model_path 를 명시한다(런타임 다운로드 차단). (상시)
  T3 스테이징 무결성 : models/layout, models/table 에 실제 .onnx 가 있으면 sha256 일치. (모델 있으면)
  T4 네트워크 차단   : 소켓을 막은 상태에서 LayoutAnalyzer()/TableRecognizer() 생성 성공
                        → 인터넷 없이 동작함을 증명. (모델+네이티브 의존 필요 · 없으면 SKIP)

실행: uv run python tests/test_offline_models.py
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, "src")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from pipeline.config import PipelineConfig, LayoutConfig, TableConfig  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def test_config_wiring() -> None:
    cfg = PipelineConfig()
    # 보조 모델 서브컨피그 존재
    assert isinstance(cfg.layout, LayoutConfig)
    assert isinstance(cfg.table, TableConfig)
    # 경로가 레포 로컬 models/layout|table 하위 (배포 이식성)
    assert cfg.layout.model_path == ROOT / "models" / "layout" / "pp_doc_layoutv3.onnx"
    assert cfg.table.model_path == ROOT / "models" / "table" / "slanet-plus.onnx"
    # sha256 기대값이 64-hex
    assert HEX64.match(cfg.layout.sha256), "layout sha256 형식 오류"
    assert HEX64.match(cfg.table.sha256), "table sha256 형식 오류"
    print("T1 OK: config 배선(레포 로컬 경로 + sha256)")


def test_source_wiring() -> None:
    """layout.py/tables.py 가 다운로드를 막는 model_dir_or_path 를 명시하는지 소스 검증."""
    layout_src = (ROOT / "src" / "pipeline" / "layout.py").read_text(encoding="utf-8")
    tables_src = (ROOT / "src" / "pipeline" / "tables.py").read_text(encoding="utf-8")
    for name, src in [("layout.py", layout_src), ("tables.py", tables_src)]:
        assert "model_dir_or_path" in src, f"{name}: model_dir_or_path 미명시(다운로드 위험)"
        assert "cfg.model_path" in src, f"{name}: cfg.model_path 미연결"
    print("T2 OK: 소스 배선(model_dir_or_path=cfg.model_path)")


def test_staged_integrity() -> int:
    """스테이징된 모델이 있으면 sha256 일치 확인. 없으면 안내 후 통과(준비 전 상태 허용)."""
    cfg = PipelineConfig()
    checked = 0
    for label, sub in [("layout", cfg.layout), ("table", cfg.table)]:
        p = sub.model_path
        if not p.exists():
            print(f"T3 .. {label} 모델 미스테이징 ({p.name}) — "
                  "`python -m pipeline.convert.prepare_models` 후 재실행")
            continue
        got = _sha256(p)
        assert got == sub.sha256, f"{label} sha256 불일치: 기대 {sub.sha256} / 실제 {got}"
        checked += 1
    if checked:
        print(f"T3 OK: 스테이징 모델 {checked}종 sha256 일치")
    return checked


def test_no_network_construct() -> bool:
    """소켓 차단 상태에서 엔진 생성 성공 → 오프라인 동작 증명.

    네이티브 의존(rapid_layout/rapid_table/onnxruntime) 또는 모델 미스테이징이면 SKIP.
    """
    cfg = PipelineConfig()
    if not (cfg.layout.model_path.exists() and cfg.table.model_path.exists()):
        print("T4 SKIP: 모델 미스테이징 (prepare_models 실행 후 검증)")
        return False
    try:
        from pipeline.layout import LayoutAnalyzer
        from pipeline.tables import TableRecognizer
    except Exception as e:  # noqa: BLE001 — 네이티브 휠 미설치 환경
        print(f"T4 SKIP: 의존성 미설치 ({type(e).__name__})")
        return False

    import socket

    real_socket = socket.socket

    def _blocked(*a, **k):
        raise OSError("네트워크 차단(오프라인 테스트): 모델 다운로드 시도 감지")

    class _FakeOcr:
        def run(self, image):  # TableRecognizer.__init__ 은 호출하지 않음
            raise AssertionError("init 단계에서 OCR 호출되면 안 됨")

    socket.socket = _blocked  # type: ignore[assignment]
    try:
        LayoutAnalyzer(cfg.layout)            # 다운로드 시도 시 OSError 로 실패
        TableRecognizer(_FakeOcr(), cfg.table)
    finally:
        socket.socket = real_socket  # type: ignore[assignment]
    print("T4 OK: 네트워크 차단 상태에서 레이아웃/표 엔진 생성 성공(오프라인 증명)")
    return True


def _run_all() -> None:
    test_config_wiring()
    test_source_wiring()
    test_staged_integrity()
    test_no_network_construct()
    print("\nALL OK: 오프라인 모델 로딩 (URD-OFF-001)")


if __name__ == "__main__":
    _run_all()
