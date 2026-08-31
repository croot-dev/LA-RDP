# `ardp-connector-v2` — 작업결과서

> **계획** — [`plan.md`](plan.md) · **설계** — [`docs/design/0002-collection.md`](../../../backend/ardp-connector-v2/docs/design/0002-collection.md)

**실제로 어떻게 구현됐나와 이슈를 적는 자리입니다.** 작업 ID 는 `plan.md` 와 같은 것을
씁니다. 지우지 않습니다. 다시 손대면 새 항목으로 **insert** 합니다.

**결과 없는 계획은 진행 중이지 완료가 아닙니다.** 부분 성공을 성공이라 하지 않습니다.

---

## `CV2-0002` — 마일스톤 2: 수집

| | |
|---|---|
| 상태 | **완료 (2026-08-28)** |
| 브랜치 | `feat/connector-v2-collection` — Task 하나에 커밋 하나 |
| 검사 | `uv run --extra dev pytest -q` **346 passed**, 158초 · 경고 0 · `ruff check` · `ruff format --check` · `mypy src` 전부 clean |
| 실제 인프라 확인 | 개발서버 Postgres(10.240.1.10:5500)와 SeaweedFS(10.240.1.10:8333)에 `doctor` · `demo` 를 돌려 수집 한 건이 실제로 올라가는 것까지 확인했습니다 |

### 작업 ID 별 결과

### T01 · `CV2-0002-T01` · IF 없음 — 마이그레이션과 열거형

