# `ardp-connector` 설계문서 2: 수집

| | |
|---|---|
| 작성일 | 2026-08-27 |
| 상태 | 구현됨. 입구는 루트 [`docs/design/0001`](../../../../docs/design/0001-job-registration-and-collection.md) 로 확정했습니다 (2026-09-03) |
| 대상 | 두 번째 마일스톤. 원천의 파일과 테이블을 오브젝트 스토리지로 옮깁니다 |
| 앞 문서 | [`0001-connection-management.md`](0001-connection-management.md) |

---

## 1. 이 문서가 정하는 것

첫 마일스톤에서 이 서비스는 목록만 만들었습니다. 원천에 접속해서 파일이나 테이블이
무엇이 있는지 조회하고, 그중 무엇을 처리할지 선택하는 것까지가 범위였습니다.
바이트를 옮기지는 않았습니다.

이 문서는 실제 수집을 정합니다. 오케스트레이터가 파일 목록을 보내면 커넥터가 원천에서
읽어 오브젝트 스토리지에 적재하고, 파일마다 결과를 알려주는 기능입니다.

**엔진과 입구를 나누어 적습니다.** 엔진은 큐, 워커, 전송, 보고처럼 커넥터 안에서
완결되는 부분입니다. 입구는 오케스트레이터가 어떤 값을 보내고 커넥터가 접속 정보를
어디서 읽는가이고, 처음에는 미정이었다가 루트 설계문서 0001 로 확정됐습니다.
그 결정으로 바뀐 것은 13장에 모아 두었습니다.

---

## 2. 시나리오

Job 등록부터 수집 완료까지의 흐름입니다. 전체는 루트 설계문서 0001 에 있고 여기는
커넥터가 보는 부분입니다.

```
1. 오케스트레이터가 Job 을 등록합니다
      커넥터의 scans · scan_items 를 조인해 파일 1건마다 run 을 만들고,
      그 시점의 접속 정보를 ardp.orc_job_connection 에 사본으로 굳힙니다

2. 오케스트레이터가 커넥터에 수집을 요청합니다 (파일 1건에 1번)
      POST /main/execute { input_uri, output_uri, callback_url, parameters }
      parameters.job_connection_id 가 어느 사본으로 접속할지를 말합니다
      run_id 는 callback_url 의 경로에 실려 옵니다

3. 커넥터가 처리합니다
      run_id 로 이미 받은 요청인지 보고 큐에 넣습니다
      워커가 job_connection 사본을 읽어 원천에 접속하고 항목을 옮깁니다
      output_uri 프리픽스 아래에 드라이버가 정한 이름으로 놓습니다

4. 완료를 알립니다
      run 마다 callback_url 로 1번 보냅니다
      오케스트레이터가 run 을 COMPLETED 나 FAILED 로 확정하고 다음 단계 run 을 만듭니다
```

**커넥터는 Job 을 모릅니다.** 커넥터가 다루는 식별자는 오케스트레이터가 준 `run_id`
와 `job_connection_id` 뿐입니다. 어느 것도 해석하지 않습니다. 이 원칙은 첫
마일스톤에서 스캔에 `job_id` 를 두지 않기로 한 것과 같습니다.

---

## 3. 범위

| 넣습니다 | 넣지 않습니다 |
|---|---|
| FTP 파일 수집 | 압축 파일 해제 |
| PostgreSQL 테이블을 CSV 로 내보내기 | 큰 테이블 분할 |
| run 단위 접수와 콜백 보고 | 배포(outbound) |
| 콜백 | 큰 파일 이어받기 |
| 같은 run 의 재제출 처리 | 완료된 수집 기록 자동 정리 |
| | 취소. 루트 설계문서 0001 의 미정 항목입니다 |
| 일시적 오류를 짧게 다시 시도 | 실패한 파일을 다시 수집할지 판단하는 일 |

마지막 줄이 헷갈리기 쉬워 덧붙입니다. 커넥터는 연결 거부나 시간 초과 같은 일시적
오류를 몇 번 다시 시도합니다. 그래도 안 되면 실패로 보고하고 거기서 손을 뗍니다.
그 파일을 다시 수집할지 포기할지는 오케스트레이터가 정합니다.

**압축 파일은 그대로 적재합니다.** 해제를 누가 할지는 정해지지 않았고, extractor 가
하지 않는다는 것만 정해졌습니다. 15장에 미정으로 올립니다.

**테이블 하나가 CSV 파일 하나가 됩니다.** 분할하지 않습니다. 스캔이 이미 테이블 하나를
항목 하나로 조회했고, 분할하면 run 수가 등록 시점에 확정되지 않습니다.

---

## 4. 경계

첫 마일스톤에서 이 서비스가 접근하는 외부는 원천 하나뿐이었습니다. 수집은 세 개를
더합니다.

| 새 의존 | 용도 | 없을 때 |
|---|---|---|
| 오케스트레이터의 `job_connection` 표 (같은 DB, 읽기) | 접속 정보 사본을 조회합니다 | 접수가 503 입니다. 오케스트레이터 `migrate` 가 돌면 됩니다 |
| 오브젝트 스토리지 (쓰기) | 파일을 적재합니다 | 옮길 곳이 없습니다 |
| 오케스트레이터 HTTP (송신) | 완료 콜백을 보냅니다 | 보고가 쌓였다가 살아나면 순서대로 나갑니다. 수집 자체는 동작합니다 |

앞의 둘이 없으면 수집이 동작하지 않습니다. 그래도 **서비스는 기동해야 하고 커넥션
관리와 스캔은 정상 동작해야 합니다.** 수집 API 만 503 을 반환합니다. 형제 컴포넌트가
없어도 혼자 뜬다는 것이 이 저장소의 대전제입니다.

`doctor` 가 세 항목을 각각 표시합니다. 연결 실패 한 줄로 끝내면 셋 중 무엇이 문제인지
알 수 없어 설정을 세 번 고치게 됩니다.

---

## 5. 데이터 모델

테이블 하나를 추가합니다. `con_collect_runs` 가 곧 큐입니다.

처음에는 `collections`(요청)와 `collection_items`(티켓) 두 계층이었습니다. 루트
[`docs/design/0001`](../../../../docs/design/0001-job-registration-and-collection.md) 에서
오케스트레이터가 파일 1건마다 요청을 보내고 그 신원을 `run_id` 로 정하기로 하면서,
티켓 번호와 `file_ref` 가 할 일이 없어졌습니다. 그래서 행 하나가 run 하나인 표
하나로 바꿨습니다 (2026-09-03, 마이그레이션 002).

