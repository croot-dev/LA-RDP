# Job 상세 화면 API — 설계

작성 2026-09-08 · 대상 `ardp-app-orchestrator` · 화면 `frontend/apps/portal/app/(ui)/(sidebar)/jobs/[job_id]`

---

## 1. 무엇을 만드나

Job 상세 화면의 세 판이 지금 mock 을 본다. 그 셋에 실제 API 를 붙인다.

| 화면 판 | 엔드포인트 |
|---|---|
| 수집 Pipeline 상태 | `GET /jobs/{job_id}/steps/{stage_id}/pipeline` |
| Connections | `GET /jobs/{job_id}/connections` |
| STEP 산출물 | `GET /jobs/{job_id}/steps/{stage_id}/outputs` |

셋 다 오케스트레이터가 낸다. `ardp-app-api` 는 중계만 한다 (규칙 6).

**`ardp-connector` 는 안 건드린다.** 코드도 DDL 도 계약도 그대로다. 세 API 는 오케스트레이터가
자기 DB(`orc_*`)만 읽고 형제를 HTTP 로 부르지 않는다.

**범위 밖** — 헤더의 `Run #12` 회차와 `reviewCount` 는 정의가 없다. 화면에서 내린다.

---

## 2. 결정과 근거

### 2.1 단계의 신원은 `stage_id` 다. `cell_id` 는 없앤다

지금 오케스트레이터는 단계를 **세 가지 방식**으로 말한다.

| 자리 | 만드는 곳 | 항목 | 개수 |
|---|---|---|---|
| `GET /jobs` → `items[].stages[]` | `_brief` (`api.py:610`) | `{id: cell_id, status, failed}` | 5 |
| `GET /jobs/{id}/details` → `stages[]` | `job_progress` (`transitions.py:945`) | `{id: cell_id, status, percent, counts}` | 5 |
| `GET /jobs/{id}` → `pipeline[]` | `_progress` (`api.py:546`) | `{sequence_no, component_nm, module_nm, run_type, …}` | 6 |

세 번째는 `id` 가 없고 6행이다. 「실행 단계 여섯」과 「화면 칸 다섯」이 이미 갈라져 있는데
이름이 안 붙어 있다.

**두 개념에 이름을 준다.**

- **실행 단계 (6)** — 신원은 `(component_nm, module_nm)`. `orc_component_module` 한 행.
  `GET /jobs/{id}` 의 `pipeline` 이 이것이고 **안 건드린다.**
- **화면 칸 (5)** — 신원은 `stage_id`. `GET /jobs` 와 `/details` 의 `stages` 가 이것.

`stages[]` 항목의 키는 **`id` 그대로 둔다.** 그 배열의 항목이 이미 단계라 `stage.stage_id` 는
같은 말을 두 번 하는 것이고, 프론트(`JobStageSummary.id: StageId`)가 이미 그 이름을 쓴다.
`stage_id` 라는 이름은 **새 엔드포인트의 최상위에서만** 쓴다 — 거기선 `job_id` 옆이라
`id` 만으로는 무엇의 id 인지 모호하다.

`cell_id` 는 그 둘을 한 문자열에 섞으려던 값이고, 그래서 다섯 중 하나가 **DB 에 없는 짝**이다.

| `cell_id` | `WHERE component_nm=… AND module_nm=…` |
|---|---|
| `ardp-connector_main` | 1행 |
| `ardp-extractor_main` | 1행 |
| `ardp-domain-agent_semantic_analysis` | 1행 |
| `ardp-domain-agent_relation_extraction` | 1행 |
| `ardp-packager_package` | **0행** |

`package` 라는 모듈은 없다. 실재는 `bundling` 과 `publishing` 둘이고, `cell_id_of()`
(`table.py:135`)가 `_SHARED_STAGE_IDS` 에 걸릴 때 꼬리를 `module_nm` 이 아니라 `stage_id` 로
바꿔 끼우기 때문이다. **DB 짝처럼 생겼는데 조인하면 0행이 나온다** — 하필 봉인·발행 둘을
감추는 칸이라 확인이 제일 필요한 자리다.

