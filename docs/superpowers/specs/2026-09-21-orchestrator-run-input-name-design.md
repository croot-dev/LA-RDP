# ardp-app-orchestrator run 표시 이름 설계

**작성일** 2026-09-21
**범위** `ardp.orc_run` 에 `input_name` 컬럼을 추가하고, 1단계 run 을 등록할 때 스캔 항목의
이름을 복사한다. 화면이 읽는 API 응답까지다.
**배경** [2026-09-21-connector-jira-collect-design.md](2026-09-21-connector-jira-collect-design.md)
가 이 변경을 부른 이유다. 그 설계서는 커넥터만 다루고, 이 변경은 오케스트레이터에서 끝난다.

---

## 1. 무엇을 만드는가

화면은 지금 원천 문서의 이름을 1단계 run 의 `input_uri` 로 표시한다
(`api.py` 의 `DocumentLineageOut.source_path`). FTP 와 PostgreSQL 은 그 값에서 이름이
유도되지만 Jira 는 유도되지 않는다.

| 유형 | `con_scan_items.source_path` | `con_scan_items.name` | 경로에서 이름이 나오는가 |
|---|---|---|---|
| FTP | `/upload/2026/보고서.pdf` | `보고서.pdf` | 나온다 |
| PostgreSQL | `public.orders` | `orders` | 나온다 |
| Jira | `XM-1452` | `로그인 실패 시 재시도 정책` | 나오지 않는다 |

Jira Job 의 문서 목록은 `XM-1452` 만 100줄 나열된다. 사용자는 어느 이슈인지 알 수 없다.

그래서 `ardp.orc_run` 에 표시 이름 컬럼 1개를 추가하고, run 을 등록할 때
`con_scan_items.name` 을 복사한다.

## 2. 조인이 아니라 복사인 이유

`orc_run` 주석의 규칙 ②는 계산되는 값을 저장하지 말라고 한다
(`schema/ddl/001_init.sql`). 이 값은 그 규칙에 걸리지 않는다. 나중에 계산되지 않기
때문이다.

스캔 항목은 3곳에서 삭제된다.

| 시점 | 코드 |
|---|---|
| 재스캔 | `repositories/scans.py:258` |
| 스캔 삭제 | `repositories/scans.py:271` |
| 커넥션 삭제 | `repositories/connections.py:53` |

읽는 시점에 조인하면 재스캔 1번으로 과거 Job 의 이름이 전부 사라진다. run 은 남는데
이름만 없어지므로, 조인은 답이 될 수 없다.

등록 시점의 사본이어야 한다. 같은 이유로 접속 정보가 이미 `ardp.orc_job_connection`
사본이고(`schema/ddl/003_job_connection.sql`), 이 컬럼은 그 결정을 따른다.

## 3. 컬럼

### 3.1 DDL

`schema/ddl/013_run_input_name.sql` 을 추가한다.

```sql
-- 013 — orc_run.input_name, 이 run 이 다루는 대상의 표시 이름
--
-- 화면은 원천 문서의 이름을 1단계 run 의 input_uri 로 표시해 왔다. FTP 는 경로의
-- 마지막 조각이 이름이라 그것으로 충분했지만, Jira 는 input_uri 가 이슈 키(XM-1452)여서
-- 제목이 어디에도 없다.
--
-- 값의 원천은 con_scan_items.name 이고 등록 시점에 복사한다. 조인으로 읽지 않는
-- 이유는 재스캔이 그 행을 삭제하기 때문이다. 접속 정보를 orc_job_connection 으로
-- 복사한 것과 같은 판단이다 (013 설계서 2절).
ALTER TABLE ardp.orc_run
    ADD COLUMN IF NOT EXISTS input_name text;

COMMENT ON COLUMN ardp.orc_run.input_name IS
    '이 run 이 다루는 대상의 표시 이름이다. 등록 시점의 사본이라 원천이 바뀌어도 따라가지 않는다. 1단계 run 만 값을 갖고 NULL 은 해당 없음을 뜻한다.';
```

인덱스를 만들지 않는다. 표시 전용이라 조건으로 쓰이지 않는다.

### 3.2 이름을 `input_name` 으로 정한 근거

후보는 `input_name` 과 `input_item_name` 이었고 `input_name` 으로 정했다.

- `item` 은 `con_scan_items` 라는 커넥터의 엔티티명이다. 오케스트레이터의 DDL 12개와
  `src/` 전체에 `item` 이 0건이고, `001_init.sql` 의 규칙 ①이 남의 개념을 타이핑하지
  말라고 한다. `transitions.py:1352` 는 이미 `con_scan_items.is_selected` 를 세면서
  결과를 `item_count` 가 아니라 `selected_count` 로 받는다.
