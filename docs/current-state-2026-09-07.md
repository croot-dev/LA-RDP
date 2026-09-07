# 현재 상태 — 떠 있는 것의 API · 기능 · 역할 (2026-09-07)

> **임시 문서다.** 개발서버(10.240.1.10)에서 실제로 응답한 것을 그대로 적었다.
> 구조 설명은 [`architecture.md`](architecture.md) 에 있고, 여기는 「오늘 무엇이 열려 있나」다.
> 확인이 끝나면 지우거나 컴포넌트 `docs/` 로 흩어 넣는다.
>
> 수집 방법 — 각 서비스의 `/openapi.json`, Dagster GraphQL, `psql`, `docker compose ps`.
> 안 떠 있는 컴포넌트는 코드에서 읽었고 그렇게 표시했다.

---

## 0. 한눈에

| 컴포넌트 | 역할 | 주소 (개발서버) | 오늘 | 버전 |
|---|---|---|---|---|
| portal | 화면. BFF 없음 | :3000 | 떠 있음 (healthy) | — |
| ardp-app-api | 유일한 문. 중계 · CORS · Swagger 취합 | :8000 `/api/v1` | 떠 있음 (healthy) | 1 |
| ardp-connector | 커넥션 · 스캔 · 수집(main) | :8110 | 떠 있음 (healthy) | 0.1.0 |
| ardp-app-orchestrator (api) | 콜백 수신 · Job REST | :3071 | 떠 있음 (healthy) | 0.1.0 |
| ardp-app-orchestrator (ui) | Dagster — 센서 · 잡 · 스윕 | :3070 | 떠 있음. **센서 전부 STOPPED** | dagster 1.13.17 |
| ardp-governance | 판정 · 정책 | (:8103 예정) | **안 떠 있음.** 표 14개만 생성 | 0.1.0 |
| ardp-packager | 팩 봉인 | (:8104 예정) | **안 떠 있음.** 라이브러리 | 0.1.0 |
| ardp-extractor | 파싱 · 청크 (외주) | (:8101 예정) | **안 떠 있음** | — |
| ardp-domain-agent | 의미 · 관계 (외주) | (:8102 예정) | 없음 | — |
| PostgreSQL | `ardp` · `dagster` | :5500 (호스트) / `postgres:5432` (compose) | 떠 있음 | 16 |
| SeaweedFS | S3 `ardp` 버킷 | :8333 S3 · :8888 filer | 떠 있음 | 3.68 |
| FTP | 테스트 원천 | :2121 | 떠 있음 | pure-ftpd |

기동 파일 — 앱은 루트 `docker-compose.yml`(7 서비스), 인프라는 `~/ardp/infra/docker-compose.yml`.
둘 다 프로젝트 이름 `ardp-dev`.

---

## 1. portal (:3000)

**역할** — 화면만. 백엔드 호출은 `lib/api/` 에 모으고 주소는 `lib/api/client.ts` 가
`NEXT_PUBLIC_API_HOST` · `NEXT_PUBLIC_API_PORT`(= `.env` 의 `ARDP_API_HOST` · `ARDP_API_PORT`)로
만든다. 브라우저가 부르는 주소라 개발서버 IP 다.

| 화면 | 경로 | 부르는 것 |
|---|---|---|
| 로그인 | `/auth/signin` | (세션 표시만. 인증은 app-api 의 일이고 아직 없다) |
| 커넥션 | `/connections` | `/api/v1/data-connector/connection-types` · `/connections*` · `/scans*` |
| Job 목록 | `/jobs` | **`/api/mock/orchestrator/jobs`** — Next Route Handler 목업 |
| Job 상세 | `/jobs/[job_id]` | **`/api/mock/orchestrator/jobs/{id}/details` · `/outputs` · `/inactive`** — 목업 |
| Job 등록 | `/jobs/new` | `/api/v1/jobs/definitions/*` → 오케스트레이터 `POST /jobs` (실제) |
| 거버넌스 | `/governance` · `/governance/policies` | `/api/v1/governance/*` → **502** (서비스 없음) |
| 디자인 시스템 | `/design-system` | — |

`lib/api/` 모듈 — `client.ts` · `connections.ts` · `scans.ts` · `jobs.ts` · `job-detail.ts` · `job-outputs.ts`.
타입은 `@ardp/api-client` 가 `contracts/openapi.json` 에서 생성한다.

