# ardp-domain-context — 의미 분석 · 관계 분석 (:8102)

외주 이미지 `ardp-context-engine` 하나가 두 모듈을 연다. 파이프라인 3 · 4단계다.

| 모듈 | 단계 | 단위 | 하는 일 |
|---|---|---|---|
| `semantic_analysis` | 3 | 문서마다 1건(`1-file`) | 추출 결과(`document.json` · `blocks.jsonl`) 한 문서를 도메인 어휘로 분석한다 |
| `relation_analysis` | 4 | Job 당 1건(`n-file`, 배리어) | 의미 분석이 끝난 Job 의 문서들을 함께 읽어 문서 사이 관계를 뽑는다 |

> **외주 이미지만 받는다 — 이 폴더에 소스가 없다.** 이미지는 compose 의 `domain-context` 서비스가
> 띄운다. 오케스트레이터 · app-api 는 지금까지의 두 키(`ARDP_DOMAIN_CONTEXT_SEMANTIC_URL` ·
> `ARDP_DOMAIN_CONTEXT_RELATION_URL`)를 그대로 읽고, 두 키가 같은 컨테이너를 가리킨다.
> 오케스트레이터의 단계 이름(`ardp-domain-context-semantic` · `ardp-domain-context-relation`)과
> 산출물 경로(`/5/` · `/6/`)도 그대로다.

## 설정

| 키 (`.env`) | 뜻 |
|---|---|
| `ARDP_DOMAIN_CONTEXT_SEMANTIC_URL` · `ARDP_DOMAIN_CONTEXT_RELATION_URL` | 오케스트레이터 · app-api 가 부르는 주소. 지금은 둘 다 임시 어댑터(`http://domain-context-adapter:9102`) |
| `ARDP_DOMAIN_CONTEXT_ADAPTER_UPSTREAM_URL` | 어댑터가 부르는 외주 이미지 주소. 어댑터를 지울 때 같이 지운다 |
| `ARDP_DOMAIN_CONTEXT_IMAGE` | 띄울 이미지 (`10.240.1.10:3030/ardp/ardp-context-engine:latest`) |
| `ARDP_DOMAIN_CONTEXT_PORT` | 호스트 포트 |
| `ARDP_OLLAMA_MODEL_VLM` · `ARDP_OLLAMA_MODEL_EMBEDDING` | 분석 · 임베딩 모델. compose 가 `LLM_*` 로 넘긴다 |

외주 이미지는 `ARDP_` 접두사를 모르고 자기 키 이름을 읽는다. 그 번역은
`docker-compose.yml` 의 `environment` 다 — 저장소(`STORAGE_*`), 지식 DB(`DATABASE_*` ·
`DOMAIN_EXPERT_PATH`, SeaweedFS 위의 LanceDB 파일), LLM(`LLM_ANALYSIS_*` · `LLM_ROUTER_*` ·
`LLM_EMBEDDING_*`). 적지 않은 키(`ANALYSIS_*` · `RELATION_*` · `CALLBACK_*`)는 이미지 기본값으로 돈다.

## 오케스트레이터가 보내는 것

```
POST /v1/semantic_analysis/execute                                                    ← 3단계, 문서마다
{
  "input_uri":  "s3://ardp/job/{job}/4/{extractor run}/data/extract/document.json",  ← extractor 가 보고한 output_uri 그대로
  "output_uri": "s3://ardp/job/{job}/5/{run}/",                                       ← 보내기 전에 gov.json 이 놓인다
  "callback_url": "…",
  "parameters": { …, "documents": [{ "document_id": "{수집 run_id}", "uri": "{input_uri 와 같다}" }] }
}

POST /v1/relation_analysis/execute                                                    ← 4단계, Job 당
{
  "input_uri":  "s3://ardp/job/{job}/5/",                     ← 의미 분석의 프리픽스
  "output_uri": "s3://ardp/job/{job}/6/{run}/",
  "callback_url": "…",
  "parameters": { …, "documents": [                             ← COMPLETED 인 의미 분석 run 만
    { "document_id": "{수집 run_id}", "uri": "{그 의미 분석 run 이 보고한 output_uri}" }, …
  ]}
}
```

정본은 [`contracts/interface.md`](../../contracts/interface.md) 다. 이미지와 계약이 어긋나는 곳은
[`docs/README.md`](docs/README.md) 에 적는다.

## 명령

```bash
docker compose pull domain-context
docker compose up -d domain-context domain-context-adapter      # SeaweedFS 가 먼저 떠 있어야 한다
curl -s localhost:8102/health                                   # 외주 이미지가 서 있는가
curl -s localhost:8102/v1/schemas                               # 산출물 JSON Schema 목록
scripts/execute.sh semantic s3://ardp/…/data/extract/ s3://ardp/…/5/{run}/ http://…/callback
scripts/execute.sh relation s3://ardp/job/1/5/ s3://ardp/job/1/6/{run}/ http://…/callback '[{"document_id":"…","uri":"…"}]'
```

`execute.sh` 는 기본으로 어댑터가 아니라 이미지(:8102)를 바로 부른다 — 주소를 폴더로 적어 보낸다.