`stage_id` 는 DB 에 없다는 것이 값만 봐도 드러난다. 있는 척하는 쪽이 더 위험하다.

### 2.2 `cell_id` 를 없앤 자리에 아무것도 더하지 않는다

`cell_id` 를 없애면 응답의 `id` 에서 컴포넌트·모듈 이름이 사라진다. 그 자리를 메우려고
두 안을 검토했다가 **둘 다 접었다.**

- `stages[]` 항목마다 `modules[]` 를 단다 → 그 매핑은 Job 마다 다른 값이 아니다.
  `ingest` 는 언제나 `ardp-connector/main` 이다. 목록에까지 실으면 한 쪽 20행 × 5칸에
  같은 정적 매핑이 100번 나간다
- `GET /jobs/{id}` 의 `pipeline[]` 에 `stage_id` 를 한 필드 단다 → 읽는 코드가 없다.
  「나중에 추적할 때 편하다」는 근거가 아니다 (001 규칙 ②)

**`stage_id` ↔ 모듈 짝의 표는 이미 두 곳에 있다** — `docs/design/0002:36` 과
`stages/table.py` 의 `PIPELINE`. 세 번째로 API 에 낼 이유는 그것을 읽는 코드가 생기는 날
같이 만든다.

그래서 **기존 응답은 `id` 의 «값»만 바뀐다. 새 필드는 하나도 없다.**

### 2.3 `stage_id` 값은 `ingest` 를 유지한다

`ingest` · `extract` · `semantic` · `relation` · `package`.

이 저장소의 단계 어휘로 이미 정착해 있다 — `table.py:78` · `lib/api/jobs.ts:15` 의
`STAGE_IDS` · `job-view.ts:21` 의 `STAGE_LABEL` · `docs/design/0002:36` 의 표 · 프론트 테스트 18곳.

커넥터가 자기 일을 `collect` 로 부르는 것(`ardp.con_collect_runs` · `services/collect.py`)과
어긋나지만, 그 낱말은 커넥터 **안**의 이름이다. 바꾸는 값(약 25곳)에 비해 사는 것이 적다.

대신 화면 쪽을 `ingest` 로 맞춘다 — `resources/resources.tsx` 의 `case "collect":` 한 줄.

### 2.4 라벨은 서버가 내지 않는다

`job-view.ts:21` 에 이미 `STAGE_LABEL` 이 있고 화면 다섯 곳이 쓴다. 서버가 `label` 을
같이 내면 표가 두 곳이 된다. **서버는 `stage_id` 와 상태 enum 만 내고, 사람이 읽는 문구는
프론트가 붙인다.** 새 API 셋도 같다.

### 2.5 `stage_id` 를 DB 컬럼으로 올리는 것은 미룬다

`orc_component_module.stage_id` 를 더하면 `ingest` 가 psql 에서 바로 조인되고 `GROUP BY` 도
진짜 DB 그룹이 된다. **다만 API 가 똑같다** — `stage_id: "ingest"` 는 그대로고 바뀌는 것은
그 값이 코드 상수인가 컬럼인가뿐이다. 나중에 승격해도 계약도 프론트도 안 건드린다.

지금 하면 DDL 하나와 배포 순서가 붙는데, `008` 주석이 말하듯 코드 표와 DB 가 갈리면
첫 콜백이 죽는 자리다. 그 위험을 지금 살 이유가 없다.

**이번 설계에 DDL 변경은 없다.**

---

## 3. 엔드포인트

`stage_id` 검증은 `SCREEN_STAGES`(`table.py:112`)로 한다. 목록에 없으면 404.

### 3.1 `GET /jobs/{job_id}/steps/{stage_id}/pipeline`

```jsonc
{
  "job_id": 12,
  "stage_id": "ingest",
  "status": "FAILED",
  "percent": 100,
  "counts": { "total": 150, "registered": 0, "requested": 0, "running": 0,
              "completed": 128, "failed": 2, "aborted": 20 }
}
```

**`/details` 의 `stages[]` 한 칸 그대로다.** `job_id` 와 `stage_id` 만 앞에 붙는다.