| | |
|---|---|
| **계획은** | [`plan.md` T01](plan.md) |
| **실제는** | `migrations/007_create_collections.sql` 로 `collections` · `collection_items` 신설. `enums.py` 에 `CollectionStatus` · `ItemStatus` · `CollectErrorCode` · `RETRYABLE_ERROR_CODES` · `TERMINAL_ITEM_STATUS` (커밋 `482f6cf`) |
| **계획과 달라진 것** | 없습니다 |
| **이슈** | `CollectionStatus.DONE` 이 이때 선언됐는데 끝까지 쓰이지 않았습니다. 아래 [D-6](#d-6-collectionsstatus-가-done-으로-바뀌지-않습니다) |
| **무엇이 초록인가** | `tests/unit/test_collect_enums.py` · `tests/integration/test_migrate.py`(설계서 DDL 과 실제 스키마 대조) |

### T02 · `CV2-0002-T02` · IF 없음 — 설정

| | |
|---|---|
| **계획은** | [`plan.md` T02](plan.md) |
| **실제는** | `config.py` 에 설정 18개, `.env.example` 에 같은 18개. 관계 검증 3개를 `_bounds_make_sense_together` 에 추가 (커밋 `411df87` · `718675b`) |
| **계획과 달라진 것** | 아키텍처 검사의 설정 이름 정규식(`[a-z_]+`)이 `s3_endpoint` 처럼 숫자 든 이름을 선언으로도 못 잡는 사각지대를 발견해 같이 고쳤습니다 |
| **이슈** | `orchestrator_pg_dsn` 만 배선 없이 남겨 `PENDING_SETTINGS` 에 등록했습니다. T11 에서 `doctor` 가 읽으면서 목록이 비었습니다 |
| **무엇이 초록인가** | `tests/unit/test_config.py` · `tests/architecture/test_rules.py::test_no_setting_is_declared_and_then_ignored` |

### T03 · `CV2-0002-T03` · IF 없음 — 저장소

| | |
|---|---|
| **계획은** | [`plan.md` T03](plan.md) |
| **실제는** | `repositories/collections.py` — 접수 · `FOR UPDATE SKIP LOCKED` 선점 · 정산 · `requeue_stale` · 보고 대상 조회 (커밋 `62f627f` · `a5a35fa`) |
| **계획과 달라진 것** | `mark_succeeded` · `mark_failed` 에 status 가드를 추가했습니다. 가드가 없으면 회수된 뒤 늦게 도착한 결과가 남의 상태를 덮습니다 |
| **이슈** | 없습니다 |
| **무엇이 초록인가** | `tests/integration/test_collection_repository.py` — 진짜 Postgres 위 |

### T04 · `CV2-0002-T04` · IF 없음 — 오브젝트 스토리지 어댑터

| | |
|---|---|
| **계획은** | [`plan.md` T04](plan.md) |
| **실제는** | `storage.py` — `ObjectStore.upload` · `is_configured` · `parse_s3_uri`. path-style 강제 (커밋 `4372424`) |
| **계획과 달라진 것** | 없습니다 |
| **이슈** | T11 에서 `list_buckets()` 를 더했습니다 |
| **무엇이 초록인가** | `tests/unit/test_storage.py` — `moto` 로 인프로세스 S3 |

### T05 · `CV2-0002-T05` · IF 없음 — 드라이버 세션과 FTP 전송

| | |
|---|---|
| **계획은** | [`plan.md` T05](plan.md) |
| **실제는** | `drivers/base.py` 에 `Sink` · `Session` · `Driver.open_session`, `drivers/ftp.py` 에 `FtpSession.copy_to` (커밋 `e21cb92`) |
| **계획과 달라진 것** | **계약을 끌어오기에서 밀어내기로 바꿨습니다.** 아래 [D-1](#d-1-드라이버-계약을-끌어오기에서-밀어내기로-바꿨습니다) |
| **이슈** | `ftp = await asyncio.to_thread(connect)` 의 소켓 누수가 남았습니다. 아래 [D-3](#d-3-ftp-세션에-소켓-누수가-남아-있습니다) |
| **무엇이 초록인가** | `tests/integration/test_ftp_session.py`(`pyftpdlib` 서버) · `tests/unit/test_collect_error_mapping.py` |

### T06 · `CV2-0002-T06` · IF 없음 — PostgreSQL 테이블 내보내기

| | |
|---|---|
| **계획은** | [`plan.md` T06](plan.md) |
| **실제는** | `PostgresSession.copy_to` — `COPY (SELECT * FROM ...) TO STDOUT WITH (FORMAT csv, HEADER true)`. 존재 확인을 `pg_class` 로 옮겨 구체화 뷰 포함 (커밋 `f749c39`) |
| **계획과 달라진 것** | 전송에 벽시계 타임아웃을 걸지 않되 **카탈로그 조회에는 겁니다.** 아래 [D-4](#d-4-timeout_seconds-의-적용-범위를-좁혔습니다) |
| **이슈** | SQL 안전 검사의 범위를 `src/connector` 전체로 넓히면서 `copy_to` 의 이름 조립이 잡혔습니다. `noqa` 로 덮지 않고 `_SQL_SAFE_BY_REVIEW` 에 사유와 함께 등록했습니다 |
| **무엇이 초록인가** | `tests/integration/test_postgres_session.py` · `tests/unit/test_postgres_error_mapping.py` · `tests/architecture/test_rules.py::test_no_unsafe_sql_reaches_the_database` |

### T07 · `CV2-0002-T07` · IF 없음 — 전송 한 건

| | |
|---|---|
| **계획은** | [`plan.md` T07](plan.md) |
| **실제는** | `services/collections.py` 의 `transfer_one` · `_Hashing` · `_of_upload_exception` (커밋 `ecd0746`) |
| **계획과 달라진 것** | 계획에 없던 테스트 둘을 추가로 요구받았습니다. 아래 [D-5](#d-5-계획에-없던-것을-작업-중에-추가로-요구했습니다) |
| **이슈** | 업로드 실패를 갈라 분류하기로 여기서 정했고, 그 결정이 설계문서 10장의 표와 어긋난 채로 남아 T11 에서 표를 고쳤습니다 |
| **무엇이 초록인가** | `tests/integration/test_transfer.py`(FTP + `moto`) · `tests/unit/test_collections_error_mapping.py` |

### T08 · `CV2-0002-T08` · IF 없음 — 워커와 디스패처

| | |
|---|---|
| **계획은** | [`plan.md` T08](plan.md) |
| **실제는** | `CollectRunner` — 디스패처 · 워커 · 두 층 동시 전송 제한 · 클레임 갱신 · 지수 백오프 · `_settle_all_waiting` (커밋 `b4fe9fe`) |
| **계획과 달라진 것** | 없습니다 |
| **이슈** | 커넥션 층 실패가 재시도 예산을 안 쓰면서 종착점이 사라졌습니다. 아래 [D-2](#d-2-커넥션-층-실패에-종착점이-없습니다) |
| **무엇이 초록인가** | `tests/integration/test_collect_runner.py` — `tick_once` 로 한 주기를 밖에서 부릅니다. sleep 으로 재는 테스트는 느린 기계에서 흔들립니다 |

### T09 · `CV2-0002-T09` · IF 없음 — 완료 보고

| | |
|---|---|
| **계획은** | [`plan.md` T09](plan.md) |
| **실제는** | 콜백(`httpx`)과 폴링. `component_version` 을 `importlib.metadata` 로 읽어 보고에 실음 (커밋 `9a1dbdd`) |
| **계획과 달라진 것** | 없습니다 |
| **이슈** | `callback_url` 의 허용 호스트를 제한하지 않습니다. 내부망 전제가 언제까지 참인가가 미정입니다 |
| **무엇이 초록인가** | `tests/integration/test_collect_report.py` — `httpx.MockTransport` |

### T10 · `CV2-0002-T10` · IF 없음 — API

| | |
|---|---|
| **계획은** | [`plan.md` T10](plan.md) |
| **실제는** | `api/collections.py` 의 라우트 5개. `CollectRunner` 를 lifespan 에서 기동하고, 스토리지가 없으면 안 띄웁니다 (커밋 `adc407e` · `f7585d0`) |
| **계획과 달라진 것** | `collection_id` 가드를 계획 밖에서 요구받았습니다. 아래 [D-5](#d-5-계획에-없던-것을-작업-중에-추가로-요구했습니다) |
| **이슈** | `collections.status` 를 `done` 으로 바꾸는 코드가 어느 Task 에도 배정되지 않았습니다. 아래 [D-6](#d-6-collectionsstatus-가-done-으로-바뀌지-않습니다) |
| **무엇이 초록인가** | `tests/integration/test_collections_api.py` · `tests/contract/test_openapi_snapshot.py` |

### T11 · `CV2-0002-T11` · IF 없음 — doctor 와 실행 문서

| | |
|---|---|
| **계획은** | [`plan.md` T11](plan.md) |
| **실제는** | `__main__.py` 에 `doctor`(5항목)와 `demo` 를 **신설**. `storage.py` 에 `list_buckets()`. `README.md` · `docs/STATUS.md` · 설계문서 0001·0002 · `.env.example` · `Makefile` 갱신. 이 폴더(`plan.md` · `result.md` · `README.md`) 신설 (커밋 `24b5b63`) |
| **계획과 달라진 것** | **`doctor` 와 `demo` 가 아예 없었습니다** — 계획은 확장한다고 적었지만 만드는 작업이었습니다. 그리고 `doctor` 가 `orchestrator_pg_dsn` 을 읽게 되면서 `PENDING_SETTINGS` 를 비웠습니다(조회 경로는 여전히 안 바꿨습니다) |
| **이슈** | `demo` 는 개발서버 스토리지의 첫 버킷에 객체 하나(`demo/ardp.schema_migrations.csv`)를 남깁니다. 매번 같은 자리에 덮어씁니다 |
| **무엇이 초록인가** | `tests/unit/test_doctor.py`(10) · `tests/integration/test_doctor.py`(3). 구현을 지워 실제로 빨개지는 것까지 확인했습니다 |

### 무엇이 초록인가

| 검사 | 무엇을 지키나 |
|---|---|
| `tests/architecture/test_rules.py` 26개 | 설정을 `os.getenv` 로 읽지 않는다 · DDL 이 파이썬에 없다 · SQL 이 `repositories/` 밖에 없다 · 드라이버가 우리 테이블을 안 본다 · 선언만 되고 안 읽히는 설정이 없다 · 사용자 대면 문서에 번역투 강조 기호가 없다 |
| `tests/integration/` | 진짜 Postgres · `pyftpdlib` FTP 서버 · `moto` S3 위에서 돕니다. 대역을 두지 않습니다 |
| `tests/contract/test_openapi_snapshot.py` | 라우트를 고치고 `make openapi` 를 안 돌리면 빨개집니다 |
| `python -m connector doctor` · `demo` | 개발서버 실물에 대고 돌렸습니다 |

---

## 어긋남 — 계획이나 설계와 실제가 다른 것

> **어긋남 자체는 잘못이 아닙니다.** 만들면서 알게 되는 것이 있습니다.
> 잘못은 어긋난 채로 두는 것입니다. 여기 적고 **회의에서 정합니다.**

### 열린 항목

#### D-1. 드라이버 계약을 끌어오기에서 밀어내기로 바꿨습니다

| | |
|---|---|
| **설계는** | 처음 쓴 [설계문서 0002 7장](../../../backend/ardp-connector-v2/docs/design/0002-collection.md) 이 `Session.read(source_path) -> AsyncIterator[bytes]` 로 정했습니다 |
| **실제는** | `Session.copy_to(source_path, sink) -> None` 입니다. 드라이버가 `sink.write` 를 부르며 밀어냅니다 |
| **왜 갈렸나** | **FTP 의 자연스러운 모양을 계약으로 삼고 PostgreSQL 이 거기 맞는지 확인하지 않았습니다.** `asyncpg` 의 COPY 는 `output=` 으로 밀어내는 API 라, 반복자로 뒤집으려면 큐 하나와 생산자 태스크 하나, 그 태스크의 예외를 소비자로 옮기는 배관, 소비자가 일찍 끊었을 때의 태스크 정리가 전부 필요했습니다. 실제로 구현했더니 그 이음매에서 `CancelledError` 로 인한 데드락과 읽기 중단 뒤 세션이 죽는 문제가 나왔습니다 |
| **어느 쪽이 옳은가** | **실제입니다.** 계약을 밀어내기로 바꾸자 그 넷이 전부 없어졌습니다. FTP 쪽은 손해가 없습니다. 스레드 안 `recv` 루프가 `yield` 대신 `sink.write` 를 부르면 되고, 스레드에서 읽은 것을 이벤트 루프로 넘기던 배관이 오히려 사라졌습니다 |
| **포기한 것** | 받는 쪽이 흐름을 조절하는 것입니다. 지금은 받는 쪽이 임시 파일 하나뿐이라 조절할 것이 없습니다. 원천이 스토리지로 직접 흘러가는 구조로 바꾸게 되면 그때 다시 봐야 합니다 |
| **결론** | 설계문서 7장을 그렇게 고쳤고 근거도 같이 적었습니다. **커밋 히스토리에는 이 전환이 보이지 않습니다** — Task 단위로 squash 했기 때문입니다. 그래서 이 항목이 남습니다 |

#### D-2. 커넥션 층 실패에 종착점이 없습니다

| | |
|---|---|
| **설계는** | 규칙은 연결 거부와 타임아웃을 실패가 아니라 아직으로 다루는 것입니다 (ADR 0011). 설계문서 6장도 재시도 예산을 그렇게 씁니다 |
| **실제는** | `open_session` 이 `unreachable` 로 실패하면 그 커넥션의 대기 항목 전부를 `count_retry=False` 로 미룹니다 (`services/collections.py` 의 `_settle_all_waiting`). **재시도 예산을 쓰지 않습니다** |
| **왜 갈렸나** | 접속이 안 섰다는 것은 그 항목들이 시도된 적이 없다는 뜻입니다. 시도되지 않았다는 바로 그 이유로 예산을 깎으면, 원천이 20초(5초 + 15초 백오프) 안 뜨는 것만으로 그 커넥션의 대기 항목 전체가 `failed` 가 됩니다. 고치기 전에 실제로 그랬습니다 |
| **그래서 무엇이 남았나** | **원천이 영구히 안 뜨면**(호스트명 오타 · 폐기된 서버 · DNS 실패) 그 항목들이 **영원히 `queued` 로 남고 요청이 종단 상태에 도달하지 않습니다.** 화면은 계속 진행 중으로 보입니다 |
| **어느 쪽이 옳은가** | **실제가 규칙과 일치합니다.** 되돌리자는 것이 아닙니다 |
| **결론** | **미정.** 영원히 대기하는 항목을 누가 끝내는가가 아직 어디에도 적혀 있지 않습니다. 오케스트레이터가 job 단위 만료로 그 종착을 맡는 것이 자연스럽지만, 그 문장이 `contracts/interface.md` 에도 오케스트레이터 설계에도 없습니다. **회의 안건입니다** |

#### D-3. FTP 세션에 소켓 누수가 남아 있습니다

| | |
|---|---|
| **설계는** | 종료 신호를 받으면 진행 중인 전송을 유예 시간만큼 기다리고, 남은 것은 다음 기동에서 회수합니다. 자원은 `try/finally` 로 반드시 정리합니다 |
| **실제는** | [`drivers/ftp.py:219`](../../../backend/ardp-connector-v2/src/connector/drivers/ftp.py) 와 `:270` 의 `ftp = await asyncio.to_thread(connect)` 입니다. 이 `await` 가 취소되거나 종료 유예에서 포기되면 **스레드는 `connect()` 를 마치고 `ftplib.FTP` 객체를 만들지만 받을 주인이 없어 아무도 `close()` 하지 않습니다** |
| **왜 갈렸나** | `to_thread` 로 감싼 함수의 반환값은 `await` 가 성립해야 손에 들어옵니다. 취소는 그 사이에 일어납니다. 같은 자리에서 `login()` 이 실패하는 경우는 이미 막아 두었지만(`connect` 안의 `try/except`), 취소는 그 밖입니다 |
| **어느 쪽이 옳은가** | **설계입니다.** 고객 FTP 서버 입장에서는 우리가 접속을 열어 두고 안 닫는 것입니다 |
| **드러난 곳** | Task 10 에서 전체 스위트가 5회 중 3회 빨개진 원인이었습니다. 스토리지 미설정이면 전송 워커를 안 띄우게 하면서 창이 좁아졌지만 **0 이 된 것은 아닙니다** |
| **결론** | 구현 수정. 스레드 안에서 만든 객체를 `await` 밖으로 안전하게 넘기는 방법(예를 들어 취소를 감지하면 그 자리에서 닫는 래퍼)이 필요합니다 |

#### D-4. `timeout_seconds` 의 적용 범위를 좁혔습니다

| | |
|---|---|
| **계획은** | [`docs/plan/0002-collection.md`](../../../backend/ardp-connector-v2/docs/plan/0002-collection.md) Task 6 이 `timeout_seconds` 는 접속을 세우는 데만 씁니다라고 적었습니다 |
| **실제는** | 접속과 **카탈로그 조회**에 걸고, COPY 전송에는 걸지 않습니다 |
| **왜 갈렸나** | 그 문장의 근거는 COPY 전송 시간이 예측 불가하다는 것이지 카탈로그 조회가 아니었습니다. 문장이 넓어서 조회까지 면제하는 것으로 읽혔고, 실제로 `copy_to` 의 존재 확인이 락 뒤에 걸린 원천에서 영구히 매달릴 수 있는 경로가 생겼습니다. Task 6 에서 고쳤습니다 |
| **어느 쪽이 옳은가** | **실제입니다.** 조회에는 걸고 전송에는 걸지 않는다가 정확한 문장입니다 |
| **결론** | 설계문서 0002 7장에 그렇게 좁혀 적었습니다. `docs/plan/` 은 insert-only 기록이라 원문을 고치지 않았습니다 |

#### D-5. 계획에 없던 것을 작업 중에 추가로 요구했습니다

| | |
|---|---|
| **계획은** | `docs/plan/0002-collection.md` 의 Task 7 과 Task 10 에 아래 셋이 없었습니다 |
| **실제는** | Task 7 에 테스트 둘, Task 10 에 가드 하나가 들어갔습니다 |
| **무엇** | 업로드가 실패해도 임시 파일이 남지 않는다(`test_the_temp_file_is_gone_after_an_upload_failure`) · 전송이 중간에 끊기면 올리지 않는다(`test_a_transfer_that_fails_partway_does_not_upload`) · `collection_id` 를 주면서 나머지 값을 다르게 보내면 400 |
| **왜 갈렸나** | 계획을 쓸 때 임시 파일 정리는 성공 경로만 생각했고, 이어 붙이기 요청이 다른 커넥션을 가리키는 경우를 생각하지 않았습니다 |
| **어느 쪽이 옳은가** | **추가한 쪽입니다.** 셋 다 조용한 실패를 막는 자리입니다 |
| **결론** | 반영 완료. 계획과 결과가 갈린 자리라 기록으로 남깁니다 |

#### D-6. `collections.status` 가 `done` 으로 바뀌지 않습니다

| | |
|---|---|
| **설계는** | [설계문서 0002 10장](../../../backend/ardp-connector-v2/docs/design/0002-collection.md) 이 항목이 전부 종료 상태가 되면 `done` 이라고 적었고, `enums.py` 의 `CollectionStatus` docstring 도 같은 말을 합니다 |
| **실제는** | `CollectionStatus.DONE` 은 선언되어 있지만 **그 값을 쓰는 코드가 없습니다.** 요청 행은 `running` 인 채로 남습니다 |
| **왜 갈렸나** | 요청이 끝났는지는 항목 상태와 건수로 알 수 있어서, 요청 행을 갱신하는 코드가 어느 Task 에도 배정되지 않았습니다. 항목이 10만 건이면 매번 세는 비용도 따져야 합니다 |
| **어느 쪽이 옳은가** | **미정입니다.** 판정을 오케스트레이터가 항목별 결과로 한다면 요청 단위 상태는 편의 값이고, 화면이 그것을 본다면 필요합니다 |
| **결론** | [`docs/contract/api.md`](../../../backend/ardp-connector-v2/docs/contract/api.md) 에는 **사실대로** 적혀 있습니다(지금은 `done` 으로 바뀌지 않는다, 대안은 항목 상태와 건수로 판정). 설계문서와 열거형 docstring 이 그와 어긋난 채로 남아 있습니다. 어느 쪽으로 맞출지가 회의 안건입니다 |

#### D-7. `contracts/interface.md` 에 이 컴포넌트가 없습니다

| | |
|---|---|
| **리포 규칙은** | 컴포넌트 간 인터페이스의 정본은 `contracts/interface.md` 이고, 계약에 있는 기능은 단위 테스트에도 있어야 합니다(IF-ID) |
| **실제는** | 이 컴포넌트의 항목이 없습니다. `ardp-app-api` 의 중계표도 옛 커넥터(:8100)를 가리키고, 오케스트레이터 담당표에도 없습니다 |
| **왜 갈렸나** | 연결 작업(누가 이 컴포넌트를 부르게 할 것인가)과 수집 구현 중 무엇을 먼저 할지 물었고, **수집을 먼저 하기로 정했습니다 (2026-08-26).** 연결은 옛 커넥터와 v2 가 같이 떠 있는 기간을 어떻게 다룰지와 얽혀 있어 회의 결정이 필요합니다 |
| **어느 쪽이 옳은가** | 순서 결정 자체는 사용자가 정한 것입니다. 다만 **지금 이 컴포넌트는 만들어졌는데 아무도 못 부르는 상태**입니다 |
| **결론** | **회의 안건.** 정해지면 `contracts/interface.md` 등록 → IF-ID 부여 → [`plan.md`](plan.md) 에 화면 ID 를 앞에 붙인 작업 ID 로 insert 순서입니다 |

### 닫힌 항목

아직 없습니다.

## 라이브러리 동작에서 온 함정

구현 중에 라이브러리 소스를 읽어야만 알 수 있었던 것들입니다. **이름만 보고
짐작하면 틀리는 자리**라 남깁니다. 다음에 이 코드를 만질 때 되돌리기 쉬운 결정들이
여기 걸려 있습니다.

### asyncpg 는 sink 예외 위에 자기 예외를 덧씌우고, 취소를 무한정 기다립니다

`copy_from_query(output=sink)` 에서 sink 가 예외를 던지면 asyncpg 가 COPY 취소를
**새 접속으로** 보내고 `cancel_waiter` 를 **타임아웃 없이** 기다립니다. 실측으로
그 뒤의 `fetchval` 과 `close` 가 전부 정지하는 것을 확인했습니다.

그래서 `PostgresSession` 은 sink 예외를 asyncpg 안으로 넘기지 않습니다.
`_MarkingSink` 가 표시만 하고 다시 던지며, `_kill` 이 `conn.terminate()` 로
접속을 즉시 끊고 세션을 죽은 것으로 표시합니다. 다음 `copy_to` 는 `unreachable`
로 거절되고, 그 코드는 재시도 대상이라 그 항목은 다시 시도됩니다.

가두고 남은 바이트를 버리는 방식도 검토했으나 **비용이 테이블 크기에 정비례**
합니다. 실측 — 460MB·200만 행에서 드레인 7.13초(`write` 23305회) 대
`terminate()` 0.00초(1회).

FTP 는 반대로 세션을 살립니다. 제어 채널이 데이터 채널과 따로 있어서
`voidresp()` 로 정리할 수 있기 때문입니다. **두 드라이버의 실패 뒤 거동이 다른
것은 프로토콜 차이이지 실수가 아닙니다.**

### botocore 의 `ReadTimeoutError` 는 `ConnectionError` 하위가 아닙니다

`HTTPClientError` 를 상속합니다. 그래서 "연결 못 함"을 잡으려고
`except BotoConnectionError` 만 쓰면 읽기 타임아웃이 빠집니다.

`_of_upload_exception`(업로드 실패 분류)과 `doctor` 의 스토리지 점검이 **둘 다**
`(BotoConnectionError, ReadTimeoutError)` 튜플을 씁니다. 한쪽만 고치면 전송은
재시도하는데 `doctor` 는 "자격증명을 보라"고 안내하는 상태가 됩니다.

`except` 절은 `X | Y` 를 못 받습니다. 튜플이어야 합니다.

### 파이썬 버퍼드 쓰기의 마지막 플러시는 `with` 블록을 나갈 때 일어납니다

```python
with tmp.open("wb") as fh:
    await session.copy_to(item.source_path, sink)   # 드라이버의 except 는 여기까지
# ← close() 의 ENOSPC 는 여기서 난다
```

그래서 드라이버 안의 `errno == 28` 검사가 **디스크 부족을 못 잡습니다.** 그것이
서비스 층 catch-all 에 잡히면 `unknown`(비재시도)이 되어, 디스크가 찬 동안 그
커넥션의 대기 항목이 차례로 영구 실패합니다.

`_of_temp_file_exception` 이 `services/` 에 있는 이유입니다 — 임시 파일은 원천도
스토리지도 아닌 **우리 로컬 디스크**라 그 자리가 맞습니다.

### S3 객체는 원자적이지만 로컬 임시 파일은 아닙니다

설계문서 6장이 "같은 `output_uri` 에 다시 써도 안전하다"로 중복 전송을 허용하는데,
그 논증은 **S3 에서만** 참입니다. 워커 둘이 같은 임시 경로를 열면 바이트가 섞이고
각자는 자기가 쓴 것만으로 해시를 계산합니다. 게다가 `mark_succeeded` 의
`status='running'` 가드 때문에 한 번만 기록되어 **아무도 두 번 처리됐다는 것을
모릅니다.**

임시 파일 이름에 시도별 `uuid` 가 붙어 있는 것이 그 때문입니다. 이름을 티켓
번호만으로 되돌리면 그 사고가 되살아납니다.
