# `ardp-connector-v2` 설계문서 2: 수집

| | |
|---|---|
| 작성일 | 2026-08-27 |
| 상태 | 작성 중. 엔진은 확정, 입구는 미정 |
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
완결되는 부분이고 이 문서에서 확정합니다. 입구는 오케스트레이터가 어떤 값을 보내고
커넥터가 커넥션 정보를 어디서 읽는가인데, 오케스트레이터의 테이블 설계가 아직
없어서 확정하지 못합니다. 13장에 모아 두었습니다.

---

## 2. 시나리오

Job 생성부터 수집 완료까지의 흐름입니다.

```
1. Job 생성 마법사 완료
      오케스트레이터가 job 테이블에 저장합니다
        - 마법사에서 정한 설정
        - is_selected 가 true 인 파일 목록
        - 그 시점의 커넥션 정보 (자격증명 포함)

2. 오케스트레이터가 커넥터에 수집을 요청합니다 (여러 번)
      요청 하나 = 커넥션 하나 + 소스 위치 하나 + 파일 목록
      파일마다 file_ref, source_path, output_uri 를 함께 보냅니다
      한 요청의 파일 수에 상한이 있습니다

3. 커넥터가 처리합니다
      파일마다 티켓을 발행하고 큐에 넣습니다
      워커가 원천에 접속해서 파일을 하나씩 옮깁니다
      커넥션 정보는 오케스트레이터 job 테이블에서 조회합니다

4. 완료를 알립니다
      콜백으로 보내고, 폴링으로도 조회할 수 있습니다
      오케스트레이터가 파일 상태를 DISCOVERED 에서 INGESTED 로 바꿉니다

5. 프론트엔드는 오케스트레이터 데이터로 파일별 상태를 표시합니다
```

**커넥터는 Job 을 모릅니다.** 커넥터가 다루는 식별자는 자기가 발행한 `collection_id`,
`ticket_id` 와 오케스트레이터가 준 `file_ref` 뿐입니다. `file_ref` 는 해석하지 않고
그대로 돌려줍니다. 이 원칙은 첫 마일스톤에서 스캔에 `job_id` 를 두지 않기로 한 것과
같습니다.

---

## 3. 범위

| 넣습니다 | 넣지 않습니다 |
|---|---|
| FTP 파일 수집 | 압축 파일 해제 |
| PostgreSQL 테이블을 CSV 로 내보내기 | 큰 테이블 분할 |
| 파일 단위 티켓과 상태 보고 | 배포(outbound) |
| 콜백과 폴링 | 큰 파일 이어받기 |
| 취소 | 완료된 수집 기록 자동 정리 |
| 일시적 오류를 짧게 다시 시도 | 실패한 파일을 다시 수집할지 판단하는 일 |

마지막 줄이 헷갈리기 쉬워 덧붙입니다. 커넥터는 연결 거부나 시간 초과 같은 일시적
오류를 몇 번 다시 시도합니다. 그래도 안 되면 실패로 보고하고 거기서 손을 뗍니다.
그 파일을 다시 수집할지 포기할지는 오케스트레이터가 정합니다.

**압축 파일은 그대로 적재합니다.** 해제를 누가 할지는 정해지지 않았고, extractor 가
하지 않는다는 것만 정해졌습니다. 15장에 미정으로 올립니다.

**테이블 하나가 CSV 파일 하나가 됩니다.** 분할하지 않습니다. 스캔이 이미 테이블 하나를
항목 하나로 조회했고, 분할하면 티켓 수가 요청 시점에 확정되지 않습니다.

---

## 4. 경계

첫 마일스톤에서 이 서비스가 접근하는 외부는 원천 하나뿐이었습니다. 수집은 세 개를
더합니다.

