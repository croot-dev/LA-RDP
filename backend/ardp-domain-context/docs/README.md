# ardp-domain-context 문서

- 인터페이스 정본 — [`contracts/interface.md`](../../../contracts/interface.md)
- 판정 기준(gov.json) · 제안 묶음 형식 — [`contracts/governance-policy-exchange.md`](../../../contracts/governance-policy-exchange.md)
- 컴포넌트 공통 표면 — [`contracts/component-surface.md`](../../../contracts/component-surface.md)

## 이미지

`10.240.1.10:3030/ardp/ardp-context-engine` — Gitea 패키지 `ardp-context-engine`.

| 항목 | 값 (`latest` = `0.1.4`, digest `sha256:1c055cc2…`, 2026-10-19 빌드) |
|---|---|
| 앱 | FastAPI `app.main:app` — 패키지 `ardp-domain-agent-api` 0.1.4. 소스 없이 `.pyc` 만 실린다 |
| CMD | `uvicorn app.main:app --host 0.0.0.0 --port 8103` → compose 의 `command` 로 8102 를 준다 |
| 경로 | `GET /health` · `POST /v1/semantic_analysis/execute` · `POST /v1/relation_analysis/execute` · `POST /v1/imports/{domain,expert}` · `GET /v1/schemas[/{analysis}/{schema_file}]` |
| 설정 접두사 | `STORAGE_` · `DATABASE_`(+ `DOMAIN_EXPERT_PATH`) · `LLM_EMBEDDING_` · `LLM_ANALYSIS_` · `LLM_ROUTER_` · `DOMAIN_EXPERT_` · `ANALYSIS_` · `RELATION_` · `CALLBACK_` |
| 기동 조건 | 기동할 때 LanceDB(SeaweedFS)에 붙는다 — SeaweedFS 가 없으면 `Application startup failed` 로 죽는다 |

## 이미지와 계약이 어긋나는 곳

외주에 고쳐 달라고 할 목록이다. 고쳐지면 이 표에서 지운다.

> **그동안은 임시 어댑터를 거친다** (`tools/domain_context_adapter.py` · compose `domain-context-adapter`).
> 주소만 바꾼다 — S3 를 건드리지 않는다. 아래 «입력» 세 줄이 고쳐지면 `.env` 의
> `ARDP_DOMAIN_CONTEXT_SEMANTIC_URL` · `ARDP_DOMAIN_CONTEXT_RELATION_URL` 을 `http://domain-context:8102`
> 로 바꾸고 어댑터 서비스 · `ARDP_DOMAIN_CONTEXT_ADAPTER_UPSTREAM_URL` 을 지운다.

| 항목 | 계약 | 이미지 | 지금 우리가 하는 것 |
|---|---|---|---|
| 의미 분석 `input_uri` | extractor 가 보고한 `document.json` (파일) | run UUID 로 끝나는 «폴더» (아니면 422) | 어댑터가 `output_uri`(`…/5/{run}/`)로 바꾼다 |
| 의미 분석 `documents[].uri` | `input_uri` 와 같다 (파일) | `document.json` · `blocks.jsonl` 이 있는 «폴더» | 어댑터가 파일의 폴더로 바꾼다 |
| 관계 분석 `documents[].uri` | 의미 분석 run 이 보고한 `output_uri` | 의미 분석의 `items.jsonl` 이 있는 «폴더». 그런데 의미 분석이 보고하는 `output_uri` 는 `semantic_manifest.json` (파일) | 어댑터가 파일의 폴더로 바꾼다 |
| 포트 | 8102 | CMD 가 `--port 8103`(governance 자리) | compose 의 `command` 로 8102 를 준다 |
| `GET /health` 본문 | `{status, component, component_version}` | `{code, message, component_version, data: {component, runs}}` (봉투) | 없음 — 오케스트레이터는 200 과 `component_version` 만 본다. `runs` 가 `data` 안이라 모듈 대조는 건너뛴다 |
| `component` 이름 | `ardp-domain-context-*` | `ardp-domain-agent` (health · 콜백) | 없음 — 오케스트레이터는 이름을 대조하지 않는다 |

## 이력

| 날짜 | 내용 |
|---|---|
| 2026-10-14 | `prod-20261014`(`ardp-data-domainagent`) — 의미 분석만. 경로 · `/health` · `parameters` 가 계약과 달라 `semantic-adapter` 가 S3 복사까지 했다 |
| 2026-10-15 | 오케스트레이터에서 의미 분석(`ardp-domain-context-semantic`, 5) · 관계 분석(`ardp-domain-context-relation`, 6) 두 단계로 갈렸다 (`schema/ddl/014`) |
| 2026-10-20 | 외주가 두 모듈을 이미지 하나(`ardp-context-engine`)로 냈다. compose 서비스를 `domain-context` 하나로 합치고 두 URL 이 같은 컨테이너를 가리키게 했다. 오케스트레이터 · DB 는 그대로다. 어댑터는 주소 번역만 남았다(`domain-context-adapter`) |
| 2026-10-20 | Job 30 — 이미지가 gov.json 의 `domain_cd` 를 `{축}-{코드}`(`IND` · `TEC` · `BFN`)로만 받아 `COMMON` · `DEFENSE` 판을 거부했다. 계약을 이미지 쪽에 맞췄다 — governance 코드표를 분류표 3종으로 바꾸고(`schema/010` · `011` · `012`) 정책 교환 계약 §2.4 를 고쳤다 |
