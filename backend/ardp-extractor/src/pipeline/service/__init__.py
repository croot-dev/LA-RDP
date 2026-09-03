"""`ardp-extractor` 의 HTTP 어댑터 — 우리가 얹는 유일한 것

파이프라인 본체(`pipeline.pipeline` · `pipeline.ocr` · `pipeline.docs` …)는
받은 것이고 **한 줄도 안 고침.** 이 폴더가 그 위에 얹는 것은
「남이 시킬 수 있는 길」뿐.

    app.py       GET /health · POST /{run}/execute   (EX-IF-001 · EX-IF-002)
    runner.py    MODULES · 큐 · 워커 · 429            받아오기 → 처리 → 올리기 → 알리기
    storage.py   httpx 만 — boto3 도 자격증명도 없음
    callback.py  끝났다고 알리기 · 재시도 3회
    settings.py  읽는 키는 3개
    version.py   component_version · model_version   (계보의 협상 조건)

`{run}` = 이 컴포넌트가 외부 호출용으로 여는 독립 모듈 이름. 지금은 `main` 하나.
등록 안 된 이름은 404 — 조용히 전체 실행으로 돌려 주지 않음.

계약 정본은 `contracts/interface.md` §2.1 · §2.2.
"""

from __future__ import annotations
