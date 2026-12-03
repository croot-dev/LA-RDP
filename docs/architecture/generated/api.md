<!-- 생성물 — 손으로 고치지 않는다. tools/arch_from_code.py 가 라우트 데코레이터에서 다시 쓴다 -->
# HTTP 표면 — 코드가 «지금» 여는 것

라우트 데코레이터(`@app.get` · `@router.post` …)를 센 것이다. 스키마는 컴포넌트의
`/openapi.json` 과 `contracts/` 가 정본이고, 여기는 「무엇이 있나」의 목차다.

## ardp-app-api — 유일한 문 (`/api/v1`)

| 경로 | 뜻 |
|---|---|
| `GET /api/v1/health` | 자기 자신만 말한다 |
| `* /api/v1/data-connector/{rest}` | 중계 → `ardp-connector` (`ARDP_CONNECTOR_URL`) |
| `* /api/v1/governance/{rest}` | 중계 → `ardp-governance` (`ARDP_GOVERNANCE_URL`) |
| `* /api/v1/packager/{rest}` | 중계 → `ardp-packager` (`ARDP_PACKAGER_URL`) |
| `* /api/v1/extractor/{rest}` | 중계 → `ardp-extractor` (`ARDP_EXTRACTOR_URL`) |
| `* /api/v1/domain-context/{rest}` | 중계 → `ardp-domain-context` (`ARDP_DCE_URL`) |
| `* /api/v1/governance-builder/{rest}` | 중계 → `ardp-governance-builder` (`ARDP_GD_URL`) |
| `* /api/v1/jobs/definitions/{rest}` | 중계 → `ardp-handler` (`ARDP_HANDLER_CALLBACK_URL`) |
| `GET /docs` · `/docs/specs/{component}` | Swagger 취합 |

## ardp-handler — `ARDP_HANDLER_CALLBACK_URL` (:3071)

| 메서드 | 경로 |
|---|---|
| `POST` | `/callback/{run_id}` |
| `GET` | `/gd_groups/{gdb_job_id}/jobs` |
| `GET` | `/health` |
| `GET` | `/jobs` |
| `POST` | `/jobs` |
| `DELETE` | `/jobs/{job_id}` |
| `GET` | `/jobs/{job_id}` |
| `POST` | `/jobs/{job_id}/cancel` |
| `GET` | `/jobs/{job_id}/connections` |
| `GET` | `/jobs/{job_id}/details` |
| `GET` | `/jobs/{job_id}/errors` |
| `POST` | `/jobs/{job_id}/holds` |
| `DELETE` | `/jobs/{job_id}/holds/{stage_id}` |
| `GET` | `/jobs/{job_id}/lineage` |
| `GET` | `/jobs/{job_id}/lineage/documents` |
| `GET` | `/jobs/{job_id}/lineage/graph` |
| `GET` | `/jobs/{job_id}/outputs` |
| `PUT` | `/jobs/{job_id}/priority` |
| `POST` | `/jobs/{job_id}/publish` |
| `POST` | `/jobs/{job_id}/rerun` |
| `GET` | `/jobs/{job_id}/runs` |
| `GET` | `/jobs/{job_id}/runs/{run_id}/download` |
| `POST` | `/jobs/{job_id}/start` |
| `POST` | `/jobs/{job_id}/steps/rerun-range` |
| `POST` | `/jobs/{job_id}/steps/{stage_id}/approve` |
| `GET` | `/jobs/{job_id}/steps/{stage_id}/outputs` |
| `GET` | `/jobs/{job_id}/steps/{stage_id}/pipeline` |
| `POST` | `/jobs/{job_id}/steps/{stage_id}/reject` |
| `POST` | `/jobs/{job_id}/steps/{stage_id}/retry` |
| `PUT` | `/jobs/{job_id}/steps/{stage_id}/review` |
| `PUT` | `/jobs/{job_id}/steps/{stage_id}/standby` |
| `GET` | `/jobs/{job_id}/versions` |
| `GET` | `/kpis/components` |
| `GET` | `/kpis/jobs` |
| `GET` | `/kpis/jobs/{job_id}/documents/{doc_id}/timeline` |
| `GET` | `/kpis/jobs/{job_id}/timeline` |
| `GET` | `/kpis/step-timings` |
| `GET` | `/kpis/step-timings/documents` |
| `GET` | `/kpis/step-timings/jobs` |
| `GET` | `/queues` |
| `GET` | `/runs/{run_id}` |
| `POST` | `/runs/{run_id}/cancel` |
| `GET` | `/runs/{run_id}/lineage` |
| `POST` | `/runs/{run_id}/retry` |
| `GET` | `/storage/download` |

## ardp-connector — `ARDP_CONNECTOR_URL` (:8110)

| 메서드 | 경로 |
|---|---|
| `GET` | `/connection-types` |
| `POST` | `/connections/options/{connection_type}/{field_name}` |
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

## ardp-governance — `ARDP_GOVERNANCE_URL` (:8103)

| 메서드 | 경로 |
|---|---|
| `GET` | `/candidates` |
| `POST` | `/candidates` |
| `GET` | `/candidates/{candidate_type}/{subject_id}` |
| `GET` | `/domains` |
| `GET` | `/expression-types` |
| `DELETE` | `/expressions/{expression_id}` |
| `PATCH` | `/expressions/{expression_id}` |
| `POST` | `/expressions/{expression_id}/status` |
| `GET` | `/gd_groups/upload_rules` |
| `DELETE` | `/gd_groups/{group_id}` |
| `GET` | `/gd_groups/{group_id}` |
| `POST` | `/gd_groups/{group_id}/cancel` |
| `GET` | `/gd_groups/{group_id}/files` |
| `POST` | `/gd_groups/{group_id}/files` |
| `POST` | `/gd_groups/{group_id}/rebuild` |
| `GET` | `/gd_groups/{group_id}/report` |
| `POST` | `/gd_groups/{group_id}/start` |
| `GET` | `/gd_groups/{group_id}/tables/{name}` |
| `GET` | `/gd_tables/{name}` |
| `GET` | `/health` |
| `GET` | `/origins` |
| `GET` | `/relations` |
| `GET` | `/rule-policies` |
| `GET` | `/rule-types` |
| `GET` | `/rules` |
| `DELETE` | `/rules/{rule_id}` |
| `GET` | `/rules/{rule_id}` |
| `GET` | `/rules/{rule_id}/evidences` |
| `GET` | `/rules/{rule_id}/history` |
| `POST` | `/rules/{rule_id}/status` |
| `GET` | `/terms` |
| `POST` | `/terms` |
| `DELETE` | `/terms/{term_id}` |
| `GET` | `/terms/{term_id}` |
| `PATCH` | `/terms/{term_id}` |
| `POST` | `/terms/{term_id}/expressions` |
| `GET` | `/terms/{term_id}/history` |
| `POST` | `/terms/{term_id}/status` |
| `POST` | `/v1/{MODULE}/execute` |

## ardp-packager — `ARDP_PACKAGER_URL` (:8104)

| 메서드 | 경로 |
|---|---|
| `POST` | `/bundling/execute` |
| `GET` | `/health` |
| `POST` | `/publishing/execute` |