**별도 메시지 브로커를 두지 않습니다.** 진행 상태를 어차피 DB 에 남겨야 하고, 콜백이
그 값을 읽습니다. 브로커를 두면 진행 상태의 정본이 두 곳이 됩니다.

```sql
CREATE TABLE ardp.con_collect_runs (
    run_id             uuid        PRIMARY KEY,
    job_connection_id  bigint      NOT NULL,
    source_path        text        NOT NULL,
    output_prefix      text        NOT NULL,
    output_uri         text,
    callback_url       text        NOT NULL,
    status             text        NOT NULL DEFAULT 'queued',
    retry_count        integer     NOT NULL DEFAULT 0,
    next_attempt_at    timestamptz NOT NULL DEFAULT now(),
    claimed_at         timestamptz,
    claimed_by         text,
    size_bytes         bigint,
    source_hash        text,
    error_code         text,
    error              text,
    reported_at        timestamptz,
    started_at         timestamptz,
    finished_at        timestamptz,
    outputs            jsonb,
    extra              jsonb,
    created_at         timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX collect_runs_claimable
    ON ardp.con_collect_runs (job_connection_id, next_attempt_at)
    WHERE status = 'queued';
CREATE INDEX collect_runs_running
    ON ardp.con_collect_runs (claimed_at)
    WHERE status = 'running';
CREATE INDEX collect_runs_unreported
    ON ardp.con_collect_runs (finished_at)
    WHERE reported_at IS NULL AND status IN ('succeeded', 'failed');
```

### 컬럼을 그렇게 둔 이유

| 결정 | 이유 |
|---|---|
| `run_id` 가 기본키입니다 | 오케스트레이터가 `uuid5` 로 계산한 값이라 같은 요청이 다시 와도 행이 하나입니다. 접수는 이 키로 상태를 보고 4가지로 나뉩니다 (8장) |
| `job_connection_id` 만 저장하고 접속 정보를 복사하지 않습니다 | 사본은 오케스트레이터의 `job_connection` 하나뿐입니다. 커넥터가 또 복사하면 어느 것이 정본인지 알 수 없게 됩니다. 워커가 처리하는 동안 메모리에 들고 씁니다 |
| `output_prefix` 와 `output_uri` 를 나눕니다 | 앞엣것은 오케스트레이터가 준 자리이고 뒤엣것은 그 안에 실제로 쓴 파일입니다. 파일 이름은 드라이버가 정하므로 접수 시점에는 뒤엣것을 모릅니다 |
| `callback_url` 을 행마다 둡니다 | 주소가 run 마다 다릅니다. 경로에 `run_id` 가, 쿼리에 토큰이 들어 있어서 묶어 보낼 수 없습니다 |
| `next_attempt_at` | 일시적 오류일 때 워커가 그 자리에서 기다리지 않고 항목을 대기로 되돌립니다. 워커 슬롯이 묶이지 않습니다 |
| `claimed_at` 을 주기적으로 갱신합니다 | 전송이 오래 걸려도 회수되지 않게 합니다. 6장 참고 |
| `reported_at` | 콜백을 보낸 행을 표시합니다. 콜백이 실패하면 값이 안 채워지므로 다음 주기에 다시 보냅니다. 같은 `run_id` 가 `succeeded` 상태로 다시 접수되면 이 값만 비워서 전송 없이 콜백만 다시 보냅니다 |
| `source_hash` | 옮기면서 같이 계산합니다. 올린 뒤에 다시 읽어 계산하면 그 사이에 원천이 바뀐 경우 해시가 실제로 올린 것을 가리키지 않게 됩니다 |
| FK 를 걸지 않습니다 | 기존 테이블과 같은 방식입니다. `job_connection_id` 는 남의 DB 의 키라 걸 수도 없습니다 |
| 부분 인덱스를 씁니다 | 완료된 행이 쌓여도 대기 중인 것을 찾는 조회가 느려지지 않습니다 |
| `outputs` | run 하나가 놓은 파일 목록입니다. 계약의 LINEAGE_INFO 가 그 목록을 요구합니다. `NULL` 은 이 컬럼이 생기기 전에 끝난 run 입니다 (마이그레이션 008) |
| `extra` | `Session.copy_all()` 이 돌려준 컴포넌트 고유 부가 정보입니다. Jira 는 건너뛴 첨부와 댓글 잘림 여부를 담습니다. FTP·PostgreSQL 은 항상 `NULL` 입니다 (마이그레이션 009) |

**모르는 값을 채우지 않습니다.** `size_bytes` 와 `source_hash` 는 옮기기 전에는
`NULL` 입니다. 0 으로 채우면 0 바이트 파일과 구분되지 않습니다.

---

## 6. 큐와 워커

### 구조

```
디스패처 (1개, 서비스가 떠 있는 동안 계속 동작합니다)
   - 큐를 보고 처리할 항목이 있는 커넥션을 찾습니다
   - 그 커넥션에 전송 워커가 상한 미만이면 하나 더 띄웁니다
   - 진행 중인 항목의 claimed_at 을 갱신합니다
   - 갱신이 멈춘 항목을 대기로 되돌립니다
   - 잠시 대기 후 반복합니다

전송 워커 (커넥션당 상한까지, 전체 상한까지)
   - 원천에 접속합니다
   - 자기 커넥션의 큐에서 항목을 하나 집습니다
   - 파일을 옮기고 결과를 기록합니다
   - 다시 집습니다. 접속을 유지한 채 반복합니다
   - 더 집을 것이 없으면 접속을 닫고 종료합니다
```

**워커가 접속을 유지하는 것이 중요합니다.** 파일마다 접속을 새로 열면 10만 개를
옮길 때 로그인이 10만 번입니다. 작은 파일이 많은 원천에서는 전송 시간보다 로그인
왕복 시간이 커집니다.

**워커는 일이 없으면 종료합니다.** FTP 접속을 놀려 두면 서버가 시간 초과로 끊습니다.
끊긴 접속을 들고 있다가 새 파일이 오면 그때 실패합니다.

### 디스패처가 도는 쿼리

```sql
SELECT c.job_connection_ref, count(*) AS waiting
  FROM ardp.collection_items i
  JOIN ardp.collections c USING (collection_id)
 WHERE i.status = 'queued' AND i.next_attempt_at <= now()
 GROUP BY c.job_connection_ref
```

