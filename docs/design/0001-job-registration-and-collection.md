# Job 등록부터 수집까지

> **상태: 구현됨.** 등록은 PR #28, 수집 입구는 `feat/connector-main-execute`, 오케스트레이터
> 배선과 배리어 결함 수정은 `feat/orchestrator-execute-parameters` 에 있습니다 (2026-09-03).
> 작성 2026-09-02. 대상은 `ardp-app-orchestrator` 와 `ardp-connector` 입니다.
>
> 계약의 정본은 [`contracts/interface.md`](../../contracts/interface.md) 이고,
> 이 문서와 어긋나면 그쪽이 옳습니다. 여기 적힌 것 중 계약을 바꾸는 항목은
> `계약과 문서에서 고쳐야 하는 것` 절에 따로 모아 두었습니다.

---

## 이 문서가 정하는 것

오케스트레이터가 `scan_ids` 로 Job 을 받아 커넥터에 파일 1건씩 수집을 요청하고,
마지막에 목적지로 내보내기까지의 흐름 전체입니다. 두 컴포넌트에 걸쳐 있어서 어느
한쪽 저장소가 아니라 루트에 둡니다.

---

## 결정된 것과 그 근거

| 결정 | 근거 |
|---|---|
| Job 등록은 `job_name`, `scan_ids[]`, `destination` 을 받습니다 | 파일 목록을 화면이 내려받아 다시 올리면 수만 줄이 왕복합니다. 선택의 정본은 커넥터의 `scan_items.is_selected` 입니다 |
| 오케스트레이터가 커넥터 테이블을 **직접 조회**합니다 | 두 컴포넌트가 이미 같은 DB 의 `ardp` 스키마를 씁니다. 등록이 한 트랜잭션으로 끝나고, 커서 페이징과 부분 실패가 없어집니다 |
| 접속 정보 사본을 `ardp.orc_job_connection` 에 보관합니다 | 커넥션 관리에서 원본을 수정하거나 삭제해도 진행 중인 Job 이 끝까지 실행되어야 합니다 |
| 목적지 접속 정보는 등록 요청 본문으로 받습니다 | 목적지는 미리 등록해 두는 것이 아니라 Job 마다 정해집니다. 커넥터에 `direction` 컬럼이 필요 없어집니다 |
| `run.input_uri` 에 원천 경로를 **그대로** 담습니다 | URI 로 감쌌다가 다시 해제하면 유형별 변환이 하나 생깁니다. FTP 는 `/upload/a.txt`, PostgreSQL 은 `ardp.con_scan_items` 라서 모양이 다릅니다 |
| `run.job_connection_id` 컬럼을 둡니다 | `connections.name` 에 형식 제약이 없어서, URI authority 에 넣으면 슬래시 하나로 경로가 조용히 잘못 해석됩니다 |
| `run_id` 재료에 `job_connection_id` 를 넣습니다 | 경로만으로는 서로 다른 커넥션의 같은 경로가 같은 `run_id` 가 되어 **파일 하나가 조용히 누락됩니다** |
| `run_id` 계산을 DB 의 `uuid_generate_v5` 로도 합니다 | 대상 수만 건을 한 문장으로 INSERT 하기 위해서입니다. 파이썬과 같은 값이 나오는 것을 실제 DB 에서 확인했습니다 |
| 커넥터에 `job_connection_id` 만 전달합니다 | 비밀번호가 HTTP 요청과 로그에 포함되지 않습니다. 커넥터가 `ardp.orc_job_connection` 을 읽기 전용으로 조회합니다 |
| `job_connection_id` 는 `parameters` 안에 싣습니다 | 계약 §2.2 의 공통 본문 4개 필드를 그대로 두기 위해서입니다. 카탈로그의 `component_module.parameters` 가 모듈별 파라미터를 선언하는 자리라 거기에 적습니다. 사용자 `parameters` 와 키가 겹치면 오케스트레이터 값이 이깁니다 (2026-09-03) |
| 배리어는 열린 run 이 0이고 성공이 1건 이상이면 엽니다 | 마지막으로 끝난 run 이 실패여도 열립니다. 전부 실패면 `abort_job` 으로 사유를 남기고 닫습니다. run 이 terminal 이 되는 모든 경로가 `external.close_run` 하나를 지납니다 (2026-09-03) |
| 커넥터는 별도 DSN 없이 자기 풀로 `job_connection` 을 읽습니다 | 같은 DB 의 같은 스키마입니다. 공용 인프라 키(`ARDP_PG_DSN` · `ARDP_S3_*`)는 루트 `.env` 와 같은 이름을 씁니다 (2026-09-03) |
| 티켓 번호를 새로 만들지 않습니다 | `run_id` 가 그 역할을 대신합니다. 결정론적이라서 타임아웃 재제출이 자동으로 중복 처리됩니다 |

---

