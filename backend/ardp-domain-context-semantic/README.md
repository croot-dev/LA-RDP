# ardp-domain-context-semantic — 의미 분석 (:8102)

추출 결과(`document.json` · `blocks.jsonl`) 한 문서를 읽어 도메인 어휘로 분석하고,
`output_uri` 밑에 결과를 놓고 `callback_url` 로 알린다. 파이프라인 3단계, 문서마다 1건(`1-file`).

> **외주 이미지만 받는다 — 이 폴더에 소스가 없다.** 이미지는 compose 의
> `domain-context-semantic` 서비스가 띄우고, 오케스트레이터는 `.env` 의
> `ARDP_DOMAIN_CONTEXT_SEMANTIC_URL` 한 줄만 안다. 이미지가 없을 때의 대역은 `stub` 이 맡는다.

## 설정

| 키 (`.env`) | 뜻 |
|---|---|
| `ARDP_DOMAIN_CONTEXT_SEMANTIC_URL` | 오케스트레이터 · app-api 가 부르는 주소 |
| `ARDP_DOMAIN_CONTEXT_SEMANTIC_IMAGE` | 띄울 이미지 (Gitea 레지스트리 날짜 태그) |
| `ARDP_DOMAIN_CONTEXT_SEMANTIC_PORT` | 호스트 포트 |
| `ARDP_DOMAIN_CONTEXT_SEMANTIC_PREFIX` | app-api 중계 경로 |
| `ARDP_OLLAMA_MODEL_EMBEDDING` | 임베딩 모델. compose 가 `LLM_EMBEDDING_MODEL` 로 넘긴다 |

외주 이미지는 `ARDP_` 접두사를 모르고 자기 키 이름을 읽는다. 그 번역은
`docker-compose.yml` 의 `environment` 다 — 저장소(`STORAGE_*`), 지식 DB(`DATABASE_*` ·
`DOMAIN_EXPERT_PATH`, SeaweedFS 위의 LanceDB 파일), LLM(`LLM_ANALYSIS_*` · `LLM_EMBEDDING_*`).

## 오케스트레이터가 보내는 것

```
POST /v1/semantic_analysis/execute
{
  "input_uri":  "s3://ardp/job/{job}/4/{extractor run}/data/extract/document.json",  ← extractor 가 보고한 output_uri 그대로
  "output_uri": "s3://ardp/job/{job}/5/{run}/",                                       ← 보내기 전에 gov.json 이 놓인다
  "callback_url": "…",
  "parameters": { …, "documents": [{ "document_id": "{수집 run_id}", "uri": "{input_uri 와 같다}" }] }
}
```

정본은 [`contracts/interface.md`](../../contracts/interface.md) 다. 이미지와 계약이 아직 어긋나는
곳은 [`docs/README.md`](docs/README.md) 에 적는다.

## 명령

```bash
docker compose up -d domain-context-semantic
scripts/execute.sh s3://ardp/…/document.json s3://ardp/…/out/ http://…/callback   # 요청 한 번 보내 보기
```