커넥션 단위 집계이므로 파일 개수와 무관하게 결과가 몇 줄뿐입니다.

### 워커가 도는 쿼리

```sql
SELECT i.ticket_id, i.source_path, i.output_uri
  FROM ardp.collection_items i
  JOIN ardp.collections c USING (collection_id)
 WHERE c.job_connection_ref = $1
   AND i.status = 'queued' AND i.next_attempt_at <= now()
 ORDER BY i.ticket_id
 LIMIT 1
 FOR UPDATE OF i SKIP LOCKED
```

집으면 `status` 를 `running` 으로 바꾸고 **즉시 커밋합니다.** 파일을 옮기는 동안
트랜잭션을 열어 두면 그 행이 계속 잠겨 있고, 긴 트랜잭션이 `autovacuum` 을 막습니다.

```
트랜잭션 시작, 선점, status 변경, 커밋      수 밀리초
파일 전송                                   몇 초에서 몇 시간, 트랜잭션 없음
트랜잭션 시작, 결과 기록, 커밋               수 밀리초
```

`SKIP LOCKED` 는 잠긴 행을 기다리지 않고 건너뜁니다. 이것이 없으면 워커 여러 개가
같은 행을 기다리며 줄을 섭니다. 테이블 전체가 잠기지는 않습니다. 테이블에는
`ROW SHARE` 잠금만 걸리고, 그것은 DDL 만 막습니다.

### 동시 전송을 두 층으로 제한합니다

| 층 | 설정 | 목적 |
|---|---|---|
| 전체 | `ARDP_CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS` | 우리 프로세스를 보호합니다 |
| 커넥션당 | `ARDP_CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION` | 고객 원천을 보호합니다 |

두 번째 층이 없으면 문제가 됩니다. 요청 상한이 1000 이므로 파일 10만 개는 요청
100 건으로 나뉘어 오는데, 그 100 건이 전부 같은 커넥션입니다. 커넥션당 제한이 없으면
같은 서버에 동시 접속이 전체 상한만큼 열립니다.

**상한은 항목을 집는 조건으로 씁니다.** 집은 뒤에 세마포어에서 기다리게 하면, 같은
커넥션의 항목을 집은 워커들이 슬롯을 점유한 채 아무 일도 안 하게 됩니다. 그러면 다른
커넥션의 파일이 들어와도 처리할 슬롯이 없습니다.

### 살아 있음을 알립니다

워커가 파일을 옮기다가 죽으면 그 행은 `running` 인 채로 남습니다. 아무도 옮기지 않는데
상태는 진행 중입니다. 오케스트레이터는 영원히 기다리고 아무도 그 사실을 모릅니다.

그것을 막기 위해 `claimed_at` 이 `ARDP_CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES` 보다
오래된 `running` 항목을 대기로 되돌립니다. 같은 `output_uri` 에 다시 써도 안전하므로
중복 전송이 문제되지 않습니다.

**전송이 오래 걸리는 파일 때문에 이 값을 크게 둘 필요는 없습니다.** 디스패처가
진행 중인 항목의 `claimed_at` 을 주기적으로 갱신하기 때문입니다.

```
00:00   워커가 티켓을 집습니다.  claimed_at = 00:00
00:01   갱신                     claimed_at = 00:01
  ...    1분마다 계속
02:59   갱신                     claimed_at = 02:59
03:00   전송 완료

회수 조건은 claimed_at 이 5분 이상 지난 것입니다.
갱신이 1분마다 있으므로 3시간이 걸려도 회수되지 않습니다.
```

갱신은 디스패처가 한 번의 UPDATE 로 처리합니다. 워커마다 갱신 루프를 두지 않습니다.

```sql
UPDATE ardp.collection_items SET claimed_at = now()
 WHERE ticket_id = ANY($1) AND status = 'running'
```

**진행하고 있는 항목만 갱신합니다.** 무조건 갱신하면 워커가 멈춰 있어도 살아 있는
것으로 보입니다. 소켓은 열려 있는데 바이트가 안 오는 경우가 그렇습니다.

워커는 바이트를 읽을 때마다 마지막 진행 시각을 메모리에 기록합니다. 디스패처는 그
값이 최근인 항목만 갱신 대상으로 삼습니다. 진행이 멈춘 항목은 갱신되지 않으므로
회수됩니다.

### 일시적 오류 재시도

연결 거부, 시간 초과, 원천 과부하, 디스크 부족일 때는 실패로 기록하지 않고 항목을
대기로 되돌립니다.

```
status = 'queued'
retry_count = retry_count + 1
next_attempt_at = now() + 대기시간
claimed_at = NULL, claimed_by = NULL
```

대기 시간은 `ARDP_CONNECTOR_COLLECT_RETRY_DELAY_SECONDS` 에서 시작해 재시도마다 3배씩
늘어납니다. 기본값 5 이면 5초, 15초입니다.

`retry_count` 가 `ARDP_CONNECTOR_COLLECT_MAX_RETRIES` 를 넘으면 `failed` 로 기록하고
보고합니다. 그 뒤에 다시 시도할지는 오케스트레이터가 정합니다. **재시도 횟수의 정본은
오케스트레이터입니다.** 커넥터가 하는 것은 일시적 오류를 흡수하는 것까지입니다.

파일 없음이나 권한 없음처럼 다시 해도 같은 결과인 오류는 재시도하지 않고 즉시
`failed` 입니다.

### 취소

```sql
UPDATE ardp.collection_items SET status = 'cancelled'
 WHERE collection_id = $1 AND status = 'queued'
```

**이미 `running` 인 항목은 건드리지 않습니다.** 전송 중인 것을 중간에 끊으면 오브젝트
스토리지에 잘린 파일이 남습니다. 워커가 그 파일을 다 옮긴 뒤 다음 항목을 집을 때
취소를 확인하고 멈춥니다. 취소 반응 시간은 가장 큰 파일 하나를 옮기는 시간입니다.

**이미 적재한 파일은 지우지 않습니다.** 지우는 것은 복구할 수 없고, 같은
`output_uri` 아래에 다른 실행의 결과가 있을 수도 있습니다. 재개할 때 이미 옮긴 것을
다시 받지 않아도 되는 이점도 있습니다.

### 종료 처리