## 0. 시작하기 전에 있는 것

커넥터에 커넥션 2개가 등록되어 있고 각각 스캔을 한 번씩 실행한 상태입니다.

```
ardp.con_connections   3  ftp-dev   ftp        {host:10.253.9.190, port:15002, base_path:/upload, ...}
                   5  pg-dev    postgres   {host:10.240.1.10,  port:5500,  database:ardp, ...}

ardp.con_scans          8  connection_id=3   source_path=/upload   status=done
                   10  connection_id=5   source_path=ardp      status=done

ardp.con_scan_items     8  /upload/version20260901073044.txt   is_selected=true
                    8  /upload/SFTPConnection111110.jpg    is_selected=true
                    8  /upload/SFTP-SFTP.jpg               is_selected=true
                    8  /upload/version20260901073014.txt   is_selected=true
                    8  /upload/version20260901073054.txt   is_selected=true
                   10  ardp.con_connections                    is_selected=true
                   10  ardp.con_scan_items                     is_selected=true
                   10  ardp.con_scans                          is_selected=true
```

오케스트레이터에는 아직 아무 데이터도 없습니다.

---

## 1. Job 등록

화면이 `ardp-app-api` 를 거쳐 오케스트레이터를 호출합니다.

```json
POST /jobs
{
  "job_name": "AAAAA",
  "scan_ids": [8, 10],
  "destination": {
    "connection_type": "ftp",
    "config": { "host": "10.253.9.190", "port": 15002, "base_path": "/AAA",
                "username": "ardp", "is_passive": true },
    "secret": "ardp"
  },
  "parameters": { "domain_code": "..." }
}
```

오케스트레이터가 **한 트랜잭션 안에서** 아래를 전부 처리합니다. 두 컴포넌트가 같은
`ardp` 스키마를 쓰므로 커넥터에 HTTP 로 조회할 일이 없습니다.

### 1-1. 검증

스캔이 존재하는지, `status` 가 `done` 인지, 선택된 항목이 0건은 아닌지,
`destination.config` 가 그 유형의 스키마에 맞는지 확인합니다. 하나라도 어긋나면 그
자리에서 거절합니다. 등록해 두고 시작할 때 종료시키면 사용자가 이유를 두 번 찾게
됩니다.

`destination.config` 검증은 오케스트레이터가 판정할 수 없습니다. 유형별 스키마를 아는
곳은 커넥터의 드라이버뿐입니다. 이 항목은 아직 정하지 못했고 마지막 절에 적어
두었습니다.

### 1-2. `ardp.orc_job`

| job_id | title | status | parameters |
|---|---|---|---|
| 42 | AAAAA | DRAFT | `{"domain_code": "..."}` |

### 1-3. `ardp.orc_job_connection`

접속 정보를 여기서 고정합니다. **3개 행은 이후 절대 UPDATE 하지 않습니다.**

| job_connection_id | role | origin_connection_id | connection_nm | connection_type | config | secret |
|---|---|---|---|---|---|---|
| 17 | source | 3 | ftp-dev | ftp | `{host:10.253.9.190, port:15002, base_path:/upload, ...}` | ardp |
| 18 | source | 5 | pg-dev | postgres | `{host:10.240.1.10, port:5500, database:ardp, ...}` | ... |
| 19 | destination | NULL | 10.253.9.190:15002 | ftp | `{host:10.253.9.190, port:15002, base_path:/AAA, ...}` | ardp |

17번과 18번은 `ardp.con_connections` 에서 복사한 것이고, 19번은 요청 본문 그대로입니다.

### 1-4. `ardp.orc_run`

1단계 run 8행을 `REGISTERED` 로 생성합니다. `uuid_generate_v5` 로 한 문장에
INSERT 합니다.

| run_id | job_connection_id | input_uri |
|---|---|---|
| `14b93046-576f-5f49-9c15-96020e36d07d` | 17 | `/upload/version20260901073044.txt` |
| `f0a210c3-ec51-5156-9059-77f96861c788` | 17 | `/upload/SFTPConnection111110.jpg` |
| `8ba298ae-bde5-5589-950a-675ae9943658` | 17 | `/upload/SFTP-SFTP.jpg` |
| `8ae0e365-62ff-561e-bbe8-81565fa63ef6` | 17 | `/upload/version20260901073014.txt` |
| `5d65f43d-0c82-5f8d-b516-59c64423b040` | 17 | `/upload/version20260901073054.txt` |
| `16f87196-c77f-5f09-955f-4fa309121496` | 18 | `ardp.con_connections` |
| `bd2274b4-a30a-522e-aa7b-f98c0b7d24af` | 18 | `ardp.con_scan_items` |
| `6f7ef0cb-98a4-5f12-b17d-f4d9a43bf9af` | 18 | `ardp.con_scans` |