| 새 의존 | 용도 | 없을 때 |
|---|---|---|
| 오케스트레이터 DB (읽기) | 커넥션 정보를 조회합니다 | 수집 요청을 받아도 원천에 접속할 수 없습니다 |
| 오브젝트 스토리지 (쓰기) | 파일을 적재합니다 | 옮길 곳이 없습니다 |
| 오케스트레이터 HTTP (송신) | 완료 콜백을 보냅니다 | 폴링으로만 알립니다. 수집 자체는 동작합니다 |

앞의 둘이 없으면 수집이 동작하지 않습니다. 그래도 **서비스는 기동해야 하고 커넥션
관리와 스캔은 정상 동작해야 합니다.** 수집 API 만 503 을 반환합니다. 형제 컴포넌트가
없어도 혼자 뜬다는 것이 이 저장소의 대전제입니다.

`doctor` 가 세 항목을 각각 표시합니다. 연결 실패 한 줄로 끝내면 셋 중 무엇이 문제인지
알 수 없어 설정을 세 번 고치게 됩니다.

---

## 5. 데이터 모델

테이블 두 개를 추가합니다. `collection_items` 가 곧 큐입니다.

**별도 메시지 브로커를 두지 않습니다.** 진행 상태를 어차피 DB 에 남겨야 하고, 폴링
응답이 그 값을 읽습니다. 브로커를 두면 진행 상태의 정본이 두 곳이 됩니다.

```sql
CREATE TABLE ardp.collections (
    collection_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_connection_ref text        NOT NULL,
    source_path        text        NOT NULL,
    callback_url       text,
    status             text        NOT NULL DEFAULT 'running',
    item_count         integer     NOT NULL DEFAULT 0,
    succeeded_count    integer     NOT NULL DEFAULT 0,
    failed_count       integer     NOT NULL DEFAULT 0,
    created_at         timestamptz NOT NULL DEFAULT now(),
    updated_at         timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX collections_by_created ON ardp.collections (created_at DESC);

CREATE TABLE ardp.collection_items (
    ticket_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    collection_id    bigint      NOT NULL,
    file_ref         text        NOT NULL,
    source_path      text        NOT NULL,
    output_uri       text        NOT NULL,
    status           text        NOT NULL DEFAULT 'queued',
    retry_count      integer     NOT NULL DEFAULT 0,
    next_attempt_at  timestamptz NOT NULL DEFAULT now(),
    claimed_at       timestamptz,
    claimed_by       text,
    size_bytes       bigint,
    source_hash      text,
    error_code       text,
    error            text,
    reported_at      timestamptz,
    started_at       timestamptz,
    finished_at      timestamptz,
    created_at       timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX collection_items_file_ref_key
    ON ardp.collection_items (collection_id, file_ref);
CREATE INDEX collection_items_claimable
    ON ardp.collection_items (next_attempt_at)
    WHERE status = 'queued';
CREATE INDEX collection_items_running
    ON ardp.collection_items (claimed_at)
    WHERE status = 'running';
CREATE INDEX collection_items_unreported
    ON ardp.collection_items (collection_id)
    WHERE reported_at IS NULL AND status IN ('succeeded', 'failed', 'cancelled');
CREATE INDEX collection_items_by_file_ref
    ON ardp.collection_items (file_ref);
```

### 컬럼을 그렇게 둔 이유

