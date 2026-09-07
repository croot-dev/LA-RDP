<!-- 생성물 — 손으로 고치지 않는다. tools/arch_from_code.py 가 라우트 데코레이터에서 다시 쓴다 -->
# HTTP 표면 — 코드가 «지금» 여는 것

라우트 데코레이터(`@app.get` · `@router.post` …)를 센 것이다. 스키마는 컴포넌트의
`/openapi.json` 과 `contracts/` 가 정본이고, 여기는 「무엇이 있나」의 목차다.

## ardp-app-api — 유일한 문 (`/api/v1`)

| 경로 | 뜻 |
|---|---|
| `GET /api/v1/health` | 자기 자신만 말한다 |
| `* /api/v1/data-connector/{rest}` | 중계 → `ardp-connector` (`ARDP_CONNECTOR_URL`) |
| `* /api/v1/governance/{rest}` | 중계 502 — 표면 없음 |
| `* /api/v1/packager/{rest}` | 중계 502 — 표면 없음 |
| `* /api/v1/jobs/definitions/{rest}` | 중계 → `ardp-app-orchestrator` (`ARDP_ORCHESTRATOR_CALLBACK_URL`) |
| `GET /docs` · `/docs/specs/{component}` | Swagger 취합 |

## ardp-app-orchestrator — `ARDP_ORCHESTRATOR_CALLBACK_URL` (:3071)

| 메서드 | 경로 |
|---|---|
| `POST` | `/callback/{run_id}` |
| `GET` | `/health` |
| `POST` | `/jobs` |
| `GET` | `/jobs/{job_id}` |
| `GET` | `/jobs/{job_id}/lineage` |
| `GET` | `/jobs/{job_id}/runs` |
| `POST` | `/jobs/{job_id}/start` |
| `GET` | `/runs/{run_id}` |
| `GET` | `/runs/{run_id}/lineage` |

## ardp-connector — `ARDP_CONNECTOR_URL` (:8110)

| 메서드 | 경로 |
|---|---|
| `GET` | `/connection-types` |
| `POST` | `/connections/test` |
| `DELETE` | `/connections/{connection_id}` |
| `GET` | `/connections/{connection_id}` |
| `PATCH` | `/connections/{connection_id}` |
| `POST` | `/connections/{connection_id}/test` |
| `GET` | `/health` |
| `POST` | `/main/execute` |
| `GET` | `/ready` |
| `DELETE` | `/scans/{scan_id}` |
| `GET` | `/scans/{scan_id}` |
| `POST` | `/scans/{scan_id}/cancel` |
| `GET` | `/scans/{scan_id}/items` |
| `PATCH` | `/scans/{scan_id}/items` |
| `POST` | `/scans/{scan_id}/rerun` |

## ardp-extractor — `ARDP_EXTRACTOR_URL` (:8101)

| 메서드 | 경로 |
|---|---|
| `GET` | `/health` |
| `POST` | `/{run}/execute` |

## 스키마 정본

- `contracts/components/connector.openapi.json`
- `contracts/openapi.json`