`SIGTERM` 을 받으면 새 항목을 집지 않고 진행 중인 전송이 끝나기를 기다립니다. 대기
시간을 넘기면 강제로 끊지 않고 그대로 둡니다. 남은 행은 갱신이 멈추므로 회수됩니다.

---

## 7. 드라이버 확장과 전송

### 드라이버 계약에 세션을 더합니다

워커가 접속을 유지한 채 파일 여러 개를 옮기므로, 매번 접속하는 기존 형태로는
안 됩니다.

```python
class Driver(Protocol):
    # 첫 마일스톤에서 정한 것
    def list_columns(self) -> list[Column]: ...
    def summarize(self, config) -> ConnectionInfo: ...
    def default_path(self, config) -> str: ...
    async def probe(self, config, secret, *, path, timeout_seconds) -> ProbeResult: ...
    def walk(self, config, secret, *, path, max_depth, timeout_seconds) -> AsyncIterator[ScannedItem]: ...

    # 수집에서 추가합니다
    def open_session(self, config, secret, *, timeout_seconds) -> AsyncContextManager[Session]: ...


class Sink(Protocol):
    """바이트를 받는 곳입니다. 파일 객체가 그대로 맞습니다."""

    def write(self, data: bytes) -> object: ...


class SinkFactory(Protocol):
    """이름을 주면 그 이름으로 쓸 자리를 여는 비동기 컨텍스트 매니저를 돌려줍니다."""

    def __call__(self, name: str, *, role: str = "artifact") -> AbstractAsyncContextManager[Sink]: ...


class Session(Protocol):
    """접속 하나입니다. 열려 있는 동안 항목 여러 개를 옮깁니다."""

    async def copy_all(self, source_path: str, open_sink: SinkFactory) -> None: ...
```

| 유형 | 세션의 실체 | `copy_all()` 이 하는 일 |
|---|---|---|
| FTP | `ftplib.FTP` 객체 | `RETR` 로 소켓을 열고 받은 청크마다 `sink.write` 를 부릅니다 |
| PostgreSQL | `asyncpg.Connection` | `copy_from_query(..., output=sink)` 한 줄입니다 |

**드라이버는 바이트만 내놓고 오브젝트 스토리지를 모릅니다.** 드라이버가 스토리지를
알면 유형이 늘어날 때마다 업로드 코드가 복제됩니다. `Sink` 는 `write` 하나만
요구하므로 스토리지가 아니라 임시 파일입니다.

#### 왜 끌어오지 않고 밀어내는가

처음에는 `read(source_path) -> AsyncIterator[bytes]` 로 정했습니다. FTP 의
`recv` 루프가 그 모양이라 자연스러웠는데, PostgreSQL 이 거기 맞지 않습니다.
`asyncpg` 의 `copy_from_query` 는 `output=` 으로 **밀어내는** API 이고, 그것을
반복자로 뒤집으려면 큐 하나와 생산자 태스크 하나, 그 태스크에서 난 예외를
소비자로 옮기는 배관, 소비자가 일찍 끊었을 때의 태스크 정리가 전부 필요합니다.
실제로 구현했더니 `CancelledError` 로 인한 데드락과 읽기 중단 뒤 세션이 죽는
문제가 그 이음매에서 나왔습니다.

밀어내는 계약에서는 그 넷이 전부 없어집니다. 반복자가 없으니 중간에 끊을 자리도
없고, 예외는 그냥 위로 올라갑니다. FTP 쪽은 손해가 없습니다. 스레드 안 `recv`
루프가 `yield` 대신 `sink.write` 를 부르면 되고, 스레드에서 읽은 것을 이벤트
루프로 넘기던 배관이 오히려 사라집니다.

**대신 받는 쪽이 흐름을 조절하는 것을 포기합니다.** 지금은 받는 쪽이
임시 파일 하나뿐이라 조절할 것이 없습니다. 원천이 스토리지로 직접 흘러가는
구조로 바꾸게 되면 그때 다시 봐야 합니다.

### 바이트가 가는 길

임시 파일을 거칩니다.

```
원천 -> 로컬 임시 파일    받으면서 해시를 계산합니다
임시 파일 -> 스토리지     boto3 의 upload_fileobj 가 멀티파트를 자동으로 처리합니다
임시 파일 삭제           성공하든 실패하든 지웁니다
```

해시는 임시 파일을 **감싸는 sink** 가 계산합니다. `write` 가 불릴 때마다 파일에
쓰고 같은 바이트를 해시에 넣습니다. 올린 뒤 다시 읽어서 계산하면, 그 사이에
원천이 바뀐 경우 해시가 올린 것이 아니라 그다음 것을 가리킵니다. 계보의 뿌리가
되는 값이라 원본을 손에 쥔 이 순간에만 정직하게 계산할 수 있습니다.
기존 `ardp-connector` 의 `service.py` 에 있는 `_Hashing` 이 같은 방식이고 근거도
같습니다.

스트리밍으로 바로 올리는 방식보다 디스크를 쓰지만, 구조가 단순하고 어느 단계에서
실패했는지가 명확합니다. 큰 파일의 멀티파트 업로드도 라이브러리가 처리합니다.

| 항목 | 결정 |
|---|---|
| 위치 | `ARDP_CONNECTOR_COLLECT_TEMP_DIR`. 기본값은 시스템 임시 디렉터리입니다 |
| 이름 | `collect-{ticket_id}-{난수 8자}.tmp`. 6장이 중복 전송을 허용하므로 티켓 하나에 파일 하나가 아닙니다. 같은 이름을 두 워커가 열면 한 파일에 두 스트림이 섞여 쓰이고, 각자 자기가 쓴 바이트로 센 크기·해시가 실제 객체와 달라집니다. 시도마다 다른 이름을 씁니다 |
| 정리 | `try/finally` 로 반드시 지웁니다 |
| 프로세스가 죽어 남은 것 | 기동할 때(`CollectRunner.start`) mtime 이 `ARDP_CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES` 보다 오래된 `collect-*.tmp` 를 지웁니다 |

**필요한 디스크 공간은 전체 동시 전송 수 곱하기 가장 큰 파일 크기입니다.** 전체 상한이
8 이고 원천에 1GB 파일이 있으면 최악의 경우 8GB 가 필요합니다. 이 계산식을
`README.md` 에 적습니다.

디스크가 부족하면 일시적 오류로 분류합니다. 다른 전송이 끝나면 공간이 생깁니다.
수집 요청에는 파일 크기가 오지 않으므로 받기 전에 확인할 수는 없습니다.

