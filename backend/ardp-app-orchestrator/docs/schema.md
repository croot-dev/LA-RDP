# 스키마 — `schema/ddl/` 이 정본이다

> `ardp-app-orchestrator` 컴포넌트 문서. 여기는 「`schema/` 의 .sql 을 누가 언제
> 적용하는가」만 적는다. 표·컬럼의 «이유»는 DDL 파일 안의 주석과 `COMMENT ON` 이 말한다.

---

## 이름 — `orc_` 는 「우리 것」이다

`ardp` 스키마는 **커넥터와 같이 쓴다.** `\dt ardp.*` 한 줄에 `job` · `run` · `scans` ·
`connections` 가 섞여 나오면 이름만 보고는 주인을 알 수 없고, 남의 표에 쓰는 일이
사고가 아니라 실수로 일어난다. 그래서 오케스트레이터 소유 표는 전부 `orc_` 로 시작한다.

**표만이 아니다** — 인덱스와 제약(`orc_run_pkey` · `orc_run_dispatch_idx`), 시퀀스,
그리고 마이그레이션 기록표(`ardp.orc_migrations`)까지 간다. 반쯤 지켜지는 규칙은
규칙이 아니다. 예외는 함수 `ardp.run_identity()` 하나다 — 이름을 바꾸면 등록 SQL 과
`identity.py` 대조 테스트가 같이 움직여야 해서 미뤘다 (**미정**, `ddl/006` 헤더 참고).

집행하는 것은 `tests/unit/test_orc_prefix.py` 다 — 표를 만들고 rename 을 빠뜨리거나,
코드가 옛 이름을 말하면 `make check` 가 깨진다. 커넥터 소유 표(`connections` ·
`scans` …)는 그 파일의 `FOREIGN` 에 이유와 함께 적혀 있다.

`ddl/` 의 옛 파일들은 옛 이름 그대로다. 001~005 는 이미 적용된 파일이라 옛 이름으로
만들고 **`006_orc_prefix.sql` 하나가 표·제약·인덱스·시퀀스를 `RENAME` 한다.**
**적용된 파일을 고치면 배포된 DB 와 새로 만든 DB 가 갈린다** (003 · 005 와 같은 원칙).

기록표만 번호 붙은 파일로 못 바꾼다. `apply_pending` 이 파일을 열기 «전»에 그것을
읽으므로, 바꾸는 자리가 부트스트랩 «안»이다 — `CREATE TABLE` 앞의 DO 블록이
`ardp.orchestrator_migrations` 를 넘겨받는다. 뒤에 두면 빈 표가 먼저 생겨 001 부터 다시 돈다.

## 폴더

```
schema/            컴포넌트 루트 — 백엔드 컴포넌트 공통 폴더 규약 (2026-09-04)
└── ddl/           표의 «모양». 한 번 적용하고 파일 이름을 기록한다
```

카탈로그(`orc_component` · `orc_component_module` · `orc_run_type`)의 씨앗은 지금
`ddl/` 안에 있다 (001 이 넣고, 003·004 가 고치고, 005 가 중복을 지우고 유니크를 건다).
씨앗을 «내용» 폴더(`seed/`)로 갈라내는 안은 **미정**이다 — 가르면 「컴포넌트를 하나
늘렸다」가 새 마이그레이션 파일이 아니라 목록 수정이 된다.

실제로 그렇게 깨진 적이 있다 — 카탈로그 INSERT 가 `001_init.sql` 안에 `ON CONFLICT`
없이 있었고, compose 가 `up` 마다 `migrate` 를 돌리는 개발서버에서 컴포넌트 7행이
91행으로 쌓였다 (2026-09-03). `Transitions.module()` 이 run 과 다른 `module_id` 를
집어 **제출이 0건**이 됐다. `ddl/005_catalog_unique.sql` 이 그 뒷수습이다.

## `migrate` 가 하는 일

```
uv run --package ardp-app-orchestrator python -m src migrate
```

아직 안 돌린 `ddl/*.sql` 만 번호 순서로 적용하고, 파일 이름을 `ardp.orc_migrations`
에 기록한다. 파일 하나가 한 트랜잭션이다. 두 번째 호출은 「이미 최신」이다.

**기록은 파일 이름이다.** 이미 적용된 파일은 이름을 바꾸지 않는다 — 바꾸면 그 DB
에서 다시 돈다.