- **모양을 새로 만들지 않는다.** `counts` 객체는 `/details` 가 이미 쓰는 것이고, 같은 여섯 수를
  배열로 다시 내면 화면 한 곳이 같은 값을 두 방식으로 읽는다. 순서는 라벨 표를 가진
  프론트가 이미 안다 (2.4)
- `status` 어휘는 `FAILED | DONE | RUNNING | DRAFT` 다 (`transitions.py:905-911`).
  `orc_run.status` 어휘가 아니라 퍼센트에서 파생시킨 값이다 —
  `PENDING` 은 `GET /jobs/{id}` 의 `pipeline` 쪽 값이고 여기 어휘가 아니다
- `counts.total` 이 `null` 이면 그 단계에 run 이 아직 하나도 없다는 뜻이다 (`rows = 0`).
  0 으로 내면 「돌았는데 하나도 안 됐다」로 읽힌다
- **집계는 `Transitions.job_progress()` 를 재사용한다.** 그 결과에서 한 칸을 골라 내는 것이
  구현의 전부다 — 새 SQL 을 쓰면 규칙이 두 벌이 되어 목록 화면과 수가 갈린다

### 3.2 `GET /jobs/{job_id}/connections`

**단계 범위가 아니라 Job 범위다.** 커넥션은 Job 에 딸린 것이고, 다른 단계에서 부르면 늘
빈 배열이 나올 경로를 만들 이유가 없다.

```jsonc
{
  "job_id": 12,
  "items": [
    { "job_connection_id": 31,
      "connection_nm": "상담 NAS",
      "connection_type": "ftp",
      "config": { "host": "nas.company.internal", "port": 21, "base_path": "/ardp" },
      "total": 72, "completed": 70, "failed": 2, "aborted": 0 }
  ]
}
```

- `orc_job_connection` 의 `role = 'source'` 만. 목적지는 이 카드가 아니다.
- 수치는 1단계 run 을 `job_connection_id` 로 GROUP BY 한다. 최신 시도 기준 (`_LATEST` 재사용).
- `connection_type` 은 원값이다. 배지 색은 `connection-ui.ts` 의 `badgeOf()` 가 안다.
- **`config` 를 그대로 낸다. `secret` 은 안 낸다.** 비밀번호는 `config` 가 아니라 별개
  컬럼(`003:45`)이라 빼면 그만이다. `target` 같은 표시용 한 줄을 서버가 조립하면
  `if connection_type == "ftp"` 분기가 생기는데, `003:44` 가 「모양은 유형이 정하고 우리는
  해석하지 않는다」고 못 박아 뒀다 — 유형별 분기는 커넥터 `drivers/` 안에서 끝난다.
  화면은 이미 커넥터의 `config_schema` 로 폼을 만들고 있다 (`lib/api/connections.ts:27`).
- 「제외」는 내지 않는다 — 커넥터의 스캔 선택 정보라 오케스트레이터가 모른다.
  화면의 `{connections.length + 1} Sources` 하드코딩도 같이 지운다.
- **「대상」 숫자가 바뀐다.** 화면은 지금 `대상 86 · 수집 70 · 실패 2 · 제외 14` 인데,
  86은 스캔이 «찾은» 수이고 오케스트레이터가 아는 것은 등록 때 «고른» 72건뿐이다.
  제외한 14건은 `orc_run` 에 행이 없다. 그래서 화면은 `대상 72 · 수집 70 · 실패 2` 가 된다
  (2026-09-08 확인).

### 3.3 `GET /jobs/{job_id}/steps/{stage_id}/outputs?q=&page=1&size=5`

```jsonc
{ "items": [
    { "run_id": "8f1c2d34-5a6b-5c7d-8e9f-0a1b2c3d4e5f", "attempt_seq": 1,
      "name": "2146252.pdf",
      "input_uri":  "/archive/2026/07/2146252.pdf",
      "output_uri": "s3://ardp/job/12/3/8f1c2d34-5a6b-5c7d-8e9f-0a1b2c3d4e5f/2146252.pdf",
      "status": "COMPLETED",
      "size_text": "11 KB",
      "completed_at": "2026-07-28T21:41:58+09:00" } ],
  "total": 128, "page": 1, "size": 5 }
```

