"""명령행 진입점.

사용 예:
    uv run python -m pipeline.cli data/input/sample.pdf
    uv run python -m pipeline.cli data/input/*.pdf --out data/output --json
"""

from __future__ import annotations

import argparse
import glob
import json
import sys
from pathlib import Path

from .config import PipelineConfig
from .pipeline import DocumentPipeline

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def build_config(args: argparse.Namespace) -> PipelineConfig:
    cfg = PipelineConfig()
    cfg.use_cls = not args.no_cls
    cfg.pdf_render_dpi = args.dpi
    if args.threads:
        cfg.num_threads = args.threads
    cfg.ocr_mode = getattr(args, "ocr_mode", "auto")
    return cfg


def parse_cmd(argv: list[str]) -> int:
    """layout-aware 파싱 -> document.json/md, chunks.jsonl, validation.json, assets/."""
    parser = argparse.ArgumentParser(
        prog="pipeline.cli parse",
        description="PDF layout-aware 파싱 (document.json/md + chunks + validation + assets)",
    )
    parser.add_argument("inputs", nargs="+", help="입력 PDF (glob 가능)")
    parser.add_argument("-o", "--out", default="outputs", help="결과 루트 폴더")
    parser.add_argument("--chunk-size", type=int, default=1200, help="청크 최대 글자수")
    parser.add_argument("--chunk-overlap", type=int, default=150, help="청크 겹침 글자수")
    parser.add_argument("--no-cls", action="store_true", help="각도(180도) 분류 비활성화")
    parser.add_argument("--dpi", type=int, default=200, help="PDF 렌더 DPI (기본 200)")
    parser.add_argument("--ocr-mode", choices=("auto", "force", "off"), default="auto",
                        help="auto=텍스트레이어 우선+OCR폴백(기본), force=항상OCR, off=텍스트레이어만")
    parser.add_argument("--threads", type=int, default=0, help="onnxruntime 스레드 수")
    parser.add_argument("--source-meta", default=None,
                        help="수집 메타데이터 JSON (published_at/source_url/entity_hints 등)")
    args = parser.parse_args(argv)

    from .xbrl import is_xbrl_input

    files: list[str] = []
    for pattern in args.inputs:
        matched = glob.glob(pattern)
        files.extend(matched if matched else [pattern])
    # PDF 파일, 또는 XBRL 입력(.xbrl 파일 / 패키지 디렉터리) 허용
    files = [
        f for f in files
        if (Path(f).is_file() and Path(f).suffix.lower() == ".pdf")
        or is_xbrl_input(f)
    ]
    if not files:
        print("입력(PDF 또는 XBRL)을 찾을 수 없습니다.", file=sys.stderr)
        return 2

    pipeline = DocumentPipeline(build_config(args))
    for f in files:
        print(f"\n>>> 파싱 중: {f}", file=sys.stderr)
        try:
            out = pipeline.parse(
                f, args.out, chunk_size=args.chunk_size,
                chunk_overlap=args.chunk_overlap, source_meta=args.source_meta,
            )
        except Exception as e:  # noqa: BLE001
            print(f"  [실패] {f}: {e}", file=sys.stderr)
            continue
        m = out.validation["metrics"]
        print(
            f"  완료: {m['page_count']}p / blocks {m['block_count']} / "
            f"tables {m['table_count']} / figures {m['figure_count']} / "
            f"chunks {m['chunk_count']} -> {out.output_dir}",
            file=sys.stderr,
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "parse":
        return parse_cmd(argv[1:])

    parser = argparse.ArgumentParser(description="내부망 문서 OCR 파이프라인 (PP-OCRv5/ONNX)")
    parser.add_argument("inputs", nargs="+", help="입력 파일 (pdf/이미지/docx/xlsx/pptx). glob 가능")
    parser.add_argument("--out", default="data/output", help="결과 저장 폴더")
    parser.add_argument("--json", action="store_true", help="JSON(라인별 박스/점수)도 저장")
    parser.add_argument("--no-cls", action="store_true", help="각도(180도) 분류 비활성화")
    parser.add_argument("--dpi", type=int, default=200, help="PDF 렌더 DPI (기본 200)")
    parser.add_argument("--ocr-mode", choices=("auto", "force", "off"), default="auto",
                        help="auto=텍스트레이어 우선+OCR폴백(기본), force=항상OCR, off=텍스트레이어만")
    parser.add_argument("--threads", type=int, default=0, help="onnxruntime 스레드 수 (0=자동)")
    parser.add_argument("--quiet", action="store_true", help="콘솔 텍스트 출력 생략")
    args = parser.parse_args(argv)

    files: list[str] = []
    for pattern in args.inputs:
        matched = glob.glob(pattern)
        files.extend(matched if matched else [pattern])
    files = [f for f in files if Path(f).is_file()]
    if not files:
        print("입력 파일을 찾을 수 없습니다.", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    pipeline = DocumentPipeline(build_config(args))

    for f in files:
        print(f"\n>>> 처리 중: {f}", file=sys.stderr)
        try:
            doc = pipeline.process(f)
        except Exception as e:  # noqa: BLE001
            print(f"  [실패] {f}: {e}", file=sys.stderr)
            continue

        stem = Path(f).stem
        txt_path = out_dir / f"{stem}.txt"
        txt_path.write_text(doc.full_text, encoding="utf-8")
        if args.json:
            (out_dir / f"{stem}.json").write_text(
                json.dumps(doc.to_dict(), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )

        n_lines = sum(len(p.lines) for p in doc.pages)
        print(f"  완료: {len(doc.pages)} 페이지, OCR {n_lines} 줄 -> {txt_path}",
              file=sys.stderr)
        if not args.quiet:
            print(doc.full_text)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