> **어긋남.** `app/api/mock/orchestrator/**/route.ts` 다섯 개가 Next 서버에 살아 있다.
> CLAUDE.md 4장 「BFF 없음 · Route Handlers 제거」와 맞지 않는다. Job 목록 · 상세가 실제
> `orchestrator-api` 의 `GET /jobs/{id}` · `/runs` 로 옮겨 가면 지울 수 있다.

---

## 2. ardp-app-api (:8000)

**역할** — 프론트가 아는 유일한 주소. 라우팅표 · CORS · Swagger 취합. 도메인 로직 없음.

| 경로 | 무엇 |
|---|---|
| `GET /api/v1/health` | `{"status":"ok","component":"app-api","observability":false}` |
| `GET /` → `/docs` | Swagger UI. 드롭다운으로 App API · 각 컴포넌트 스키마 선택 |
| `GET /docs/specs/app-api` | 자기 스키마 |
| `GET /docs/specs/{component}` | 컴포넌트의 `/openapi.json` 을 가져와 보여 준다 (타임아웃 1.5초 · 캐시 60초) |
| `* /api/v1/data-connector/{rest}` | → `http://connector:8110/{rest}` |
| `* /api/v1/jobs/definitions/{rest}` | → `http://orchestrator-api:3071/{rest}` |
| `* /api/v1/governance/{rest}` | → `http://10.240.1.10:8103/{rest}` — 지금 502 |
| `* /api/v1/packager/{rest}` | → `http://10.240.1.10:8104/{rest}` — 지금 502 |

`*` = GET · POST · PUT · PATCH · DELETE. 중계 라우트는 OpenAPI 에서 숨긴다.
CORS 허용 origin 은 `ARDP_WEB_ORIGIN` (`http://10.240.1.10:3000` · `localhost:3000` · `127.0.0.1:3000`).

**설정 키** — `ARDP_{CONNECTOR,GOVERNANCE,PACKAGER}_URL/PREFIX` · `ARDP_ORCHESTRATOR_CALLBACK_URL` ·
`ARDP_ORCHESTRATOR_PREFIX` · `ARDP_OUTSOURCED_TIMEOUT_S` · `ARDP_COMPONENT_SPEC_TIMEOUT_S` ·
`ARDP_COMPONENT_SPEC_CACHE_TTL_S` · `ARDP_WEB_ORIGIN`.

**기동** — `build/Dockerfile.api` · `uvicorn src.main:app --reload --reload-dir backend/ardp-app-api/src`.

---

## 3. ardp-connector (:8110)

**역할** — 데이터 원천에 접속해 **무엇이 있는지 목록을 만들고**(스캔), 오케스트레이터가
시키면 **고른 것을 옮긴다**(수집). 워크스페이스 밖. 자기 락 · 자기 Dockerfile.

### API (openapi.json 그대로)

| 메서드 | 경로 | 요약 | 누가 |
|---|---|---|---|
| GET | `/health` | 헬스 체크 → `{"status":"ok","component":"ardp-connector","component_version":"0.1.0","runs":["main"]}` | 오케스트레이터 |
| GET | `/ready` | 준비 상태 (DB 닿나) | 배포 |
| GET | `/connection-types` | 커넥션 유형 목록 — 등록 폼의 입력칸 | 화면 |
| POST | `/connections/test` | 저장 «전» 접속 테스트. **실패해도 200**, `connected` 로 판단 | 화면 |
| POST | `/connections` | 커넥션 등록 | 화면 |
| GET | `/connections` | 목록 | 화면 |
| GET | `/connections/{connection_id}` | 단건 | 화면 |
| PATCH | `/connections/{connection_id}` | 수정 | 화면 |
| DELETE | `/connections/{connection_id}` | 삭제 | 화면 |
| POST | `/connections/{connection_id}/test` | 저장된 커넥션 테스트 | 화면 |
| POST | `/scans` | 스캔 요청. 즉시 응답, 목록 수집은 백그라운드 | 화면 |
| GET | `/scans` | 스캔 목록 | 화면 |
| GET | `/scans/{scan_id}` | 단건 — `status` · `error` 로 실패를 본다 | 화면 |
| DELETE | `/scans/{scan_id}` | 삭제 | 화면 |
| POST | `/scans/{scan_id}/cancel` | 취소 | 화면 |
| POST | `/scans/{scan_id}/rerun` | 재실행 | 화면 |
| GET | `/scans/{scan_id}/items` | 항목 목록 | 화면 |
| PATCH | `/scans/{scan_id}/items` | 항목 선택 변경 (`is_selected`) | 화면 |
| POST | `/main/execute` | **수집 요청 접수** — 항목 1건을 원천에서 읽어 스토리지에 놓고 `callback_url` 로 1번 알린다. 202 | 오케스트레이터 |

