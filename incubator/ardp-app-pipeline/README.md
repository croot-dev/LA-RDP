# ardp-app-pipeline

Job(파일 1만~100만 건)을 등록받아 외주 추출·분석을 거치고, 성공한 결과만
번들로 묶어 배포하는 파이프라인 실행 엔진. Dagster 위에서 돈다.

`backend/ardp-app-orchestrator` 대체 후보. 아직 `backend/` 미승격, 나란히 둔 상태.

---

## 핵심 규칙

| # | 규칙 | 왜 |
|---|---|---|
| 1 | **단계는 서로 안 부른다.** discover→ingest→extract_submit→extract_poll→analyze_submit→analyze_poll, Dagster job 1개 = 단계 1개. 연결은 `pipeline_file.status` 컬럼뿐 | 단계 하나 멈춰도 나머지는 계속 돔. 배리어 없음 |
| 2 | **Job = 배포 단위 1개.** 파일 전부 `ANALYZED`/`FAILED` 되면 `job_finalize`가 성공분만 번들 하나로, 실패는 사유만 manifest에 | 대가: 파일 1개가 3시간 버티면 나머지 배포도 늦어짐(감수한 트레이드오프, `state.py` docstring 참고) |
| 3 | **apply ≠ start.** `create_job()` 직후 `DRAFT`, `start_job()`(CLI `start --job-id`) 불러야 `RUNNING`. `discover`가 유일한 게이트 | UI에서 등록·실행을 분리해서 보여주고 싶다는 요구 |
| 4 | **폴링·콜백 둘 다 전이할 수 있다.** 콜백에 결과(산출물 위치)가 있으면 즉시 전이(`resolve_callback`), 없으면 신호만(`note_callback`) | `WHERE status = 제출 상태` 조건부 UPDATE라 먼저 반영되는 쪽만 이기고 레이스 안 갈라짐 |
| 5 | **스토리지 키 = `job_id/file_id`.** `ardp/job/{job_id}/{raw\|extract\|analyze}/{file_id}/{파일명}` | file_id는 PK라 재시도해도 같은 키. sha256은 아예 계산·저장 안 함(내용 체크섬·dedup 없음) |

```
DRAFT ──start_job()──▶ RUNNING ──(파일 전부 ANALYZED/FAILED)──▶ FINALIZING ──▶ DONE
```
`CANCELED`: `JobStatus`에 값만 있고 세팅하는 코드 없음(미구현).

---

## 배경

- **Job 하나에 파일 1만~100만 건** → "파일마다 런"·"Job마다 런"은 Dagster 런
  오버헤드가 건수에 비례 폭발, "한 런이 전 구간 담당"은 런 하나가 몇 시간을
  붙잡음. 그래서 상태 큐를 여러 단계가 나눠 갉아먹는 구조(규칙 1) → 폴링만
  전이 권한(규칙 4)
- **외주 소요시간 1분~1시간, 예측 불가** → 제출이 응답 기다리면 실행 슬롯
  점유. 제출/폴링 분리, 폴링은 벌크 조회(건당이면 10만 건×2분 주기 = 초당
  800 요청)

---

## 왜 `backend/` 가 아니라 여기 있는가

`tests/architecture/test_03_orchestrator_free.py`(이 리포에서 가장 중요한
테스트)가 **`backend/` 안 `ardp-app-orchestrator` 밖에서 dagster import 하면
실패**시킨다. 이 모듈은 Dagster 설계라 `backend/`에 두면 그 테스트가 깨짐 →
설계 채택 전까진 `incubator/`에 둔다.

`incubator/`는 아키텍처 테스트 검사 범위(`backend`·`tools`·`tests`·`build`)
밖이라 `make check`엔 영향 없음.

### 승격 체크리스트

1. `git mv incubator/ardp-app-pipeline backend/`
2. 루트 `pyproject.toml` workspace members·sources 등록
3. `test_03`의 `ORCHESTRATOR`를 "엔진을 아는 모듈 집합"으로 확장 (규칙 약화 아님 — 가두는 곳이 1→2, 대신 하나는 지워질 예정이어야 함)
4. `test_09` 얇기 검사 대상 포함 여부 결정
5. 설정 필드를 루트 `.env.example`로 이전 (`test_02` 요구사항)
6. **`settings.py`의 `Path(__file__).resolve().parents[4]` 재검토** — Dagster가
   op을 별도 프로세스로 띄우면 작업 디렉터리가 달라져 `.env` 상대경로를
   못 찾는 버그(외주 URL·MAX_IN_FLIGHT가 조용히 빈 값)를 이걸로 고쳤는데,
   이 패턴 자체가 `test_08_native_artifact`가 금지하는 것(네이티브 빌드에서
   `__file__`이 리포 경로 안 가리킴). 승격 시 환경변수 주입 방식으로 교체 필요