**임시 파일 I/O 의 분류는 드라이버가 아니라 서비스에서 합니다**
(`services/collect/transfer.py` 의 `_of_temp_file_exception`). 드라이버의
`collect_error_of` 가 잡는 것은 `copy_to` 가 실행되는 동안 나는 것뿐이라,
버퍼드 쓰기의 마지막 플러시(파일을 닫을 때)나 파일을 여는 시점의 `ENOSPC` 는
거기 안 걸립니다. 원천 유형과 무관한 우리 로컬 디스크 오류이므로 자리도 여기가
맞습니다. 스토리지 예외를 `_of_upload_exception` 이 맡는 것과 같습니다.

### `timeout_seconds` 는 조회에 걸고 전송에는 걸지 않습니다

접속을 세우는 데 겁니다. **카탈로그 조회에도 겁니다.** 락 뒤에 걸린 원천에 접속하면
그 조회 하나가 워커를 영원히 붙잡습니다. 전송에는 걸지 않습니다.

전송에 제한 시간을 걸지 않는 근거는 소요 시간을 예측할 수 없다는 것입니다. `asyncpg` 의
`copy_from_query` 는 `timeout` 인자를 COPY 전체에 걸리는 제한 시간으로 씁니다. 실측에서 2초로
설정하고 52MB 를 옮기다가 2.12초에 실패했고, 기본값인 10초라면 10초를 넘는 테이블은
전부 실패합니다. 그 실패는 재시도 대상이라 같은 실패를 세 번 반복하고 끝납니다.

처음에는 `timeout_seconds` 는 접속을 세우는 데만 씁니다라고 적었습니다. 그 문장이 넓어서
카탈로그 조회까지 면제하는 것으로 읽혔고, 실제로 `copy_to` 가 영원히 매달릴 수 있는
경로가 생겼습니다. **조회에는 걸고 전송에는 걸지 않는다**로 좁혀 적습니다.

멈춘 전송을 회수하는 것은 타임아웃이 아니라 워커의 클레임 만료입니다 (6장).

### 일시적 오류 판별은 드라이버 안에서 합니다

접속 수 초과를 알아보는 방식이 유형마다 다릅니다. FTP 는 `421` 이나 `530` 으로 오고,
PostgreSQL 은 `too many connections for role` 같은 메시지입니다. 이 판별이 드라이버
밖으로 나가면 서비스 층에 유형별 분기가 생깁니다.

### 버킷 이름을 설정에 두지 않습니다

`output_uri` 가 `s3://버킷/키` 형태로 오므로 그 안에 이미 들어 있습니다. 설정에 또
두면 둘이 어긋났을 때 어느 쪽이 이기는지 실행해 봐야 알게 됩니다.

---

## 8. API

기존 규칙을 따릅니다. 경로에 버전을 붙이지 않고, 콜론을 쓰지 않습니다.

입구는 하나입니다. 요청과 응답의 모양은 모든 컴포넌트가 같고 정본은 루트
`contracts/interface.md` 2.2절입니다. 필드별 설명과 거절 조건은
[`../contract/api.md`](../contract/api.md) 의 수집 절에 있습니다.

```
POST /main/execute
{
  "input_uri":    "/upload/SFTP-SFTP.jpg",
  "output_uri":   "s3://ardp/job/42/3/8ba298ae-…/",
  "callback_url": "http://orchestrator:3071/callback/8ba298ae-…?t=…",
  "parameters":   { "domain_code": "…", "job_connection_id": 17 }
}

202
{ "accepted": true, "component_version": "0.1.0" }
```

### 접수의 4갈래

`callback_url` 의 run_id 로 `con_collect_runs` 를 보고 갈래를 정합니다. 넷 다 202 입니다.

| 그 run 의 상태 | 하는 일 | 왜 |
|---|---|---|
| 없음 | `queued` 로 넣고 워커를 깨웁니다 | 처음 온 요청입니다 |
| `queued` · `running` | 아무것도 하지 않습니다 | 응답이 끊겨 다시 보낸 것입니다 |
| `failed` | `queued` 로 되돌리고 재시도 횟수와 사유를 지웁니다 | 오케스트레이터가 재시도 행을 만들어 같은 run_id 로 다시 보낸 것입니다 |
| `succeeded` | `reported_at` 만 비웁니다 | 콜백이 유실되어 타임아웃 회수 뒤 다시 온 것입니다. 전송하지 않고 보고만 다시 합니다 |

**티켓 번호를 만들지 않습니다.** `run_id` 가 그 역할을 하고, 오케스트레이터가
결정론적으로 계산하므로 재제출이 자동으로 중복 처리됩니다.

### 거절

| 상황 | 응답 | 오케스트레이터가 하는 일 |
|---|---|---|
| `callback_url` 에 run_id 가 없거나 `output_uri` 가 `s3://` 프리픽스가 아님 | 422 | 영구 실패로 닫습니다. 다시 보내도 같습니다 |
| `job_connection_id` 행이 없음 | 400 | 같습니다 |
| 사본 표를 읽지 못함 (DB 에 못 닿거나 표가 없음) | 503 | 선점만 풀고 다음 주기에 다시 보냅니다 |
| 오브젝트 스토리지 설정이 없음 | 503 | 같습니다 |

조회 실패를 400 이 아니라 503 으로 두는 이유는 루트 설계문서 0001 의 설계에서 막아야
하는 것 1번입니다. 400 은 다시 보내도 같다는 뜻이라 설정 실수 하나로 그 배치가
통째로 영구 실패가 됩니다.

**폴링 API 가 없습니다.** 오케스트레이터가 폴링을 하지 않기로 했고, 콜백이 유실되면
타임아웃 회수가 같은 run 을 다시 보내므로 위 4갈래의 마지막이 그 자리를 맡습니다.

---

## 9. 완료 보고

보고 루프가 주기적으로 아직 알리지 않은 종료 run 을 하나씩 보냅니다. 원본은
`con_collect_runs` 한 곳입니다.

```sql
SELECT run_id, callback_url, status, output_uri, size_bytes, source_hash, error_code, error
  FROM ardp.con_collect_runs
 WHERE reported_at IS NULL
   AND status IN ('succeeded', 'failed')
 ORDER BY finished_at
 LIMIT $batch
```

```
POST {callback_url}
{ "status": "COMPLETED",
  "status_msg": "{\"size_bytes\": 284719, \"source_hash\": \"sha256:…\"}",
  "output_uri": "s3://ardp/job/42/3/8ba298ae-…/SFTP-SFTP.jpg",
  "component_version": "0.1.0" }
```

