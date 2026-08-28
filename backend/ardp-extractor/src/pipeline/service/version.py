"""버전 — **계보의 협상 조건** (`contracts/interface.md` §2.2).

`component_version` 이 없으면 「어떤 코드가 이 결과를 만들었나」에 답할 수 없고,
그 답이 이 제품이 파는 것이다. 그래서 콜백에 반드시 싣는다.

`model_version` 을 따로 두는 이유 — **같은 코드가 다른 결과를 낸다.** 모델 파일을
바꾸면 코드는 그대로인데 OCR 결과가 달라진다. 하나로 합치면 그 변화가 계보에서
사라진다.
"""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

COMPONENT = "ardp-extractor"

#: 동봉된 모델의 판. `models/onnx/` 의 것과 같이 움직여야 한다 —
#: 여기만 고치면 계보가 «거짓»이 된다.
MODEL_VERSION = "PP-OCRv5-ko"


def component_version() -> str:
    try:
        return version("pipeline")
    except PackageNotFoundError:
        #: 소스에서 바로 돌릴 때. **「모른다」를 그렇게 적는다** —
        #: 그럴듯한 값을 지어내면 계보가 조용히 거짓이 된다.
        return "0.0.0+source"


__all__ = ["COMPONENT", "MODEL_VERSION", "component_version"]