- 1행 = run 의 **최신 시도**. 시도 이력은 `GET /runs/{run_id}` 가 이미 낸다.
- **`component_nm` · `module_nm` 은 싣지 않는다.** `stage_id` 로 범위가 이미 정해져 있고,
  화면은 봉인·발행을 구분해 그리지 않는다. 어느 모듈이 냈는지는 `run_id` 로 답한다.
- `status` 는 `orc_run.status` 어휘다 (`COMPLETED | FAILED | ABORTED | …`). 단계의 표시
  상태(3.1)와 낱말이 겹치지만 가리키는 것이 다르다 — 이쪽은 run 한 건이다.
- **`COMPLETED` 인 run 만 낸다** (2026-09-08 결정). 「STEP 산출물」 판은 «만들어진 것»의
  목록이고, 실패·중단 run 은 `output_uri` 가 없어 그 자리에 실을 것이 없다. 실패 건수는
  3.1 의 `counts.failed` 와 3.2 의 커넥션 카드가 이미 낸다 — 세 판이 같은 화면에 있으므로
  놓칠 자리가 없다.
  질의 파라미터로 열지 «않는다» — 화면이 쓸 일이 없는 선택지를 계약에 늘리지 않는다.
  거르는 자리는 **`DISTINCT ON` 뒤**다. 앞에서 거르면 「최신 시도가 완료」가 아니라
  「완료한 시도 중 가장 늦은 것」이 되어, 시도 1이 성공하고 시도 2가 도는 run 이
  완료로 보인다.
- **그래서 `total` 이 3.1 의 `counts.total` 과 다르다.** 저쪽은 그 단계의 «분모»이고
  이쪽은 «실제로 나온 산출물 수»다. 화면 위아래에 다른 수가 나란히 보이는데 맞는 동작이다.
- `input_uri` 는 URI 가 아니라 **원천 «안»의 경로**다 (`seed.py:241`). FTP 는 `/archive/…`,
  PostgreSQL 은 `voc.consult_log`. 어느 서버인지는 `run.job_connection_id` 가 안다.
- `name` 은 `input_uri` 의 마지막 세그먼트다. PostgreSQL 행은 `voc.consult_log` 통째가 된다.
- `size_text` 는 `orc_run.status_msg` 에서 읽은 크기를 사람이 읽는 문구로 바꾼 값이다. 커넥터가
  `json.dumps({"size_bytes":…, "source_hash":…})` 로 채운다 (`services/collect.py:122`). **새로
  요청하는 것이 아니라 이미 온 것을 읽는다.**
- **파싱은 파이썬에서 `try` 로 한다.** SQL 에서 `status_msg::jsonb` 로 캐스팅하면 안 된다 —
  그 칸은 `text` 이고 실패 경로(`transitions.py:592`)가 평문을 넣는다. 게다가 컴포넌트가
  문자열 대신 객체를 보내면 `_as_text`(`protocol.py:131`)가 `repr()` 을 씌워 작은따옴표가 된다.
  캐스팅으로 하면 평문 한 줄이 조회 전체를 500 으로 만든다. 못 읽으면 `null` 이다.

  **가정이 아니라 개발서버에서 확인한 사실이다 (2026-09-08).** `status_msg` 가 있는 run
  154행 중 **54행이 JSON 이 아예 아니다** — 평문 `fake run=main` 이다. 34행에서 `size_bytes`
  를 읽었고, 나머지 120행은 실패 run 의 `{"error_code": …, "error": …}` 라 그 키가 없어
  `null` 이 된다. SQL 캐스팅이었으면 그 54행 때문에 산출물 조회가 통째로 500 이었다.
- `q` 는 `name` 부분일치. 정렬은 `completed_at DESC NULLS LAST, created_at DESC`.

### 3.4 응답 모델을 pydantic 으로 선언한다

지금 오케스트레이터 조회는 전부 `-> Any` 라 `openapi.json` 이 비어 있고, 그래서 프론트가
`Promise<any>` 다. `ardp-app-api` 는 컴포넌트의 스펙을 그대로 중계하므로(`swagger.py`),
**응답 모델을 선언해야 `make codegen` 이 타입을 만든다.**

