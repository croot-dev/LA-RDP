"""ARDP Extractor API — OpenAPI 3.0.2 문서를 만든다 → contracts/extractor-openapi.yaml

    cd backend/ardp-extractor
    uv run --with pyyaml python scripts/build_spec.py            # 쓴다
    uv run --with pyyaml python scripts/build_spec.py --check    # 디스크와 같은가

정본은 이 파일이다 — YAML 을 손으로 고치지 말고 여기를 고친다. 어휘(오류 코드 · role · 형식 ·
설계 문서 판)는 코드(src/extract.py · src/version.py)에서 가져와 둘이 갈리지 않게 한다.
정의서(docx)는 이 YAML 을 읽어 `scripts/build_docx.py` 가 만든다.
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
COMPONENT_DIR = HERE.parent
REPO = COMPONENT_DIR.parents[1]
OUT = REPO / "contracts" / "extractor-openapi.yaml"
SERVED = COMPONENT_DIR / "src" / "openapi.json"
sys.path.insert(0, str(COMPONENT_DIR))

from src.extract import DOCUMENT_RECORD_VERSION, ERROR_CODES, MEDIA_TYPES, ROLES  # noqa: E402
from src.service import MODULES  # noqa: E402
from src.version import (  # noqa: E402
    COMPONENT_VERSION,
    DESIGN_DOC_ID,
    DESIGN_DOC_VERSION,
)

RUN = "a011b155-d51d-5610-a3cb-d5b13df68cb5"
SRC_RUN = "442a48e0-74bf-5ad5-b94a-f4a9b65345c9"
PREFIX = f"s3://ardp/job/88/4/{RUN}/"
INPUT = f"s3://ardp/job/88/3/{SRC_RUN}/20260710_company_575054000.pdf"
CALLBACK = f"http://orchestrator-api:3071/callback/{RUN}?a=1&t=9c1e4a7b2f"
SOURCE_SHA = "sha256:f92dc4ee886a007f57324e2b324f47f1d6d5777a83c7274b8c5ab22b9c1d4d3e"

ERROR_MEANING = {
    "invalid_input": "input_uri 가 받는 모양이 아니다 (s3:// 가 아님 · 로컬 경로 비허용)",
    "input_not_found": "input_uri 에 파일이 없다",
    "input_unreadable": "입력을 읽지 못했다 (S3 권한 · 연결)",
    "unsupported_format": "지원하지 않는 형식 — 샘플 구현은 PDF 만 받는다",
    "corrupt_input": "PDF 로 열리지 않는다 (깨진 파일)",
    "no_text_layer": "텍스트를 한 줄도 못 읽었다 — 스캔본(OCR 필요)이거나 깨진 입력",
    "storage_failed": "산출물을 output_uri 에 쓰지 못했다",
    "unknown": "분류하지 못함",
}

OUTPUTS = [
    ("plan.json", 1242, "f936ff2f20ef46edf01ed9c00f343304f8a105e17370ade0f2fe5480aa1cfa24"),
    ("blocks.jsonl", 295139, "d323a28fe24b8841eacafbd3dc63157bfe71dc706a6cc1639d6c52f05dbe7c02"),
    (
        "validation_report.json",
        324370,
        "05268a0b29e6e044328fb3512ca9733462e38d7e8b539245ecaf57211619440c",
    ),
    ("extracted.md", 14720, "f046aefb989e4707dee3446699213346139c7e2e6d9db38895be422454571dee"),
    ("document.json", 5243, "554bc6aa4739993d5b646ea99fe88ea823b7482ba552f9c847e11e47fa09cd95"),
    ("구성명세.json", 2201, "21aeba4b01972198f573344c370cc239885017add90129f25a7d69e3b27d6df9"),
]


def media(name: str) -> str:
    return MEDIA_TYPES.get(Path(name).suffix.lower(), "application/octet-stream")


def lineage_example() -> dict:
    outputs = [
        {
            "uri": PREFIX + name,
            "name": name,
            "bytes": size,
            "sha256": "sha256:" + digest,
            "role": ROLES[name],
            "format": media(name),
        }
        for name, size, digest in OUTPUTS
    ]
    steps = ["fetch", "parse", "caption", "export", "validate"]
    return {
        "document_management": {
            "design_doc_id": DESIGN_DOC_ID,
            "design_doc_version": DESIGN_DOC_VERSION,
            "format": "application/json",
            "record_version": DOCUMENT_RECORD_VERSION,
            "url": PREFIX + "document.json",
            "file_size": 5243,
            "lineage": {
                "job_id": 88,
                "component_id": 4,
                "run_id": RUN,
                "source_uri": INPUT,
                "source_format": "application/pdf",
                "source_size": 543315,
                "source_sha256": SOURCE_SHA,
                "steps": steps,
                "file_count": 6,
                "total_size": sum(o["bytes"] for o in outputs),
            },
        },
        "outputs": outputs,
        "inputs": [
            {"uri": INPUT, "bytes": 543315, "sha256": SOURCE_SHA, "format": "application/pdf"}
        ],
        "steps": [
            {
                "name": "fetch",
                "tool": "ardp-extractor/extract-sample-0.1.0",
                "inputs": [INPUT],
                "outputs": ["20260710_company_575054000.pdf"],
                "started_at": "2026-09-17T07:09:04Z",
                "ended_at": "2026-09-17T07:09:04Z",
            },
            {
                "name": "parse",
                "tool": "pypdfium2/4.30.1",
                "inputs": ["20260710_company_575054000.pdf"],
                "outputs": ["blocks.jsonl"],
                "parameters": {"line_gap_ratio": 1.2},
                "started_at": "2026-09-17T07:09:04Z",
                "ended_at": "2026-09-17T07:09:06Z",
            },
            {
                "name": "caption",
                "tool": "ollama/api-chat",
                "inputs": ["blocks.jsonl"],
                "outputs": ["blocks.jsonl"],
                "models": ["hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M"],
                "parameters": {"max_captions": 2, "figures": 6},
                "started_at": "2026-09-17T07:09:06Z",
                "ended_at": "2026-09-17T07:10:28Z",
            },
            {
                "name": "export",
                "tool": "ardp-extractor/extract-sample-0.1.0",
                "inputs": ["blocks.jsonl"],
                "outputs": ["plan.json", "blocks.jsonl", "extracted.md", "document.json"],
                "started_at": "2026-09-17T07:10:28Z",
                "ended_at": "2026-09-17T07:10:29Z",
            },
            {
                "name": "validate",
                "tool": "ardp-extractor/extract-sample-0.1.0",
                "inputs": ["blocks.jsonl"],
                "outputs": ["validation_report.json", "구성명세.json"],
                "started_at": "2026-09-17T07:10:29Z",
                "ended_at": "2026-09-17T07:10:29Z",
            },
        ],
        "stub": True,
    }


def failure_example() -> dict:
    return {
        "error_code": "no_text_layer",
        "error": "텍스트를 한 줄도 못 읽었다 (5쪽) — 스캔본이거나 깨진 입력",
        "document_management": {
            "design_doc_id": DESIGN_DOC_ID,
            "design_doc_version": DESIGN_DOC_VERSION,
            "format": None,
            "record_version": None,
            "url": None,
            "file_size": None,
            "lineage": {"job_id": 88, "component_id": 4, "run_id": RUN, "source_uri": INPUT},
        },
    }


def dumps_compact(obj: dict) -> str:
    import json

    return json.dumps(obj, ensure_ascii=False, separators=(", ", ": "))


def refusal(example: dict) -> dict:
    return {
        "application/json": {"schema": {"$ref": "#/components/schemas/Refusal"}, "example": example}
    }


def spec() -> dict:
    success = lineage_example()
    failure = failure_example()
    return {
        "openapi": "3.0.2",
        "info": {
            "title": "ARDP Extractor API",
            "description": (
                "ARDP(AI Ready Data Platform) 의 추출 컴포넌트(`ardp-extractor`)가 여는 HTTP 표면이다.\n\n"
                "추출기는 파이프라인 2단계다. 커넥터가 S3 에 옮겨 놓은 **원본 문서 1건**을 읽어 구조(블록 · 절 · "
                "요약)를 뽑고, 같은 run 의 `output_uri` 밑에 **산출물 6종**(`document.json` 대표)을 놓은 뒤 "
                "`callback_url` 로 결과를 알린다. 산출물을 해석해 의미 · 관계를 만드는 것은 다음 단계"
                "(domain-agent)의 일이다.\n\n"
                "### 부르는 쪽\n\n"
                "- **오케스트레이터(`ardp-app-orchestrator`)** — `GET /health` 로 받을 수 있는지 보고 "
                "`POST /main/execute` 로 문서 1건씩 넘긴 뒤, 끝났다는 것을 `callback_url` 로 «받는다».\n"
                "- **app-api** — `GET /openapi.json` 을 읽어 Swagger(`/docs`)의 Extractor 탭에 싣는다. "
                "화면이 추출기를 직접 부르는 API 는 없다.\n\n"
                "### 알아 둘 것\n\n"
                "- 인증이 없다. 사내망 · compose 네트워크 안에서만 닿는 것을 전제한다.\n"
                "- **202 는 «받았다»다.** 처리는 워커 하나가 순서대로 하고, 결과는 콜백으로만 온다.\n"
                "- **콜백 `status_msg` 는 JSON 문자열**이다. 성공이면 LINEAGE_INFO 에 **문서관리 정보"
                "(`document_management`: 모듈설계문서 판 · 형식 · url · 파일 크기 · lineage)** 가 실린다.\n"
                "- 지금 떠 있는 것은 **샘플 구현(stub)** 이다 — PDF 텍스트 레이어만 읽고 그림 캡션은 ollama 로 "
                "만든다. 외주 이미지로 교체돼도 이 표면은 그대로다.\n\n"
                "정본: `contracts/interface.md` §2.2 · `contracts/component-surface.md` · "
                "`contracts/extractor-interface.md`. 코드: `backend/ardp-extractor/src/*.py`."
            ),
            "contact": {"name": "ARDP 플랫폼팀 (AX3)", "email": "sslee@ligaccuver.dooray.com"},
            "license": {"name": "Proprietary — LIG 내부용"},
            "version": DESIGN_DOC_VERSION,
        },
        "servers": [
            {
                "url": "http://extractor:8101",
                "description": "compose 네트워크 안 — 오케스트레이터가 부르는 주소 (ARDP_EXTRACTOR_URL)",
            },
            {
                "url": "http://localhost:8000/api/v1/extractor",
                "description": "로컬 — app-api 중계 (Swagger 탭 · ARDP_EXTRACTOR_PREFIX)",
            },
            {
                "url": "http://10.240.1.10:8000/api/v1/extractor",
                "description": "개발서버 — app-api 중계",
            },
            {
                "url": "http://10.240.1.10:8101",
                "description": "개발서버 — 직접 (compose 가 호스트로 낸 포트 ARDP_EXTRACTOR_PORT)",
            },
        ],
        "tags": [
            {
                "name": "system",
                "description": "받을 수 있는가 · 무엇을 여는가. 오케스트레이터가 보내기 «전»에 본다",
            },
            {
                "name": "execute",
                "description": "추출 — 파이프라인 2단계. 오케스트레이터만 부른다. 화면이 직접 부르는 API 가 아니다",
            },
        ],
        "externalDocs": {
            "description": "extractor 인터페이스 명세 — 산출물 · LINEAGE_INFO · LLM 사용",
            "url": "contracts/extractor-interface.md",
        },
        "x-ardp-callers": {
            "orchestrator": "ardp-app-orchestrator 가 부른다 (backend/ardp-app-orchestrator/src/adapters/component.py)",
            "gateway": "ardp-app-api 가 Swagger 취합을 위해 부른다 (backend/ardp-app-api/src/swagger.py)",
            "ops": "운영 · 모니터링(헬스체크 · compose healthcheck)",
        },
        "paths": {
            "/health": {
                "get": {
                    "tags": ["system"],
                    "summary": "헬스 체크 — 받을 수 있는가",
                    "description": (
                        "지금 일을 받을 수 있는지 답한다. **200 만 «받을 수 있다»다** — 큐가 차면 503 이다. "
                        "뒤쪽 의존(S3 · ollama)의 건강은 보지 않는다 — ollama 가 없어도 캡션만 빠지고 일은 받는다.\n\n"
                        "**오케스트레이터가 배치를 보내기 «전» 매번 부른다** (`component.py` `health()`). 200 이 아니면 "
                        "«지금은 없다»로 보고 그 배치를 다음 주기로 미룬다 — 실패로 세지 않는다. `runs` 에 `main` 이 "
                        "있어야 표(`stages/table.py`)와 대조가 맞는다."
                    ),
                    "operationId": "getHealth",
                    "x-ardp-id": "EX-IF-001",
                    "x-ardp-caller": ["orchestrator", "ops"],
                    "x-ardp-source": "src/service.py health()",
                    "responses": {
                        "200": {
                            "description": "받을 수 있다",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/HealthOut"},
                                    "example": {
                                        "status": "ok",
                                        "component": "ardp-extractor",
                                        "component_version": COMPONENT_VERSION,
                                        "runs": list(MODULES),
                                        "queue_depth": 0,
                                        "llm": {
                                            "url": "http://ollama:11434",
                                            "caption_model": "hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M",
                                        },
                                    },
                                }
                            },
                        },
                        "503": {
                            "description": "떠 있으나 지금은 못 받는다 — 큐가 찼다(`status=busy`). 오케스트레이터는 다음 주기에 다시 본다",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/HealthOut"},
                                    "example": {
                                        "status": "busy",
                                        "component": "ardp-extractor",
                                        "component_version": COMPONENT_VERSION,
                                        "runs": ["main"],
                                        "queue_depth": 8,
                                    },
                                }
                            },
                        },
                    },
                }
            },
            "/{module}/execute": {
                "post": {
                    "tags": ["execute"],
                    "summary": "추출 요청 접수 — 원본 문서 1건 → 산출물 6종",
                    "description": (
                        "원본 문서 1건을 추출해 달라는 요청을 접수한다. **202 는 «받았다»다.** 실제 처리는 워커가 "
                        "순서대로 하고, 끝나면 `callback_url` 로 결과를 1번 보낸다(아래 callbacks). 본문 네 필드는 "
                        "모든 컴포넌트가 공통으로 받는 모양이다 (`contracts/interface.md` §2.2).\n\n"
                        "**`{module}` 은 `main` 하나다.** 등록 안 된 이름은 404 — 조용히 `main` 으로 돌리지 않는다.\n\n"
                        "처리 순서 (콜백 `steps` 에 실제로 돈 것만 남는다):\n"
                        "- fetch — `input_uri` 를 S3 에서 읽는다. 적힌 것만 읽는다\n"
                        "- parse — PDF 텍스트 레이어 → 줄 → 블록 · 절 (OCR · 레이아웃 모델 없음)\n"
                        "- caption — 차트(Form XObject) · 그림(이미지)을 잘라 ollama VLM 에 설명을 묻는다 (`ARDP_OLLAMA_URL` 이 있고 "
                        "`parameters.use_llm` 이 true, `max_captions` > 0 일 때만)\n"
                        "- export — `plan.json` · `blocks.jsonl` · `extracted.md` · `document.json`\n"
                        "- validate — `validation_report.json` · `구성명세.json`\n\n"
                        "산출물 이름은 **고정**이다. `output_uri` 프리픽스 밑에 6장을 쓰고, 콜백의 `output_uri` 는 "
                        "`document.json` 의 전체 주소다. **같은 `output_uri` 로 다시 와도 안전하다** — 덮어쓴다.\n\n"
                        "**오케스트레이터가 부르는 방식** (`stages/external.py` `run_submit`): 1단계(connector) 콜백이 "
                        "`COMPLETED` 로 들어오면 같은 트랜잭션에서 2단계 run 을 열고, `extractor_main` 센서가 "
                        "`input_uri = 커넥터 콜백의 output_uri`, `output_uri = s3://ardp/job/{job_id}/{component_id}/{run_id}/`, "
                        "`callback_url = {ARDP_ORCHESTRATOR_CALLBACK_URL}/callback/{run_id}?a={attempt_seq}&t={token}`, "
                        "`parameters = job.parameters` 로 보낸다. 202 를 받으면 run 을 `RUNNING` 으로 옮기고 "
                        "`ARDP_EXECUTE_TIMEOUT_MINUTES`(120) 안에 콜백이 없으면 스윕이 재제출한다."
                    ),
                    "operationId": "executeModule",
                    "x-ardp-id": "EX-IF-002",
                    "x-ardp-caller": ["orchestrator"],
                    "x-ardp-source": "src/service.py execute() · src/extract.py process()",
                    "parameters": [{"$ref": "#/components/parameters/Module"}],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ExecuteIn"},
                                "example": {
                                    "input_uri": INPUT,
                                    "output_uri": PREFIX,
                                    "callback_url": CALLBACK,
                                    "parameters": {"max_captions": 2, "use_llm": True},
                                },
                            }
                        },
                    },
                    "responses": {
                        "202": {
                            "description": "접수했다 — 끝났다는 뜻이 아니다. 결과는 콜백으로 온다",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/ExecuteAcceptedOut"},
                                    "example": {
                                        "accepted": True,
                                        "component_version": COMPONENT_VERSION,
                                    },
                                }
                            },
                        },
                        "400": {
                            "description": (
                                "요청 모양이 틀렸다 — `output_uri` 가 슬래시로 끝나지 않거나, `input_uri` · `output_uri` 가 "
                                "`s3://` 가 아니다. 다시 보내도 같다 — 오케스트레이터는 그 run 을 영구 실패로 닫는다"
                            ),
                            "content": refusal(
                                {
                                    "accepted": False,
                                    "error": "output_uri 는 슬래시로 끝나는 프리픽스다",
                                }
                            ),
                        },
                        "404": {
                            "description": "모르는 모듈 — 표(`stages/table.py`)가 틀렸다",
                            "content": refusal(
                                {"accepted": False, "error": "모르는 모듈: parse", "runs": ["main"]}
                            ),
                        },
                        "422": {
                            "description": "본문이 JSON 스키마와 맞지 않는다 — 필수 필드(`input_uri` · `output_uri` · `callback_url`)가 없다",
                            "content": {
                                "application/json": {
                                    "schema": {"$ref": "#/components/schemas/ValidationError"},
                                }
                            },
                        },
                        "429": {
                            "description": "지금은 바쁘다 — 큐가 찼다. 백프레셔는 실패가 아니다 — 오케스트레이터는 재시도 횟수에 안 세고 다음 주기에 다시 보낸다",
                            "headers": {
                                "Retry-After": {
                                    "description": "다시 보내 볼 때까지의 초",
                                    "schema": {"type": "integer", "example": 30},
                                }
                            },
                            "content": refusal({"accepted": False, "error": "큐가 찼다"}),
                        },
                    },
                    "callbacks": {
                        "onFinished": {
                            "{$request.body#/callback_url}": {
                                "post": {
                                    "summary": "EX-CB-001 추출 결과 콜백 — 추출기가 오케스트레이터를 부른다",
                                    "description": (
                                        "처리가 끝나면(성공 · 실패 확정) 접수 때 받은 `callback_url` 을 **쿼리까지 그대로** "
                                        "부른다. `a` · `t` 는 해석하지 않는다.\n\n"
                                        "- 성공: `status=COMPLETED`, `output_uri` 는 `document.json` 의 `s3://` 주소, "
                                        "`status_msg` 는 **LineageInfo JSON 문자열** — `document_management`(문서관리 정보: "
                                        "모듈설계문서 판 · 형식 · url · 파일 크기 · lineage) · `outputs[]` · `inputs[]` · `steps[]`.\n"
                                        "- 실패: `status=FAILED`, `output_uri=null`, `status_msg` 는 **FailureInfo JSON 문자열** "
                                        "— `error_code`(9.3) · `error` · `document_management`(설계 문서 판과 입력만).\n\n"
                                        "**부분 성공은 실패다.** 텍스트를 한 줄도 못 읽었거나 산출물 한 장이라도 못 썼으면 "
                                        "`FAILED` 다. 그림 캡션 실패는 문서 실패가 아니다 — 그 블록의 `review` 에 남긴다.\n\n"
                                        "**2xx 면 멈춘다. 4xx 면 재시도하지 않는다.** 5xx · 무응답은 1 · 5 · 25초 뒤 세 번 다시 "
                                        "보내고 포기한다 — 오래 끊긴 경우는 오케스트레이터 타임아웃 스윕이 재제출한다. "
                                        '오케스트레이터는 옛 시도의 늦은 콜백에도 200 `{ok:true, outcome:"already"}` 를 준다 (`OR-IF-001`).'
                                    ),
                                    "requestBody": {
                                        "required": True,
                                        "content": {
                                            "application/json": {
                                                "schema": {
                                                    "$ref": "#/components/schemas/CallbackResult"
                                                },
                                                "examples": {
                                                    "completed": {
                                                        "summary": "성공",
                                                        "value": {
                                                            "status": "COMPLETED",
                                                            "status_msg": dumps_compact(success),
                                                            "output_uri": PREFIX + "document.json",
                                                            "component_version": COMPONENT_VERSION,
                                                        },
                                                    },
                                                    "failed": {
                                                        "summary": "실패 확정",
                                                        "value": {
                                                            "status": "FAILED",
                                                            "status_msg": dumps_compact(failure),
                                                            "output_uri": None,
                                                            "component_version": COMPONENT_VERSION,
                                                        },
                                                    },
                                                },
                                            }
                                        },
                                    },
                                    "responses": {
                                        "200": {
                                            "description": "받았다 — 추출기는 여기서 멈춘다. `outcome=already` 는 이미 끝난 run 이었다는 뜻",
                                            "content": {
                                                "application/json": {
                                                    "schema": {
                                                        "type": "object",
                                                        "properties": {
                                                            "ok": {"type": "boolean"},
                                                            "outcome": {
                                                                "type": "string",
                                                                "nullable": True,
                                                            },
                                                        },
                                                    },
                                                    "example": {"ok": True, "outcome": "completed"},
                                                }
                                            },
                                        },
                                        "404": {
                                            "description": "모르는 run · 토큰 불일치 — 재시도하지 않는다"
                                        },
                                        "422": {
                                            "description": "본문이 계약과 다르다 (status 어휘 · output_uri 자리) — 다시 보내도 같다"
                                        },
                                        "5XX": {
                                            "description": "오케스트레이터 저장소 장애 — 짧게 재시도한 뒤 포기한다"
                                        },
                                    },
                                }
                            }
                        }
                    },
                }
            },
            "/openapi.json": {
                "get": {
                    "tags": ["system"],
                    "summary": "API 명세 — Swagger 탭의 원천",
                    "description": (
                        "이 컴포넌트의 OpenAPI 문서(JSON)를 낸다. app-api 가 1.5초(`ARDP_COMPONENT_SPEC_TIMEOUT_S`) 안에 "
                        "읽어 `/docs` 의 Extractor 탭에 싣는다. 못 읽으면 그 탭만 503 이고 중계는 영향이 없다. "
                        "`servers` 는 app-api 가 `/api/v1/extractor` 로 덮어쓴다."
                    ),
                    "operationId": "getOpenapi",
                    "x-ardp-id": "EX-IF-003",
                    "x-ardp-caller": ["gateway"],
                    "x-ardp-source": "FastAPI 기본 (src/service.py create_app)",
                    "responses": {
                        "200": {
                            "description": "OpenAPI 문서 — `paths` 객체를 포함한다",
                            "content": {"application/json": {"schema": {"type": "object"}}},
                        }
                    },
                }
            },
        },
        "components": {
            "schemas": schemas(),
            "parameters": {
                "Module": {
                    "name": "module",
                    "in": "path",
                    "required": True,
                    "description": "여는 모듈 이름. 표(`stages/table.py` PIPELINE)의 `module_nm` — 추출기는 `main` 하나",
                    "schema": {"type": "string", "enum": list(MODULES), "example": "main"},
                }
            },
        },
    }


def schemas() -> dict:
    uri = {"type": "string"}
    return {
        "ExtractErrorCode": {
            "type": "string",
            "description": "추출이 실패한 이유. 콜백 `status_msg.error_code` (9.3)",
            "enum": list(ERROR_CODES),
            "example": "no_text_layer",
        },
        "OutputRole": {
            "type": "string",
            "description": "산출물의 역할. `primary` 는 다음 단계의 `input_uri` 가 되는 것 — 정확히 하나(`document.json`)",
            "enum": ["primary", "artifact", "report", "spec", "log"],
            "example": "primary",
        },
        "HealthOut": {
            "type": "object",
            "description": "헬스 체크 응답. `status` · `component` · `component_version` 은 모든 컴포넌트가 같다 (`contracts/interface.md` §2.1)",
            "required": ["status", "component", "component_version"],
            "properties": {
                "status": {
                    "type": "string",
                    "description": "`ok`(200) · `busy`(503)",
                    "example": "ok",
                },
                "component": {
                    "type": "string",
                    "description": "컴포넌트 이름 — 고정",
                    "example": "ardp-extractor",
                },
                "component_version": {
                    "type": "string",
                    "description": "떠 있는 코드의 판. 오케스트레이터가 `orc_component.version` 에 적는다. `stub+` 로 시작하면 샘플 구현이다",
                    "example": COMPONENT_VERSION,
                },
                "runs": {
                    "type": "array",
                    "description": "여는 모듈. `POST /{이름}/execute` 로 부른다. 오케스트레이터가 표와 대조한다",
                    "items": {"type": "string"},
                    "example": ["main"],
                },
                "queue_depth": {
                    "type": "integer",
                    "description": "대기 중인 요청 수 (선택)",
                    "example": 0,
                },
                "llm": {
                    "type": "object",
                    "description": "LLM 서빙 설정 (선택). url 이 null 이면 캡션을 만들지 않는다",
                    "properties": {
                        "url": {
                            "type": "string",
                            "nullable": True,
                            "example": "http://ollama:11434",
                        },
                        "caption_model": {
                            "type": "string",
                            "nullable": True,
                            "example": "hf.co/mradermacher/CapRL-3B-GGUF:Q4_K_M",
                        },
                    },
                },
            },
        },
        "ExecuteIn": {
            "type": "object",
            "description": "추출 요청 본문. 네 필드는 모든 컴포넌트가 같다 (`contracts/interface.md` §2.2). 모르는 필드는 무시한다",
            "required": ["input_uri", "output_uri", "callback_url"],
            "properties": {
                "input_uri": {
                    **uri,
                    "description": "읽을 원본 문서 **하나**의 `s3://` 주소 — 앞 단계(connector) run 의 대표 산출물. 여기 적힌 것만 읽는다",
                    "example": INPUT,
                },
                "output_uri": {
                    **uri,
                    "description": "산출물을 놓을 자리. `s3://ardp/job/{job_id}/{component_id}/{run_id}/` — **슬래시로 끝나는 프리픽스**. 파일 이름은 추출기가 정한다(6종 고정)",
                    "example": PREFIX,
                },
                "callback_url": {
                    **uri,
                    "format": "uri",
                    "description": "끝났을 때 결과를 보낼 곳. **쿼리까지 그대로** 부른다. 경로의 마지막 세그먼트가 `run_id`",
                    "example": CALLBACK,
                },
                "parameters": {"$ref": "#/components/schemas/MainParameters"},
            },
        },
        "MainParameters": {
            "type": "object",
            "description": "`POST /main/execute` 의 `parameters` — `job.parameters` 가 그대로 온다. 추출기가 읽는 키는 아래뿐이고 나머지는 무시한다",
            "properties": {
                "max_captions": {
                    "type": "integer",
                    "description": "VLM 으로 설명을 붙일 그림 수 상한. CPU 서빙에서 그림 1장에 30~40초라 처리 시간을 여기서 자른다",
                    "default": 2,
                    "minimum": 0,
                    "example": 2,
                },
                "use_llm": {
                    "type": "boolean",
                    "description": "false 면 ollama 를 부르지 않는다 (캡션 생략)",
                    "default": True,
                    "example": True,
                },
                "line_gap_ratio": {
                    "type": "number",
                    "description": "줄을 한 블록으로 묶는 세로 간격 — 본문 글자 높이의 배수",
                    "default": 1.2,
                    "example": 1.2,
                },
            },
            "additionalProperties": True,
        },
        "ExecuteAcceptedOut": {
            "type": "object",
            "description": "접수 결과. «받았다»이지 «됐다»가 아니다",
            "required": ["accepted", "component_version"],
            "properties": {
                "accepted": {
                    "type": "boolean",
                    "description": "202 와 함께 항상 true",
                    "example": True,
                },
                "component_version": {
                    "type": "string",
                    "description": "이 요청을 접수한 추출기의 판",
                    "example": COMPONENT_VERSION,
                },
            },
        },
        "Refusal": {
            "type": "object",
            "description": "접수 거절 (400 · 404 · 429). `accepted` 는 항상 false",
            "required": ["accepted", "error"],
            "properties": {
                "accepted": {"type": "boolean", "example": False},
                "error": {
                    "type": "string",
                    "description": "사람 읽는 사유. 분기 조건으로 쓰지 않는다 — HTTP 상태로 분기한다",
                    "example": "큐가 찼다",
                },
                "runs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "404 일 때만 — 여는 모듈",
                    "example": ["main"],
                },
            },
        },
        "ValidationError": {
            "type": "object",
            "description": "FastAPI 요청 검증 오류 (422)",
            "properties": {
                "detail": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "loc": {"type": "array", "items": {"type": "string"}},
                            "msg": {"type": "string"},
                            "type": {"type": "string"},
                        },
                    },
                }
            },
        },
        "CallbackResult": {
            "type": "object",
            "description": "추출기 → 오케스트레이터 콜백 본문 (`contracts/interface.md` §2.2 ②). 오케스트레이터 `POST /callback/{run_id}` 가 받는다",
            "required": ["status", "status_msg", "output_uri", "component_version"],
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["COMPLETED", "FAILED"],
                    "description": "성공코드 — 이 둘뿐이다. 다른 값은 오케스트레이터가 422 로 거절한다",
                },
                "status_msg": {
                    "type": "string",
                    "description": (
                        "성공메시지 · 실패메시지 — **JSON 객체를 직렬화한 문자열**. 성공 `LineageInfo`(문서관리 정보 "
                        "`document_management` 포함), 실패 `FailureInfo`. 오케스트레이터는 `orc_run.status_msg` 에 그대로 "
                        "보관하고 계보 API 가 `lineage_info` 로 푼다"
                    ),
                },
                "output_uri": {
                    "type": "string",
                    "nullable": True,
                    "description": "성공이면 `document.json` 의 `s3://` 주소 — 우리가 준 `output_uri` 프리픽스 «밑»이어야 한다(아니면 422). `LineageInfo.document_management.url` 과 같다. 실패면 null",
                    "example": PREFIX + "document.json",
                },
                "component_version": {"type": "string", "example": COMPONENT_VERSION},
            },
        },
        "LineageInfo": {
            "type": "object",
            "description": "성공 콜백 `status_msg` 의 내용 (JSON 문자열로 실린다). 공통 규격 `component-surface.md` §4.1 에 문서관리 정보를 더한 것",
            "required": ["document_management", "outputs", "inputs", "steps"],
            "properties": {
                "document_management": {"$ref": "#/components/schemas/DocumentManagement"},
                "outputs": {
                    "type": "array",
                    "description": "`output_uri` 밑에 실제로 쓴 파일 **전부** (6종). 패키저가 해시를 다시 재 대조한다",
                    "items": {"$ref": "#/components/schemas/OutputFile"},
                },
                "inputs": {
                    "type": "array",
                    "description": "실제로 읽은 것. `sha256` 이 앞 run(connector) 의 `source_hash` 와 같아야 두 run 이 이어진다",
                    "items": {"$ref": "#/components/schemas/InputFile"},
                },
                "steps": {
                    "type": "array",
                    "description": "컴포넌트 안에서 실제로 돈 과정, 순서대로. 추정 금지",
                    "items": {"$ref": "#/components/schemas/Step"},
                },
                "stub": {
                    "type": "boolean",
                    "description": "샘플 구현(대역)이면 true. 진짜(외주) 구현은 적지 않는다",
                    "example": True,
                },
            },
        },
        "DocumentManagement": {
            "type": "object",
            "description": (
                "문서관리 정보 — 대표 산출물(`document.json`)이 «어느 설계 문서의 어느 판으로 · 어떤 형식으로 · 어디에 · "
                "얼마만큼 · 무엇으로부터» 만들어졌는지. 성공이면 모든 필드가 차고, 실패면 설계 문서 판과 `lineage` 의 "
                "관리 ID · `source_uri` 만 찬다(나머지 null)"
            ),
            "required": [
                "design_doc_id",
                "design_doc_version",
                "format",
                "record_version",
                "url",
                "file_size",
                "lineage",
            ],
            "properties": {
                "design_doc_id": {
                    "type": "string",
                    "description": "모듈설계문서 번호 — 이 인터페이스 정의서의 문서 번호",
                    "example": DESIGN_DOC_ID,
                },
                "design_doc_version": {
                    "type": "string",
                    "description": "모듈설계문서 판 — 이 산출물을 만든 코드가 따른 정의서 판(`info.version`)",
                    "example": DESIGN_DOC_VERSION,
                },
                "format": {
                    "type": "string",
                    "nullable": True,
                    "description": "형식 — 대표 산출물의 media type",
                    "example": "application/json",
                },
                "record_version": {
                    "type": "string",
                    "nullable": True,
                    "description": "대표 산출물 스키마 판 — `document.json` 의 `record_version`",
                    "example": DOCUMENT_RECORD_VERSION,
                },
                "url": {
                    "type": "string",
                    "nullable": True,
                    "description": "대표 산출물의 주소 — 콜백 최상위 `output_uri` 와 같다",
                    "example": PREFIX + "document.json",
                },
                "file_size": {
                    "type": "integer",
                    "format": "int64",
                    "nullable": True,
                    "description": "대표 산출물 크기(bytes)",
                    "example": 5243,
                },
                "lineage": {"$ref": "#/components/schemas/DocumentLineage"},
            },
        },
        "DocumentLineage": {
            "type": "object",
            "description": "문서 단위 계보 요약 — 관리 ID(주소에서 읽은 것) · 원본 · 과정 · 산출물 합계",
            "required": ["job_id", "component_id", "run_id", "source_uri"],
            "properties": {
                "job_id": {
                    "type": "integer",
                    "nullable": True,
                    "description": "`output_uri` 의 `job/{job_id}/` — 모양이 다르면 null",
                    "example": 88,
                },
                "component_id": {
                    "type": "integer",
                    "nullable": True,
                    "description": "`output_uri` 의 `{component_id}`",
                    "example": 4,
                },
                "run_id": {
                    "type": "string",
                    "nullable": True,
                    "description": "`output_uri` 의 `{run_id}`",
                    "example": RUN,
                },
                "source_uri": {
                    "type": "string",
                    "description": "원본(= `input_uri`)",
                    "example": INPUT,
                },
                "source_format": {
                    "type": "string",
                    "description": "원본 media type (성공만)",
                    "example": "application/pdf",
                },
                "source_size": {
                    "type": "integer",
                    "format": "int64",
                    "description": "원본 크기(bytes) (성공만)",
                    "example": 543315,
                },
                "source_sha256": {
                    "type": "string",
                    "description": "원본 해시 (성공만) — connector 콜백 `source_hash` · `document.source.sha256` 과 같다",
                    "example": SOURCE_SHA,
                },
                "steps": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "돈 과정 이름 (성공만)",
                    "example": ["fetch", "parse", "caption", "export", "validate"],
                },
                "file_count": {
                    "type": "integer",
                    "description": "산출물 수 (성공만)",
                    "example": 6,
                },
                "total_size": {
                    "type": "integer",
                    "format": "int64",
                    "description": "산출물 합계 크기(bytes) (성공만)",
                    "example": 642915,
                },
            },
        },
        "OutputFile": {
            "type": "object",
            "required": ["uri", "name", "bytes", "sha256", "role", "format"],
            "properties": {
                "uri": {
                    "type": "string",
                    "description": "절대 `s3://` 주소",
                    "example": PREFIX + "document.json",
                },
                "name": {
                    "type": "string",
                    "description": "프리픽스 밑 상대 이름",
                    "example": "document.json",
                },
                "bytes": {"type": "integer", "format": "int64", "example": 5243},
                "sha256": {
                    "type": "string",
                    "description": "`sha256:` 접두사 + 내용 해시",
                    "example": "sha256:554bc6aa…",
                },
                "role": {"$ref": "#/components/schemas/OutputRole"},
                "format": {
                    "type": "string",
                    "description": "media type",
                    "example": "application/json",
                },
            },
        },
        "InputFile": {
            "type": "object",
            "required": ["uri"],
            "properties": {
                "uri": {"type": "string", "example": INPUT},
                "bytes": {"type": "integer", "format": "int64", "example": 543315},
                "sha256": {"type": "string", "example": SOURCE_SHA},
                "format": {"type": "string", "example": "application/pdf"},
            },
        },
        "Step": {
            "type": "object",
            "required": ["name", "tool"],
            "properties": {
                "name": {
                    "type": "string",
                    "enum": ["fetch", "parse", "caption", "export", "validate"],
                    "example": "caption",
                },
                "tool": {"type": "string", "description": "이름/판", "example": "ollama/api-chat"},
                "inputs": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "이 run 의 파일 이름(상대) — fetch 만 절대 주소",
                },
                "outputs": {"type": "array", "items": {"type": "string"}},
                "models": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "LLM 을 불렀으면 요청에 쓴 태그 그대로",
                },
                "parameters": {"type": "object", "additionalProperties": True},
                "started_at": {"type": "string", "format": "date-time"},
                "ended_at": {"type": "string", "format": "date-time"},
            },
        },
        "FailureInfo": {
            "type": "object",
            "description": "실패 콜백 `status_msg` 의 내용 (JSON 문자열로 실린다)",
            "required": ["error_code", "error", "document_management"],
            "properties": {
                "error_code": {"$ref": "#/components/schemas/ExtractErrorCode"},
                "error": {
                    "type": "string",
                    "description": "사람 읽는 사유",
                    "example": failure_example()["error"],
                },
                "document_management": {"$ref": "#/components/schemas/DocumentManagement"},
            },
        },
    }


HEADER = (
    "# ARDP Extractor API — OpenAPI 3.0.2\n"
    "# 생성: backend/ardp-extractor/scripts/build_spec.py — 손으로 고치지 말고 스크립트를 고친다.\n"
    "# x-ardp-id: 인터페이스 ID · x-ardp-caller: 누가 부르나(orchestrator · gateway · ops) · x-ardp-source: 근거 코드\n"
)


class _Dumper(yaml.SafeDumper):
    def ignore_aliases(self, data):  # noqa: ARG002
        return True


def _str(dumper, data):
    return dumper.represent_scalar(
        "tag:yaml.org,2002:str", data, style="|" if "\n" in data else None
    )


_Dumper.add_representer(str, _str)


def render() -> str:
    body = yaml.dump(spec(), Dumper=_Dumper, allow_unicode=True, sort_keys=False, width=140)
    return HEADER + body


def outputs() -> dict[Path, str]:
    """쓸 파일 둘 — 같은 문서의 두 모양.

    - contracts/extractor-openapi.yaml — 사람 · 정의서(docx)가 읽는 정본
    - src/openapi.json — 컨테이너가 `GET /openapi.json` 으로 내보내는 것 (Swagger 탭).
      빌드 컨텍스트가 이 폴더라 contracts/ 는 이미지에 안 들어가므로 여기 한 벌 둔다.
    """
    import json

    return {
        OUT: render(),
        SERVED: json.dumps(spec(), ensure_ascii=False, indent=2) + "\n",
    }


def main() -> int:
    files = outputs()
    if "--check" in sys.argv:
        stale = [
            p
            for p, text in files.items()
            if not p.is_file() or p.read_text(encoding="utf-8") != text
        ]
        for p in stale:
            print(f"다르다 — python scripts/build_spec.py 로 다시 만든다: {p}")
        print("같다" if not stale else "")
        return 1 if stale else 0
    for p, text in files.items():
        p.write_text(text, encoding="utf-8")
        print(f"썼다 {p} ({len(text.splitlines())}줄)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
