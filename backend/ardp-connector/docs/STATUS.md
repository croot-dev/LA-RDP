# 현재 상태와 이어받기

새 세션이 이 서비스를 이어서 작업할 때 먼저 읽는 문서입니다.
**결정된 것과 아직 안 정한 것을 나누어 적습니다.** 왜 그렇게 정했는지는
[`design/0001-connection-management.md`](design/0001-connection-management.md) 와
[`design/0002-collection.md`](design/0002-collection.md) 에 있습니다.

마지막 갱신: 2026-09-04

---

## 한 줄 요약

원천(FTP · PostgreSQL)에 접속해 **무엇이 있는지 목록을 만들고, 고른 것을 오브젝트
스토리지로 옮겨 주는** 서비스입니다. 마일스톤 1(커넥션 관리 + 스캔)과 마일스톤 2(수집)에
더해, 오케스트레이터가 부르는 입구(`POST /main/execute`)까지 붙었습니다.

| | |
|---|---|
| 마일스톤 1 | **`main` 에 머지됨** (PR #15, 2026-08-26) |
| 마일스톤 2 | **`main` 에 머지됨.** 엔진(큐 · 워커 · 전송 · 보고) |
| 입구 | **`main` 에 머지됨.** 큐를 `run_id` 단위로 바꾸고 `/main/execute` 와 run 단위 콜백을 붙였습니다 (2026-09-03) |
| 구조 정리 | **`refactor/connector-layout` 브랜치** (2026-09-04). 폴더가 `ardp-connector` 가 되고, 패키지가 `src/` 자체가 되고, DDL 이 패키지 밖 `schema/` 로 나가고, 표에 `con_` 접두사가 붙었습니다 |
| 검사 | `uv run --no-sync --extra dev pytest -q` · `ruff` clean · `mypy src` clean |
| 다음 | `deliver` 와 미정 항목. 아래 `다음에 할 것` 절 참고 |

---

## 띄우는 법

**[`../README.md`](../README.md) 에 처음부터 끝까지 적어 두었습니다.** 여기서는 요점만 적습니다.

```bash
cd backend/ardp-connector
uv sync --extra dev
cp .env.example .env                   # Windows: Copy-Item .env.example .env
uv run python -m src migrate
uv run python -m src doctor      # 의존하는 것에 하나씩 닿아 봅니다
uv run python -m src serve       # http://localhost:8110/docs
```

`.env` 는 커밋되지 않습니다. 공용 인프라(DB · 오브젝트 스토리지)는 루트 `.env` 와 같은
`ARDP_` 키를 쓰고, 이 서비스 고유 설정은 `CONNECTOR_` 접두사입니다. 루트 `.env` 를 먼저
읽고 이 폴더의 `.env` 가 있으면 덮어씁니다. **반드시 채워야 하는 것은 `ARDP_PG_DSN`
하나**이고, 수집을 쓰려면 오브젝트 스토리지 3개가 더 필요합니다.

```ini
# .env — 개발서버를 볼 때
ARDP_PG_DSN=postgresql://ardp:비밀번호@10.240.1.10:5500/ardp
ARDP_S3_ENDPOINT=http://10.240.1.10:8333
ARDP_S3_BUCKET=ardp
ARDP_S3_ACCESS_KEY=ardp
ARDP_S3_SECRET_KEY=ardp-secret
```

**오브젝트 스토리지를 비워 두어도 서비스는 뜹니다.** `/main/execute` 만 503 을 반환하고
커넥션 관리와 스캔은 그대로 동작합니다. `doctor` 는 그것을 실패가 아니라 미설정으로
표시하고 종료 코드 0 을 냅니다.

`python -m src demo` 는 우리 DB 를 원천으로 삼아 연결 테스트, 목록 조회, 수집
한 건까지 실제로 돌려 보여 줍니다. 밖에서 준비할 것이 없습니다.

테스트는 **환경변수를 export 할 필요가 없습니다.** 커밋된 `.env.test` 를 읽습니다.

```bash
docker compose up -d postgres    # 55433 포트
uv run --extra dev pytest -q
```

포트가 55433인 이유는 이 PC에 ARDP 개발 스택이 함께 떠 있어서입니다.
5432는 흔히 쓰이고, 5433은 `ardp-postgres-dagster-1`이, 15432는 `ardp-postgres-1`이 씁니다.

### 개발서버

```
DB       10.240.1.10:5500 / ardp
스토리지  http://10.240.1.10:8333 (SeaweedFS)

ardp      우리 테이블 5개. 오케스트레이터의 job · run · job_connection 도 같은
          스키마에 있고, 커넥터는 그중 job_connection 을 읽기 전용으로 조회합니다.
          2026-09-04 확인: 개발서버는 002 까지 적용됐고 이름은 아직 전부 옛 것입니다
          (connections · scans · scan_items · collect_runs · schema_migrations).
          003 을 돌리면 con_ 이 붙습니다
ardp_bak  팀의 기존 테이블 7개 (job · source_connection · source_scan · …)
```

`ardp_bak`은 **어떤 경우에도 건드리지 않습니다.** 팀이 함께 보는 데이터입니다.

---

## 코드 읽는 순서

요청 한 건이 접수된 곳에서 실제 작업과 결과 처리까지 따라가는 순서입니다.
워커는 앱이 뜰 때 `api/app.py` 의 `lifespan` 에서 만들어지고, 끝날 때 스캔 워커,
수집 워커, DB 풀 순서로 정리됩니다.

### 수집 (`POST /main/execute`)

```
api/execute.py              execute(): 요청 검증, 202 응답
   │                        repositories/collect_runs.py accept() 로 큐에 접수
   │                        CollectRunner.wake() 로 디스패처를 깨운다
   ▼
services/collect/runner.py  CollectRunner._loop() → tick_once()
   │                        requeue_stale() 로 끊긴 run 회수, 커넥션별 워커 보충
   │                        _worker(): fetch_connection() → get_driver() → open_session()
   │                        _drain(): claim_one() 으로 run 을 선점해 같은 세션으로 반복
   ▼
services/collect/transfer.py  transfer_one(): Session.copy_all() 에 출력 파일을 열어 주고
   │                          임시 파일 → sha256 계산 → 오브젝트 스토리지 업로드
   ▼
services/collect/runner.py  성공은 mark_succeeded(), 실패는 _settle() 이 defer() 또는 mark_failed()
   ▼
services/collect/runner.py  _report_loop() → report_once(): unreported() 로 보고 대상을 읽는다
   ▼
services/collect/reporting.py  send_reports(): callback_payload() 로 본문을 만들어 run 마다 POST,
                               2xx 를 받은 run 만 mark_reported()
```

원천별 다운로드와 변환은 `drivers/` 의 세션(`FtpSession` · `PostgresSession` ·
`JiraSession`)이 `copy_all()` 안에서 처리합니다. 앱, API, CLI 는
`src.services.collect` 에서 `CollectRunner` · `component_version` · `transfer_one` 을 가져갑니다.

### 스캔 (`POST /scans`)

```
api/scans.py               start_scan(): 요청 검증, 202 응답
   ▼
services/scans/service.py  ScanService.start(): 커넥션 조회, 드라이버가 탐색 경로를 정한다
   │                       repositories/scans.py insert() 로 queued 행 생성
   │                       ScanRunner.launch() 로 백그라운드 태스크 시작
   ▼
services/scans/runner.py   ScanRunner._run(): 슬롯을 얻고 running 으로 전이
   │                       _drain(): driver.walk() 결과를 배치로 insert_items()
   │                       배치 경계마다 취소(cancelled)와 서비스 종료를 확인
   ▼
repositories/scans.py      set_status(): done · failed · interrupted 로 종료.
                           취소면 clear_items() 로 그때까지 저장한 항목을 지운다
```

취소(`POST /scans/{scan_id}/cancel`)와 재실행(`POST /scans/{scan_id}/rerun`)은
`ScanService.cancel()` · `ScanService.rerun()` 이 처리합니다. 앱이 다시 뜰 때
`running` 으로 남은 스캔은 `mark_orphans_interrupted()` 가 `interrupted` 로 바꿉니다.
앱과 API 는 `src.services.scans` 에서 `ScanService` · `ScanRunner` 를 가져갑니다.

---

## 조심할 것

**테스트는 매번 스키마를 `DROP SCHEMA ardp CASCADE` 합니다.**
개발서버나 공용 DB를 가리키면 그 데이터가 사라집니다. 안전장치가 로컬이 아닌 호스트를
거부하지만, 그 장치가 있는 이유를 알고 있어야 합니다.

**파이썬 패키지는 `connector`, DB 스키마는 `ardp`입니다.**
`connector.` 를 일괄 치환하면 import가 전부 깨집니다.

```python
from src.repositories.scans import ...   ← 패키지
"SELECT * FROM ardp.con_scans WHERE ..."           ← 스키마
```

**`.env`에 `CONNECTOR_TEST_PG_DSN`을 적어도 테스트는 읽지 않습니다.**
테스트는 `.env.test`를 봅니다. 이름이 비슷해서 헷갈리기 쉽습니다.

**임시 디렉터리에 못 쓰면 항목이 `unknown` 으로 죽습니다.** `unknown` 은 재시도 대상이
아니라서, 설정 실수 하나로 많은 항목이 한 번에 회복 불가가 됩니다. `doctor` 가 미리
잡는 유일한 장치이므로 배포 전에 그 줄을 봅니다.

---

## 마일스톤 1에서 정해진 것 — 커넥션과 스캔

여기 적힌 것은 **사용자가 정한 결정**입니다. 바꾸려면 다시 물어야 합니다.

| | 결정 | 메모 |
|---|---|---|
| 기본키 | `bigint GENERATED ALWAYS AS IDENTITY` | UUID v7에서 전환. 20만 행 실측에서 인덱스 성능 차이가 없었고, `created_at`이 이미 있어 시간 정보도 불필요했습니다 |
| FK 제약 | **없음** | 삭제는 애플리케이션이 자식부터 한 트랜잭션으로 합니다 |
| UNIQUE | 테이블 제약이 아니라 인덱스로 | `ON CONFLICT`가 인덱스만 있으면 되어서입니다. 지우면 스캔 적재가 매번 실패합니다 |
| 비밀번호 | **평문 저장** | MVP 범위. 되돌릴 때 필요한 것은 §18에 적혀 있습니다 |
| 스키마 이름 | `ardp` | |
| **커넥션에 DB 스키마를 두지 않습니다** | 스캔 요청의 `source_path` 로 받습니다 | 이 DB 에 이 계정으로 붙는다와 그 안의 어느 스키마를 볼 것인가는 다른 질문입니다. 커넥션에 두면 스키마 하나당 커넥션이 하나씩 생기고, 비밀번호가 바뀔 때 몇 개를 고쳐야 하는지 모르게 됩니다 |
| 스캔이 `source_path` 를 생략하면 | PostgreSQL 은 `public`, FTP 는 커넥션의 `base_path` | |
| FTP 가 `source_path` 를 받으면 | `base_path` 를 대체하지 않고 그 아래로 합성합니다(`resolve_path`) | 디렉터리 경계 하나만 남기고 양쪽 슬래시를 정리합니다. `base_path` 밖으로 벗어나는 경로(`../..`)는 아직 막지 않습니다 — 미정 |
| PostgreSQL 이 `source_path` 를 받으면 | 그 스키마 이름을 그대로 씁니다(대체) | 스키마는 디렉터리가 아니라서 합성할 상위 개념이 없습니다 |
| 스키마 없이 하는 연결 테스트 | **스키마를 보지 않습니다** | 대신 `public` 을 확인하면 public 이 없는 DB 가 못 닿는다로 보고되고, 화면은 그것을 접속 정보 오류로 읽습니다 |
| 연결 테스트 결과 필드 | `reachable` 이 아니라 `connected` | `reachable` 은 네트워크 도달성만 뜻합니다. 비밀번호가 틀리거나 경로가 없으면 서버에는 닿았는데 `false` 가 되어, 화면이 네트워크 문제라고 잘못 안내하게 됩니다 |
| 연결 테스트 실패 사유 | `ProbeCode` 7개 | `ok` · `auth_failed` · `path_not_found` · `database_not_found` · `unreachable` · `timeout` · `unknown`. 나누는 기준은 사용자가 무엇을 고쳐야 하나입니다 |
| `problem.py` 의 `code` 와 | **합치지 않습니다** | 그쪽은 4xx·5xx 의 것이고 이것은 200 응답 안의 값입니다. 합치면 화면이 오류인지 결과인지를 HTTP 상태로 다시 판단해야 합니다 |
| FTP 연결 테스트 | 목록을 읽지 않습니다 | `NLST` 를 지웠습니다. 항목이 수백만 개인 원천에서 버튼 한 번이 전부를 전송받습니다 |
| 경로에 콜론 | 안 씁니다 | `/scans/{id}/cancel` 형태 |
| 입력 방식 | 쓰기는 JSON 본문, 조회는 쿼리 파라미터 | 전부 POST+JSON으로 바꾸는 안은 검토 후 취소했습니다 |
| `scan_id` 조회 | 콤마 구분 (`?scan_id=12,13`) | 반복 파라미터는 200개에서 URL이 3,044자가 되어 안전선을 넘습니다 |
| 항목 기본 선택 | `true`. 단 **압축 파일은 `false`** | 목록에서 기본으로 숨기는 것을 선택해 두면, 사용자가 본 적 없는 항목이 다음 단계로 넘어갑니다. 필터를 켜고 직접 고를 수는 있습니다 |
| 재실행 | 이전 선택을 **이어받지 않습니다** | 전부 선택된 상태로 시작합니다 |
| 취소 | 항목을 지우고 개수를 0으로 | 요청 자리와 러너 자리 두 곳에서 지웁니다 |
| 삭제 응답 | 204 No Content | |
| 문서 문체 | 국내 개발 문서 방식 | [`../CLAUDE.md`](../CLAUDE.md)에 규칙이 있고 기계 검사가 있습니다 |

---

## 마일스톤 2에서 정해진 것 — 수집

근거는 [`design/0002-collection.md`](design/0002-collection.md) 에 장별로 있습니다.

| | 결정 | 메모 |
|---|---|---|
| 실행 단위 | 파일 하나 = run 하나 | `con_collect_runs` 행 하나가 run 이고 키는 오케스트레이터가 계산한 `run_id` 입니다 (5장). 처음의 티켓 모델은 2026-09-03 에 걷어냈습니다 |
| 접수와 전송 | 나눕니다 | `POST /main/execute` 는 접수만 하고 202 로 즉시 응답합니다. 전송은 백그라운드 워커가 합니다. 같은 `run_id` 는 상태에 따라 4갈래로 처리합니다 (8장) |
| 산출물 위치 | **부르는 쪽이 `output_uri` 프리픽스로 정해 넘기고 파일 이름은 드라이버가 정합니다** | 중복 제출이 나도 같은 자리에 같은 결과가 쓰입니다. FTP 는 원본 이름, PostgreSQL 은 `schema.table.csv` 입니다 |
| 드라이버 계약 | `copy_all(source_path, open_sink)` 로 **밀어냅니다** | 처음에는 `read() -> AsyncIterator[bytes]` 로 끌어오는 계약이었습니다. `asyncpg` 의 COPY 가 밀어내는 API 라 반복자로 뒤집는 순간 큐·생산자 태스크·예외 전달이 붙었습니다 (7장) |
| JIRA 유형의 수집 | **됩니다.** 이슈 하나를 `issue.md`(primary) · 첨부 · 원본 JSON 등 파일 여럿으로 냅니다 | `open_session` 이 `JiraSession` 을 돌려주고, `copy_all` 이 `open_sink` 를 파일마다 부릅니다. `role` 이 `primary` 하나와 `artifact` 여럿으로 갈립니다 |
| 바이트가 가는 길 | 원천 → 로컬 임시 파일 → 스토리지 | 해시는 임시 파일에 쓰면서 같은 바이트로 계산합니다. 올린 뒤 다시 읽으면 그 사이에 바뀐 원천을 가리킵니다 |
| 동시 전송 제한 | 전역 8, 커넥션당 2 | 앞엣것은 우리 프로세스를, 뒤엣것은 고객 원천을 보호합니다 |
| 재시도 | 일시적 오류만 2회 더 | 연결 거부와 타임아웃은 실패가 아니라 아직입니다 |
| 업로드 실패 분류 | 연결 자체가 안 되면 `unreachable`(재시도), 닿았는데 거절당하면 `storage_failed`(비재시도) | 스토리지를 재시작하는 몇 초 때문에 항목이 영구 실패로 죽지 않게 합니다 |
| 타임아웃 | **조회에는 걸고 전송에는 걸지 않습니다** | COPY 는 소요 시간이 예측 불가합니다. 멈춘 전송은 클레임 만료가 회수합니다 |
| 스토리지 미설정 | 접수는 503, 전송 워커는 아예 안 띄웁니다 | 옮길 곳이 없는데 집으면 전부 `storage_failed` 로 기록되고 그것은 되돌릴 수 없습니다 |
| 완료 보고 | run 마다 콜백 1번 | 계약 모양 `{status, status_msg, output_uri, component_version}` 입니다. 유실되면 오케스트레이터의 타임아웃 회수가 같은 run 을 다시 보내고, 커넥터는 전송 없이 콜백만 다시 보냅니다 |
| 접속 정보를 어디서 읽나 | **오케스트레이터의 `ardp.orc_job_connection`** | 같은 DB 라 `ARDP_PG_DSN` 풀로 직접 읽습니다. 별도 DSN 이 없습니다 (13장). 조회 자체가 실패하면 503, 행이 없으면 400 입니다 |
| `doctor` 항목 | 설정 · 데이터베이스 · 오브젝트 스토리지 · 오케스트레이터 job_connection · 임시 디렉터리 | 미설정과 연결 실패와 정상이 서로 다른 출력을 냅니다. 스토리지 항목은 버킷이 실제로 있는지까지 봅니다 (4장) |

---

## 다음에 할 것

**이어받는 세션은 여기부터 읽으면 됩니다.**

### 1. 배포 전 확인

| 해야 할 일 | 메모 |
|---|---|
| 개발서버에 마이그레이션 002 · 003 적용 | `python -m src migrate`. 002 는 옛 `collections` · `collection_items` 를 지우고 `collect_runs` 를 만들고, 003 이 표 4개 · 인덱스 13개 · 제약 4개 · 시퀀스 3개에 `con_` 을 붙입니다. 2026-09-04 확인 결과 개발서버는 아직 전부 옛 이름입니다 |
| 오케스트레이터도 같이 올리는지 | **두 migrate 는 짝입니다.** 저쪽 `006_orc_prefix.sql` 이 `job_connection` 을 `orc_job_connection` 으로 바꾸고, 저쪽 Job 등록 SQL 은 우리 표를 `con_` 이름으로 조인합니다. 하나만 올리면 그쪽이 깨지고, 두 migrate 사이에는 등록이 멈춥니다 |
| 오케스트레이터 `migrate` 가 먼저 돌았는지 | `ardp.orc_job_connection` 이 없으면 접수가 전부 503 입니다. `doctor` 가 표시합니다 |
| `ARDP_CONNECTOR_URL` 이 8110 을 가리키는지 | 옛 커넥터(8100)에는 `/main/execute` 가 없어 404 이고, 오케스트레이터는 그것을 영구 실패로 기록합니다 |

### 2. 아직 안 만든 것

| 항목 | 메모 |
|---|---|
| `POST /deliver/execute` | 쓰기 방향(`copy_from`) 드라이버가 필요합니다. 루트 설계문서 0001 8장 |
| `job_connection` 계약 테스트 | 실제 DB 에 그 표와 커넥터가 읽는 3개 컬럼이 있는지 확인하는 검사입니다. 지금은 테스트 픽스처가 그 표를 흉내 냅니다 |
| 원천 미도달의 종착 | 커넥션 층 실패는 재시도 예산을 쓰지 않아 영원히 `queued` 로 남을 수 있습니다. 지금 종착은 오케스트레이터의 120분 타임아웃입니다 |

### 3. 미정 — 설계문서 0002 15장

| 미정 | 왜 먼저인가 |
|---|---|
| 압축 파일 해제를 누가 하나 | 커넥터가 맡으면 run 수가 등록 시점에 확정되지 않아 모델 자체를 바꾸는 작업이 됩니다 |
| `callback_url` 의 허용 호스트 제한 | 지금은 제한하지 않습니다. 내부망 전제가 언제까지 참인가의 문제입니다 |
| JIRA 선택 목록 조회의 호스트 제한 | 같은 질문이고 같은 답입니다. `POST /connection-types/jira/options/{key}` 도 임의의 `host` · `port` 로 TCP 수준 탐색을 허용합니다 |
| JIRA 수집 산출물 형식 | zip 하나인가 이슈 폴더인가를 협의 중입니다. 이 결정이 스캔 항목 단위까지 바꿉니다 |
| JIRA 유형의 머지 조건 | 레지스트리에 등록되어 `GET /connection-types` 에 뜨는데 포털의 등록 폼은 아직 FTP 와 PostgreSQL 만 그립니다. 포털 변경을 함께 낼지 등록을 미룰지 정해야 합니다 |
| 큰 파일 이어받기 | 3시간짜리 전송이 끊기면 처음부터 다시 합니다 |
| 완료된 수집 기록을 언제 지우나 | 스캔과 같은 문제입니다. 무한히 쌓입니다 |
| CSV 크기와 스캔이 기록한 크기의 차이 | 스캔은 `pg_total_relation_size` 를 기록했는데 CSV 크기와 다릅니다 |

---

## 아직 안 정한 것

[`design/0001-connection-management.md`](design/0001-connection-management.md) §18 과
[`design/0002-collection.md`](design/0002-collection.md) 15장에 전부 있습니다.
그중 이 자리에서 다시 짚어 두는 것입니다.

- **스캔에 소유가 없습니다.** `scan_id`를 아는 쪽이 조회·취소·삭제를 다 할 수 있고,
  id가 순차 정수라 추측도 됩니다. 정상 동선(화면이 자기 `scan_id`를 들고 조회)은
  성립하지만 접근 제한은 없습니다. 수집의 티켓 번호도 같습니다.
- **스캔 실패 사유에 안정적인 코드가 없습니다.** 백그라운드에서 실패하므로 HTTP 응답이
  아니라 `scans.error` 문자열로만 남습니다. 수집에는 `CollectErrorCode` 를 붙였습니다.
- **하위 폴더를 건너뛴 스캔을 완료로 보고해도 되는지** 안 정했습니다.
- **동시에 온 두 재실행**이 둘 다 통과할 수 있습니다.
- **자격증명 암호화**를 언제 되돌릴지, 키를 어디서 받을지.

---

## 알려진 것 중 안 고친 것

전체 리뷰가 찾았고 사용자가 우선순위를 정해 주요한 것은 고쳤습니다. 남은 것들입니다.

### 마일스톤 2 (수집)

- **커넥션 층 실패에 종착점이 없습니다.** `open_session` 이 `unreachable` 로 실패하면
  재시도 예산을 쓰지 않습니다. 그래서 원천이 영구히 안 뜨면 그 항목들이 영원히
  `queued` 로 남고 요청이 종단 상태에 도달하지 않습니다. 규칙과는 일치하지만,
  **누가 그 종착을 맡는지가 아직 어디에도 적혀 있지 않습니다.**
- **FTP 세션에 소켓 누수가 남아 있습니다.** `drivers/ftp.py` 의
  `ftp = await asyncio.to_thread(connect)` 가 취소되면 스레드는 접속을 마치는데
  받을 주인이 없어 아무도 닫지 않습니다. 스토리지 미설정 시 워커를 안 띄우게 하면서
  창이 좁아졌지만 0 이 된 것은 아닙니다.

### 마일스톤 1 (커넥션과 스캔)

- **FTP 의 passive 모드가 막힌 경우를 연결 테스트가 못 잡습니다.** `NLST` 를 지우면서
  데이터 커넥션을 아예 안 열게 됐는데, passive 포트가 방화벽에 막히는 것은 그 커넥션을
  실제로 열어 봐야 드러납니다. 그런 원천은 **연결 테스트가 통과한 뒤 스캔에서 처음
  실패합니다.** `is_ssl` 처럼 `is_passive` 설정이 맞는지 검증하는 자리가 지금 없습니다.
- **연결 테스트의 `code` 를 커넥션 행에 저장하지 않습니다.** 목록에서 `status=error` 인
  커넥션이 왜 error 인지는 `last_error` 문자열로만 남습니다. 화면이 배지로 보여주려면
  `connections.last_error_code` 컬럼이 필요합니다.
- **마지막 페이지를 넘긴 `page` 를 안 막습니다.** 빈 목록에 `page=5` ·
  `total_pages=1` 이 같이 나갑니다. 흔한 REST 동작이고 422 로 바꾸면 오히려
  클라이언트가 깨집니다. 그대로 둡니다.

---

## 문서 지도

| 알고 싶은 것 | 어디 |
|---|---|
| 왜 그렇게 정했나 (커넥션 · 스캔) | [`design/0001-connection-management.md`](design/0001-connection-management.md) |
| 왜 그렇게 정했나 (수집) | [`design/0002-collection.md`](design/0002-collection.md) |
| 남이 나를 부르는 법 | [`contract/api.md`](contract/api.md) |
| 무엇을 어떤 순서로 만들었나 | [`plan/0001-connection-and-scan.md`](plan/0001-connection-and-scan.md) · [`plan/0002-collection.md`](plan/0002-collection.md) — 고쳐 쓰지 않고 쌓는 기록입니다 |
| 규칙과 문체 | [`../CLAUDE.md`](../CLAUDE.md) |
| 띄우는 법 · 실패 모드 | [`../README.md`](../README.md) |

작업 과정의 판단 근거는 `.superpowers/sdd/0002-collection/progress.md`에 있습니다.
git에 올라가지 않는 기록이라 이 PC에만 있습니다.