7. **`dagster/sensors/`·`dagster/schedules/`의 `default_status=RUNNING`을
   다시 본다** — 개발 편의로 켜둔 것이라, 운영 환경에서도 이대로면 Dagster를
   띄우는 순간 자동으로 처리가 시작된다. 승격 시 `STOPPED`로 되돌릴지 결정

---

## 구조

```
src/ardp/app/pipeline/
├── state.py             상태 머신 · 전이표 — 순수 파이썬
├── uri.py               스토리지 키·URI 규칙 — 순수 파이썬
├── settings.py          .env 읽기 — 순수 파이썬
├── lineage.py            lineage.json 조립 — 순수 파이썬
├── dagster/               Dagster 배선 — dagster 를 아는 «유일한» 폴더
│   ├── session.py           op·센서가 공유하는 세션 조립
│   ├── jobs/                 단계 하나 = 파일 하나 (op + job 을 같이 담는다)
│   │   ├── discover.py · ingest.py · extract_submit.py · extract_poll.py
│   │   └── analyze_submit.py · analyze_poll.py · finalize.py
│   ├── sensors/               센서 하나 = 파일 하나
│   │   ├── discover.py · ingest.py · finalize.py    (판정 로직이 저마다 다름)
│   │   ├── extract_submit.py · extract_poll.py       (같은 팩토리로 생성)
│   │   ├── analyze_submit.py · analyze_poll.py        (같은 팩토리로 생성)
│   │   └── _common.py                                 공용 팩토리 · 헬퍼
│   ├── schedules/              백업 크론 하나 = 파일 하나
│   │   └── extract_poll_backup.py · analyze_poll_backup.py
│   └── definitions.py         진입점. `Definitions` 조립만, 로직 없음
├── adapters/             외부 경계 — 여기만 인프라를 안다
│   ├── repository.py       DB 접근 · 선점 쿼리
│   ├── schema.sql           DDL
│   ├── storage.py           오브젝트 스토리지 (S3 호환)
│   ├── sources.py           소스 드라이버
│   ├── destinations.py      배포 목적지 드라이버
│   └── outsourced.py        외주 컴포넌트 클라이언트
├── stages/               파이프라인 단계 — adapters 를 조합해 부른다
│   ├── runner.py            파일 단위 공통 골격 · 선점 프로토콜 실행
│   ├── context.py           단계가 받는 것 (DI)
│   ├── discover.py · ingest.py
│   ├── external.py          extract/analyze 의 제출·폴링 4단계
│   └── finalize.py          **Job 단위** 마무리 — runner 를 안 쓴다 (아래 참고)
└── __main__.py            doctor · demo · submit · start (이 모듈 전용 CLI)
```

- `finalize.py`만 `stages/runner.py`의 파일 단위 선점 프로토콜 안 씀 — 단위가
  Job이라서. 대신 `repository.py: claim_jobs_ready_to_finalize()`가 Job 단위로 같은 역할
- `adapters/`는 `ardp-connector`와 같은 이름·같은 자리 — 인프라/순수 로직 경계.
  `state.py`·`uri.py`·`lineage.py`·`stages/runner.py`는 인프라 없이 테스트됨
- `dagster/jobs/`는 파일 하나에 op+job 같이 (1:1이라 쪼개면 파일만 늘어남).
  `from __future__ import annotations` 안 씀 — op의 `context` 타입힌트를 Dagster가 런타임에 읽어서
- `dagster/sensors/`는 판정 로직이 다른 것(discover·ingest·finalize)과 같은
  팩토리로 찍어내는 것(extract/analyze 네 개, `_common.py: _queue_sensor()`)이 섞여 있음

---

## 아직 안 되는 것

정직하게 적는다. **조용히 성공하지 않고 예외로 터진다.**