- `orc_run` 은 `run_type` 중립이다. `api` 와 `block` 짜리 run 에는 항목이라는 것이
  없지만 입력은 있다. `input_uri` 가 모든 `run_type` 에 있으므로 `input_name` 도 있다.
- db-naming 규칙은 같은 의미의 컬럼을 같은 이름으로 유지하고, 역할별로 참조할 때
  역할을 앞에 붙인다(`root_run_id`, `parent_run_id`). 원본이 `name` 이므로
  `input_` 을 붙이면 `input_name` 이다.

### 3.3 채우는 범위

1단계 run 만 채운다. 컬럼은 nullable 이다.

| run | `input_name` |
|---|---|
| 1단계 (connector/main) | 스캔 항목의 이름 |
| 2단계 이후 (extractor 등) | NULL |

후손 run 은 콜백이 만들고 스캔 항목이 없다. 화면이 읽는 것은 계보의 뿌리 1개뿐이므로
(`api.py:2378` 의 `source_path=root.input_uri`) 상속시킬 이유가 없다. 상속시키면 같은
문자열이 파이프라인 단계 수만큼 복제되고 읽는 코드는 생기지 않는다.

### 3.4 `run_identity` 재료가 아니다

`run_id = uuid5(NS, "{job_id}:{module_id}:{job_connection_id}:{input_uri}")` 는 그대로
둔다. 이름을 재료에 넣으면 Jira 에서 이슈 제목을 수정한 순간 같은 이슈가 다른 run 이
되어 재시도가 새 run 으로 갈라진다.

`schema/ddl/002_run_identity.sql` 과 `src/identity.py` 를 고치지 않는다.

## 4. 등록 문장

`adapters/transitions.py` 의 `register_targets()` 한 문장이다. 지금은 `i.source_path`
1개만 넘긴다.

### 4.1 `DISTINCT` 를 `DISTINCT ON` 으로 바꾼다

지금 문장의 `SELECT DISTINCT` 는 같은 커넥션의 두 스캔이 같은 파일을 담았을 때 한 행으로
접는 역할을 한다. 이것은 의도이고 검사가 있다
(`integration-tests/test_job_registration.py:158`).

`i.name` 을 SELECT 목록에 더하면 그 접기가 깨진다. 두 스캔 사이에 원천에서 이름이
바뀌면 행이 2개가 되고, `ON CONFLICT DO NOTHING` 이 둘 중 먼저 도달한 쪽을 남긴다.
어느 쪽이 남는지가 실행마다 달라진다.

`DISTINCT ON (run_id)` 로 접는 기준을 명시하고, 최신 스캔의 이름이 이기도록 정렬한다.

```sql
INSERT INTO ardp.orc_run (run_id, attempt_seq, job_id, module_id,
                          run_type, status, input_uri, input_name, job_connection_id)
SELECT DISTINCT ON (t.run_id)
       t.run_id, 1, %(job_id)s, %(module_id)s,
       %(run_type)s, %(registered)s, t.source_path, t.name, t.job_connection_id
  FROM (
        SELECT ardp.run_identity(%(ns)s::uuid, %(job_id)s, %(module_id)s,
                                 jc.job_connection_id, i.source_path) AS run_id,
               i.source_path, i.name, i.scan_id, jc.job_connection_id
          FROM ardp.con_scan_items i
          JOIN ardp.con_scans s ON s.scan_id = i.scan_id
          JOIN ardp.orc_job_connection jc
            ON jc.job_id = %(job_id)s
           AND jc.direction_type = 'source'
           AND jc.origin_connection_id = s.connection_id
         WHERE i.scan_id = ANY(%(scan_ids)s)
           AND i.is_selected
       ) t
 ORDER BY t.run_id, t.scan_id DESC
ON CONFLICT DO NOTHING
  RETURNING run_id
```

서브쿼리로 한 겹 감싼 이유는 `DISTINCT ON` 과 `ORDER BY` 가 같은 식을 요구해서
`run_identity(...)` 를 2번 적게 되기 때문이다. 별칭을 한 번만 쓰는 쪽이 읽기 낫다.

`ON CONFLICT DO NOTHING` 은 남긴다. 접는 대상이 다르다. `DISTINCT ON` 은 이 문장 안의
중복을 접고, `ON CONFLICT` 는 이미 표에 있는 행을 접는다.

반환은 그대로 `len(rows)` 이고 등록 건수의 뜻이 바뀌지 않는다.

### 4.2 docstring

기존 docstring 의 `DISTINCT` 설명 1줄을 바꾼다. 나머지는 손대지 않는다.

## 5. 읽는 쪽