**run 마다 1번씩 그 run 의 주소로 보냅니다.** 주소가 run 마다 다르므로 묶을 수
없습니다. `LIMIT` 은 묶음이 아니라 한 주기가 얼마나 오래 실행되는지의 상한입니다.

2xx 를 받으면 그 run 의 `reported_at` 을 채웁니다. 실패하면 채우지 않으므로 다음
주기에 다시 잡힙니다. **콜백이 유실돼도 묻힌 채로 끝나지 않습니다.** 한 주소에 닿지
못해도 나머지 run 의 보고는 그 주기에 나갑니다.

**`output_uri` 는 실제로 쓴 `s3://` 위치 그대로입니다.** 오케스트레이터가 자기가 준
프리픽스 아래인지 확인합니다. 처음에는 filer HTTP 주소로 주고받았는데, 컴포넌트가
다른 서버에 있을 수 있어 자격증명 없는 읽기를 전제할 수 없다는 이유로 `s3://` 로
바꿨습니다 (2026-09-03).

**`status_msg` 는 JSON 문자열입니다.** 성공이면 크기와 해시, 실패면 `error_code` 와
메시지입니다. 받는 쪽이 문자열로 저장하므로 객체로 보내지 않습니다.

**`component_version` 을 싣습니다.** 어떤 코드가 이 결과를 만들었는지 답할 수
없으면 계보가 기록이 아니라 사후 추정이 됩니다.

**같은 run 을 두 번 보고해도 안전합니다.** 오케스트레이터가 이미 끝난 run 에도 200
을 주므로 무한 재전송이 없고, 조건부 UPDATE 라 아무 행도 바꾸지 않습니다.

**`callback_url` 을 요청에서 받습니다.** 설정에 두면 오케스트레이터 주소가 바뀔 때
커넥터를 다시 배포해야 합니다.

---

## 10. 에러와 상태

### run 의 상태는 넷입니다

| 상태 | 뜻 |
|---|---|
| `queued` | 대기 중입니다. 재시도 대기도 여기입니다 |
| `running` | 워커가 옮기고 있습니다 |
| `succeeded` | 옮겼습니다. `output_uri`, `size_bytes`, `source_hash` 가 채워집니다 |
| `failed` | 실패했습니다 |

콜백에는 `succeeded` 가 `COMPLETED` 로, `failed` 가 `FAILED` 로 나갑니다. 계약이
그 둘만 정했기 때문이고, 옮기는 자리는 `services/collect/reporting.py` 의 `callback_payload` 하나입니다.

### 실패 사유에 코드를 붙입니다

스캔에는 코드가 없어서 `error` 문자열을 파싱해야 하는 문제가 남아 있습니다. 수집은
처음부터 코드를 둡니다. 나누는 기준은 연결 테스트의 `ProbeCode` 와 같습니다.
사용자나 오케스트레이터가 무엇을 해야 하는가입니다.

| 코드 | 뜻 | 다시 시도합니다 |
|---|---|---|
| `source_busy` | 원천이 접속 수를 초과했습니다 | 예 |
| `unreachable` | 원천이나 오브젝트 스토리지에 닿지 못했습니다 | 예 |
| `timeout` | 응답이 없습니다 | 예 |
| `disk_full` | 임시 파일을 쓸 공간이 없습니다 | 예 |
| `auth_failed` | 인증에 실패했습니다 | 아니오 |
| `source_not_found` | 그 경로에 파일이 없습니다 | 아니오 |
| `source_unreadable` | 읽을 권한이 없습니다 | 아니오 |
| `storage_failed` | 오브젝트 스토리지가 요청을 거절했습니다. 버킷 없음, `output_uri` 형식 오류, 권한 부족입니다 | 아니오 |
| `connection_not_found` | 커넥션 정보를 찾지 못했습니다 | 아니오 |
| `unknown` | 분류하지 못했습니다 | 아니오 |

`unknown` 을 두는 이유는 분류를 붙이지 않은 드라이버가 조용히 성공처럼 보이지 않게
하기 위해서입니다.

**업로드 실패는 한 코드로 묶지 않고 갈라서 분류합니다.** 연결 자체가 서지 않는 것은
`unreachable` 이고 다시 시도합니다. 스토리지를 재시작하거나 교체하는 몇 초는 실패가
아니라 아직입니다. 닿았는데 거절당한 것은 `storage_failed` 이고, 다시 보내도 같은
결과라 재시도하지 않습니다. 판별은 `services/collect/transfer.py` 의
`_of_upload_exception` 이 botocore 예외 타입으로 합니다.

### 두 이름공간을 섞지 않습니다

| | 어디 |
|---|---|
| HTTP 4xx, 5xx 의 `code` | `problem.py`. 요청 자체가 성립하지 않을 때입니다 |
| 수집 실패의 `error_code` | 콜백 `status_msg` 안의 값입니다. 요청은 정상이고 그 run 이 실패한 것입니다 |

합치면 오케스트레이터가 이것이 오류인지 결과인지를 HTTP 상태로 다시 판단해야 합니다.

### 요청 단위 상태가 없습니다

요청이 곧 run 하나라 묶음 단위의 상태가 없습니다. Job 전체가 어디까지 왔는지는
오케스트레이터가 run 을 집계해서 만듭니다.

---

## 11. 설정

수집이 `ARDP_CONNECTOR_COLLECT_*` 11개와 공용 인프라 키 5개를 더합니다. 값을 채워야 하는
것은 `ARDP_S3_ENDPOINT` · `ACCESS_KEY` · `SECRET_KEY` 3개이고, 나머지는
기본값으로 동작합니다.

**키는 두 갈래입니다.** DB 와 오브젝트 스토리지처럼 컴포넌트가 공용으로 쓰는 인프라는
루트 `.env` 와 같은 `ARDP_` 이름을 그대로 쓰고, 이 서비스 고유 설정은 `CONNECTOR_`
접두사입니다. 같은 값을 두 이름으로 적으면 한쪽만 고쳐집니다 (2026-09-03 결정).
루트 `.env` 를 먼저 읽고 이 폴더의 `.env` 가 있으면 그것이 덮어씁니다.