- 오류 형식 RFC 9457 (`type` · `title` · `status` · `detail` · `code`). 루트 `/` 는 404.
- 스토리지 설정(`ARDP_S3_*`)이 비면 `/main/execute` 만 503.
- `deliver` 모듈은 **안 연다** (`runs: ["main"]`). 오케스트레이터 표 5단계가 여기서 막힌다.

### 표 (`con_`)

| 표 | 컬럼 요지 |
|---|---|
| `con_connections` | connection_id · name · connection_type · config(jsonb) · secret · status · last_tested_at · last_latency_ms · last_error |
| `con_scans` | scan_id · connection_id · source_path · status · item_count · total_bytes · unknown_size_count · error · started/finished_at |
| `con_scan_items` | item_id · scan_id · source_path · name · item_type · size_bytes · modified_at · is_archive · is_selected |
| `con_collect_runs` | run_id(uuid) · job_connection_id · source_path · output_prefix · output_uri · callback_url · status · retry_count · claimed_at/by · size_bytes · source_hash · error_code · reported_at |
| `con_migrations` | 001_init · 002_collect_runs · 003_prefix_con (오늘 적용) |

**CLI** — `python -m src {migrate|doctor|demo|serve}`.
**설정** — 접두사 `CONNECTOR_` (풀 · 포트 · 스캔/수집 한계 등 26개). 공용은 `ARDP_PG_DSN` · `ARDP_S3_*` alias.

---

## 4. ardp-app-orchestrator

### 4.1 orchestrator-api (:3071) — 콜백 수신 + Job REST

**역할** — 컨테이너가 «끝났다»고 알리는 문이자, 화면이 Job 을 등록 · 시작 · 조회하는 REST.
엔진(dagster)을 모르는 별도 프로세스다.

| 메서드 | 경로 | 무엇 |
|---|---|---|
| GET | `/health` | `{"status":"ok","component":"ardp-app-orchestrator","component_version":"0.1.0"}` — 자기만 말한다 |
| POST | `/callback/{run_id}?t={token}` | `{status: COMPLETED\|FAILED, status_msg, output_uri, component_version}`. RUNNING→COMPLETED/FAILED, 같은 트랜잭션에서 다음 단계 run 생성, 끝이면 Job DONE. 중복 콜백은 0행 + 200 |
| POST | `/jobs` → 201 | `{job_name, scan_ids, parameters, destination…}` (`OR-IF-003`). Job `DRAFT` · 접속 정보 사본(`orc_job_connection`) · 1단계 run 을 `REGISTERED` 로. `scan_ids` 는 connector 에 HTTP 로 확인. 카탈로그에 1단계가 없으면 503 |
| POST | `/jobs/{job_id}/start` | `DRAFT → RUNNING`. `REGISTERED → REQUESTED` 는 센서가 한다 |
| GET | `/jobs/{job_id}` | Job 1건 + **5단계 진행**(단계별 total/completed/failed, run 이 없으면 `PENDING`). 저장하지 않고 만든다 |
| GET | `/jobs/{job_id}/runs` | run 목록 |
| GET | `/runs/{run_id}` | run 1건 + 시도 이력 (`attempt_seq` 행) |

화면에서는 `/api/v1/jobs/definitions/…` 로 닿는다. 예: `GET /api/v1/jobs/definitions/jobs/1` 이 지금 200.

### 4.2 orchestrator-ui (:3070) — Dagster