| 파일 | 변경 |
|---|---|
| `src/state.py` | `Run` 에 `input_name: str \| None = None` 추가 |
| `src/adapters/transitions.py` | `to_run()` 에 `input_name=row.get("input_name")` 추가 |
| `src/api.py` | `DocumentLineageOut` 에 `source_name: str \| None` 추가, `_document_lineage()` 가 `root.input_name` 을 넣는다 |

`to_run()` 이 `row.get()` 을 쓰므로 컬럼이 없는 DB 에서도 죽지 않는다. 그래도 배포
순서는 DDL 이 먼저다 (7절).

### 5.1 응답 예

```json
{
  "source_id": "c7d2...41ef",
  "source_path": "XM-1452",
  "source_name": "로그인 실패 시 재시도 정책",
  "job_connection_id": 88,
  "status": "COMPLETED",
  "last_stage_id": "extract",
  "lineage_coverage": "EXPLICIT",
  "chain": []
}
```

### 5.2 문서 1건 조회의 기준을 바꾸지 않는다

`GET /jobs/{job_id}/lineage/documents/{document_nm}` 은 `input_uri` 로 찾는다
(`api.py:2026`). 그 기준을 유지한다.

`input_name` 은 표시 전용이고 유일성이 없다. 같은 Job 안에 제목이 같은 이슈가 2건
있을 수 있고, FTP 는 폴더가 다른 동명 파일이 흔하다. 조회 기준을 이름으로 옮기면
409 후보가 늘기만 한다. 문서의 신원은 `input_uri` 다.

## 6. 기존 행

`UPDATE` 를 돌리지 않는다. 013 적용 전에 등록된 run 은 `input_name` 이 NULL 로 남고,
나중에도 채우지 않는다. 채울 원천인 `con_scan_items` 행이 이미 삭제되었기 때문이다.

경계는 013 적용 시점이 아니라 Job 등록 시점이다.

| | `input_name` |
|---|---|
| 013 이전에 등록된 Job 의 run | NULL (영구) |
| 013 이후에 등록된 Job 의 run | 스캔이 준 이름 |

`input_uri` 값으로 백필하는 안을 기각했다. 근거는 3가지다.

- 백필한 값은 이름이 아니다. FTP 는 `보고서.pdf` 대신 `/upload/2026/보고서.pdf` 가
  들어가고, PostgreSQL 은 `orders` 대신 `public.orders` 가 들어간다.
  `con_scan_items.name` 의 정의(경로의 마지막 조각)와 어긋난다.
- 스캔이 준 진짜 이름과 백필한 가짜 이름이 같은 컬럼에 섞이는데, 값만 봐서 구분할 수
  없다.
- `SELECT count(*) FROM ardp.orc_run WHERE input_name IS NULL` 로 답하던 질문이
  불가능해진다.

화면은 `source_name` 이 없으면 `source_path` 를 표시한다. 사용자 눈에 옛 Job 은 지금과
같고, 달라지는 것은 새 Job 부터다.

## 7. 배포

개발서버는 소스와 DDL 을 bind 마운트로 보므로 재빌드가 필요 없다. 의존성이 바뀌지
않는다.

1. `git pull`
2. `python -m src migrate` 로 013 을 적용한다
3. 컨테이너를 재시작한다

DDL 이 코드보다 먼저다. `to_run()` 은 컬럼이 없어도 견디지만 `register_targets()` 의
INSERT 는 컬럼 이름을 적으므로, 코드가 먼저 뜨면 Job 등록이 실패한다.

`migrate` 는 `ardp.orc_migrations` 에 파일 이름을 기록하므로 재실행이 안전하다.

> 관찰만 적어 둔다. `schema/ddl/` 에 `012_direction_type.sql` 과
> `012_dispatch_control.sql` 이 있고 `pending_scripts()` 가 번호로 정렬하므로 두 파일의
> 순서는 `iterdir()` 이 정한다. 둘 사이에 의존이 없어 지금은 문제가 없다. 이 설계에서
> 고치지 않는다.

## 8. 테스트

`integration-tests/test_job_registration.py` 에 더한다. 이 문장은 DB 없이 검증할 수 없다.

- 선택된 항목의 `name` 이 `orc_run.input_name` 에 그대로 들어간다
- 두 스캔이 같은 `source_path` 를 다른 이름으로 담으면 run 이 1건이고, 이름은 나중
  스캔의 것이다
- 이름만 다르고 `source_path` 가 같으면 `run_id` 가 같다
- `_items()` 헬퍼는 이미 `name` 을 넣고 있으므로 픽스처를 바꾸지 않는다

`tests/unit/` 에 더한다.

- `to_run()` 이 `input_name` 없는 행을 받아 `None` 으로 만든다
- `_document_lineage()` 가 `root.input_name` 을 `source_name` 으로 낸다

## 9. 이 설계가 하지 않는 것

- **커넥터를 고치지 않는다.** `con_scan_items.name` 은 이미 있고 Jira 스캔도 이미
  채운다.