| 설정 | 기본값 | 의미 |
|---|---|---|
| `ARDP_CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS` | 8 | 프로세스 전체의 동시 전송 수입니다 |
| `ARDP_CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION` | 2 | 원천 하나에 대한 동시 전송 수입니다 |
| `ARDP_CONNECTOR_COLLECT_MAX_RETRIES` | 2 | 일시적 오류를 몇 번까지 다시 시도할지입니다 |
| `ARDP_CONNECTOR_COLLECT_RETRY_DELAY_SECONDS` | 5 | 첫 재시도까지의 대기입니다. 이후 3배씩 늘어납니다 |
| `ARDP_CONNECTOR_COLLECT_QUEUE_POLL_SECONDS` | 1 | 디스패처가 큐를 확인하는 주기입니다 |
| `ARDP_CONNECTOR_COLLECT_CLAIM_REFRESH_SECONDS` | 60 | 진행 중인 run 의 `claimed_at` 을 갱신하는 주기입니다 |
| `ARDP_CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES` | 5 | 갱신이 이 시간 동안 없으면 대기로 되돌립니다 |
| `ARDP_CONNECTOR_COLLECT_TEMP_DIR` | 시스템 임시 디렉터리 | 전송 중인 파일이 잠시 놓이는 곳입니다 |
| `ARDP_CONNECTOR_COLLECT_REPORT_INTERVAL_SECONDS` | 5 | 콜백 보고 주기입니다 |
| `ARDP_CONNECTOR_COLLECT_REPORT_BATCH_SIZE` | 200 | 보고 한 주기에 보내는 콜백 수의 상한입니다 |
| `ARDP_CONNECTOR_COLLECT_SHUTDOWN_GRACE_SECONDS` | 30 | 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간입니다 |
| `ARDP_S3_ENDPOINT` | 없음 | 오브젝트 스토리지 주소입니다 |
| `ARDP_S3_BUCKET` | `ardp` | 전송에는 쓰지 않습니다. `doctor` 가 있는지 확인하고 `demo` 가 씁니다 |
| `ARDP_S3_ACCESS_KEY` | 없음 | |
| `ARDP_S3_SECRET_KEY` | 없음 | |
| `ARDP_S3_REGION` | `us-east-1` | |

### 값 사이의 관계도 검증합니다

기존 `config.py` 의 `_bounds_make_sense_together` 에 두 가지를 더합니다.

| 검증 | 틀리면 무슨 일이 나나 |
|---|---|
| `MAX_TRANSFERS_PER_CONNECTION` 이 `MAX_CONCURRENT_TRANSFERS` 이하 | 커넥션당 상한이 전체보다 크면 그 값이 아무 일도 하지 않습니다. 선언은 됐는데 바꿔도 변화가 없는 설정이 됩니다 |
| `CLAIM_REFRESH_SECONDS` 가 `REQUEUE_AFTER_MINUTES` 미만 | 살아 있는 워커가 회수됩니다. 큰 파일이 전부 중복 전송됩니다 |

하한도 겁니다. `MAX_CONCURRENT_TRANSFERS` 가 0 이면 디스패처가 워커를 하나도 띄우지
않고, 오류도 로그도 없이 모든 수집이 대기 상태로 남습니다.

### 기본값의 근거

**커넥션당 2** 는 FTP 서버 관리자가 IP 당 동시 접속을 제한할 때 흔히 쓰는 값의
하한입니다. FTP 는 전송 하나에 제어 커넥션과 데이터 커넥션을 함께 쓰므로 우리가
2개를 동시에 전송하면 서버 입장에서 4개로 보일 수도 있습니다. 3이나 4로 올리는 것은
위험 대비 이득이 크지 않습니다.

**전체 8** 은 커넥션당 상한에 동시에 다룰 원천 수를 곱한 값입니다. 원천 4개를 동시에
다루는 경우를 기준으로 잡았습니다.

이 값들은 실측한 것이 아니라 추정입니다. 개발서버에서 커넥션당 1, 2, 4 로 올려가며
전체 소요 시간과 실패율을 재고 조정해야 합니다. 설정이므로 코드를 고치지 않고 확인할
수 있습니다.

---

## 12. 검사

### 단위 테스트

DB 나 원천 없이 도는 것입니다.

| 무엇 | 왜 |
|---|---|
| 오류를 일시적인 것과 아닌 것으로 나누는 판별 | 이것이 틀리면 영구 오류를 세 번 다시 시도하거나 일시적 오류를 한 번에 포기합니다 |
| 재시도 대기 시간 계산 | 5초, 15초가 나오는지 |
| 설정 관계 검증 | 잘못된 조합에서 기동하지 않아야 합니다 |
| 상태 전이 | 각 상태에서 갈 수 있는 곳이 맞는지 |

### 통합 테스트

실제 PostgreSQL 이 필요한 것입니다.

| 무엇 | 왜 |
|---|---|
| 워커 여러 개가 같은 파일을 두 번 집지 않습니다 | `FOR UPDATE SKIP LOCKED` 를 이 서비스에서 처음 씁니다 |
| 갱신이 없으면 회수되고 있으면 회수되지 않습니다 | 큰 파일이 중복 전송되지 않는 근거입니다 |
| 같은 요청을 두 번 보내도 티켓이 두 벌 생기지 않습니다 | |
| 취소가 대기 항목만 바꾸고 진행 중인 것은 안 건드립니다 | |
| 상한을 넘긴 요청이 400 이 됩니다 | |

전송을 실제로 확인하려면 원천과 저장소가 필요합니다. **둘 다 인프로세스로 띄웁니다.**
컨테이너를 늘리지 않습니다.

| 무엇 | 어떻게 |
|---|---|
| FTP 원천 | `pyftpdlib`. 이미 개발 의존성에 있고 스캔 테스트가 쓰고 있습니다 |
| PostgreSQL 원천 | 기존 `docker compose` 의 Postgres 를 원천으로도 씁니다 |
| 오브젝트 스토리지 | `moto`. boto3 호출을 가로채는 인프로세스 S3 입니다 |

`moto` 를 쓰는 이유는 `pyftpdlib` 를 쓴 이유와 같습니다. 순수 파이썬이라 컨테이너보다
가볍고, 이 폴더 안에서 테스트가 완결됩니다.

### 계약 테스트

오케스트레이터 테이블에 필요한 컬럼이 있는지 확인합니다. **인프라가 없을 때 skip
하지 않고 실패로 둡니다.** 남의 스키마에 의존하는 것을 알고 들어가는 것이므로,
조용히 넘어가면 그 의존이 언제 깨졌는지 알 수 없습니다.

