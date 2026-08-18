"""가짜 외주 컴포넌트 — extract·analyze 역할을 겸하는 echo 서비스.

**실제 파싱·분석을 하지 않는다.** 계약(`POST /jobs` · `POST /jobs/status` ·
`GET /health`)만 지켜서, extract → analyze → package → deliver 가 실제로
끝까지 도는 것을 확인하기 위한 것이다. 진짜 외주 이미지가 오면 이 파일은 버린다.

    uv run python tools/fake_component.py [--port 9100]

그 다음 `.env` 에 이 서비스를 외주로 등록한다 — extract·analyze 양쪽 다 같은
서비스를 가리켜도 된다. 계약이 같고, 이 서비스는 역할을 구분하지 않는다.

    ARDP_PIPELINE_EXTRACTOR_URL=http://localhost:9100
    ARDP_PIPELINE_EXTRACTOR_MAX_IN_FLIGHT=10
    ARDP_PIPELINE_ANALYZER_URL=http://localhost:9100
    ARDP_PIPELINE_ANALYZER_MAX_IN_FLIGHT=10

⚠️ 실제 외주는 `/jobs` 응답(job_ref 발급)만 빠르게 주고 실제 처리는 1분~1시간
뒤에 끝나는데, 이 가짜는 `/jobs` 안에서 처리까지 **즉시** 끝낸다 — 실제
지연을 흉내낼 이유가 없어서다. 그래서 첫 폴링에 바로 `succeeded` 가 뜬다.
"""

from __future__ import annotations

import argparse
import json
import uuid

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

from ardp.app.pipeline.adapters.storage import ObjectStore
from ardp.app.pipeline.settings import S3Settings

COMPONENT_VERSION = "fake-echo-1.0.0"

app = FastAPI(title="fake-outsourced-component")
store = ObjectStore(S3Settings())

#: job_id → output_uri. 메모리에만 있다 — 서비스를 재시작하면 진행 중이던
#: (사실상 즉시 끝나므로 없는) 제출은 잊혀진다. 실제 외주라면 문제지만
#: 이 가짜는 그 문제를 흉내낼 필요가 없다.
_DONE: dict[str, str] = {}


class SubmitRequest(BaseModel):
    input_uri: str
    output_uri: str


class StatusRequest(BaseModel):
    job_ids: list[str]


@app.post("/jobs")
def submit(body: SubmitRequest) -> dict:
    payload = {
        "source": body.input_uri,
        "component_version": COMPONENT_VERSION,
        "note": "가짜 컴포넌트가 만든 최소 산출물 — 실제 파싱·분석이 아니다",
    }
    store.put_bytes(body.output_uri, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
    job_id = uuid.uuid4().hex
    _DONE[job_id] = body.output_uri
    return {"job_id": job_id}


@app.post("/jobs/status")
def status(body: StatusRequest) -> dict:
    jobs = []
    for job_id in body.job_ids:
        output_uri = _DONE.get(job_id)
        if output_uri is None:
            jobs.append({"job_id": job_id, "state": "running"})
        else:
            jobs.append(
                {
                    "job_id": job_id,
                    "state": "succeeded",
                    "output_uri": output_uri,
                    "component_version": COMPONENT_VERSION,
                }
            )
    return {"jobs": jobs}


@app.get("/health")
def health() -> dict:
    return {"ok": True}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9100)
    args = parser.parse_args()
    uvicorn.run(app, host="0.0.0.0", port=args.port)


if __name__ == "__main__":
    main()