---

## 4. 바뀌는 기존 응답

| 엔드포인트 | 지금 | 뒤 |
|---|---|---|
| `GET /jobs` → `items[].stages[]` | `{id: "ardp-connector_main", status, failed}` | `{id: "ingest", status, failed}` |
| `GET /jobs/{id}/details` → `stages[]` | `{id: "ardp-connector_main", status, percent, counts}` | `{id: "ingest", status, percent, counts}` |
| `JobProgress.current_stage` | `"ardp-connector_main"` | `"ingest"` |
| `GET /jobs/{id}` → `pipeline[]` | 6행 | **손대지 않음** |

**키도 모양도 안 바뀐다. `id` 의 값만 바뀐다. 새 필드는 없다.**

그래서 프론트의 `JobStageSummary.id: StageId` · `current_stage: StageId` · `STAGE_LABEL` ·
`STAGE_IDS` 는 **전부 이미 맞다.** 고칠 것이 없다.

---

## 5. 변경 목록

### 서버 — DDL 없음

| 파일 | 할 일 |
|---|---|
| `src/stages/table.py` | `cell_id_of`(:125) · `CELL_IDS`(:140) · `_SHARED_STAGE_IDS`(:118) 삭제. `as_arrays()`(:171)에서 `cell_ids` 제거 |
| `src/adapters/transitions.py` | `:818` unnest 에서 `cell_ids` 제거. `:869` · `:885` · `:914` 를 `GROUP BY stage_id` 로. `:945` 의 `"id"` 값이 `stage_id` 가 된다 |
| `src/api.py` | **고칠 것 없음.** `_brief`(:610) 도 `_progress`(:546) 도 그대로다 — 값만 따라 바뀐다 |
| 새 파일 | 엔드포인트 셋 + 응답 모델 |

`transitions.py:861-862` 의 `stage_id = 'package'` · `'relation'` 리터럴은 **안 건드린다.**
계산 규칙이라 값이 SQL 안에 있다. 다만 그 둘을 나중에 개명하면 예외 없이 분모만 틀린다 —
`.superpowers/sdd/2026-09-07-job-list-api/progress.md:15` 의 `R3` 로 이미 기록돼 있다.

### 테스트

- `tests/unit/test_stage_id_maps_the_screen.py` :83 · :94 · :103
- `integration-tests/test_job_list_api.py` :19–23 · :58 · :61 · :201 · :216
- `integration-tests/test_job_progress.py` 상수 다섯(:25–29) 의 **값** ·
  :307 의 키 집합은 `{"id","status","percent","counts"}` 그대로다.
  `s["id"]` 를 읽는 15곳은 키가 그대로라 **상수 다섯만 고치면 따라온다**

### 프론트

- `app/api/mock/orchestrator/**` 다섯 파일 삭제
- `lib/api/jobs.ts` — **고칠 것 없음.** `STAGE_IDS` · `JobStageSummary.id` · `current_stage` 가 이미 맞다
- `lib/api/job-detail.ts` · `job-outputs.ts` — 새 경로로. `any` 를 생성된 타입으로
- `jobs/[job_id]/_components/resources/resources.tsx` — `case "collect"` → `case "ingest"`
- 새 파일 — 실행 상태 enum 의 한국어 표 (`REGISTERED`→「등록」…). `job-view.ts` 옆에 둔다

### 설정

`ARDP_ORCHESTRATOR_PREFIX=/jobs/definitions` 로는 `/api/v1/jobs/definitions/jobs/12/…` 가 된다.
`/orchestrator` 로 바꾼다. `.env` · `.env.example` 한 줄이고, 지금이 제일 싸다.

---

## 6. 배포 순서

**서버를 먼저 올린다.** 지금 화면은 mock 을 보고 있어서 실서버 응답을 읽는 소비자가 없다.
서버 → 프론트 순이면 중간 어느 시점에도 화면이 멀쩡하다. 반대로 프론트를 먼저 전환하면
그 사이 화면이 빈다.

DDL 이 없으므로 마이그레이션 순서를 볼 것이 없다.

---

## 7. 남겨 두는 것