- **백필하지 않는다** (6절).
- **문서 조회 기준을 바꾸지 않는다** (5.2).
- **프론트엔드 화면을 만들지 않는다.** 이 엔드포인트를 읽는 화면이 아직 없다
  (`frontend/apps/portal` 에 `lineage` 사용처가 0건이다). 생성 타입
  (`frontend/packages/api-client/generated/orchestrator.schema.d.ts`)에 `source_name` 이
  늘어나는 것까지가 이 설계의 범위다. `source_name ?? source_path` 로 표시하는 것은
  그 화면을 만드는 쪽의 일이다.
- **후손 run 에 상속시키지 않는다** (3.3).

## 10. 최종 리뷰에서 드러난 것 (2026-09-22)

### 10.1 §1 의 전제가 틀렸다 — 화면은 `lineage/documents` 를 안 읽는다

§1 은 「화면은 지금 원천 문서의 이름을 1단계 run 의 `input_uri` 로 표시한다
(`DocumentLineageOut.source_path`)」고 적었다. 실제로 프론트가 부르는 것은
`GET /jobs/{job_id}/steps/{stage_id}/outputs`(`stage_outputs()`, OR-IF-013)이고,
`lineage/documents` 는 `frontend/apps/portal` 안에 사용처가 0건이다 (§9 의 서술은
「아직 없다」가 아니라 「다른 문을 쓴다」가 맞다).

`stage_outputs()` 의 `name` 은 `regexp_replace(input_uri, '^.*/', '')` 로 만든다.
Jira 는 `input_uri = "XM-1452"` 라 이 값이 그대로 `XM-1452` 다. **이 설계가 고친
`lineage/documents` 는 사용자가 실제로 보는 화면이 아니다.**

`stage_outputs()` 를 이 설계에 포함시킬지는 사용자 판단으로 **별건으로 뺀다.**
근거: 이번 설계는 배선까지만 하고, `stage_outputs()` 는 `q` 검색 대상 확장(계약
`OR-IF-013` 의 `q` 는 지금 `input_uri` 부분일치다)까지 같이 봐야 해서 범위가 다르다.
후속 설계서에서 다룬다.

### 10.2 `RUN_FIELDS` 에 `input_name` 이 빠졌다 — 실제 결함이었다

`adapters/transitions.py` 의 `RUN_FIELDS` 는 `_RUN_COLUMNS`(SELECT 목록)의 원천이고
`_RUN_VIEW`·`_LATEST`·`claim()` 이 전부 그것을 쓴다. `input_name` 이 그 목록에 없어서
`to_run()` 의 `row.get("input_name")` 이 **항상 `None`** 을 받았다. DB 는 맞게
채워지는데 읽는 쪽이 그 컬럼을 SELECT 조차 안 한 것이다.

**검사 7건이 왜 이것을 못 잡았는지** — 등록 검사(`test_job_registration.py`)는
`_runs()` 라는 별도의 생 SQL로 직접 읽어 `_RUN_VIEW` 를 안 지나고, 단위 검사
(`test_run_input_name.py`)는 행 dict 를 손으로 만들어 SELECT 자체가 없고,
`test_lineage_for_the_screen.py` 도 `Run` 객체를 스텁으로 만든다. DB → SELECT →
`Run` → JSON 을 한 번에 지나는 검사가 계획의 세 Task 어디에도 속하지 않았다.

고친다: `RUN_FIELDS` 에 `input_name` 추가.

### 10.3 재시도가 이름을 잃는다 — 실제 결함이었다

`fail()` 의 다음 시도 INSERT 가 컬럼을 손으로 나열하는데 `input_name` 이 빠졌다.
같은 함수에 「재시도 행이 접속 정보를 잃으면 안 된다」는 주석과 함께
`job_connection_id` 를 옮기는 처리가 바로 위에 있는데, 같은 판단을 이름에는
안 붙였다. `_LATEST` 가 `attempt_seq DESC` 로 최신 시도만 보여주므로, 1단계
run 이 한 번이라도 재시도되면 그 순간부터 이름이 영구히 사라진다. Jira 는
429·타임아웃 재시도가 흔해서 드문 경로가 아니다.

고친다: `fail()`(그리고 같은 모양이면 `retry_failed()`)의 INSERT 에 `input_name`
을 옮기는 한 줄을 더한다.

### 10.4 검사를 보강한다

`integration-tests/test_run_lineage.py`(실제 DB로 `/jobs/{job_id}/lineage/documents`
를 부르는 자리)에 `source_name` 단언을 더한다. 이것이 §8 의 빈틈을 메운다 —
DB에 쓰고 화면 JSON 으로 나오는 것까지 한 번에 지나는 검사가 이제 생긴다.
