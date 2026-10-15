# ardp-domain-context-semantic 문서

- 인터페이스 정본 — [`contracts/interface.md`](../../../contracts/interface.md)
- 판정 기준(gov.json) · 제안 묶음 형식 — [`contracts/governance-policy-exchange.md`](../../../contracts/governance-policy-exchange.md)
- 컴포넌트 공통 표면 — [`contracts/component-surface.md`](../../../contracts/component-surface.md)

## 이미지와 계약이 어긋나는 곳 (`prod-20261014`, 2026-10-14 로컬 실행으로 확인)

외주에 고쳐 달라고 할 목록이다. 고쳐지면 이 표에서 지운다.

> **그동안은 임시 어댑터를 거친다** (2026-10-15, `tools/semantic_adapter.py` · compose `semantic-adapter`).
> `/health` 를 대신 답하고, 경로 · 입력 폴더 · `properties` 를 외주 형식으로 옮긴다. 입력 폴더를 맞추려고
> extractor 산출물(`document.json` · `blocks.jsonl`)을 run 폴더로 복사한다 — 계보상 «원본 그대로
> 전달»에서 벗어난 임시 상태다. 아래 표가 다 고쳐지면 `.env` 의 `ARDP_DOMAIN_CONTEXT_SEMANTIC_URL` 을
> `http://domain-context-semantic:8102` 로 되돌리고 어댑터 서비스 · `ARDP_SEMANTIC_ADAPTER_UPSTREAM_URL` 을 지운다.

| 항목 | 계약 | 이미지 | 지금 우리가 하는 것 |
|---|---|---|---|
| `GET /health` | 200 · `{status, component, component_version}` | 없음(404) | 오케스트레이터가 404 면 작업을 집지 않는다 — 파이프라인이 멈춘다 |
| 실행 경로 | `/v1/semantic_analysis/execute` | `/v1/semantic/execute` | 없음 — 404 |
| 포트 | 8102 | CMD 가 `--port 8103` | compose 의 `command` 로 8102 를 준다 |
| 실행 옵션 필드 | `parameters` | `properties` | 없음 — 이미지는 기본값으로 돈다 |
| 입력 | `input_uri` = extractor 가 보고한 `document.json`, 같은 폴더의 `blocks.jsonl` | run UUID 로 끝나는 폴더 바로 밑의 `document.json` · `blocks.jsonl` (아니면 422 / `extraction_not_found`) | 없음 |
| `gov.json` 자리 | `output_uri` 바로 밑 | `input_uri` 폴더 밑 (없으면 경고 후 정책 없이 진행) | — |
| `document_id` | `parameters.documents[].document_id`(수집 run_id) | `document.json` 의 extractor 값 | — |
| 제안 묶음 `batch_id` | 그 run 의 `run_id` (정책 교환 계약 §2.1) | 임의 UUID | — |
| 일부 실패 | 실패가 있으면 그렇다고 보고 | 섹션 분석이 전부 실패해도 `COMPLETED` | — |

## 이력

| 날짜 | 내용 |
|---|---|
| 2026-10-14 | `prod-20261014` 로컬 실행. LanceDB 서버 없이 SeaweedFS 위 파일로 돈다. 산출물 6종(`enrichment.jsonl` · `items.jsonl` · `candidates.json` · `validation_report.json` · `lineage.json` · `semantic_manifest.json`) |
| 2026-10-15 | `ardp-domain-agent` 에서 의미 분석 컴포넌트로 갈라졌다 (번호 5, 오케스트레이터 `schema/ddl/014`) |