| 결정 | 이유 |
|---|---|
| `ticket_id` 가 기본키입니다 | 별도 티켓 발급기를 두지 않습니다. 커넥션과 스캔이 이미 `bigint IDENTITY` 를 쓰고 있습니다 |
| 커넥션 정보를 복사하지 않습니다 | 자격증명 사본은 오케스트레이터 job 테이블에 있습니다. 커넥터가 또 복사하면 세 벌이 되고 어느 것이 정본인지 알 수 없게 됩니다. 요청을 처리하는 동안 메모리에 들고 씁니다 |
| `UNIQUE (collection_id, file_ref)` | 같은 요청이 두 번 들어와도 티켓이 두 벌 생기지 않습니다. `ON CONFLICT DO NOTHING` 으로 접수합니다 |
| `next_attempt_at` | 일시적 오류일 때 워커가 그 자리에서 기다리지 않고 항목을 대기로 되돌립니다. 워커 슬롯이 묶이지 않습니다 |
| `claimed_at` 을 주기적으로 갱신합니다 | 전송이 오래 걸려도 회수되지 않게 합니다. 6장 참고 |
| `reported_at` | 콜백을 보낸 항목을 표시합니다. 콜백이 실패하면 값이 안 채워지므로 다음 주기에 다시 보냅니다 |
| `source_hash` | 옮기면서 같이 계산합니다. 올린 뒤에 다시 읽어 계산하면 그 사이에 원천이 바뀐 경우 해시가 실제로 올린 것을 가리키지 않게 됩니다 |
| FK 를 걸지 않습니다 | 기존 테이블과 같은 방식입니다. 삭제는 애플리케이션이 자식부터 한 트랜잭션으로 처리합니다 |
| 부분 인덱스를 씁니다 | 완료된 항목이 쌓여도 대기 중인 것을 찾는 조회가 느려지지 않습니다 |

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
| 전체 | `CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS` | 우리 프로세스를 보호합니다 |
| 커넥션당 | `CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION` | 고객 원천을 보호합니다 |

두 번째 층이 없으면 문제가 됩니다. 요청 상한이 1000 이므로 파일 10만 개는 요청
100 건으로 나뉘어 오는데, 그 100 건이 전부 같은 커넥션입니다. 커넥션당 제한이 없으면
같은 서버에 동시 접속이 전체 상한만큼 열립니다.

**상한은 항목을 집는 조건으로 씁니다.** 집은 뒤에 세마포어에서 기다리게 하면, 같은
커넥션의 항목을 집은 워커들이 슬롯을 점유한 채 아무 일도 안 하게 됩니다. 그러면 다른
커넥션의 파일이 들어와도 처리할 슬롯이 없습니다.

### 살아 있음을 알립니다

워커가 파일을 옮기다가 죽으면 그 행은 `running` 인 채로 남습니다. 아무도 옮기지 않는데
상태는 진행 중입니다. 오케스트레이터는 영원히 기다리고 아무도 그 사실을 모릅니다.

그것을 막기 위해 `claimed_at` 이 `CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES` 보다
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

대기 시간은 `CONNECTOR_COLLECT_RETRY_DELAY_SECONDS` 에서 시작해 재시도마다 3배씩
늘어납니다. 기본값 5 이면 5초, 15초입니다.

`retry_count` 가 `CONNECTOR_COLLECT_MAX_RETRIES` 를 넘으면 `failed` 로 기록하고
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


class Session(Protocol):
    """접속 하나입니다. 열려 있는 동안 항목 여러 개를 옮깁니다."""

    async def copy_to(self, source_path: str, sink: Sink) -> None: ...