- **`Run #12` 회차** — `orc_job_versions`(009)와 재실행 개념을 정해야 한다. 화면에서 내린다.
- **`reviewCount`** — 거버넌스 소관. 화면에서 내린다.
- **「제외」수치** — 커넥터의 스캔 선택 정보. 필요해지면 Job 등록 시
  `orc_job_connection` 에 스냅샷하는 것이 첫 후보다.
- **산출물의 실제 파일 목록** — `output_uri` 는 디렉터리 프리픽스일 수 있다. 지금은
  run 1건을 산출물 1건으로 본다. 스토리지 나열이 필요해지면 그때 정한다.
- **`stage_id` 컬럼 승격** — 2.5 참고. API 를 안 건드리고 나중에 얹는다.
- **배리어 단계의 `name` 이 빈다** (2026-09-08 개발서버에서 확인). 산출물의 `name` 은
  `input_uri` 의 마지막 조각인데, `n-file` 배리어 단계(`semantic` · `relation` ·
  `package`(bundling))는 `input_uri` 가 Job 프리픽스(`s3://ardp/job/2/`)라 슬래시로
  끝나고 이름이 `''` 가 된다. `ingest` 와 `extract` 는 제대로 나온다.
  **고치지 않고 둔다** — 뒷단계 컴포넌트가 아직 없고 그것들이 무엇을 `input_uri` 로
  받을지 안 정해졌다. 지금 맞춰 짜면 붙는 날 다시 고친다.
  고칠 때 후보는 `name` 을 `output_uri` 에서 뽑는 것이다. 이 목록은 「산출물」이므로
  «입력»이 아니라 «출력»에서 이름을 따는 쪽이 뜻에도 맞고, `COMPLETED` 만 내므로
  `output_uri` 가 `null` 일 수 없다(콜백이 「COMPLETED 인데 output_uri 없음」을 422 로 막는다).
  다만 `output_uri` 가 프리픽스로 끝나는 경우의 대비가 같이 필요하다.
  **산출물 테스트 아홉이 전부 `ardp-connector` run 이라 나머지 넷을 아무도 안 본다** —
  고칠 때 배리어 단계 검사를 같이 더한다.
- **`orc_run.status_msg` 가 `text` 인데 때로 JSON 이 든다** — 이것이 3.3 의 파싱을 파이썬으로
  미는 «원인»이다. 콜백 계약(`protocol.py:126`)이 모양을 안 정해 커넥터는 `json.dumps` 를
  보내는데 우리 실패 경로(`transitions.py:592`)는 평문을 넣는다.
  제대로 고치는 길은 둘이고 **둘 다 DDL 이라 이번 범위 밖이다** —
  그 칸을 `jsonb` 로 바꾸거나(그러면 SQL 로 읽는 것이 맞다), `orc_run` 에
  `size_bytes bigint` 를 두거나(파싱 자체가 없어진다).
  그때 `api.size_of()` 를 지운다.
  참고로 지금 DB 는 전부 PG 16(`postgres:16-alpine` · `postgres:16`)이라
  `pg_input_is_valid()` 로 SQL 안에서 막을 수는 있다. 그렇게 안 한 이유는 가드가 셋
  필요하고, 적어 둔 적 없는 PG 16 하한을 코드에 박게 되며, 순수 함수라 DB 없이
  단위 테스트할 수 있는 자리를 잃기 때문이다 (2026-09-08 결정).
- **`tools/dagsterctl.py:5`** — `run ingest` 는 실제 Dagster 잡 이름(`dispatch_connector_main`)과
  안 맞는 예시다. 이번 범위 밖이라 언급만 한다.

---

## 8. 부록 — 샘플 한 벌

Job 12 한 건의 같은 시점이다. **수집 끝(실패 2 · 중단 20), 추출 진행 중, 나머지 미착수.**
경로는 `.env` 의 prefix 를 `/orchestrator` 로 바꾼 뒤 기준이다.

### 8.1 `GET /api/v1/orchestrator/jobs?page=1&size=10` — 기존, `id` 값만 바뀜