| 잡 | 센서 / 스케줄 | 오늘 |
|---|---|---|
| `activate_jobs` | `activate_jobs_sensor` | STOPPED |
| `dispatch_connector_main` | `connector_main_sensor` | STOPPED |
| `dispatch_extractor_main` | `extractor_main_sensor` | STOPPED |
| `dispatch_domain_agent_main` | `domain_agent_main_sensor` | STOPPED |
| `dispatch_packager_main` | `packager_main_sensor` | STOPPED |
| `dispatch_connector_deliver` | `connector_deliver_sensor` | STOPPED |
| `sweep_runs` | `sweep_schedule` (10분) | STOPPED |

코드 로케이션 `src.definitions` LOADED. 인스턴스 — Postgres 저장소(`dagster` DB) · 동시 런 2 ·
`DefaultRunLauncher`. **센서를 켜기 전에는 Job 을 `start` 해도 움직이지 않는다.**

### 4.3 카탈로그 (`orc_component` · `orc_component_module`) — DB 에 실제로 있는 값

| component_nm | owner | 모듈 | parameters |
|---|---|---|---|
| ardp-app-api | ours | — | |
| ardp-app-orchestrator | ours | — | |
| ardp-connector (0.1.0) | ours | `main` | `job_connection_id`(필수) · `overwrite` |
| | | `deliver` | `job_connection_id`(필수) · `remote_path` |
| ardp-extractor | outsourced | `main` | `ocr` · `languages` · `chunk_size` · `chunk_overlap` |
| ardp-domain-agent | outsourced | `main` | `domain_code`(필수) · `governance_uri` |
| ardp-governance | ours | `main` | `reference_id` |
| ardp-packager | ours | `main` | `pack_format` |

`orc_run_type` — `1-file` · `n-file` · `api` · `block` · `section`.

### 4.4 표 (`orc_`) 와 오늘의 데이터

| 표 | 컬럼 요지 |
|---|---|
| `orc_component` | component_id · component_nm(UK) · version · owner · description · is_enabled |
| `orc_component_module` | module_id · component_id · module_nm · description · parameters(jsonb) · is_enabled |
| `orc_run_type` | run_type · description |
| `orc_job` | job_id · title · status · status_msg · parameters · status_changed_at |
| `orc_job_connection` | job_connection_id · job_id · role · origin_connection_id · connection_nm · connection_type · config · secret |
| `orc_run` | (run_id, attempt_seq) · job_id · module_id · run_type · job_connection_id · input_uri · output_uri · status · status_msg · requested_at · completed_at |
| `orc_migrations` | 001~006 (006 = `orc_` 접두사) |

| 오늘 | 수 |
|---|---|
| Job | RUNNING 3 · DRAFT 1 |
| run | REQUESTED 31 · COMPLETED 31 · FAILED 15 · REGISTERED 2 |

**CLI** — `python -m src {doctor|demo|status|migrate|seed|serve}`.
**설정** — `ARDP_PG_DSN` · `ARDP_DAGSTER_PG_DSN` · `ARDP_ORCHESTRATOR_CALLBACK_URL/PORT` · `ARDP_CALLBACK_SECRET` ·
`ARDP_<컴포넌트>_URL` · `ARDP_IN_FLIGHT_LIMIT[_<컴포넌트>]` · `ARDP_MAX_ATTEMPT_COUNT` ·
`ARDP_STALE_CLAIM_MINUTES` · `ARDP_EXECUTE_TIMEOUT_MINUTES`.

**doctor 가 오늘 말하는 것** — 정의 로드 ok · Postgres ok · 콜백 주소 ok ·
connector/main ok · connector/deliver 안 연다 · extractor/domain-agent/packager 안 닿는다 ·
「없는 테이블: component, …」(doctor 의 표 목록이 옛 이름 — 코드 부채, 실동작 무관).

---

## 5. ardp-governance — 안 떠 있음

**역할** — 판정 + 근거 + `policy_version`. 넷(connector · extractor · domain-agent · packager)이
판정을 받고, domain-agent 가 후보 규칙을 제안하고, 사람이 화면에서 승인한다.

**오늘** — 라이브러리. HTTP 표면 없음. `ARDP_GOVERNANCE_URL=http://10.240.1.10:8103` 에 아무것도 없어
app-api 중계는 502.