```

| 유형 | 세션의 실체 | `copy_to()` 가 하는 일 |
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
| 위치 | `CONNECTOR_COLLECT_TEMP_DIR`. 기본값은 시스템 임시 디렉터리입니다 |
| 이름 | `collect-{ticket_id}-{난수 8자}.tmp`. 6장이 중복 전송을 허용하므로 티켓 하나에 파일 하나가 아닙니다. 같은 이름을 두 워커가 열면 한 파일에 두 스트림이 섞여 쓰이고, 각자 자기가 쓴 바이트로 센 크기·해시가 실제 객체와 달라집니다. 시도마다 다른 이름을 씁니다 |
| 정리 | `try/finally` 로 반드시 지웁니다 |
| 프로세스가 죽어 남은 것 | 기동할 때(`CollectRunner.start`) mtime 이 `CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES` 보다 오래된 `collect-*.tmp` 를 지웁니다 |

**필요한 디스크 공간은 전체 동시 전송 수 곱하기 가장 큰 파일 크기입니다.** 전체 상한이
8 이고 원천에 1GB 파일이 있으면 최악의 경우 8GB 가 필요합니다. 이 계산식을
`README.md` 에 적습니다.

디스크가 부족하면 일시적 오류로 분류합니다. 다른 전송이 끝나면 공간이 생깁니다.
수집 요청에는 파일 크기가 오지 않으므로 받기 전에 확인할 수는 없습니다.

**임시 파일 I/O 의 분류는 드라이버가 아니라 서비스에서 합니다**
(`services/collections.py` 의 `_of_temp_file_exception`). 드라이버의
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

기존 규칙을 따릅니다. 경로에 버전을 붙이지 않고, 콜론을 쓰지 않습니다. 쓰기는 JSON
본문, 조회는 쿼리 파라미터입니다.

### 수집 요청 접수

```
POST /collections
{
  "job_connection_ref": "jc-8-1",
  "source_path": "/data/consulting",
  "callback_url": "http://orchestrator:3070/collections/callback",
  "items": [
    { "file_ref": "f-1001",
      "source_path": "/data/consulting/customer_2026_07.csv",
      "output_uri": "s3://ardp/jobs/8/ingest/f-1001/customer_2026_07.csv" }
  ]
}

201
{ "collection_id": 77, "accepted_count": 1000, "duplicate_count": 0 }
```

| 거절하는 경우 | 응답 |
|---|---|
| `items` 가 상한을 넘음 | 400. 몇 개까지인지 응답에 적습니다 |
| `items` 가 비어 있음 | 400. 0 개를 수집하는 것은 대부분 실수입니다 |
| `job_connection_ref` 를 찾지 못함 | 400 |
| 오케스트레이터 DB 나 오브젝트 스토리지 설정이 없음 | 503 |
| 같은 요청이 다시 옴 | 201. `duplicate_count` 에 세고 티켓은 다시 만들지 않습니다 |

**티켓 목록을 응답에 싣지 않습니다.** 티켓은 콜백과 조회 응답에 `file_ref` 와 나란히
실려 갑니다. 오케스트레이터는 자기 `file_ref` 로 모든 것을 되짚을 수 있으므로 대응표를
따로 만들 필요가 없습니다.

응답에 전부 실으면 응답이 중간에 끊겼을 때 문제가 됩니다. 삽입은 끝났는데 부르는 쪽이
티켓을 모르는 상태가 되고, 그때 재요청하면 중복이고 안 하면 아무도 모르는 티켓이
남습니다.

### 상태 조회

```
POST /collections/status
{ "file_refs": ["f-1001", "f-1002"] }

200
{ "reports": [
  { "ticket_id": 90001, "file_ref": "f-1001", "state": "succeeded",
    "output_uri": "s3://ardp/jobs/8/ingest/f-1001/customer_2026_07.csv",
    "size_bytes": 260046848, "source_hash": "sha256:...",
    "component_version": "0.2.0" },
  { "ticket_id": 90002, "file_ref": "f-1002", "state": "running" }
]}
```

`ticket_ids` 로 물어도 됩니다. 한 번에 물을 수 있는 개수에 상한이 있습니다.

**폴링은 조회일 뿐이고 `reported_at` 을 건드리지 않습니다.** 폴링했다고 콜백을 안
보내면 콜백 경로가 조용히 죽습니다.

### 나머지

| 경로 | 용도 |
|---|---|
| `GET /collections/{id}` | 요청 하나의 진행 상황과 건수 |
| `GET /collections/{id}/items` | 항목 목록. 페이지 조회입니다 |
| `POST /collections/{id}/cancel` | 취소 |

---

## 9. 완료 보고

콜백과 폴링을 둘 다 씁니다. 둘이 어긋나지 않는 이유는 같은 데이터를 읽기 때문입니다.
원본은 `collection_items` 한 곳입니다.

보고 루프가 주기적으로 아직 알리지 않은 종료 항목을 모아서 보냅니다.

```sql
SELECT ticket_id, file_ref, status, output_uri, size_bytes, source_hash, error_code, error
  FROM ardp.collection_items
 WHERE collection_id = $1
   AND reported_at IS NULL
   AND status IN ('succeeded', 'failed', 'cancelled')
 ORDER BY ticket_id
 LIMIT $batch