`scan_items.source_path` 가 한 글자도 바뀌지 않고 들어갑니다. **이 8행이 곧 대상
목록**이고 별도 원장 테이블은 없습니다.

```
→ 201 { "job_id": 42, "status": "DRAFT", "file_count": 8 }
```

이 시점까지 커넥터는 아무것도 모릅니다.

---

## 2. 시작

```
POST /jobs/42/start      →  job.status = RUNNING
```

상태만 변경합니다. run 8행은 아직 `REGISTERED` 입니다. 10만 건짜리 Job 에서 화면
요청 하나가 10만 행 UPDATE 를 기다리지 않게 하려는 것입니다.

30초 뒤 `activate_jobs` 센서가 `start_jobs()` 를 실행해 8행을 `REGISTERED` 에서
`REQUESTED` 로 변경합니다. **`REQUESTED` 가 곧 제출 대기열입니다.**

---

## 3. 오케스트레이터가 요청을 보냅니다

`connector_main_sensor` 가 30초마다 대기열을 확인하고, 비어 있지 않으면
`run_submit("ardp-connector", "main")` 을 실행합니다.

```
1. GET /health  (배치당 1회)
   → 200 { "status":"ok", "component":"ardp-connector", "component_version":"0.1.0",
           "runs":["main","deliver"] }

   200 이 아니면 아무것도 선점하지 않고 다음 주기로 넘어갑니다.
   선점했다가 되돌리는 것보다 비용이 적습니다.

2. 보낼 건수 = min(chunk_size 200, in_flight_limit_connector 50 − 지금 RUNNING 인 run 수)

3. 그만큼의 REQUESTED run 을 선점하고 커밋합니다.
   (claim 이 job_connection 을 조인해 접속 정보를 같이 조회합니다)
```

**FTP 파일 1건**

```json
POST http://connector:8110/main/execute
{
  "input_uri":  "/upload/SFTP-SFTP.jpg",
  "output_uri": "s3://ardp/job/42/3/8ba298ae-.../",
  "callback_url": "http://orchestrator:3071/callback/8ba298ae-...?t=fe296dba...",
  "parameters": { "overwrite": false, "domain_code": "...", "job_connection_id": 17 }
}
→ 202 { "accepted": true, "component_version": "0.1.0" }
```

**PostgreSQL 테이블 1건**

```json
{
  "input_uri":  "ardp.con_scan_items",
  "output_uri": "s3://ardp/job/42/3/bd2274b4-.../",
  "callback_url": "http://orchestrator:3071/callback/bd2274b4-...?t=...",
  "parameters": { "overwrite": false, "domain_code": "...", "job_connection_id": 18 }
}
→ 202
```

두 요청의 모양이 같습니다. 오케스트레이터는 FTP 인지 PostgreSQL 인지 모릅니다.

짚어 둘 것이 4가지입니다.

- **파일 1건에 요청 1번**입니다. 8건이면 8번이고 묶이지 않습니다.
- `output_uri` 는 슬래시로 끝나는 **프리픽스**입니다. 그 안의 이름은 커넥터가
  결정합니다.
- **비밀번호가 요청에 포함되지 않습니다.** `parameters.job_connection_id` 만 전달됩니다.
- **202 를 받은 뒤에야** run 이 `RUNNING` 이 됩니다. 여기서 HTTP 연결이 종료되고
  오케스트레이터는 다음 건을 보냅니다.

---

## 4. 커넥터가 접수합니다

```
1. callback_url 의 run_id 로 이미 받은 요청인지 확인합니다.
     없음           → 새로 만들어 큐에 넣습니다
     queued·running → 아무것도 만들지 않고 202 를 반환합니다
     failed         → 다시 큐에 넣습니다 (오케스트레이터가 재시도를 생성한 것입니다)
     succeeded      → 전송하지 않고 콜백만 다시 보냅니다 (콜백이 유실된 경우입니다)

2. job_connection_id 로 ardp.orc_job_connection 을 조회합니다.
     → connection_type · config · secret

3. output_uri 가 s3://버킷/키/ 프리픽스인지 확인합니다.

4. 큐에 행 하나를 queued 로 만들고 워커를 깨웁니다.
```

**티켓 번호를 새로 만들지 않습니다.** `run_id` 가 그 역할을 대신하고, 결정론적이라서
재제출이 자동으로 중복 처리됩니다.

첫 항목의 마지막 갈래가 이 구조에서 이득이 가장 큰 부분입니다. 지금 설계로는 콜백
유실이 곧 재전송인데, 여기서는 이미 전송한 것을 확인하고 보고만 다시 합니다.

---

## 5. 커넥터가 실제로 전송합니다

디스패처가 대기 항목을 커넥션별로 집계해 워커를 배분합니다. 상한은 전역 8개,
커넥션당 2개입니다.

