"""모델 준비 (재현용) — OCR/레이아웃/표 ONNX 다운로드 + SHA256 검증 + dict 추출.

배경: PP-OCRv5 는 PIR(inference.json) 포맷이라 Windows 용 paddle2onnx 1.3.1 로는
변환되지 않는다(2.x 는 win wheel 없음). 그래서 RapidOCR 가 공식 배포하는
사전변환 ONNX(= 동일 PP-OCRv5 모델)를 받아 사용한다.

dict 는 PaddleX 가 받은 동일 모델의 inference.yml 에서 추출하므로 모델과 100% 일치.
(dict 추출은 paddleocr/PaddleX 로 모델을 한번 받아둔 상태가 필요 -> extract_dict 참고)

추가(URD-OFF-001): rapid_layout(PP-DocLayoutV3) / rapid_table(SLANet-plus) 는 기본적으로
첫 실행 시 ModelScope 에서 자체 모델을 site-packages 캐시로 내려받는다. 내부망(무인터넷)
배포에서 런타임 다운로드 시도 자체를 없애기 위해, 이 스크립트가 두 모델도 함께 받아
models/layout, models/table 에 둔다. 코드는 config 의 경로를 model_dir_or_path 로 명시한다.

인터넷 되는 개발 PC 에서 1회 실행 후, models/(onnx·layout·table) + dicts/ 를 내부망으로 복사.
"""

from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parents[3]
MODELS = ROOT / "models" / "onnx"
LAYOUT = ROOT / "models" / "layout"
TABLE = ROOT / "models" / "table"

BASE = "https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.8.0/onnx/PP-OCRv5"
FILES = [
    {
        "url": f"{BASE}/det/ch_PP-OCRv5_det_mobile.onnx",
        "dir": MODELS,
        "out": "det.onnx",
        "sha256": "4d97c44a20d30a81aad087d6a396b08f786c4635742afc391f6621f5c6ae78ae",
    },
    {
        "url": f"{BASE}/rec/korean_PP-OCRv5_rec_mobile.onnx",
        "dir": MODELS,
        "out": "rec_korean.onnx",
        "sha256": "cd6e2ea50f6943ca7271eb8c56a877a5a90720b7047fe9c41a2e541a25773c9b",
    },
    {
        "url": f"{BASE}/cls/ch_PP-LCNet_x0_25_textline_ori_cls_mobile.onnx",
        "dir": MODELS,
        "out": "cls.onnx",
        "sha256": "54379ae5174d026780215fc748a7f31910dee36818e63d49e17dc598ecc82df7",
    },
    # ── 보조 모델 (URD-OFF-001 오프라인) ──
    {
        "url": "https://www.modelscope.cn/models/RapidAI/RapidLayout/resolve/"
               "v1.2.0/onnx/pp_doc_layout/pp_doc_layoutv3.onnx",
        "dir": LAYOUT,
        "out": "pp_doc_layoutv3.onnx",
        "sha256": "250dbad1dfb9e4983fab75e1bf5085cd56ec3f41d5c7d0f8623ec74856e7aa67",
    },
    {
        "url": "https://www.modelscope.cn/models/RapidAI/RapidTable/resolve/"
               "v2.0.0/slanet-plus.onnx",
        "dir": TABLE,
        "out": "slanet-plus.onnx",
        "sha256": "d57a942af6a2f57d6a4a0372573c696a2379bf5857c45e2ac69993f3b334514b",
    },
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    for spec in FILES:
        target_dir = spec["dir"]
        target_dir.mkdir(parents=True, exist_ok=True)
        out = target_dir / spec["out"]
        if out.exists() and sha256(out) == spec["sha256"]:
            print(f"[skip] {spec['out']} (이미 존재, 해시 일치)")
            continue
        print(f"[download] {spec['url']}")
        urllib.request.urlretrieve(spec["url"], out)
        got = sha256(out)
        ok = got == spec["sha256"]
        print(f"   -> {spec['out']}  {out.stat().st_size / 1024:.1f} KB  "
              f"SHA256 {'OK' if ok else 'MISMATCH'}")
        if not ok:
            sys.exit(f"해시 불일치! 기대 {spec['sha256']} / 실제 {got}")

    print("\n다음으로 dict 추출:  python -m pipeline.convert.extract_dict")


if __name__ == "__main__":
    main()