```

```
POST {callback_url}
{ "collection_id": 77, "reports": [ ... ] }
```

2xx 를 받으면 그 항목들의 `reported_at` 을 채웁니다. 실패하면 채우지 않으므로 다음
주기에 다시 잡힙니다. **콜백이 유실돼도 묻힌 채로 끝나지 않습니다.**

**파일 하나마다 콜백을 보내지 않습니다.** 10만 건이면 요청이 10만 번입니다. 5초마다
200 개씩 묶으면 500 번입니다.

**`component_version` 을 응답에 싣습니다.** 어떤 코드가 이 결과를 만들었는지 답할 수
없으면 계보가 기록이 아니라 사후 추정이 됩니다.

**같은 항목을 두 번 보고해도 안전합니다.** 오케스트레이터가 조건부 UPDATE 로 상태를
바꾸므로 이미 반영된 보고는 아무 행도 바꾸지 않습니다. 커넥터가 중복 방지를 따로
하지 않습니다.

**`callback_url` 을 요청에서 받습니다.** 설정에 두면 오케스트레이터 주소가 바뀔 때
커넥터를 다시 배포해야 합니다. 커넥터가 부르는 쪽의 주소를 모르는 편이 결합이 적습니다.

---

## 10. 에러와 상태

### 항목의 상태는 다섯입니다

| 상태 | 뜻 |
|---|---|
| `queued` | 대기 중입니다. 재시도 대기도 여기입니다 |
| `running` | 워커가 옮기고 있습니다 |
| `succeeded` | 옮겼습니다. `output_uri`, `size_bytes`, `source_hash` 가 채워집니다 |
| `failed` | 실패했습니다 |
| `cancelled` | 취소됐습니다 |

오케스트레이터에 보고하는 값도 같습니다. 안과 밖이 다르면 매핑 표가 하나 더 생깁니다.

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
결과라 재시도하지 않습니다. 판별은 `services/collections.py` 의
`_of_upload_exception` 이 botocore 예외 타입으로 합니다.

### 두 이름공간을 섞지 않습니다

| | 어디 |
|---|---|
| HTTP 4xx, 5xx 의 `code` | `problem.py`. 요청 자체가 성립하지 않을 때입니다 |
| 수집 실패의 `error_code` | 200 응답 안의 값입니다. 요청은 정상이고 그 파일이 실패한 것입니다 |

합치면 오케스트레이터가 이것이 오류인지 결과인지를 HTTP 상태로 다시 판단해야 합니다.

### 요청 단위 상태

`collections.status` 는 `running`, `done`, `cancelled` 셋입니다. 항목이 전부 종료
상태가 되면 `done` 이 됩니다. **실패한 항목이 있어도 `done` 입니다.** 요청 단위의
실패라는 것이 없습니다. 판단은 오케스트레이터가 항목별 결과를 보고 합니다.

---

## 11. 설정

수집이 설정 18 개를 더합니다. 기존 15 개와 합쳐 33 개가 됩니다. 값을 채워야 하는 것은
오브젝트 스토리지 네 개이고, 나머지는 기본값으로 동작합니다.

**오케스트레이터 DSN 은 이번 마일스톤에서 비워 둡니다** (13장). 비어 있으면 커넥터가
자기 `connections` 테이블을 읽으므로 그대로 끝까지 돌아갑니다. `.env.example` 도 같은
개수를 말합니다. 반드시 채워야 하는 것은 `CONNECTOR_PG_DSN` 과 오브젝트 스토리지 네 개,
합쳐 다섯 개입니다.

| 설정 | 기본값 | 의미 |
|---|---|---|
| `CONNECTOR_COLLECT_MAX_ITEMS_PER_REQUEST` | 1000 | 한 요청에 받는 파일 수 상한입니다 |
| `CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS` | 8 | 프로세스 전체의 동시 전송 수입니다 |
| `CONNECTOR_COLLECT_MAX_TRANSFERS_PER_CONNECTION` | 2 | 원천 하나에 대한 동시 전송 수입니다 |
| `CONNECTOR_COLLECT_MAX_RETRIES` | 2 | 일시적 오류를 몇 번까지 다시 시도할지입니다 |
| `CONNECTOR_COLLECT_RETRY_DELAY_SECONDS` | 5 | 첫 재시도까지의 대기입니다. 이후 3배씩 늘어납니다 |
| `CONNECTOR_COLLECT_QUEUE_POLL_SECONDS` | 1 | 디스패처가 큐를 확인하는 주기입니다 |
| `CONNECTOR_COLLECT_CLAIM_REFRESH_SECONDS` | 60 | 진행 중인 항목의 `claimed_at` 을 갱신하는 주기입니다 |
| `CONNECTOR_COLLECT_REQUEUE_AFTER_MINUTES` | 5 | 갱신이 이 시간 동안 없으면 대기로 되돌립니다 |
| `CONNECTOR_COLLECT_TEMP_DIR` | 시스템 임시 디렉터리 | 전송 중인 파일이 잠시 놓이는 곳입니다 |
| `CONNECTOR_COLLECT_REPORT_INTERVAL_SECONDS` | 5 | 콜백 보고 주기입니다 |
| `CONNECTOR_COLLECT_REPORT_BATCH_SIZE` | 200 | 한 번에 보고하는 항목 수입니다 |
| `CONNECTOR_COLLECT_MAX_TICKETS_PER_QUERY` | 500 | 상태 조회 한 번에 물을 수 있는 티켓 수입니다 |
| `CONNECTOR_COLLECT_SHUTDOWN_GRACE_SECONDS` | 30 | 종료 신호를 받은 뒤 진행 중인 전송을 기다리는 시간입니다 |
| `CONNECTOR_S3_ENDPOINT` | 없음 | 오브젝트 스토리지 주소입니다 |
| `CONNECTOR_S3_ACCESS_KEY` | 없음 | |
| `CONNECTOR_S3_SECRET_KEY` | 없음 | |
| `CONNECTOR_S3_REGION` | `us-east-1` | |
| `CONNECTOR_ORCHESTRATOR_PG_DSN` | 없음 | 커넥션 정보를 조회할 곳입니다. 읽기 전용 계정을 권합니다. 이번 마일스톤에서는 비워 둡니다 |

### 값 사이의 관계도 검증합니다

기존 `config.py` 의 `_bounds_make_sense_together` 에 세 가지를 더합니다.

| 검증 | 틀리면 무슨 일이 나나 |
|---|---|
| `MAX_TRANSFERS_PER_CONNECTION` 이 `MAX_CONCURRENT_TRANSFERS` 이하 | 커넥션당 상한이 전체보다 크면 그 값이 아무 일도 하지 않습니다. 선언은 됐는데 바꿔도 변화가 없는 설정이 됩니다 |
| `CLAIM_REFRESH_SECONDS` 가 `REQUEUE_AFTER_MINUTES` 미만 | 살아 있는 워커가 회수됩니다. 큰 파일이 전부 중복 전송됩니다 |
| `REPORT_BATCH_SIZE` 가 `MAX_TICKETS_PER_QUERY` 이하 | 콜백으로 보낸 것을 폴링으로 되물을 수 없는 상황이 생깁니다 |

하한도 겁니다. `MAX_CONCURRENT_TRANSFERS` 가 0 이면 디스패처가 워커를 하나도 띄우지
않고, 오류도 로그도 없이 모든 수집이 대기 상태로 남습니다.

### 기본값의 근거

**한 요청 1000 개**는 요청 본문이 300KB 내외가 되는 크기입니다. 이 정도면 단일
INSERT 로 접수할 수 있고 파싱 비용도 일반적인 요청과 다르지 않습니다. 파일 10만 개는
오케스트레이터가 100 번 나누어 보내게 되는데, 그 정도면 진행량을 조절하기에 적당한
단위입니다.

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

## 13. 입구: 아직 정해지지 않은 부분

오케스트레이터의 job 테이블은 아직 만들어지지 않았습니다. 코드가 `ardp.pipeline_file`
을 조회하고 갱신하지만 그 테이블을 만드는 DDL 이 저장소 어디에도 없고,
`ardp-app-orchestrator` 에 `schema/` 폴더 자체가 없습니다.

그래서 **엔진을 먼저 만들고 입구는 나중에 붙입니다.** 엔진을 만드는 동안에는 커넥터가
자기 `connections` 테이블에서 커넥션 정보를 읽습니다. 그러면 지금 당장 끝까지
돌려볼 수 있습니다. 오케스트레이터 설계가 나오면 조회 경로만 바꿉니다.

### 커넥터가 요구하는 계약

커넥터는 아래 네 항목만 조회합니다. 다른 컬럼이 있어도 읽지 않습니다.

| 요구 | 이유 |
|---|---|
| job 단위 커넥션 사본을 행 하나로 식별할 수 있어야 합니다 | 수집 요청이 그 행을 가리킵니다 |
| 그 행에 `connection_type` | 어느 드라이버를 쓸지 결정합니다 |
| 그 행에 `config` (jsonb) | 호스트, 포트, 계정 등 접속 정보입니다 |
| 그 행에 `secret` | 비밀번호입니다 |

세 컬럼의 이름과 형태를 커넥터의 `connections` 테이블과 같게 맞추었습니다.
오케스트레이터가 커넥터에서 복사해 오는 값이므로, 이름을 바꾸면 복사하는 쪽에서
매핑 표를 하나 더 만들게 됩니다.

**그 행은 한 번 만들어진 뒤 변경되지 않아야 합니다.** 커넥션을 나중에 수정하거나
삭제해도 진행 중인 job 이 끝까지 도는 것이 이 구조의 목적입니다. 값이 바뀌면 같은
job 의 두 요청이 다른 자격증명을 쓰게 됩니다.

**커넥터는 읽기 전용으로 접근합니다.** 커넥터가 오케스트레이터 테이블에 쓰면 그
테이블의 소유가 두 곳이 되고, 어느 쪽이 마지막에 썼는지 알 수 없게 됩니다.

### 이 결정으로 생기는 비용

| 비용 | 대응 |
|---|---|
| 커넥터 테스트가 이 폴더 안에서 완결되지 않습니다 | 그 테이블을 테스트 픽스처로 만들어 씁니다. 커넥터의 `migrations/` 에는 넣지 않습니다. 남의 테이블이기 때문입니다 |
| 오케스트레이터가 컬럼을 바꾸면 커넥터가 배포 후에 깨집니다 | 계약 테스트를 둡니다. 실제 DB 에 그 테이블과 컬럼이 있는지 확인합니다 |

### 저장소의 기존 계약 문서와 어긋납니다

`contracts/interface.md` 세 곳에 같은 문장이 있습니다.

> `job` · `job_run` · `pipeline_file` · `pipeline_file_event` 는 오케스트레이터가
> 소유한다. connector 는 읽지 않는다

DB 를 공유하기로 한 것은 이 문장을 바꾸는 결정입니다. 오케스트레이터 설계가 확정될 때
그 문서도 같이 고쳐야 합니다.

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