```jsonc
{
  "total": 24,
  "counts": { "total": 24, "draft": 3, "running": 5, "done": 15, "failed": 1 },
  "items": [
    {
      "job_id": 12,
      "title": "고객 상담 데이터 분석",
      "status": "RUNNING",
      "created_at": "2026-07-28T20:48:11+09:00",
      "file_count": 150,
      "progress": { "percent": 36, "at": "2026-07-28T21:42:03+09:00" },
      "stages": [
        { "id": "ingest",   "status": "FAILED",  "failed": 2 },
        { "id": "extract",  "status": "RUNNING", "failed": 0 },
        { "id": "semantic", "status": "DRAFT",   "failed": 0 },
        { "id": "relation", "status": "DRAFT",   "failed": 0 },
        { "id": "package",  "status": "DRAFT",   "failed": 0 }
      ]
    }
  ]
}
```

### 8.2 `GET /api/v1/orchestrator/jobs/12/details` — 기존, `id` 값만 바뀜

```jsonc
{
  "job_id": 12,
  "stages": [
    { "id": "ingest",   "status": "FAILED",  "percent": 100,
      "counts": { "total": 150, "registered": 0, "requested": 0, "running": 0,
                  "completed": 128, "failed": 2, "aborted": 20 } },
    { "id": "extract",  "status": "RUNNING", "percent": 78,
      "counts": { "total": 128, "registered": 0, "requested": 0, "running": 28,
                  "completed": 100, "failed": 0, "aborted": 0 } },
    { "id": "semantic", "status": "DRAFT",   "percent": 0,
      "counts": { "total": null, "registered": 0, "requested": 0, "running": 0,
                  "completed": 0, "failed": 0, "aborted": 0 } },
    { "id": "relation", "status": "DRAFT",   "percent": 0,
      "counts": { "total": null, "registered": 0, "requested": 0, "running": 0,
                  "completed": 0, "failed": 0, "aborted": 0 } },
    { "id": "package",  "status": "DRAFT",   "percent": 0,
      "counts": { "total": null, "registered": 0, "requested": 0, "running": 0,
                  "completed": 0, "failed": 0, "aborted": 0 } }
  ]
}
```

### 8.3 `GET /api/v1/orchestrator/jobs/12/steps/ingest/pipeline` — 신규

```jsonc
{
  "job_id": 12,
  "stage_id": "ingest",
  "status": "FAILED",
  "percent": 100,
  "counts": { "total": 150, "registered": 0, "requested": 0, "running": 0,
              "completed": 128, "failed": 2, "aborted": 20 }
}
```

```jsonc
// GET …/jobs/12/steps/semantic/pipeline   — 미착수 단계
{ "job_id": 12, "stage_id": "semantic", "status": "DRAFT", "percent": 0,
  "counts": { "total": null, "registered": 0, "requested": 0, "running": 0,
              "completed": 0, "failed": 0, "aborted": 0 } }
```

### 8.4 `GET /api/v1/orchestrator/jobs/12/connections` — 신규

```jsonc
{
  "job_id": 12,
  "items": [
    { "job_connection_id": 31, "connection_nm": "상담 NAS",       "connection_type": "ftp",
      "config": { "host": "nas.company.internal", "port": 21, "base_path": "/ardp" },
      "total": 72, "completed": 70, "failed": 2, "aborted": 0 },

    { "job_connection_id": 32, "connection_nm": "VOC PostgreSQL", "connection_type": "postgres",
      "config": { "host": "10.240.1.10", "port": 5432, "database": "voc" },
      "total": 38, "completed": 38, "failed": 0, "aborted": 0 },

    { "job_connection_id": 33, "connection_nm": "상담 녹취",       "connection_type": "ftp",
      "config": { "host": "nas.company.internal", "port": 21, "base_path": "/voice" },
      "total": 40, "completed": 20, "failed": 0, "aborted": 20 }
  ]
}
```

커넥터 드라이버는 `ftp` 와 `postgres` 둘뿐이다 (`backend/ardp-connector/src/drivers/`).
화면 시안의 「상담 녹취 S3」는 뒤에 드라이버가 없어서 `ftp` 로 뒀다.