**기록 표 이전의 DB** (2026-09-03 이전의 `migrate` 는 기록 없이 매번 전부를 돌렸다)
는 둘로 나뉜다. 005 가 아직 안 돈 DB 는 001 이 한 번 더 돌고 005 가 중복을 지워
결과가 같다. 005 까지 돈 DB 는 001 의 카탈로그 INSERT 가 005 의 유니크 인덱스
(`component_nm_key`)에 걸린다 — 개발서버가 그랬다 (2026-09-07). 그래서 기록이
비었는데 그 인덱스가 있으면 `apply_pending` 의 `_baseline` 이 001~005 를 **돌리지
않고 기록만** 하고, 006 부터 적용한다.

**파일 하나가 실패하면** 그 파일의 변경만 되돌리고 파일 이름과 원인을 말한다
(`MigrationFailed`). 앞서 성공한 파일은 기록돼 있으므로 다음 호출은 실패한 파일부터
다시 본다. 실패한 트랜잭션 위에서 unlock 을 돌리면 `InFailedSqlTransaction` 이 진짜
원인을 가리므로, unlock 앞에 rollback 이 있다.

## 카탈로그는 샘플이 아니다

`orc_run.module_id` 가 `orc_component_module` 의 한 줄을 가리킨다 — 없으면 Job 등록이
첫 INSERT 에서 죽는다. 그래서 카탈로그 씨앗은 DDL 과 «같이» 간다.

「모델을 눈으로 확인하는」 샘플 Job 은 다른 것이고, `src/seed.py` 가
`python -m src seed [--reset]` 으로 따로 넣는다. 그쪽은 배포에 안 낀다.

## 어디에 있고, 어떻게 실리나

컴포넌트 루트 `schema/` 가 소스 트리의 정본이다 (폴더 규약). 배포에는 두 길이 있다.

- **이미지** — Dockerfile 이 `backend/` 를 통째로 COPY 하므로 루트 `schema/` 가 그대로 있다.
- **휠** — hatchling `force-include` 가 `schema/` 를 패키지 안(`src/schema`)으로 실어 준다.

`__main__.SCHEMA_DIR` 가 그래서 둘 다 본다 — `files("src")/schema/ddl` (휠·네이티브)이
없으면 패키지 «옆»의 `schema/ddl` (소스 트리). 리포 구조를 가정한 `parents[N]` 계산은
안 한다 (`test_08` 이 집행).

## 007 — 실행 «사이»의 계보

시도 이력은 `orc_run` 의 행이 말한다. 「이 run 은 어느 run 의 산출물을 먹었나」는
지금까지 없었고, `input_uri = 앞 run 의 output_uri` 로 «추정»할 수만 있었다 — 배리어
(`n-file`) 는 입력이 Job 프리픽스라 그 추정조차 안 됐다. `007_run_lineage.sql` 이 둘을 더한다.

| 무엇 | 어디 | 뜻 |
|---|---|---|
| `orc_run_edge` | 새 표 | 부모 시도 → 자식 시도, 관계 하나가 행 하나(n:m). `input_uri` 는 «실제로 준» 객체 |
| `orc_run.component_version` | 컬럼 | 성공 콜백이 실어 온 «그 시도를 처리한» 버전 |
| `orc_run.retry_limit` | 컬럼 | 백필이 준 이 run 의 재시도 한계(몇 번째 시도까지). NULL 이면 설정 |
| `orc_run.backfill_engine_run_id` | 컬럼 | 이 시도를 «연» 워크플로우 엔진 실행 ID. 백필이 연 시도만 값이 있다 |
| `orc_run.dispatch_engine_run_id` | 컬럼 | 이 시도를 컨테이너로 «보낸» 엔진 실행 ID — `claim` 이 찍는다 (010). 엔진 실행 하나가 여러 행을 갖는 것이 곧 1:N. 만료 후 다시 집히면 마지막 것 |

**간선은 다음 run 을 INSERT 하는 그 트랜잭션에서 쓴다** (`external.open_next` →
`Transitions.link_inputs`). 자식이 재시도되면 `fail()` 이 새 시도로 복사한다.
양쪽 FK 가 `(run_id, attempt_seq, job_id)` 라 다른 Job 의 run 을 잇는 행은 DB 가 거절한다 —
그래서 `orc_run` 에 그 셋의 유니크(`orc_run_attempt_job_key`)가 같이 생긴다.
앞→뒤 방향은 코드가 지킨다. 부모는 언제나 표(`PIPELINE`)의 바로 앞 단계다.

007 이전의 run 에는 간선이 없다. **되살리지 않는다** — 같은 경로·시각을 보고 관계를
확정하면 그것은 기록이 아니라 추정이다. API 는 그런 run 을 `UNRECORDED` 로 표시한다.