| 있는 것 | |
|---|---|
| 코드 | `BundleGovernance`(판정) · `PolicyBundle` · `GovernanceRequest` · `Decision` · `Verdict` |
| CLI | `python -m src {doctor|demo|migrate|seed|release}` |
| 표 | `ardp.gov_*` 14개 — **2026-09-07 개발서버에 생성.** domain · term · term_expression · rule · rule_type · rule_policy · policy_version · policy_rule · policy_expression · expression_type · origin · ref_type · evidence · change_log |
| 마이그레이션 | 기록 표 없음. 001~008 을 매번 전부. 재실행 안전 (빈 DB 에서 2회 확인) |
| 찌꺼기 | 옛 `governance.*` 스키마 14표 (domain 2 · change_log 2 외 비어 있음) |

**다음** — `serve`(:8103) 를 만들거나 compose 에 넣기. `seed` 로 세 화면의 표본 행.

---

## 6. ardp-packager — 안 떠 있음

**역할** — 팩 봉인. 산출물을 `bundle.tar.gz` 로 묶어 스토리지에 놓는다. 배포는 connector 의 `deliver` 가.

**오늘** — 라이브러리 (`BundlePackager` · `PackedArtifact` · Provenance/Semantic/Governance/Lineage/Execution 레코드).
CLI `doctor` · `demo`. HTTP 표면 없음. DB 표 없음. `.env` 는 `:8104`.

---

## 7. ardp-extractor · ardp-domain-agent — 외주

| | extractor | domain-agent |
|---|---|---|
| 코드 | `backend/ardp-extractor` (벤더링, 자기 락 · Dockerfile) | 없음 |
| 표면 (코드 기준) | `GET /health` · `POST /{run}/execute` | 계약만 (`interface.md`) |
| 개발서버 | `:8101` 닿지 않음 | — |
| 카탈로그 parameters | `ocr` · `languages` · `chunk_size` · `chunk_overlap` | `domain_code` · `governance_uri` |

---

## 8. 인프라

| | 주소 | 비고 |
|---|---|---|
| PostgreSQL 16 | compose 안 `postgres:5432` · 호스트 `127.0.0.1:5500` | DB `ardp`(스키마 `ardp` — `orc_` 7 · `con_` 5 · `gov_` 14; 옛 `governance` · `ardp_bak` 스키마 잔존) · DB `dagster` |
| SeaweedFS 3.68 | S3 `:8333` · filer `:8888` · master `:9333` | 버킷 `ardp`. 자격증명은 `.env` 의 `ARDP_S3_*` |
| FTP (pure-ftpd) | `:2121` · PASV 30000-30009 | 테스트 원천. `~/ardp/data/ftp` |
| 통합 테스트 Postgres | `:55434` (orchestrator) · `:55433` (connector, 지금 안 떠 있음) | 컴포넌트별 `docker-compose.yml` |

---

## 9. 오늘 확인된 어긋남 (한 줄씩)

1. 포털 Job 목록 · 상세가 Next 목업(`/api/mock/…`)을 부른다 — BFF 없음 규칙 위반.
2. 거버넌스 · 패키저에 HTTP 표면이 없다. 화면과 컴포넌트가 판정을 받을 곳이 없다.
3. Dagster 센서 · 스케줄이 전부 STOPPED. 켜기 전엔 아무것도 흐르지 않는다.
4. connector 가 `deliver` 를 안 연다. 5단계 표의 마지막이 비어 있다.
5. extractor 가 개발서버에 안 떠 있다. 2단계에서 멈춘다.
6. 오케스트레이터 `doctor` 의 표 목록이 옛 이름이다.
7. 아키텍처 검사 test_02 가 main 에서 빨강 (connector 키가 루트 `.env.example` 에 없음).
8. `build/Dockerfile.orchestrator` ENTRYPOINT — `uv run` 이면 `src` 가 app-api 로 풀린다. 직접 실행 vs `uv run --no-sync` 미정.
9. import 이름 `src` 넷 — 루트 `.venv` 에서 하나만 보인다.
10. 앱 compose 와 인프라 compose 가 프로젝트 이름을 공유 — `--remove-orphans` 금지.
11. 옛 스키마 `governance.*` · `ardp_bak.*` 와 미사용 볼륨 `ardp-dev_ardp-postgres` · `ardp-dev_connector-postgres` 잔존.
12. `deploy/chart/` 없음. `Dockerfile.engine` · `make images` 는 죽은 CLI 를 가리킨다.
13. connector 포트가 문서(`:8100`)와 실제(`:8110`)로 갈린다.
