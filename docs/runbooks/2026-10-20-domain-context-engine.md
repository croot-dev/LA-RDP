# Runbook — 도메인 컨텍스트 엔진(외주 이미지) · gov.json 분류코드 개발서버 반영

> 작성 2026-10-20 · 기준 커밋 Gitea `main` **`8dea589`** (#132 패키저 tar GNU 고정)
> 변경 브랜치 `feature/domain-context-image` (기준 커밋 위에 얹은 변경. PR 머지 후에는 `main`)
> 로컬(WSL docker)에서 Job 36 으로 수집 → 추출 → 의미 분석 → 관계 분석까지 끝까지 돈 상태를 개발서버(10.240.1.10)에 옮긴다.

---

## 0. 한눈에

| 무엇이 바뀌나 | 전 (main 8dea589) | 후 |
|---|---|---|
| 의미 분석 · 관계 분석 컨테이너 | `domain-context-semantic`(외주 `ardp-data-domainagent:prod-…`) + `semantic-adapter` + 관계 분석은 `stub` | **`domain-context`** 하나 (`ardp-context-engine:latest` = 0.1.4) + **`domain-context-adapter`** |
| 오케스트레이터가 부르는 주소 | 의미 → `semantic-adapter:9102`, 관계 → `stub:9101` | 둘 다 → `domain-context-adapter:9102` |
| 분석 모델 | VESSL ollama `vessl.ai:31449` (닫혀 있음) | 사내 GPU vLLM **`vessl.ai:31923`** `Qwen/Qwen3.8-27B-FP8` |
| gov.json `domain_cd` | `COMMON` · `DEFENSE` | **`IND-…` · `TEC-…` · `BFN-…`** (분류표 3종, 3,123 코드) |
| 판정 기준 | 옛 도메인 용어 13 · 기준 5 ACTIVE | 옛 것은 INACTIVE, 새 분류 샘플 용어 3 · 기준 4 · 표현 15 ACTIVE |

**바뀌지 않는 것** — 오케스트레이터 코드 · DB(`orc_*`) · 단계 이름(`ardp-domain-context-semantic` / `-relation`) ·
산출물 경로(`/5/` 의미, `/6/` 관계) · app-api · 프론트 · 다른 컴포넌트 코드.

---

## 1. 변경 파일 (기준 커밋 대비)

| 파일 | 상태 | 내용 |
|---|---|---|
| `backend/ardp-domain-context/README.md` · `docs/README.md` · `scripts/execute.sh` | 신규 | 컴포넌트 폴더(외주 이미지만 받음, `src/` 없음). 설정 키 · 이미지와 계약이 어긋나는 곳 · 요청 한 번 보내 보기 |
| `docker-compose.yml` | 수정 | `domain-context-semantic` · `semantic-adapter` · `domain-context-relation` 서비스 제거 → `domain-context` · `domain-context-adapter` 추가. 모델 · 저장소 키 번역 |
| `tools/domain_context_adapter.py` | 신규 | 임시 어댑터 — 파일 주소를 폴더로 바꿔 넘긴다 (표준 라이브러리만) |
| `build/Dockerfile.domain-context-adapter` | 신규 | 어댑터 이미지 |
| `tools/semantic_adapter.py` · `build/Dockerfile.semantic-adapter` | 삭제 | 옛 어댑터 (S3 복사까지 하던 것) |
| `.env.example` | 수정 | 키 정리 (§3) |
| `backend/ardp-governance/scripts/build_domain_codes.py` | 신규 | 분류표 xlsx 3종 → `010` SQL 생성기 |
| `backend/ardp-governance/schema/010_domain_classification.sql` | 신규 (생성물 2.3MB) | `gov_domain` 에 IND 2,038 · TEC 710 · BFN 375 = 3,123 코드 |
| `backend/ardp-governance/schema/011_retire_legacy_domains.sql` | 신규 | `COMMON` · `DEFENSE` 사용 중지, 그 도메인 ACTIVE 용어 · 기준 → INACTIVE |
| `backend/ardp-governance/schema/012_sample_terms.sql` | 신규 | 새 분류 샘플 용어 3 · 기준 4 · 표현 15 |
| `contracts/governance-policy-exchange.md` | 수정 | §2.4 `domain_cd` 형식 |
| `contracts/examples/governance-proposals.example.json` | 수정 | 예시 `DEFENSE` → `IND-84320` |
| `docs/architecture/generated/*.c4` | 재생성 | `make arch-gen` 결과 |

---

## 2. 사전 점검 (개발서버에서)

```bash
ssh <계정>@10.240.1.10
cd <개발서버 리포 경로>            # 예: ~/lardp — docker-compose.yml 이 있는 곳

git status                         # 개발서버에서 손으로 고친 파일이 없는지
git log --oneline -1               # 지금 어느 커밋인지 적어 둔다 (되돌릴 때 쓴다)
docker compose ps                  # 지금 떠 있는 것
```

### 2.1 네트워크 — 개발서버에서 닿아야 하는 곳

```bash
# 레지스트리 (이미지 받기)
curl -s -o /dev/null -w '%{http_code}\n' http://10.240.1.10:3030/v2/            # 401 이면 정상(살아 있음)

# 사내 GPU vLLM — 분석 모델. 인증서가 CN=vessl.ai 라 이름으로 부른다
curl -sk --resolve vessl.ai:31923:10.240.1.2 https://vessl.ai:31923/v1/models | head -c 300
#   → "Qwen/Qwen3.8-27B-FP8" 가 목록에 있어야 한다

# (참고) 임베딩용 ollama — 2026-10-20 기준 둘 다 닫혀 있었다. §8 참고
curl -s -m 5 -o /dev/null -w '%{http_code}\n' http://10.240.1.10:11434/api/tags
curl -sk -m 5 -o /dev/null -w '%{http_code}\n' --resolve vessl.ai:31449:10.240.1.2 https://vessl.ai:31449/api/tags
```

### 2.2 docker 가 레지스트리를 http 로 받는지

레지스트리는 `http://10.240.1.10:3030` (TLS 없음)이다. 예전 외주 이미지(`ardp-data-domainagent`)를 받던 서버면 이미 설정돼 있다.

```bash
docker info 2>/dev/null | grep -A3 "Insecure Registries"     # 10.240.1.10:3030 이 있어야 한다
```

없으면 `/etc/docker/daemon.json` 에 `{"insecure-registries": ["10.240.1.10:3030"]}` 를 넣고 docker 를 재시작한다
(다른 컨테이너가 같이 내려간다 — 시간을 잡고 한다).

### 2.3 백업 — DB 는 반드시

`011` 은 옛 도메인의 ACTIVE 용어 · 기준을 INACTIVE 로 내린다 (지우지는 않는다). 되돌릴 수 있게 덤프를 남긴다.

```bash
mkdir -p ~/backup
docker compose exec -T postgres pg_dump -U ardp -d ardp -Fc > ~/backup/ardp-$(date +%Y%m%d-%H%M)-before-domain-context.dump
ls -la ~/backup/
cp .env ~/backup/.env-$(date +%Y%m%d-%H%M)
```

---

## 3. 코드 받기

PR 이 `main` 에 머지됐으면:

```bash
git fetch origin
git checkout main
git pull --ff-only origin main
```

머지 전에 먼저 올려 보려면 브랜치로:

```bash
git fetch origin
git checkout feature/domain-context-image
git pull --ff-only
```

확인 — 아래 파일이 있어야 한다:

```bash
ls backend/ardp-domain-context/ tools/domain_context_adapter.py build/Dockerfile.domain-context-adapter
ls backend/ardp-governance/schema/01[0-2]_*.sql
grep -n "^  domain-context:\|^  domain-context-adapter:" docker-compose.yml
```

---

## 4. `.env` 고치기 (개발서버의 `.env` 는 git 에 없다 — 손으로)

`.env.example` 이 정본이다. 개발서버 `.env` 에서 아래만 바꾼다. 비밀번호 · `ARDP_API_HOST` 등 서버 값은 그대로 둔다.

### 4.1 지운다

```
ARDP_SEMANTIC_ADAPTER_UPSTREAM_URL=…
ARDP_DOMAIN_CONTEXT_SEMANTIC_IMAGE=…
ARDP_DOMAIN_CONTEXT_SEMANTIC_PORT=…
ARDP_DOMAIN_CONTEXT_RELATION_IMAGE=…
ARDP_DOMAIN_CONTEXT_RELATION_PORT=…
```

### 4.2 값을 바꾼다 (키 이름은 그대로 — 오케스트레이터 · app-api 가 읽는다)

```
ARDP_DOMAIN_CONTEXT_SEMANTIC_URL=http://domain-context-adapter:9102
ARDP_DOMAIN_CONTEXT_RELATION_URL=http://domain-context-adapter:9102
```

### 4.3 더한다

```
# 어댑터가 부르는 외주 이미지 주소. 어댑터를 지울 때 같이 지운다.
ARDP_DOMAIN_CONTEXT_ADAPTER_UPSTREAM_URL=http://domain-context:8102

# [domain-context] 외주 이미지 — 의미 분석 · 관계 분석 둘 다 연다
ARDP_DOMAIN_CONTEXT_IMAGE=10.240.1.10:3030/ardp/ardp-context-engine:latest
ARDP_DOMAIN_CONTEXT_PORT=8102

# 분석 · 도메인 고르기 모델 — 사내 GPU vLLM. 호스트는 IP 가 아니라 vessl.ai (인증서 CN)
ARDP_DOMAIN_CONTEXT_LLM_URL=https://vessl.ai:31923/v1
ARDP_DOMAIN_CONTEXT_LLM_MODEL=Qwen/Qwen3.8-27B-FP8
```

### 4.4 그대로인데 확인할 것

| 키 | 값 | 왜 |
|---|---|---|
| `ARDP_VESSL_IP` | `10.240.1.2` | compose 가 컨테이너 안에서 `vessl.ai` → 이 IP 로 잇는다 (`extra_hosts`) |
| `ARDP_S3_ENDPOINT` · `ARDP_S3_BUCKET` · `ARDP_S3_ACCESS_KEY` · `ARDP_S3_SECRET_KEY` · `ARDP_S3_REGION` | 서버 값 | 이미지의 `STORAGE_*` · `DATABASE_*` 로 넘어간다. **이미지는 기동할 때 S3(LanceDB)에 붙는다 — SeaweedFS 가 먼저 떠 있어야 한다** |
| `ARDP_OLLAMA_URL` · `ARDP_OLLAMA_MODEL_EMBEDDING` | 서버 값 | 임베딩(`LLM_EMBEDDING_*`)만 이것을 쓴다. §8 |
| `ARDP_IN_FLIGHT_LIMIT_DOMAIN_CONTEXT_SEMANTIC` · `…_RELATION` | 20 · 5 | 그대로 |
| `ARDP_DOMAIN_CONTEXT_SEMANTIC_PREFIX` · `…_RELATION_PREFIX` | 그대로 | app-api 중계 경로 (둘이 같은 컨테이너를 가리킨다) |

### 4.5 `.env` 이 맞는지 compose 로 확인

```bash
docker compose --env-file .env config domain-context | grep -E "image:|LLM_(ANALYSIS|ROUTER)_(PROVIDER|BASE_URL|MODEL)|STORAGE_ENDPOINT|DOMAIN_EXPERT_PATH|ANALYSIS_TIMEOUT"
```

기대값:

```
image: 10.240.1.10:3030/ardp/ardp-context-engine:latest
ANALYSIS_TIMEOUT_SECONDS_PER_CHUNK: "300"
DOMAIN_EXPERT_PATH: s3://ardp/component/domain-context-semantic/lance
LLM_ANALYSIS_BASE_URL: https://vessl.ai:31923/v1
LLM_ANALYSIS_MODEL: Qwen/Qwen3.8-27B-FP8
LLM_ANALYSIS_PROVIDER: vllm
LLM_ROUTER_BASE_URL: https://vessl.ai:31923/v1
LLM_ROUTER_MODEL: Qwen/Qwen3.8-27B-FP8
LLM_ROUTER_PROVIDER: vllm
STORAGE_ENDPOINT_URL: http://seaweedfs:8333
```

`config` 가 `WARN … The "ARDP_DOMAIN_CONTEXT_LLM_URL" variable is not set` 같은 경고를 내거나 위 값이 비어 있으면
§4.3 의 키가 빠진 것이다 — compose 는 멈추지 않고 빈 값으로 띄우므로 경고를 반드시 본다.

---

## 5. 반영 — 순서대로

### 5.1 외주 이미지 받기

```bash
docker compose --env-file .env pull domain-context
docker image inspect 10.240.1.10:3030/ardp/ardp-context-engine:latest --format '{{.Id}} {{.Created}}'
```

2026-10-20 기준 `latest` = `0.1.4`, digest `sha256:1c055cc2…`, 2026-10-19 빌드.
`latest` 는 외주가 올릴 때마다 내용이 바뀐다 — 받은 날 무엇이었는지 위 출력을 작업 기록에 남긴다.

### 5.2 governance 마이그레이션 (`010` · `011` · `012`)

governance 는 **이미지에 schema 가 구워진다** — 이미지를 다시 굽고 `governance-migrate` 를 돌린다.
`migrate` 는 매번 모든 `.sql` 을 처음부터 다시 돌린다. `010`~`012` 는 다시 돌려도 결과가 같게 짜여 있다.

```bash
docker compose --env-file .env up -d --build governance-migrate governance
docker compose logs governance-migrate | tail -6
```

기대:

```
  ok 010_domain_classification.sql 적용
  ok 011_retire_legacy_domains.sql 적용
  ok 012_sample_terms.sql   적용
```

DB 확인:

```bash
docker compose exec -T postgres psql -U ardp -d ardp <<'SQL'
SELECT split_part(domain_cd, '-', 1) AS axis, is_enabled, count(*) FROM ardp.gov_domain GROUP BY 1, 2 ORDER BY 1;
SELECT 'term' t, domain_cd, status, count(*) FROM ardp.gov_term WHERE status = 'ACTIVE' GROUP BY 1, 2, 3
UNION ALL SELECT 'rule', domain_cd, status, count(*) FROM ardp.gov_rule WHERE status = 'ACTIVE' GROUP BY 1, 2, 3
UNION ALL SELECT 'expr', t.domain_cd, e.status, count(*) FROM ardp.gov_term_expression e JOIN ardp.gov_term t USING (term_id)
          WHERE e.status = 'ACTIVE' GROUP BY 1, 2, 3 ORDER BY 1, 2;
SQL
```

기대:

```
 axis    | is_enabled | count
 BFN     | t          |   375
 COMMON  | f          |     1
 DEFENSE | f          |     1
 IND     | t          |  2038
 TEC     | t          |   710

 expr | BFN-200102 | ACTIVE | 4
 expr | IND-62010  | ACTIVE | 4
 expr | TEC-300802 | ACTIVE | 7
 rule | BFN-200102 | ACTIVE | 2
 rule | IND-62010  | ACTIVE | 1
 rule | TEC-300802 | ACTIVE | 1
 term | BFN-200102 | ACTIVE | 1
 term | IND-62010  | ACTIVE | 1
 term | TEC-300802 | ACTIVE | 1
```

**개발서버에 이미 새 분류(`IND-…` 등)로 등록한 용어가 있으면 그것도 ACTIVE 로 보인다** — 정상이다.
옛 도메인(`COMMON` · `DEFENSE`) 행이 ACTIVE 로 남아 있으면 안 된다 (판 전체가 거부된다).

판이 봉인되는지 (선택 — Job 이 시작될 때 자동으로 봉인되므로 건너뛰어도 된다):

```bash
docker compose exec governance /app/.venv/bin/python -m src release --note "IND/TEC/BFN 분류 반영" --by "<이름>"
#   ok gov-YYYY-MM-DD.N   용어 3 · 기준 4 · 표현 15 — …
```

### 5.3 옛 서비스 내리기

compose 에서 빠진 서비스(`domain-context-semantic` · `semantic-adapter` · `domain-context-relation`)의 컨테이너가 남아 있으면 지운다.

```bash
docker compose --env-file .env up -d --remove-orphans --no-deps domain-context domain-context-adapter
docker ps -a --format '{{.Names}}' | grep -E "domain-context-semantic|semantic-adapter|domain-context-relation"   # 아무것도 안 나와야 한다
```

`--remove-orphans` 는 compose 파일에 없는 같은 프로젝트의 컨테이너를 지운다. 지울 것이 위 셋뿐인지 `docker compose ps -a` 로 먼저 본다.

### 5.4 새 서비스 띄우기

```bash
docker compose --env-file .env up -d --build domain-context domain-context-adapter
sleep 30
docker compose ps domain-context domain-context-adapter        # 둘 다 Up (healthy)
```

`domain-context` 가 재시작을 반복하면 `docker compose logs domain-context | tail -30` —
`Failed to connect to namespace … seaweedfs:8333` 면 SeaweedFS 가 안 떠 있는 것이다 (§9).

### 5.5 오케스트레이터 · app-api 가 새 주소를 읽게

`.env` 의 URL 을 바꿨으므로 그것을 읽는 서비스만 다시 만든다 (이미지는 그대로).

```bash
docker compose --env-file .env up -d --force-recreate orchestrator-api orchestrator-ui app-api
docker compose ps orchestrator-api orchestrator-ui app-api
```

`docker compose ps` 의 PORTS 칸이 비어 있지 않은지 본다 — app-api 는 `0.0.0.0:8000->8000/tcp`.
(호스트 포트를 다른 프로세스가 쥐고 있으면 컨테이너가 «포트 없이» 뜬다. §9)

---

## 6. 점검

### 6.1 외주 이미지 · 어댑터

```bash
curl -s localhost:8102/health; echo
#  {"code":"success","message":"OK","component_version":"0.1.4","data":{"component":"ardp-domain-agent","runs":["semantic_analysis","relation_analysis"]}}

docker compose exec domain-context-adapter python -c "import urllib.request as u; print(u.urlopen('http://127.0.0.1:9102/health').read().decode())"
#  같은 응답 — 어댑터가 /health 를 그대로 전달한다

curl -s localhost:8102/v1/schemas | head -c 300; echo      # 산출물 JSON Schema 목록
```

### 6.2 이미지 안의 모델 설정 · 연결

```bash
docker compose exec domain-context sh -c 'env | grep -E "^LLM_(ANALYSIS|ROUTER)_(PROVIDER|BASE_URL|MODEL|ENABLE_THINKING)|^ANALYSIS_TIMEOUT" | sort'
#  LLM_ANALYSIS_PROVIDER=vllm · LLM_ANALYSIS_ENABLE_THINKING=false · …

docker compose exec domain-context python -c "import httpx; print(httpx.get('https://vessl.ai:31923/v1/models', timeout=15).status_code)"
#  200  — TLS 를 끄지 않고 검증한 결과다 (SSL_CERT_FILE=/etc/ardp/certs/vessl-ai.pem)
```

### 6.3 Job 하나 끝까지

센서가 꺼져 있으면 켠다 (Dagster `:3070` → Automation, 또는):

```bash
for s in activate_jobs_sensor connector_main_sensor extractor_main_sensor governance_policy_snapshot_sensor \
         domain_context_semantic_analysis_sensor domain_context_relation_analysis_sensor \
         packager_bundling_sensor packager_publishing_sensor asset_events_sensor; do
  python3 tools/dagsterctl.py sensor on $s
done
```

끝난 Job 하나를 재실행한다 (같은 원천 · 같은 목적지로 새 Job 이 생기고 바로 시작한다):

```bash
curl -s -X POST localhost:3071/jobs/<끝난 job_id>/rerun -H 'content-type: application/json' \
     -d '{"job_name":"domain-context engine 반영 확인"}'
#  {"job_id":N,"status":"RUNNING","file_count":…}
```

진행 보기 (run 마다 마지막 시도만):

```bash
docker compose exec -T postgres psql -U ardp -d ardp <<'SQL'
SELECT c.component_nm || '/' || m.module_nm AS stage, r.status, count(*)
  FROM (SELECT DISTINCT ON (run_id) * FROM ardp.orc_run WHERE job_id = <N> ORDER BY run_id, attempt_seq DESC) r
  JOIN ardp.orc_component_module m USING (module_id) JOIN ardp.orc_component c USING (component_id)
 GROUP BY 1, 2 ORDER BY min(r.created_at), 2;
SQL
```

로컬 Job 36 의 결과 (참고):

| 단계 | 결과 | 걸린 시간 |
|---|---|---|
| 판 스냅샷 | COMPLETED — `gov.json` 용어 3 · 기준 4 · 표현 15 | 1초 |
| 추출 | 4 COMPLETED | |
| 의미 분석 | 4 COMPLETED, `component_version 0.1.4` | 문서당 4~14분 |
| 관계 분석 | 1 COMPLETED, 4 문서 · 6 쌍 판단 | 11초 |
| 봉인 · 발행 | 이어서 진행 | |

### 6.4 gov.json 이 새 형식인지

판 스냅샷의 산출물은 `s3://ardp/job/<N>/7/<run>/gov.json`, 의미 분석 run 폴더(`…/<N>/5/<run>/gov.json`)에 복사된다.

```bash
# filer 로 본다 (경로는 위 진행 보기의 run_id)
curl -s "http://localhost:8888/buckets/ardp/job/<N>/7/" -H 'Accept: application/json' | head -c 400
curl -s "http://localhost:8888/buckets/ardp/job/<N>/7/<snapshot run>/gov.json" | python3 -m json.tool | head -40
```

기대 모양 (요약):

```json
{
  "format": "ardp.governance.policy/1",
  "policy_version": "gov-YYYY-MM-DD.N",
  "counts": {"terms": 3, "rules": 4, "expressions": 15},
  "terms": [
    {"term_id": …, "term_nm": "제안요청서",    "domain_cd": "IND-62010",  "description": "…", "parent_term_id": null},
    {"term_id": …, "term_nm": "인공지능 모델", "domain_cd": "TEC-300802", "description": "…", "parent_term_id": null},
    {"term_id": …, "term_nm": "사업기간",      "domain_cd": "BFN-200102", "description": "…", "parent_term_id": null}
  ],
  "rules": [ {"rule_nm": "제안요청서 사업명 필수", "rule_type": "REQUIRED", "domain_cd": "IND-62010", …}, … ],
  "expressions": [ {"term_nm": "제안요청서", "expression": "RFP", "expression_type": "ABBREVIATION", "domain_cd": "IND-62010", …}, … ]
}
```

이미지가 판을 받아들였는지 — 로그에 아래가 있어야 하고 `GovernanceInvalidError` 가 없어야 한다:

```bash
docker compose logs domain-context | grep -E "Governance policy|GovernanceInvalidError" | tail -3
#  INFO app.services.semantic.governance: Governance policy gov-…: 3 terms, 4 rules, 15 expressions
```

### 6.5 산출물

```
s3://ardp/job/<N>/5/<의미 분석 run>/   enrichment.jsonl · items.jsonl · candidates.json · validation_report.json · lineage.json · semantic_manifest.json · gov.json
s3://ardp/job/<N>/6/<관계 분석 run>/   relations.jsonl · relation_tables.zip · validation_report.json · lineage.json · relation_manifest.json
```

브라우저: `http://10.240.1.10:8888/buckets/ardp/job/<N>/`

---

## 7. 동작 방식 — 왜 이렇게 걸려 있나

### 7.1 요청이 흐르는 길

```
orchestrator-ui (Dagster 센서 30초)
   │ POST /v1/semantic_analysis/execute   (ARDP_DOMAIN_CONTEXT_SEMANTIC_URL)
   │ POST /v1/relation_analysis/execute   (ARDP_DOMAIN_CONTEXT_RELATION_URL)
   ▼
domain-context-adapter :9102   ← 주소만 바꾼다. S3 는 안 건드린다
   │  의미:  input_uri ← output_uri (run UUID 폴더),  documents[].uri ← 파일의 폴더
   │  관계:  documents[].uri ← 파일의 폴더 (의미 분석이 보고한 semantic_manifest.json → 그 폴더)
   ▼
domain-context :8102  (ardp-context-engine 0.1.4, CMD 의 8103 을 compose command 로 8102)
   │  gov.json 을 output_uri 밑에서 읽는다 (오케스트레이터가 보내기 직전에 복사해 둔다)
   │  LLM:   vllm provider → https://vessl.ai:31923/v1  (vessl.ai → ARDP_VESSL_IP, 인증서 infra/certs/vessl-ai.pem)
   │  저장:  STORAGE_* · DATABASE_* → SeaweedFS (LanceDB 파일 s3://ardp/component/domain-context-semantic/lance)
   ▼
POST {callback_url} → orchestrator-api :3071   (콜백은 이미지가 직접 보낸다)
```

### 7.2 이미지와 계약이 어긋나는 곳 (외주에 고쳐 달라고 할 것)

정본은 `backend/ardp-domain-context/docs/README.md`.

| 항목 | 계약 | 이미지 | 지금 |
|---|---|---|---|
| 의미 분석 `input_uri` | extractor 가 보고한 `document.json`(파일) | run UUID 로 끝나는 폴더 (아니면 422) | 어댑터가 바꾼다 |
| 의미 분석 `documents[].uri` | 파일 | 추출 결과가 있는 폴더 | 어댑터가 바꾼다 |
| 관계 분석 `documents[].uri` | 의미 분석이 보고한 `output_uri` | `items.jsonl` 이 있는 폴더 | 어댑터가 바꾼다 |
| 포트 | 8102 | 8103 | compose `command` |
| `/health` 본문 | `{status, component, component_version}` | 봉투 `{code, message, component_version, data}` | 오케스트레이터는 200 · `component_version` 만 본다 — 문제없음 |

외주가 고치면: `.env` 의 두 URL 을 `http://domain-context:8102` 로 바꾸고 `orchestrator-api orchestrator-ui app-api` 를
`--force-recreate`, 어댑터 서비스와 `ARDP_DOMAIN_CONTEXT_ADAPTER_UPSTREAM_URL` 을 지운다.

### 7.3 모델 provider 를 `vllm` 으로 둔 이유

| provider | 구조화 출력 | TLS 검증 끄기 | 이 서버에서 |
|---|---|---|---|
| `ollama` | tool 호출 (`tool_choice=required`) | 있음 | **400** — 서버가 `--tool-call-parser` 없이 떠 있다 (모델 3개 모두) |
| `vllm` | JSON schema (`response_format`) + `chat_template_kwargs.enable_thinking` | 없음 | **정상** — 인증서가 compose 에 이미 넣어 둔 VESSL 인증서와 같아(sha256 `64:60:AA:34:…:59:BB`) 끌 필요가 없다 |

그래서 주소를 IP 가 아니라 `vessl.ai` 로 적는다 (인증서 CN). `ENABLE_THINKING=false` 로 Qwen3 의 사고 과정을 끈다.
`ANALYSIS_TIMEOUT_SECONDS_PER_CHUNK=300` — 이미지 기본 60초에서는 `run_timed_out` 으로 끝났다.

### 7.4 gov.json 이 만들어지는 과정

1. Job 이 시작되면 오케스트레이터가 governance 에 `POST /v1/policy_snapshot/execute` 를 보낸다 (Job 당 1번).
2. governance 가 **지금의 ACTIVE** 용어 · 기준 · 표현을 한 판으로 봉인한다 (`gov_policy_version`, 이름 `gov-YYYY-MM-DD.N`).
   **ACTIVE 기준이 0건이면 봉인하지 않는다** — `policy_not_sealable`. 그때 의미 분석은 판 없이 나간다.
3. 판을 `s3://ardp/job/<N>/7/<run>/gov.json` 에 쓰고 콜백한다.
4. 의미 분석 run 을 보내기 직전에 오케스트레이터가 그 파일을 `…/<N>/5/<run>/gov.json` 으로 서버 쪽 복사한다.
5. 이미지가 `output_uri` 밑의 `gov.json` 을 읽는다. **`terms[].domain_cd` 가 `IND-` · `TEC-` · `BFN-` + 코드가 아니면 판 전체를 거부하고
   run 이 FAILED** (`GovernanceInvalidError`). 그래서 옛 도메인을 내렸다 (`011`).

### 7.5 domain_cd 형식

`{축}-{분류코드}` — 분류코드는 분류표의 코드 그대로(앞자리 0 유지). 이미지는 축 뒤의 코드를 ardp-expert-builder 의 도메인 트리와 같은 코드로 읽는다.

| 축 | 접두사 | 분류표 (원본 `D:\ardp-lite-src-2026-10-18\opendata\`) | 단계 | 코드 예 |
|---|---|---|---|---|
| 산업 | `IND` | `산업분류표_정의_20261012.xlsx` — 한국표준산업분류 제11차 | 대·중·소·세·세세 (2,038) | `IND-A` · `IND-62` · `IND-62010` |
| 기술 | `TEC` | `기술분류표_정의_20261008.xlsx` — 산업기술분류 | 대·중·소 (710) | `TEC-3` · `TEC-3008` · `TEC-300802` |
| 기능 | `BFN` | `기능분류표_정의_20261008.xlsx` — NCS 직무분류 | 대·중·소 (375) | `BFN-20` · `BFN-2001` · `BFN-200102` |

분류표가 바뀌면 (로컬에서) 다시 생성해 커밋한다:

```bash
cd backend/ardp-governance
uv run --no-project --with openpyxl python scripts/build_domain_codes.py \
    --industry  <산업분류표.xlsx> \
    --technology <기술분류표.xlsx> \
    --function  <기능분류표.xlsx>
# → schema/010_domain_classification.sql · src/industry_parents.py 를 함께 다시 쓴다.
# 바뀐 이름 · 설명 · 부모 관계만 UPDATE 된다. 출력 위치 변경은 --out-dir <디렉터리>.
```

### 7.6 샘플 판정 기준 (`012`)

| 용어 | domain_cd | 기준 | 표현 |
|---|---|---|---|
| 제안요청서 | `IND-62010` (컴퓨터 프로그래밍 서비스업) | 사업명 필수 `REQUIRED` | RFP · Request for Proposal · 제안 요청서 · RFP_DOC |
| 인공지능 모델 | `TEC-300802` (SW솔루션) | 유형 `ENUM` `분류\|회귀\|생성\|추천` | AI 모델 · AI Model · AI_MODEL_TYPE · CODE_VALUE 분류/회귀/생성/추천 |
| 사업기간 | `BFN-200102` (정보기술개발) | 형식 `FORMAT` `YYYY.MM.DD ~ YYYY.MM.DD` · 필수 `REQUIRED` | 과업기간 · 수행기간 · Project Period · PRJ_PERIOD |

행은 `source_ref = 'seed:012_sample_terms'` 로 알아본다. `012` 는 «없으면 넣는다»만 해서 화면에서 내리거나 고친 것이
배포마다 되살아나지 않는다. 진짜 용어가 쌓이면 화면에서 이 셋을 INACTIVE 로 내린다.

---

## 8. 알려진 한계 (2026-10-20)

| 무엇 | 상태 | 영향 · 할 일 |
|---|---|---|
| 임베딩 모델 | VESSL ollama `:31449` · 개발서버 ollama `:11434` 둘 다 접속 거부. GPU vLLM 에는 채팅 모델만 있다 | 로컬 Job 36 은 임베딩 없이 의미 · 관계 분석을 통과했다 (지식 DB 가 비어 있어 검색을 안 했다). 지식을 넣고(`POST /v1/imports/…`) 검색이 돌기 시작하면 임베딩이 필요하다 — 임베딩 서버를 정하면 `ARDP_OLLAMA_URL` · `ARDP_OLLAMA_MODEL_EMBEDDING` 을 맞춘다 |
| 도메인 트리 | 이미지의 LanceDB 에 domain 표가 없다 (`The database has no domain table`) | 청크마다 도메인 없이 분석한다. ardp-expert-builder 에서 내보낸 zip 을 `POST /v1/imports/domain` 으로 넣어야 도메인 분류가 돈다 |
| laya (`10.240.1.2:30355`) | 502 | ROUTER 는 laya 대신 같은 vLLM 모델을 쓴다 |
| 이미지 태그 | `latest` | 외주가 올릴 때마다 바뀐다. 고정하려면 `ARDP_DOMAIN_CONTEXT_IMAGE=…:0.1.4` |
| 관계 분석 결과 | Job 36 `relations.jsonl` 0 바이트 (6 쌍 판단, 관계 0) | 샘플 문서 4개가 서로 관련이 적어서일 수 있다 — 실제 문서로 다시 본다 |
| 처리 시간 | 의미 분석 문서당 4~14분 (27B, 사고 과정 끔) | 문서가 많으면 `ARDP_IN_FLIGHT_LIMIT_DOMAIN_CONTEXT_SEMANTIC` 과 이미지의 `ANALYSIS_MAX_CONCURRENT_RUNS`(기본 5)를 같이 본다 |
| 화면의 도메인 선택 | 2개 → 3,123개 | 프론트는 손대지 않았다. 목록이 길면 검색 · 축 필터가 필요할 수 있다 |
| `stub` 서비스 | 아무 URL 도 안 가리킨다 | 지워도 된다 (별도 작업) |

---

## 9. 장애 대응 — 로컬에서 실제로 만난 것

| 증상 | 원인 | 조치 |
|---|---|---|
| 의미 분석 FAILED `GovernanceInvalidError … must be an axis prefix (IND, TEC, BFN) … not 'DEFENSE'` | gov.json 에 옛 도메인 용어가 ACTIVE | `011` 이 돌았는지(§5.2). 옛 도메인 행이 ACTIVE 면 INACTIVE 로 |
| 판 스냅샷 FAILED `policy_not_sealable — ACTIVE 인 rule 이 0건` | 기준이 하나도 없다 | `012` 가 돌았는지. 의미 분석은 판 없이 계속 간다 |
| 의미 분석 FAILED `model_unavailable … Connection error` | 모델 서버에 못 닿는다 (예: `vessl.ai:31449` 닫힘) | §2.1 의 curl. `.env` 의 `ARDP_DOMAIN_CONTEXT_LLM_URL` |
| 의미 분석 FAILED `… tool_choice="required" requires --tool-call-parser` | provider 가 `ollama` | compose 의 `LLM_*_PROVIDER: vllm` 인지 (§4.5) |
| 의미 분석 FAILED `run_timed_out … 60s for each of its chunks` | 이미지 기본 제한 60초 | `ANALYSIS_TIMEOUT_SECONDS_PER_CHUNK: 300` 이 들어갔는지 (§4.5) |
| 이미지에 직접 보낸 요청이 422 `input_uri … must end in a folder named by the run's UUID` | 어댑터를 안 거쳤다 | `.env` 두 URL 이 `domain-context-adapter:9102` 인지 |
| `domain-context` 가 재시작 반복 `Failed to connect to namespace … seaweedfs:8333` | SeaweedFS 가 없다 (이미지는 기동 때 LanceDB 에 붙는다) | `docker compose up -d seaweedfs` 후 `restart domain-context` |
| 화면 Job 목록 «불러오지 못했습니다», 브라우저 `localhost:8000 ERR_CONNECTION_REFUSED` | app-api 가 포트 없이 떴다 (`docker compose ps` PORTS 비어 있음) — 기동 때 8000 을 다른 프로세스가 쥐고 있었다 | 그 프로세스를 끄고 `docker compose up -d --force-recreate --no-deps app-api` |
| run 이 `REQUESTED` 에서 안 움직이고 센서는 «보낼 수 있는 run 이 없다» | Job 이 보류(`ardp.orc_job_hold`)돼 있다. 또는 그 모듈의 `RUNNING` 이 in-flight 상한(`ARDP_IN_FLIGHT_LIMIT_*`)까지 차 있다 | 보류면 화면에서 재개. `SELECT * FROM ardp.orc_job_hold;`. 상한이면 콜백이 와서 `RUNNING` 이 줄 때까지 기다린다 |
| 컨테이너를 다시 만든 직후 그 안에서 돌던 run 이 RUNNING 으로 남음 | 이미지 안의 작업이 같이 죽었다 | 오케스트레이터가 `stale_claim_minutes`(30분) 뒤 회수. 급하면 `POST /jobs/<N>/steps/semantic/retry` |
| 실패한 의미 분석 한 건만 다시 | | `curl -X POST localhost:3071/jobs/<N>/steps/semantic/retry` → `{"reopened":1,…}` |

---

## 10. 되돌리기

### 10.1 서비스만 되돌리기 (DB 는 그대로)

```bash
git checkout <§2 에서 적어 둔 커밋>
cp ~/backup/.env-<시각> .env
docker compose --env-file .env up -d --remove-orphans --build
docker compose --env-file .env up -d --force-recreate orchestrator-api orchestrator-ui app-api
```

옛 의미 분석 이미지는 `gov.json` 의 옛 형식(`COMMON` · `DEFENSE`)을 기대한다 — DB 도 같이 되돌려야 판이 맞는다.

### 10.2 DB 의 governance 만 되돌리기 (옛 도메인 다시 쓰기)

`010` · `012` 가 넣은 행은 남겨 둬도 옛 이미지에는 해가 없지만, ACTIVE 인 새 분류 용어가 판에 실린다. 옛 상태로:

```sql
BEGIN;
SELECT set_config('ardp.actor', 'rollback:domain-context', true);
UPDATE ardp.gov_term            SET status = 'INACTIVE' WHERE source_ref = 'seed:012_sample_terms' AND status = 'ACTIVE';
UPDATE ardp.gov_rule            SET status = 'INACTIVE' WHERE source_ref = 'seed:012_sample_terms' AND status = 'ACTIVE';
UPDATE ardp.gov_term_expression SET status = 'INACTIVE' WHERE source_ref = 'seed:012_sample_terms' AND status = 'ACTIVE';
UPDATE ardp.gov_domain SET is_enabled = true WHERE domain_cd IN ('COMMON', 'DEFENSE');
-- 011 이 내린 행을 다시 올린다 — 누가 내렸는지는 변경 이력에 있다
UPDATE ardp.gov_term t SET status = 'ACTIVE'
  FROM ardp.gov_change_log l
 WHERE l.table_nm = 'gov_term' AND l.row_pk = t.term_id::text
   AND l.changed_by = 'migration:011_retire_legacy_domains' AND l.changed_columns = '{status}';
UPDATE ardp.gov_rule r SET status = 'ACTIVE'
  FROM ardp.gov_change_log l
 WHERE l.table_nm = 'gov_rule' AND l.row_pk = r.rule_id::text
   AND l.changed_by = 'migration:011_retire_legacy_domains' AND l.changed_columns = '{status}';
COMMIT;
```

주의: 새 코드의 `migrate` 는 매번 `011` 을 다시 돌린다 — 위를 되돌린 뒤 새 코드로 governance-migrate 를 돌리면 다시 내려간다.
되돌릴 때는 코드도 함께 되돌린다 (§10.1).

### 10.3 통째로 (덤프)

```bash
docker compose stop orchestrator-ui orchestrator-api governance packager app-api connector
docker compose exec -T postgres pg_restore -U ardp -d ardp --clean --if-exists < ~/backup/ardp-<시각>-before-domain-context.dump
docker compose start orchestrator-ui orchestrator-api governance packager app-api connector
```

덤프 이후에 들어온 Job · 승인은 사라진다.

---

## 11. 체크리스트

- [ ] §2.1 레지스트리 · GPU vLLM 에 닿는다
- [ ] §2.3 DB 덤프 · `.env` 백업
- [ ] §3 코드 받음 (`backend/ardp-domain-context/` · `schema/010~012`)
- [ ] §4 `.env` — 지움 5 · 바꿈 2 · 더함 5. `docker compose config domain-context` 기대값과 같음
- [ ] §5.1 이미지 받음, ID · 생성일 기록
- [ ] §5.2 governance-migrate `010 · 011 · 012 적용`, DB 확인 표와 같음
- [ ] §5.3 옛 컨테이너 3개 없음
- [ ] §5.4 `domain-context` · `domain-context-adapter` healthy
- [ ] §5.5 orchestrator · app-api 재생성, app-api PORTS `8000`
- [ ] §6.1 `/health` 200 (직접 · 어댑터)
- [ ] §6.2 `LLM_*_PROVIDER=vllm`, vLLM 200
- [ ] §6.3 Job 재실행 — 의미 분석 · 관계 분석 COMPLETED
- [ ] §6.4 gov.json `IND-/TEC-/BFN-`, 로그 `Governance policy … 3 terms, 4 rules, 15 expressions`