### 아키텍처 테스트

기존 규칙이 수집 코드에도 적용되는지 확인합니다. 특히 유형별 분기가 `drivers/` 안에서
끝나는지가 중요합니다. 일시적 오류 판별이 유형마다 다르므로 그 코드가 `services/` 로
새기 쉽습니다.

**기존 검사 두 개를 넓혀야 합니다.** `test_the_design_document_has_a_ddl_block` 과
`test_the_design_document_matches_the_real_schema` 가 `0001` 문서만 읽고 있습니다.
새 테이블 두 개의 DDL 이 이 문서에 있으므로, 그 검사가 이 문서도 보게 해야 합니다.
그러지 않으면 이 문서에서 DDL 이 사라져도 아무 소리가 나지 않습니다.

---

## 13. 입구: 확정된 부분

처음 이 문서를 쓸 때는 오케스트레이터의 테이블이 없어서 커넥터가 자기 `con_connections`
표를 읽었습니다. 루트 설계문서 0001 로 다음이 정해졌고 그대로 구현했습니다 (2026-09-03).

| 정한 것 | 내용 |
|---|---|
| 접속 정보 사본 | 오케스트레이터의 `ardp.orc_job_connection` 입니다. Job 등록 때 굳히고 그 뒤 바꾸지 않습니다 |
| 커넥터가 읽는 방법 | 같은 DB 의 같은 `ardp` 스키마에 있으므로 `ARDP_PG_DSN` 풀로 직접 읽습니다. 별도 DSN 이 없습니다 |
| 읽는 컬럼 | `connection_type` · `config` · `secret` 3개입니다. 다른 컬럼은 저쪽이 자유롭게 바꿔도 됩니다 |
| 요청이 가리키는 방법 | `parameters.job_connection_id` 입니다. 비밀번호는 요청에 실리지 않습니다 |
| 큐의 키 | 오케스트레이터가 계산한 `run_id` 입니다. 티켓 번호와 `file_ref` 는 없어졌습니다 (5장) |

**커넥터는 읽기 전용으로 접근합니다.** 그 표에 쓰면 소유가 두 곳이 되고 어느 쪽이
마지막에 썼는지 알 수 없게 됩니다.

### 이 결정으로 생기는 비용

| 비용 | 대응 |
|---|---|
| 커넥터 테스트가 이 폴더 안에서 완결되지 않습니다 | 커넥터가 읽는 컬럼만 가진 `job_connection` 을 테스트 픽스처로 만듭니다. 커넥터의 `schema/` 에는 넣지 않습니다. 남의 표이기 때문입니다 |
| 오케스트레이터가 컬럼을 바꾸면 커넥터가 배포 후에 깨집니다 | 계약 테스트가 필요합니다. 실제 DB 에 그 표와 컬럼이 있는지 확인하는 검사이고 **아직 없습니다** (15장) |
| 오케스트레이터 migrate 가 안 돌면 접수가 전부 503 입니다 | `doctor` 의 오케스트레이터 job_connection 항목이 배포 전에 잡습니다 |

### 저장소의 계약 문서

`contracts/interface.md` 의 CN-IF-002 가 이 입구를 적고 있습니다. 두 컴포넌트가
서로의 표를 읽기로 한 것은 루트 `CLAUDE.md` 규칙 2(경계를 넘는 호출은 전부 HTTP)의
예외이고, 그 예외를 규칙에 적는 일은 루트 설계문서 0001 의 항목으로 남아 있습니다.

---

## 14. 설계문서 1과 어긋나는 것

| 0001 에 적힌 것 | 이 문서의 결정 | 왜 |
|---|---|---|
| 실제 수집은 다음 마일스톤의 별도 모듈입니다 (17장) | 이 서비스 안에 구현합니다 | 수집이 스캔과 같은 원천, 같은 드라이버, 같은 커넥션을 씁니다. 별도 모듈로 두면 드라이버가 두 벌이 됩니다 |
| 선택의 정본이 커넥터의 `scan_items.is_selected` 인지 Job 인지 미정입니다 (18장) | Job 생성 이후로는 오케스트레이터 job 테이블입니다 | 마법사가 끝날 때 선택 목록이 job 테이블로 복사되고, 수집은 그것을 기준으로 합니다 |
| Job 이 draft 로 서버에 사는지 미정입니다 (18장) | 삽니다 | 오케스트레이터에 `JobStatus.DRAFT` 가 이미 있습니다 |

---

## 15. 미정

| 미정 | 무엇을 정해야 하나 |
|---|---|
| 압축 파일 해제 | extractor 는 하지 않습니다. 커넥터가 할지, 별도 단계를 둘지. 커넥터가 맡으면 티켓 수가 요청 시점에 확정되지 않으므로 티켓 모델 자체를 바꾸는 작업이 됩니다 |
| 오케스트레이터 테이블의 실제 이름과 컬럼 | 그쪽 설계가 나오면 `repositories/` 의 SQL 상수를 맞춥니다 |
| `callback_url` 의 허용 호스트 제한 | 지금은 제한하지 않습니다. 내부망 전제가 언제까지 참인가 |
| 큰 파일 이어받기 | 3시간짜리 전송이 끊기면 처음부터 다시 합니다. FTP `REST` 를 쓰려면 임시 파일에 얼마나 받았는지를 행에 기록해야 합니다 |
| 커넥션 간 처리 순서 | 티켓 번호 순서로 집으므로 뒤쪽 커넥션이 앞쪽이 끝날 때까지 대기합니다. 전체 완료 시간은 같지만 화면에서 대기가 길어 보입니다 |
| 유형별 동시 접속 상한 | 지금은 FTP 와 PostgreSQL 이 같은 값을 씁니다 |
| CSV 크기와 스캔이 기록한 크기의 차이 | 스캔은 `pg_total_relation_size` 를 기록했는데 CSV 크기와 다릅니다. 화면의 합계가 실제와 어긋납니다 |
| 완료된 수집 기록을 언제 지우나 | 스캔과 같은 문제입니다. 무한히 쌓입니다 |
| 워커를 별도 프로세스로 분리할 시점 | 큐 테이블은 그대로지만 커넥션당 상한을 DB 수준에서 세는 방식으로 바꿔야 합니다 |
| 자격증명 암호화 | 기존 미정 항목입니다. 오케스트레이터 job 테이블에도 같이 적용해야 합니다 |