```
FTP        copy_all("/upload/SFTP-SFTP.jpg", open_sink)
             원천 → 로컬 임시 파일 → 오브젝트 스토리지
             기록하면서 sha256 과 크기를 같은 바이트로 계산합니다
           → s3://ardp/job/42/3/8ba298ae-.../SFTP-SFTP.jpg

PostgreSQL copy_all("ardp.con_scan_items", open_sink)
             COPY (SELECT * FROM "ardp"."scan_items") TO STDOUT (format csv, header)
           → s3://ardp/job/42/3/bd2274b4-.../ardp.con_scan_items.csv
```

**`input_uri` 를 변환 없이 그대로 전달합니다.** 유형별 분기는 드라이버 선택 한 줄과
산출물 이름 결정 한 줄뿐입니다.

| 유형 | 산출물 이름 |
|---|---|
| ftp | `source_path` 의 마지막 세그먼트 |
| postgres | `source_path` 에 `.csv` 를 붙인 것 |

확장자가 필요한 이유는 다음 단계인 extractor 가 받은 것이 무엇인지 판단할 근거가
이름뿐이기 때문입니다. 스키마 이름을 남기면(`ardp.con_connections.csv`) 스키마가 다른
동명 테이블 2개가 같은 위치에 덮어쓰는 것을 막습니다.

이 동안 오케스트레이터는 아무것도 조회하지 않습니다. **폴링이 없습니다.**

---

## 6. 완료를 보고합니다

**run 마다 한 번씩** 그 run 의 주소로 보냅니다. 주소가 run 마다 다르므로 묶을 수
없습니다.

```json
POST http://orchestrator:3071/callback/bd2274b4-...?t=...
{
  "status": "COMPLETED",
  "status_msg": "{\"size_bytes\": 284719, \"source_hash\": \"sha256:...\"}",
  "output_uri": "s3://ardp/job/42/3/bd2274b4-.../ardp.con_scan_items.csv",
  "component_version": "0.1.0"
}
```

`output_uri` 는 실제로 쓴 `s3://` 위치 그대로입니다. 오케스트레이터가 자기가 전달한
프리픽스 하위인지 확인하고, 벗어나면 422 를 반환합니다. 처음에는 filer HTTP 주소로
주고받았는데, 컴포넌트가 다른 서버에 있을 수 있다는 전제가 확인되어 `s3://` 와
자격증명으로 바꿨습니다 (2026-09-03).

오케스트레이터가 한 트랜잭션에서 처리합니다.

```
1. 토큰을 다시 계산해 비교합니다.        틀리면 404
2. status 가 COMPLETED 나 FAILED 인가.   아니면 422
3. output_uri 가 s3:// 이고 전달한 위치 하위인가.   아니면 422
4. run 을 COMPLETED 로 확정합니다.
5. 같은 트랜잭션에서 2단계 run 을 생성합니다.
```

**2단계 run**

| run_id | module_id | run_type | input_uri | job_connection_id |
|---|---|---|---|---|
| `uuid5(42:4:0:s3://.../ardp.con_scan_items.csv)` | 4 (extractor/main) | 1-file | `s3://ardp/job/42/3/bd2274b4-.../ardp.con_scan_items.csv` | NULL |

`job_connection_id` 가 `NULL` 인 것이 이 컬럼의 성격을 보여 줍니다. **커넥터의 2개
단계에서만 채워집니다.** extractor 부터는 원천이 우리 스토리지이므로 커넥션이
없습니다.

```
→ 200 { "ok": true, "outcome": "completed" }
```

커넥터의 수집은 여기서 끝납니다.

---

## 7. 나머지 파이프라인

```
2단계 extractor/main     8건, 1-file    파싱 · 청크 · 임베딩
3단계 domain-agent/main  1건, n-file    Job 의 앞단계가 전부 끝나야 생성됩니다
                                        input_uri = s3://ardp/job/42/
4단계 packager/main      1건, n-file    → s3://ardp/job/42/bundle.tar.gz
5단계 connector/deliver  1건, n-file    job_connection_id = 19
```

`n-file` 단계는 배리어입니다. 마지막으로 끝나는 형제가 그 역할을 맡아 다음 단계를
생성합니다. 판정 전에 단계를 잠그지 않으면 형제 콜백들이 서로의 미커밋 전이를 보지
못하고 전원이 아직 남았다고 답해서 아무도 생성하지 않습니다.

**마지막으로 끝나는 run 이 실패여도 배리어는 열립니다.** 실패는 재시도로 늦게
끝나므로 실패가 섞인 Job 은 거의 항상 실패가 마지막입니다. 처음 구현은 실패 확정
경로 3곳(콜백 · 타임아웃 회수 · 제출 중 영구 실패)이 배리어를 시도하지 않아, 그런
Job 이 다음 단계 없이 `DONE` 으로 닫혔습니다. 이제 run 이 terminal 이 되는 모든
경로가 `external.close_run` 하나를 지나고, 그 함수가 배리어 시도와 Job 종료를
함께 맡습니다. 성공이 0건이면 빈 프리픽스로 다음 단계를 열지 않고 사유를 남겨
`FAILED` 로 닫습니다 (2026-09-03).

