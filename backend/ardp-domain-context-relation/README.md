# ardp-domain-context-relation — 관계 분석 (:8106)

의미 분석이 끝난 Job 의 문서들을 함께 읽어 문서 사이의 관계를 뽑는다. 파이프라인 4단계,
Job 당 1건(`n-file`) — 의미 분석이 전부 끝나야 열린다(배리어).

> **외주 이미지만 받는다 — 이 폴더에 소스가 없다.** 이미지는 아직 오지 않았다. 그동안
> `.env` 의 `ARDP_DOMAIN_CONTEXT_RELATION_URL` 은 `stub` 을 가리키고, compose 의
> `domain-context-relation` 서비스는 프로파일 `relation` 으로만 뜬다.

## 설정

| 키 (`.env`) | 뜻 |
|---|---|
| `ARDP_DOMAIN_CONTEXT_RELATION_URL` | 오케스트레이터 · app-api 가 부르는 주소. 이미지가 오면 `http://domain-context-relation:8106` |
| `ARDP_DOMAIN_CONTEXT_RELATION_IMAGE` | 띄울 이미지. 비어 있다 |
| `ARDP_DOMAIN_CONTEXT_RELATION_PORT` | 호스트 포트 (8105 는 extractor-structured 가 쓴다) |
| `ARDP_DOMAIN_CONTEXT_RELATION_PREFIX` | app-api 중계 경로 |

이미지가 오면 그 이미지가 읽는 키 이름을 확인해 `docker-compose.yml` 의 `environment` 에 번역을 채운다.

## 오케스트레이터가 보내는 것

```
POST /v1/relation_analysis/execute
{
  "input_uri":  "s3://ardp/job/{job}/5/",                     ← 의미 분석 컴포넌트의 프리픽스
  "output_uri": "s3://ardp/job/{job}/6/{run}/",
  "callback_url": "…",
  "parameters": { …, "documents": [                             ← COMPLETED 인 의미 분석 run 만. 읽을 대상의 정본
    { "document_id": "{수집 run_id}", "uri": "{그 의미 분석 run 이 보고한 output_uri}" },
    …
  ]}
}
```

`input_uri` 프리픽스 안에는 실패하거나 재시도된 run 의 흔적도 있다. 무엇을 읽을지는 `documents` 가 정한다.
관계 분석에는 gov.json 을 주지 않는다. 정본은 [`contracts/interface.md`](../../contracts/interface.md) 다.

## 명령

```bash
docker compose --profile relation up -d domain-context-relation
scripts/execute.sh s3://ardp/job/1/5/ s3://ardp/job/1/6/x/ http://…/callback '[{"document_id":"…","uri":"…"}]'
```