| | 지금 상태 |
|---|---|
| FTP · SFTP · NAS · S3 · DB 소스 드라이버 | `UnsupportedSource` 로 거절한다. `file://` 만 실제로 읽는다 — 인증 방식이 소스마다 달라 지금 만들면 나중에 다시 뜯어고쳐야 한다 |
| `source_connection.secret` 복호화 | 인증이 필요한 소스 드라이버가 없으므로 쓸 자리가 없다 |
| 배포 목적지 드라이버 | `file://` 와 `s3` 만. 목적지 접속정보를 어디에 둘지 아직 정해지지 않았다 |
| 정체 감지 경보 | 쿼리(`repository.recent_event_count()`)는 있지만, 경보를 어디로(Slack? 이메일?) 보낼지가 안 정해졌다 |
| `POST /jobs` HTTP API | `ardp-app-api`(`backend/ardp-app-api`) 뒤에 붙일 자리라 이 모듈의 경계가 아니다. `repository.create_job()` 이 그 자리를 대신한다 |
| 콜백 수신 HTTP 엔드포인트 | `repo.resolve_callback()`(결과 있음)·`note_callback()`(신호뿐) 둘 다 있지만 이걸 부르는 라우트가 없다. `resolve_callback()`은 개발서버에 직접 값 넣어 검증했지만, 지금까지 1만 건 규모 검증은 전부 폴링만으로 끝까지 통과시킨 것이다 |
| Job 취소 | `JobStatus.CANCELED` 값만 있고 세팅하는 코드가 없다 |
| 외주 in-flight 예산값 | `ARDP_PIPELINE_EXTRACTOR_MAX_IN_FLIGHT`/`ANALYZER_MAX_IN_FLIGHT` 가 기본값 0(=모른다)이다. 외주와 실제 협의가 끝나야 채워진다 — 그 전까진 제출 단계가 `BudgetUnset` 으로 멈춘다 |
| 파일 내용 무결성 검증 | sha256 체크섬을 코드에서 완전히 뺐다(계산도 안 함). 파일 변조·손상을 감지할 수단이 없다 — 필요해지면 다시 붙여야 한다 |

---

## 검증 결과

개발서버(Postgres · SeaweedFS) + `tools/fake_component.py`(계약만 지키는
가짜 외주)로 확인. 추측 아님. 가짜 외주를 끼워 초록으로 만들지 않는다 —
멈추는 자리가 곧 지금 어디까지 됐나다.

- **10,000건.** DB·S3 통째로 지우고 처음부터 재검증. `submit`(DRAFT) →
  `start_job`(RUNNING) → discover~job_finalize 끝까지. 실패 0건, 재시도 흔적 0건
  ```
  job_finalize: job_id=1 delivered=10000 failed=0 bundle=s3://ardp/job/1/bundle.tar.gz
  elapsed=493.8s
  ```
- **게이트 확인.** `create_job()` 직후엔 `discover`가 안 집어감 → `start_job()` 호출
  후에야 `job.status='RUNNING'` 조건 통과해 움직임
- **스토리지 레이아웃 확인.** S3 직접 조회
  ```
  job/1/raw/1/f000000.txt · job/1/extract/1/f000000.txt
  job/1/analyze/1/f000000.txt · job/1/bundle.tar.gz
  ```
  `job/1/` 아래 오브젝트 정확히 30,001개(raw·extract·analyze 각 1만 + bundle 1).
  `job-1.tar.gz`도 항목 30,001개, `manifest.json` summary `{total:10000, delivered:10000, failed:0}` 일치
- **성공·실패 섞인 Job.** 이번 라운드엔 실인프라 재검증 안 함. `tests/test_finalize.py`가
  인프라 없이 tar.gz 실제로 만들어 검증 — 성공분만 폴더 생성, 실패는 manifest에 사유만,
  실패 파일이 `DELIVERED`로 잘못 전이 안 되는지까지
- **sha256 삭제 후 재검증(50건).** sha256 계산·저장을 코드에서 통째로 뺀 뒤 DB·S3
  다시 지우고 discover~job_finalize 끝까지. 50/50 성공, 0건 실패. 번들 내부 구조가
  `files/{sha256}/`에서 `files/{file_id}/`로 바뀐 것, `manifest.json`에 `sha256`
  필드가 사라진 것까지 S3에서 직접 열어 확인

### 실제로 돌려서 잡은 버그