---

## 8. 목적지로 전송합니다

```json
POST http://connector:8110/deliver/execute
{
  "input_uri":  "s3://ardp/job/42/bundle.tar.gz",
  "output_uri": "s3://ardp/job/42/7/{run_id}/",
  "callback_url": "...",
  "parameters": { "domain_code": "...", "job_connection_id": 19 }
}
```

커넥터가 19번 사본을 조회해 `10.253.9.190:15002` 의 `/AAA` 아래에 번들을 기록합니다.
`deliver` 만 `input_uri` 가 우리 스토리지의 완전한 URI 이고 산출물이 외부로 나갑니다.

목적지가 없으면 `_open_barrier` 가 Job 을 `FAILED` 로 종료합니다. 조용히 건너뛰면
화면은 완료인데 고객에게는 아무것도 전달되지 않은 상태가 됩니다.

콜백이 도착하면 Job 이 `DONE` 이 됩니다.

---

## 어긋나는 흐름

**누가 감지하는지가 곧 어느 로그를 봐야 하는지입니다.** 오케스트레이터가 감지한 것은
Dagster 런 이력과 `run.status_msg` 에, 커넥터가 감지한 것은 큐 행의 `error_code` 에
남습니다.

### A. 컴포넌트가 기동하지 않을 때: 전부 자동으로 복구됩니다

| 상황 | 어디서 | 누가 감지하나 | 시스템이 하는 일 | 사람이 할 일 |
|---|---|---|---|---|
| 커넥터가 기동하지 않았다 | 오케스트레이터가 제출 직전에 호출하는 `GET /health` | 오케스트레이터 `run_submit` | 아무 run 도 선점하지 않고 30초 뒤 다시 확인합니다. **시도 횟수가 증가하지 않습니다.** run 은 `REQUESTED` 그대로입니다 | 커넥터를 기동하면 자동으로 이어집니다. 다만 대기에 상한이 없어서 조용히 멈춰 있을 수 있습니다 (아래 `설계에서 막아야 하는 것` 3번) |
| 커넥터가 429 를 반환한다 | 커넥터의 접수 | 오케스트레이터 `execute` | 그 run 의 선점만 해제하고 `REQUESTED` 로 둡니다. 시도로 계산하지 않습니다 | `ARDP_IN_FLIGHT_LIMIT_CONNECTOR`(기본 50)를 낮추거나 커넥터의 워커 수를 올립니다. **`Retry-After` 는 지금 읽기만 하고 사용하지 않습니다** |
| 커넥터가 503 을 반환한다 | 커넥터 | 오케스트레이터 `execute` | 429 와 같은 취급입니다 | 오브젝트 스토리지가 미설정이면 수집 경로가 503 입니다. `CONNECTOR_S3_*` 4개를 채웁니다 |
| 오케스트레이터가 기동하지 않았다 | 커넥터가 콜백을 보낼 때 | 커넥터의 보고 루프 | `reported_at` 을 채우지 않고 다음 주기에 다시 보냅니다. **수집 자체는 계속됩니다** | 오케스트레이터를 기동하면 지연된 보고가 순서대로 전달됩니다 |
| DB 가 잠깐 끊긴다 | 양쪽 | 각자 | 센서 런이 실패하고 다음 주기에 다시 실행됩니다. 커넥터는 `running` 인 행을 남긴 채 종료되고, 재기동 때 `requeue_stale` 이 첫 주기에 되돌립니다 | 복구되면 자동으로 이어집니다 |

### B. 원천이나 스토리지가 동작하지 않을 때: 시간이 지나면 실패로 확정됩니다

