"""korean_PP-OCRv5_mobile_rec 의 inference.yml 에서 문자 dictionary 를 추출.

PaddleX 가 배포하는 v5 인식 모델의 inference.yml 에는 학습에 사용된
character_dict 가 그대로 들어있다. 이는 우리가 받은 rec_korean.onnx 와
동일 모델이므로, 여기서 뽑은 dict 가 모델과 100% 일치한다.

출력: dicts/korean_v5_dict.txt  (PaddleOCR 관례: 한 줄당 한 문자, blank/space 제외)
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

# Windows 콘솔(cp949)에서 한글/한자 출력 시 UnicodeEncodeError 방지
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

DEFAULT_YML = (
    Path.home()
    / ".paddlex"
    / "official_models"
    / "korean_PP-OCRv5_mobile_rec"
    / "inference.yml"
)
OUT = Path(__file__).resolve().parents[3] / "dicts" / "korean_v5_dict.txt"


def main(yml_path: Path = DEFAULT_YML, out_path: Path = OUT) -> None:
    if not yml_path.exists():
        sys.exit(
            f"[extract_dict] inference.yml 을 찾을 수 없습니다: {yml_path}\n"
            "  먼저 `PaddleOCR(lang='korean')` 또는 PaddleX 로 v5 모델을 받아주세요."
        )

    with yml_path.open("r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)

    chars = cfg["PostProcess"]["character_dict"]
    if not isinstance(chars, list):
        sys.exit("[extract_dict] character_dict 형식이 예상과 다릅니다.")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    # 한 줄당 한 문자. yaml 이 공백 토큰을 None/'' 로 줄 수 있어 방어적으로 처리.
    lines = ["" if c is None else str(c) for c in chars]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    has_space = any(c == " " for c in lines)
    print(f"[extract_dict] 문자 수: {len(lines)}")
    print(f"[extract_dict] 처음 10개: {lines[:10]!r}")
    print(f"[extract_dict] 마지막 5개: {lines[-5:]!r}")
    print(f"[extract_dict] 공백 문자 포함: {has_space}")
    print(f"[extract_dict] 저장: {out_path}")


if __name__ == "__main__":
    main()