## 009 — 데이터의 버전은 Job 의 사슬이다

완료된 산출물은 덮어써지지 않는다 — 재시도는 `FAILED` 에만 열리고, 성공 결과의 재계산은
새 Job 이며, 경로에 `job_id` 가 들어간다. 그래서 **데이터의 버전 단위는 Job** 이고,
없던 것은 「Job 57 이 Job 42 를 대체한다」는 행뿐이었다. `009_job_versions.sql` 이 그것을 더한다.

| 무엇 | 어디 | 뜻 |
|---|---|---|
| `orc_job.supersedes_job_id` | 컬럼 | 이 Job 이 대체하는 이전 Job. 사슬의 뿌리가 데이터셋의 신원, 사슬이 버전 목록 |

- **dataset 표를 두지 않는다.** 뿌리 Job 이 그 역할이다
- **«현재» 포인터를 두지 않는다.** 같은 목적지로 나간 것 중 publishing run 이 마지막으로
  `COMPLETED` 된 Job 이 현재다 — `GET /jobs/{job_id}/versions` 가 계산한다
- **복원은 행이다.** `POST /jobs/{job_id}/publish` 가 그 Job 의 발행 run 에 `attempt_seq + 1`
  을 연다 (`Transitions.republish`). `retry_failed` 의 거울 — 그쪽은 `FAILED`, 이쪽은 `COMPLETED`
- `ON DELETE SET NULL` — 옛 버전을 지우면 그 뒤 Job 이 새 뿌리다

## 017 — run 이 다루는 문서

문서의 신원은 계보의 뿌리인 수집(커넥터) run_id 다. 의미 분석 · 관계 분석의
`document_id` 가 이미 그 값이다. `017_run_doc_id.sql` 이 그것을 run 행에 적는다.

| 무엇 | 어디 | 뜻 |
|---|---|---|
| `orc_run.doc_id` | 컬럼 | 수집 run_id. 커넥터 run 은 자기 run_id, 뒤 1-file 단계는 자기를 연 앞 run 의 값, 재시도 행은 이전 시도의 값. n-file run 은 NULL |

- **간선으로 계산되는 값이지만 저장한다** (001 규칙 ②의 예외). 패키저가 문서별 run 을
  `GROUP BY doc_id` 로 고르게 하려는 것이다 — 재귀 질의를 남의 컴포넌트에 두지 않는다
- **판 스냅샷 간선에서는 받지 않는다.** 의미 분석 run 은 판 스냅샷을 두 번째 부모로
  갖는다(015). 값은 run 을 «여는» 자리에서 앞 run 으로부터 정하고, 백필도 커넥터에서
  1-file 자식만 따라 내려간다

## 파일을 늘릴 때

| 무엇을 | 어디에 | 이름 |
|---|---|---|
| 표·컬럼·인덱스·함수를 바꾼다 | `ddl/` | 다음 번호 (`010_...`) |
| 컴포넌트나 모듈을 늘린다 | `ddl/` | 다음 번호 — 카탈로그 INSERT 도 마이그레이션이다 (미정: seed/ 분리) |
| `run_type` 값을 늘린다 | `ddl/` | `ardp.orc_run_type` 에 INSERT 한 줄 (CLAUDE.md §3) |

새 표는 처음부터 `orc_` 로 만든다 — rename 은 이행기의 장치였지 규약이 아니다.

## 이 테이블을 직접 읽는 다른 컴포넌트

| 컴포넌트 | 테이블 · 컬럼 | 정본 |
|---|---|---|
| `ardp-connector` | `orc_job_connection` | 커넥터 `repositories/collect_runs.py` |
| `ardp-packager` | `orc_job(job_id, title)` · `orc_run(run_id, attempt_seq, job_id, module_id, status, input_uri, output_uri, component_version, status_msg, requested_at, completed_at)` · `orc_component_module(module_id, component_id, module_nm)` · `orc_component(component_id, component_nm)` · `orc_run_edge(parent_run_id, child_run_id, child_attempt_seq)` · `orc_job_connection(job_connection_id, connection_type, config, secret)` | 패키저 `src/db.py` 의 `REQUIRED_COLUMNS` |

위 컬럼의 이름이나 테이블 이름을 바꾸면 해당 컴포넌트도 같은 배포에서 함께 고친다.
패키저의 로컬 통합 테스트(`backend/ardp-packager/tests/integration`, 실행 방법은 `.env.test` 주석)가 이 DDL 로 테이블을 만들어 확인한다.