| 상황 | 어디서 | 누가 감지하나 | 시스템이 하는 일 | 사람이 할 일 |
|---|---|---|---|---|
| 원천 FTP·DB 에 접속하지 못한다 | 커넥터에서 원천으로 | 커넥터의 드라이버 (`unreachable`) | 커넥터가 큐에 남기고 재시도합니다. 오케스트레이터의 run 은 `RUNNING` 상태입니다. **커넥션 층 실패에는 재시도 예산이 없어서 영원히 `queued` 로 남을 수 있습니다** | 120분 안에 원천을 복구하면 그대로 진행됩니다. 아니면 아래 줄로 넘어갑니다 |
| 그 상태가 120분을 넘긴다 | 오케스트레이터 | `sweep_runs` | run 을 회수하고 시도 1회를 소모합니다. 한계(3회) 안이면 같은 `run_id` 로 재제출합니다. **사유가 120분 동안 콜백 없음뿐이라서 원천 문제인지 알 수 없습니다** | 원천을 복구합니다. 이미 3회를 소모한 run 은 Job 을 다시 만들어야 합니다 |
| 스토리지에 기록하지 못한다 | 커넥터에서 SeaweedFS 로 | 커넥터 (`unreachable` 또는 `storage_failed`) | 연결 자체가 안 되면 재시도하고, 연결은 됐는데 거절당하면 즉시 `FAILED` 를 보고합니다 | `status_msg` 의 `error_code` 로 구분됩니다. `storage_failed` 면 버킷 이름과 권한을 확인합니다 |
| 임시 디렉터리에 기록하지 못한다 | 커넥터의 로컬 디스크 | 커넥터 (`disk_full` · `unknown`) | **재시도하지 않고 1회에 실패로 보고합니다.** 설정 실수 하나로 많은 항목이 한 번에 회복 불가가 됩니다 | 배포 전에 `python -m connector doctor` 로 확인합니다. 이것이 미리 잡는 유일한 장치입니다 |
| 콜백이 유실된다 | 커넥터에서 오케스트레이터로 | 커넥터의 보고 루프가 먼저, 안 되면 `sweep_runs` | 커넥터가 2xx 를 못 받으면 다음 주기에 다시 보냅니다. 그마저 안 되면 120분 뒤 회수되어 재제출되고, 커넥터는 `succeeded` 를 확인해 **전송하지 않고 콜백만 다시 보냅니다** | 대개 개입이 필요 없습니다. 최악의 경우 120분 지연입니다 |

### C. 요청이 틀렸을 때: 재시도 없이 1회에 확정됩니다

| 상황 | 어디서 | 누가 감지하나 | 시스템이 하는 일 | 사람이 할 일 |
|---|---|---|---|---|
| `job_connection_id` 를 찾지 못한다 | 커넥터의 접수 | 커넥터가 400 | 오케스트레이터가 `Permanent` 로 해석해 **시도와 무관하게 1회에 `FAILED`** 로 확정합니다 | 원인이 2가지입니다. Job 이 삭제됐거나, 커넥터가 오케스트레이터 DB 에 접근하지 못합니다. 뒤엣것이면 배치 전체가 한 번에 실패합니다 (아래 1번) |
| 커넥터가 `main` 이나 `deliver` 를 열지 않는다 | 커넥터 | 404 를 받은 오케스트레이터 | 1회에 `FAILED` 입니다. 사유에 `stages/table.py` 를 확인하라는 안내가 붙습니다 | 파이프라인 표와 커넥터의 라우트가 어긋난 것입니다. 두 컴포넌트의 배포 버전을 확인합니다 |
| 커넥터가 202 대신 200 이나 201 을 반환한다 | 커넥터 | 오케스트레이터 (`ContractViolation`) | 1회에 `FAILED` 입니다 | 계약 위반입니다. 200 은 처리를 기다렸다는 뜻이라서 실행 슬롯이 점유됩니다 |
| 콜백 토큰이 틀렸다 | 커넥터에서 오케스트레이터로 | 오케스트레이터가 404 | 아무 행도 변경하지 않습니다. 커넥터는 실패로 보고 다음 주기에 다시 보냅니다 | `ARDP_CALLBACK_SECRET` 이 진행 중에 변경됐는지 확인합니다. 변경하면 **전달된 모든 콜백 주소가 무효가 됩니다** |
| 콜백의 `output_uri` 가 전달한 위치 밖이다 | 커넥터 | 오케스트레이터가 422 | 아무 행도 변경하지 않습니다 | 커넥터가 프리픽스 밖에 기록했습니다 |
| `COMPLETED` 인데 `output_uri` 가 없다 | 커넥터 | 오케스트레이터가 422 | 같습니다 | 성공을 주장하면서 산출물 위치를 기록하지 못한 상태는 받지 않습니다 |

### D. 사람이 처리해야 하거나, 알고만 있으면 되는 것

| 상황 | 지금 어떻게 되나 | 할 수 있는 것 |
|---|---|---|
| 사용자가 Job 을 취소한다 | run 이 `ABORTED` 가 되지만 **커넥터는 모릅니다.** 전송이 끝까지 진행되고, 도착한 콜백은 이미 종료된 run 에 200 을 받고 아무 행도 변경하지 않습니다 | 없습니다. 커넥터의 전송을 중단하려면 프로세스를 재시작하는 방법뿐입니다. 취소 경로는 미정 항목입니다 |
| 같은 파일이 두 스캔에 겹친다 | `run_id` 가 같아서 `ON CONFLICT DO NOTHING` 이 중복을 제거합니다 | 정상 동작입니다. 파일은 한 번만 수집됩니다 |
| Job 등록 뒤에 커넥션을 수정하거나 삭제한다 | `job_connection` 사본이 있어서 진행 중인 Job 에 영향이 없습니다 | 이 설계의 목적입니다 |
| 스캔을 삭제한다 | run 이 이미 생성되어 있어서 영향이 없습니다 | 정상 동작입니다 |