### 8.5 `GET /api/v1/orchestrator/jobs/12/steps/ingest/outputs?page=1&size=5` — 신규

```jsonc
{
  "items": [
    { "run_id": "8f1c2d34-5a6b-5c7d-8e9f-0a1b2c3d4e5f", "attempt_seq": 1,
      "name": "2146252.pdf",
      "input_uri":  "/archive/2026/07/2146252.pdf",
      "output_uri": "s3://ardp/job/12/3/8f1c2d34-5a6b-5c7d-8e9f-0a1b2c3d4e5f/2146252.pdf",
      "status": "COMPLETED", "size_text": "11 KB",
      "completed_at": "2026-07-28T21:41:58+09:00" },

    { "run_id": "b2e7a109-4c3d-5e6f-9a0b-1c2d3e4f5a6b", "attempt_seq": 2,
      "name": "2146253.pdf",
      "input_uri":  "/archive/2026/07/2146253.pdf",
      "output_uri": "s3://ardp/job/12/3/b2e7a109-4c3d-5e6f-9a0b-1c2d3e4f5a6b/2146253.pdf",
      "status": "COMPLETED", "size_text": "278 KB",
      "completed_at": "2026-07-28T21:41:44+09:00" },

    { "run_id": "d4a08e65-9c1d-5b2e-9f30-4a5b6c7d8e9f", "attempt_seq": 1,
      "name": "voc.consult_log",
      "input_uri":  "voc.consult_log",
      "output_uri": "s3://ardp/job/12/3/d4a08e65-9c1d-5b2e-9f30-4a5b6c7d8e9f/consult_log.parquet",
      "status": "COMPLETED", "size_text": "12 MB",
      "completed_at": "2026-07-28T21:40:22+09:00" },

    { "run_id": "c93f5d21-7b8c-5a9d-8e0f-2a3b4c5d6e7f", "attempt_seq": 3,
      "name": "2146254.pdf",
      "input_uri":  "/archive/2026/07/2146254.pdf",
      "output_uri": null,
      "status": "FAILED", "size_text": null,
      "completed_at": "2026-07-28T21:39:02+09:00" },

    { "run_id": "e51b9f76-0d2e-5c3f-8041-5b6c7d8e9f01", "attempt_seq": 1,
      "name": "20260712_1043.wav",
      "input_uri":  "/voice/2026/07/20260712_1043.wav",
      "output_uri": null,
      "status": "ABORTED", "size_text": null,
      "completed_at": "2026-07-28T21:36:40+09:00" }
  ],
  "total": 150, "page": 1, "size": 5
}
```

### 8.6 다섯이 서로 맞는지

| 확인 | 값 |
|---|---|
| 8.1 의 `stages[0].failed` = 8.2 의 `ingest.counts.failed` = 8.3 의 `counts.failed` | 2 |
| 8.2 · 8.3 의 `counts.total` = 8.1 의 `file_count` = 8.5 의 `total` | 150 |
| 8.4 의 `total` 합 | 72 + 38 + 40 = 150 |
| 8.4 의 `completed` 합 = 8.3 의 `counts.completed` | 70 + 38 + 20 = 128 |
| 8.4 의 `failed` 합 / `aborted` 합 | 2 / 20 |
| 8.2 의 `extract.counts.total` = 150 − (실패 2 + 중단 20) | 128 |
| 8.1 의 `progress.percent` = 다섯 칸 평균 | round((100+78+0+0+0)/5) = 36 |

8.2 의 `ingest` 칸과 8.3 은 **같은 객체**다. `job_progress()` 하나에서 나오므로 갈릴 수 없다.

### 8.7 어휘가 둘인 자리

- `stages[].status` · `pipeline` 의 `status` — `FAILED | DONE | RUNNING | DRAFT`.
  단계 칸의 표시 상태다 (`transitions.py:905-911`).
- `counts` 의 키 · `outputs[].status` — `REGISTERED | REQUESTED | RUNNING | COMPLETED | FAILED | ABORTED`.
  `orc_run.status` 다.

같은 낱말(`RUNNING` · `FAILED`)이 양쪽에 있지만 가리키는 것이 다르다 — 하나는 칸, 하나는 run 한 건이다.