설계만으로는 안 나왔을 것들이 실제 인프라에 붙여 보고서야 나왔다.

| 증상 | 원인 |
|---|---|
| `column reference "file_id" is ambiguous` | 선점 쿼리의 `RETURNING` 이 CTE(`picked`)와 대상 테이블 양쪽의 `file_id` 를 봤다. 컬럼을 `f.` 로 한정해 고쳤다 |
| doctor 가 트레이스백으로 죽는다 | Windows 콘솔 기본 코드페이지(cp949)가 `✗` 를 못 실어 `UnicodeEncodeError`. **진단 도구가 진단 대상보다 먼저 죽었다.** 출력 인코딩을 UTF-8 로 고정 |
| 1000건 중 300건만 처리되고 멈춘다 | in-flight 예산이 다 찬 뒤 poll 없이 submit 만 반복 호출했다. submit→poll 을 번갈아 불러야 예산이 풀린다 — **설계된 백프레셔가 실제로 작동한 것**이었다 |
| `dagster dev` 가 안 뜬다 | `dagster-webserver` 가 `dagster` 코어와 별도 패키지인데 의존성에서 빠져 있었다 |
| 외주 URL·MAX_IN_FLIGHT 가 Dagster 에서만 조용히 0/빈 값으로 보인다 | `.env` 를 상대경로(`".env"`)로 찾았는데, Dagster 가 op 을 별도 프로세스로 띄우면 작업 디렉터리가 셸과 달라질 수 있어 못 찾고 기본값으로 떨어졌다. `settings.py` 에서 모듈 자기 위치 기준 절대경로로 고정했다 — 단 이 패턴(`__file__` 부모 거슬러 올라가기)은 `test_08_native_artifact` 가 금지하는 것이라 `backend/` 승격 시 다시 고쳐야 한다(위 승격 체크리스트 6번) |
| `FOR UPDATE SKIP LOCKED OF f` 순서 오류 | `claim_job_files()` 에 `ardp.job` 조인을 추가하면서 이렇게 썼는데 Postgres 문법 순서는 `FOR UPDATE OF f SKIP LOCKED` 다. 인프라 없는 단위 테스트로는 안 걸리는 실제 SQL 문법 오류였다 |

---

## 돌려 보기

이 모듈은 워크스페이스 멤버가 «아니다». 자기 환경을 따로 만든다.

```bash
cd incubator/ardp-app-pipeline
cp .env.example .env      # 접속 정보를 채운다 (.env 는 커밋되지 않는다)
uv sync

uv run python -m ardp.app.pipeline doctor --create-schema   # 스키마·버킷 준비
uv run python -m ardp.app.pipeline doctor                   # 서는가
uv run python -m ardp.app.pipeline demo                     # 파일 3건을 흘린다 (extract_submit 에서 멈춘다)
uv run python -m ardp.app.pipeline submit --root <폴더> --title <이름>   # 실제 폴더를 Job 으로 등록 (DRAFT)
uv run python -m ardp.app.pipeline start --job-id <id>                  # DRAFT → RUNNING (UI 의 "start" 액션과 같은 자리)

# 가짜 외주 (계약만 지키는 echo 서비스) — 없으면 extract_submit 에서 BudgetUnset 으로 멈춘다
uv run python tools/fake_component.py --port 9100

# Dagster UI
DAGSTER_HOME=$(pwd) uv run dagster dev -m ardp.app.pipeline.dagster.definitions
```

센서·크론은 전부 `default_status=RUNNING` 이다 — `dagster dev` 만 띄우면 바로
돈다. **원래는 `STOPPED` 였다** — Dagster 를 그냥 띄우는 것만으로 실제 DB에
대고 자동 처리가 시작되는 걸 막으려던 안전장치였는데, 개발 편의를 위해
`RUNNING` 으로 바꿨다. `backend/` 승격 시(운영 환경 포함) 이 기본값이 그대로
따라간다는 점을 잊지 않는다 — 승격할 때 다시 `STOPPED` 로 돌릴지 검토 필요.

`finalize_sensor` 는 다른 여섯과 대기열 판정 기준이 다르다 — 「이 상태의
파일이 있나」가 아니라 「모든 파일이 끝난 Job 이 있나」다. 게다가 `RUNNING`
이 아닌(`DRAFT`) Job 은 `discover_sensor` 가 켜져 있어도 안 집는다 — `start`
명령으로 먼저 시작시켜야 한다.