### 설계에서 막아야 하는 것

위 표에서 지금 구조가 나쁘게 끝나는 부분이 3가지입니다. 구현할 때 같이 처리합니다.

**① 커넥터가 오케스트레이터 DB 에 접근하지 못할 때 400 을 반환하면 안 됩니다.**
`CONNECTOR_ORCHESTRATOR_PG_DSN` 이 비었거나 DB 가 끊기면 모든 요청이
`job_connection_id` 를 찾지 못합니다. 400 은 다시 보내도 같다는 뜻이라서 그 배치가
통째로 영구 실패합니다. **설정 문제가 데이터 손실로 이어집니다.** 조회 자체가
실패하면 **503** 을 반환하고, 조회는 성공했는데 행이 없을 때만 400 을 반환합니다.

**② 원천 미도달에 종착점이 없습니다.**
커넥터가 그 항목을 영원히 `queued` 로 두므로 실질적인 종착은 오케스트레이터의 120분
타임아웃입니다. 그때 남는 사유가 콜백 없음이라서 계보에 원인이 보이지 않습니다.
커넥터가 일정 횟수 뒤 `FAILED` 를 사유와 함께 보고하면 그 위치에 원인이 남습니다.

**③ 관측이 없는 부분이 있습니다.**
커넥터가 오래 기동하지 않으면 run 이 `REQUESTED` 로 조용히 쌓입니다. 화면은 진행
중으로 표시되고 아무도 인지하지 못합니다. **`REQUESTED` 인 채로 N분을 넘긴 run
수**가 지금 어디에서도 보이지 않습니다. 이 값과 살아 있는 run 수가 이 파이프라인의
최소 관측 지표입니다.

---

## 만들어야 하는 것 (2026-09-03 완료 표시)

### 오케스트레이터

| 자리 | 할 일 |
|---|---|
| `schema/ddl/002_run_identity.sql` | `uuid-ossp` 확장과 `ardp.run_identity()` 함수 |
| `schema/ddl/003_job_connection.sql` | `ardp.orc_job_connection` 테이블과 `ardp.orc_run.job_connection_id` 컬럼 |
| `identity.py` | `run_id` 재료에 `job_connection_id` 를 넣습니다 |
| `api.py` 의 `JobIn` 과 `create_job` | `job_name`, `scan_ids`, `destination` 을 받고 등록을 한 트랜잭션으로 처리합니다 |
| `adapters/transitions.py` | `job_connection` 쓰기와, `claim` 이 조인해 같이 반환하도록 합니다 |
| `adapters/protocol.py` 의 `ExecuteRequest` | 바꾸지 않았습니다. `job_connection_id` 는 `parameters` 안에 싣기로 했습니다 |
| `stages/external.py` 의 `_parameters` | `run.job_connection_id` 를 `parameters` 위에 얹습니다. 완료 |
| `schema/ddl/004_module_parameters.sql` | 카탈로그의 커넥터 `main` · `deliver` 행에 `job_connection_id` 파라미터를 선언합니다. 완료. 개발서버는 수동 적용 |
| `stages/external.py` 의 `close_run` | run 이 terminal 이 되는 모든 경로의 뒤처리. 실패가 마지막이어도 배리어를 시도합니다. 완료 |
| `stages/external.py` 의 `_parameters` · `_open_barrier` | `destination_connection_id` 검사를 `role='destination'` 행의 유무로 변경합니다 |
| `state.py` | `Run.job_connection_id` 를 추가하고 `Job.destination_connection_id` 프로퍼티를 삭제합니다 |
| 마이그레이션 | 모듈 카탈로그의 `deliver` 파라미터 선언을 정리합니다 |

### 커넥터

| 자리 | 할 일 |
|---|---|
| `POST /main/execute` | 새 라우트입니다. 202 를 반환합니다 |
| `POST /deliver/execute` | 새 라우트입니다. 쓰기 방향 드라이버가 필요합니다. **미구현** |
| `GET /health` | `status`, `component`, `component_version`, `runs` 형식으로 변경합니다 |
| 접수 처리 | `run_id` 단위 멱등 처리입니다. 상태에 따라 4가지로 나뉩니다 |
| 접수 처리의 실패 구분 | `job_connection` 조회 자체가 실패하면 503, 조회는 성공했는데 행이 없으면 400 입니다 (`설계에서 막아야 하는 것` 1번) |
| 원천 미도달의 종착 | 일정 횟수 뒤 사유를 붙여 `FAILED` 를 보고합니다 (같은 절 2번). **미구현** |
| 큐 테이블 | 티켓 번호 대신 `run_id` 를 키로 사용하고 `collections` 계층을 제거합니다 |
| 드라이버 | `output_name(source_path)` 를 추가합니다 |
| `drivers/base.py` | 쓰기 방향(`copy_from`)을 추가합니다 |
| 설정 | 별도 DSN 을 두지 않았습니다. 같은 DB 라 `ARDP_PG_DSN` 풀로 읽습니다 |

