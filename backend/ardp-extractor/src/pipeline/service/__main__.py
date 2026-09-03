"""`python -m pipeline.service` — 손으로 불러 볼 자리 (ADR 0010).

    doctor   내가 설 수 있는가 — 모델 · 사전 · 설정에 하나씩 닿아 본다
    demo     대표 동작을 한 번 — 동봉된 PDF 를 파싱해 요약 한 줄
    serve    표면을 연다 (:8101)

── `ardp.core.cli` 를 «쓰지 않는» 이유 ─────────────────────────────
이 컨테이너는 워크스페이스 밖이라 그 패키지를 설치할 수 없다. 그래서 **이름만**
맞추고(doctor · demo) 구현은 여기 있다 — 이름을 맞추는 것이 규칙의 값이었지
같은 코드를 쓰는 것이 아니었다 (`docs/guide/ardp-extractor.md` §2).
"""

from __future__ import annotations

import sys
from pathlib import Path

from ..config import DICTS_DIR, LAYOUT_DIR, MODELS_DIR, TABLE_DIR
from .settings import ServiceSettings
from .version import COMPONENT, MODEL_VERSION, component_version

#: 없으면 파싱이 «시작조차» 못 하는 것들. 내부망에서는 런타임 다운로드가 불가능하므로
#: 이미지에 들어 있어야 한다 (`MODELS_DOWNLOAD.md`).
REQUIRED = (
    MODELS_DIR / "det.onnx",
    MODELS_DIR / "cls.onnx",
    MODELS_DIR / "rec_korean.onnx",
    LAYOUT_DIR / "pp_doc_layoutv3.onnx",
    TABLE_DIR / "slanet-plus.onnx",
    DICTS_DIR / "korean_v5_dict.txt",
)

SAMPLE = Path(__file__).resolve().parents[3] / "data" / "input" / "2146252.pdf"


def line(label: str, detail: str, ok: bool | None) -> None:
    """`doctor` 의 한 줄. 표시는 `ardp.core.cli.line` 과 **같은 모양**이다 —
    여섯 컴포넌트의 출력이 갈리면 모아 놓고 못 읽는다.

    기호(✓)를 안 쓰는 이유는 콘솔 코드페이지다. Windows 의 cp949 에서는
    그 글자 하나에 `doctor` 전체가 죽는다 — 진단이 진단에서 죽으면 안 된다.
    """
    mark = "  " if ok is None else ("ok" if ok else "!!")
    print(f"  {mark} {label:<22} {detail}")


def doctor() -> int:
    """**항목을 개별로 표시한다** (ADR 0010 §2).

    「모델 로딩 실패」 한 줄로 끝내면 여섯 중 무엇이 없는지 몰라 이미지를 세 번 고친다.
    """
    ok = True
    print(f"  {COMPONENT} {component_version()} · 모델 {MODEL_VERSION}")

    for path in REQUIRED:
        exists = path.is_file()
        size = f"{path.stat().st_size / 1e6:.1f}MB" if exists else "없다"
        line(path.name, f"{size}  ({path})", exists)
        ok = ok and exists

    try:
        settings = ServiceSettings()
        line(
            "설정",
            f"포트 {settings.extractor_port} · 동시 {settings.extractor_concurrency}"
            f" · 큐 {settings.extractor_queue_max}",
            True,
        )
    except Exception as exc:  # noqa: BLE001
        line("설정", f"{type(exc).__name__}: {exc}", False)
        ok = False

    #: **스토리지에 닿아 보지 않는다.** 주소는 요청이 준다 — 우리가 아는 주소가
    #: 없는 것이 이 컨테이너의 계약이다 (interface.md §2.2).
    line("스토리지", "요청이 주소를 준다 — 여기서 아는 것이 없다", None)

    print("  ─ 설 수 있다" if ok else "  ─ 설 수 없다")
    return 0 if ok else 1


def demo() -> int:
    """**대표 동작을 한 번.** 눈으로 「맞다/틀리다」를 말할 수 있게."""
    if not SAMPLE.is_file():
        line("샘플", f"없다: {SAMPLE}", False)
        return 1

    import tempfile

    from ..config import PipelineConfig
    from ..pipeline import DocumentPipeline

    with tempfile.TemporaryDirectory(prefix="ardp-extract-demo-") as tmp:
        result = DocumentPipeline(PipelineConfig()).parse(SAMPLE, tmp)
        metrics = result.validation["metrics"]
        print(f"  입력   {SAMPLE.name}")
        print(
            f"  결과   {metrics['page_count']}쪽 · 블록 {metrics['block_count']}"
            f" · 표 {metrics['table_count']} · 그림 {metrics['figure_count']}"
            f" · 청크 {metrics['chunk_count']}"
        )
        print(f"  판정   {'완전' if result.validation['valid'] else '부분 성공 → 실패로 알린다'}")
        print(f"  산출물 {sorted(p.name for p in Path(result.output_dir).iterdir())}")
    return 0


def serve() -> int:
    """표면을 연다. 처리는 워커 스레드가 한다."""
    import uvicorn

    from .app import create_app

    settings = ServiceSettings()
    uvicorn.run(
        create_app(settings),
        host="0.0.0.0",  # noqa: S104 — 컨테이너 안이다. 밖은 배포가 정한다
        port=settings.extractor_port,
        log_level=settings.log_level.lower(),
    )
    return 0


COMMANDS = {"doctor": doctor, "demo": demo, "serve": serve}


def main(argv: list[str] | None = None) -> int:
    #: 한국어 출력이 콘솔 코드페이지에서 죽지 않게. `cli.py` 가 이미 같은 것을 한다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] not in COMMANDS:
        print(f"사용법: python -m pipeline.service {{{' | '.join(COMMANDS)}}}", file=sys.stderr)
        return 2
    return COMMANDS[argv[0]]()


if __name__ == "__main__":
    sys.exit(main())