Dagster 의 센서 on/off 상태는 `(코드 위치, 센서 이름)` 단위로
`DAGSTER_HOME` 인스턴스에 저장된다. **`-m` 모듈 경로가 바뀌면 다른 코드
위치로 취급돼 기존에 켜둔 상태가 안 이어진다** — `dagster/` 로 배선을 다시
나누면서(`-m ardp.app.pipeline.definitions` → `-m
ardp.app.pipeline.dagster.definitions`) 실제로 한 번 겪은 문제다. 지금은
모듈 경로가 고정됐으니 `DAGSTER_HOME`만 같은 폴더로 유지하면 재시작해도
상태가 이어진다.

테스트는 루트 `pytest` 가 줍지 않는다 (`testpaths = ["tests"]`). 따로 돌린다.

```bash
cd incubator/ardp-app-pipeline && uv run pytest -q     # 59 passed
```

테스트는 **인프라 없이 전부 돈다.** DB·스토리지·외주가 없어도 상태 머신의 사슬,
선점 프로토콜의 커밋 시점, 외주 규약(429 처리·벌크 조회), 리니지 형태,
`job_finalize` 의 성공/실패 혼합 시나리오(실제 tar.gz 를 만들어 열어 본다)를
확인한다.

---

## 설정

기존 키를 재사용하는 것과 이 모듈이 새로 읽는 것을 나눈다.
승격 시 아래 표가 `.env.example` 에 들어갈 목록이다.

### 재사용 (`ARDP_`)

| 키 | 쓰는 곳 |
|---|---|
| `ARDP_PG_DSN` | 모든 단계 |
| `ARDP_S3_ENDPOINT` · `ARDP_S3_ACCESS_KEY` · `ARDP_S3_SECRET_KEY` · `ARDP_S3_REGION` | ingest · finalize |

### 신규 (`ARDP_PIPELINE_`)

| 키 | 기본값 | 뜻 |
|---|---|---|
| `ARDP_PIPELINE_CHUNK_SIZE` | 500 | 한 번에 선점하는 파일 개수 |
| `ARDP_PIPELINE_STALE_CLAIM_MINUTES` | 30 | 이 시간 지나면 죽은 런의 선점을 회수한다 |
| `ARDP_PIPELINE_EXTERNAL_TIMEOUT_MINUTES` | 180 | 외주 제출이 이 시간 넘게 응답 없으면 타임아웃 처리. in-flight 예산 계산에도 쓴다 |
| `ARDP_PIPELINE_POLL_MIN_INTERVAL_MINUTES` | 10 | 콜백이 안 온 파일을 다시 폴링하기까지의 최소 간격 |
| `ARDP_PIPELINE_MAX_ATTEMPT_COUNT` | 3 | 이 횟수 넘게 실패하면 재시도를 멈추고 `FAILED` |
| `ARDP_PIPELINE_WORKER_THREADS` | 8 | 런 하나 안에서 도는 스레드 수 (소스 커넥션 상한과 맞물린다) |
| `ARDP_PIPELINE_EXTRACTOR_URL` | — | 추출 외주 주소 |
| `ARDP_PIPELINE_EXTRACTOR_MAX_IN_FLIGHT` | 0 | 추출 외주 동시 처리 상한. 0 은 「모른다」다 — 외주와 협의 전까지 제출 단계가 `BudgetUnset` 으로 멈춘다 |
| `ARDP_PIPELINE_ANALYZER_URL` | — | 분석 외주 주소 |
| `ARDP_PIPELINE_ANALYZER_MAX_IN_FLIGHT` | 0 | 분석 외주 동시 처리 상한. 위와 같은 이유로 0 |
| `ARDP_PIPELINE_BUCKET` | `ardp` | 스토리지 버킷 하나. 경로는 `job/{job_id}/{raw\|extract\|analyze}/{file_id}/{filename}`, `job/{job_id}/bundle.tar.gz` |

> `*_MAX_IN_FLIGHT` 기본값 0은 의도다. 아무 숫자나 넣어 두면 외주와 협의가
> 끝난 것처럼 보이는데, 실제로는 안 끝났다. 0이면 제출 단계가 `BudgetUnset`
> 으로 멈추고 «아직 정하지 않았다»가 화면에 그대로 드러난다.