---

## 계약과 문서에서 고쳐야 하는 것

| 문서 | 무엇이 어긋나나 |
|---|---|
| `contracts/interface.md` 2.2절 | `execute` 본문에 `job_connection_id` 가 없습니다 |
| `contracts/interface.md` | 커넥터 테이블의 소유를 적은 문장입니다 |
| 루트 `CLAUDE.md` 규칙 2 | 경계를 넘는 호출은 전부 HTTP 라고 적혀 있는데, 두 컴포넌트가 서로의 테이블을 읽기로 했습니다 |
| `backend/ardp-connector/CLAUDE.md` | 완전히 독립되어 있다는 문장입니다 |
| `backend/ardp-connector/docs/design/0002-collection.md` 13장 | 오케스트레이터 테이블의 이름과 컬럼이 확정됐습니다 |
| `backend/ardp-connector/docs/STATUS.md` | 오케스트레이터 job 테이블이 아직 없다는 것은 낡은 정보입니다 |
| `orchestrator/uri.py` | 위치는 언제나 완전한 URI 라는 규칙이 1단계와 5단계에서 성립하지 않습니다 |

DB 를 공유하기로 한 것은 규칙을 바꾸는 결정입니다. **어긋난 채로 두는 것이
문제입니다.** 규칙에 다음 문장을 적어 두면, 다음 사람이 그것을 근거로 다른 곳에서도
남의 테이블을 읽는 일을 막을 수 있습니다.

> 예외: 오케스트레이터는 커넥터의 `scans`, `scan_items`, `connections` 를,
> 커넥터는 오케스트레이터의 `job_connection` 을 읽기 전용으로 조회한다.

**읽는 표면을 뷰로 좁히는 안은 제외했습니다.** 두 컴포넌트가 같은 DB 계정을 쓰는
동안에는 뷰가 아무것도 강제하지 못하고, 그러면 경계가 있다고 믿게 만드는데 실제로는
없는 상태가 됩니다. 되살릴 조건은 커넥터에 별도 계정을 부여할 때입니다. 그때는 뷰에만
SELECT 권한을 주고 테이블에는 주지 않으면 약속이 아니라 실제 경계가 됩니다.

---

## 아직 정하지 못한 것

| 미정 | 무엇을 정해야 하나 |
|---|---|
| `destination.config` 검증 | 유형별 스키마를 아는 곳은 커넥터의 드라이버뿐입니다. 등록 시점에 어떻게 검증할지 정해야 합니다 |
| `deliver` 의 목적지 경로 | `config.base_path` 와 카탈로그의 `remote_path` 가 겹칩니다. 어느 것이 우선인지 정해야 합니다 |
| `deliver` 의 `output_uri` | 산출물이 외부로 나가므로 우리 스토리지의 그 프리픽스에 무엇을 둘지 정해야 합니다 |
| Job 취소를 컴포넌트에 알리는 경로 | 지금은 없습니다. 취소해도 전송이 계속됩니다. 커넥터에 `POST /main/cancel/{run_id}` 같은 자리를 둘지, 아니면 취소가 전송을 중단하지 않는다는 것을 화면에 안내할지 정해야 합니다 |
| run 단위 `component_version` | 지금은 `ardp.orc_component.version` 만 갱신됩니다. 이 run 을 어느 버전이 처리했는지가 남지 않습니다 |
| `size_bytes` 와 `source_hash` 를 어디에 남길지 | `status_msg` 문자열로만 남습니다. 읽을 화면이 생기면 컬럼이 필요합니다 |
| extractor 가 CSV 를 받는 것 | PostgreSQL 원천의 결과물이 CSV 입니다. 외주 컴포넌트의 입력 범위에 들어 있는지 확인이 필요합니다 |
| 진행률의 크기 값 | 스캔은 `pg_total_relation_size` 를 기록하는데 CSV 크기와 다릅니다 |
| 스냅샷을 언제 삭제하나 | 계보 조회가 그때 어디로 보냈는지를 조회하므로 바로 삭제할 수 없습니다. 지금은 삭제하지 않습니다 |
| 컴포넌트마다 DB 계정을 나눌지 | 지금은 둘이 같은 계정을 씁니다. 나누면 읽기 전용과 자기 테이블만이라는 규칙이 약속이 아니라 실제 권한이 됩니다. 뷰로 표면을 좁히는 것도 그때 의미가 생깁니다 |
| 관측 지표를 어디에 노출하나 | `REQUESTED` 인 채로 N분을 넘긴 run 수와 살아 있는 run 수를 어디서 확인할지 정해야 합니다 (`설계에서 막아야 하는 것` 3번) |
