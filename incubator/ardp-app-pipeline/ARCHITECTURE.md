# ardp-app-pipeline — 아키텍처

파일 단위 컨베이어(6단계, DB status로만 연결)와 Job 단위 배리어(`job_finalize`)가
분리되어 있는 것이 핵심이다. 각 파트별 상세는 `README.md`, 상태 전이표는
`src/ardp/app/pipeline/state.py`를 본다.

```mermaid
flowchart LR
    subgraph CONVEYOR["파일 단위 컨베이어 (Dagster job 1개 = 상태 전이 1개)"]
        direction LR
        S1[discover] --> S2[ingest] --> S3[extract_submit] --> S4[extract_poll] --> S5[analyze_submit] --> S6[analyze_poll]
    end

    S2 --> RAW[("raw/{file_id}/{filename}")]
    S4 --> EXTB[("extract/{file_id}/{filename}")]
    S6 --> ANLB[("analyze/{file_id}/{filename}")]

    S3 -.제출.-> EXTOR[Extractor]
    S4 -.폴링·실제 전이.-> EXTOR
    S5 -.제출.-> ANLZ[Analyzer]
    S6 -.폴링·실제 전이.-> ANLZ
    EXTOR -.콜백 신호.-> CB
    ANLZ -.콜백 신호.-> CB
    CB["callback 수신 API<br/>(TODO)"]:::todo -.타임스탬프만.-> PF

    CONVEYOR -.SKIP LOCKED 선점.-> PF[(pipeline_file.status)]
    PF -->|ANALYZED/FAILED| WAIT{{Job 전부<br/>완료 대기}}
    WAIT --> FIN["job_finalize<br/>(Job 단위)"]
    FIN --> BUNDLE[("bundle.tar.gz")]
    FIN --> MANIFEST[manifest.json]
    FIN --> JB[(job.status)]
    BUNDLE --> DEST[배포 목적지]

    classDef todo stroke-dasharray: 5 5,fill:#3a2a00,color:#fff,stroke:#c99a00
    classDef dagsterJob fill:#134e4a,color:#fff,stroke:#2dd4bf
    class S1,S2,S3,S4,S5,S6,FIN dagsterJob
    style WAIT fill:#8B0000,color:#fff
```

모든 스토리지 경로는 `ardp` 버킷 하나 아래 `job/{job_id}/` 접두사가 공통으로 붙는다
(다이어그램에서는 반복을 줄이려고 생략) — 상세 경로는 아래 "스토리지 키 설계" 참고.

청록색 노드(discover~analyze_poll, job_finalize) 7개가 `dagster/jobs/` 아래
파일 7개(각각 그 단계의 `@job`)와 1:1로 대응하는 실제 Dagster job이다.

| Dagster job | 상태 전이 | 선점(claims) | 외부 호출 | 트리거 |
|---|---|---|---|---|
| `discover_job` | `job_file`(미등록) → `pipeline_file`(`DISCOVERED`) | ❌ 트랜잭션 잠금만 | ❌ | `discover_sensor` (30초) |
| `ingest_job` | `DISCOVERED` → `INGESTED` | ✅ | ✅ 소스에서 다운로드 | `ingest_sensor` (30초, **커넥션당 런 1개**) |
| `extract_submit_job` | `INGESTED` → `EXTRACT_SUBMITTED` | ✅ | ✅ 외주 제출(기다리지 않음) | `extract_submit_sensor` |
| `extract_poll_job` | `EXTRACT_SUBMITTED` → `EXTRACTED` | ❌ 벌크 조회 | ✅ 외주 폴링 | `extract_poll_sensor` + `extract_poll_backup`(10분 크론) |
| `analyze_submit_job` | `EXTRACTED` → `ANALYZE_SUBMITTED` | ✅ | ✅ 외주 제출 | `analyze_submit_sensor` |
| `analyze_poll_job` | `ANALYZE_SUBMITTED` → `ANALYZED` | ❌ 벌크 조회 | ✅ 외주 폴링 | `analyze_poll_sensor` + `analyze_poll_backup`(10분 크론) |
| `finalize_job` | Job의 파일 전부 `ANALYZED`/`FAILED` → `DELIVERED` | ✅ (Job 단위, `claim_jobs_ready_to_finalize()`) | ✅ 번들 배포 | `finalize_sensor` (판정 기준이 다른 여섯과 다름 — 아래 참고) |

`*_poll_job` 둘만 백업 크론이 따로 있다 — 콜백이 유실돼도 폴링이 놓치지 않게
하는 안전망(위 "콜백 vs 폴링" 절 참고). `finalize_sensor`는 「이 상태의 파일이
있나」가 아니라 「모든 파일이 끝난 Job이 있나」를 묻는다. 센서·크론은 전부
`default_status=RUNNING`이다 — `dagster dev`만 띄우면 바로 돈다. **원래는
`STOPPED`**였다(Dagster를 그냥 띄우는 것만으로 실제 DB에 자동 처리가 시작되는
걸 막던 안전장치). 개발 편의로 `RUNNING`으로 바꿨고, `backend/` 승격 시(운영
환경 포함) 이 기본값이 그대로 따라간다는 걸 승격 체크리스트에 넣어야 한다.

### job별 상세 로직

| Job | 대상 선정 | 동작 | 특이사항 |
|---|---|---|---|
| `discover_job` | `job_file.registered_at IS NULL` AND `job.status='RUNNING'`(DRAFT는 안 걸림) | `job_file` 한 줄 → `pipeline_file` 한 행 INSERT | claim 컬럼 안 씀 — DB 안에서만 움직여 트랜잭션 잠금만으로 충분. `uq_pipeline_file_identity` 충돌 시 예외 아니고 skip(이미 처리된 파일) |
| `ingest_job` | 커넥션 하나 = 런 하나 | 원본을 `raw_uri(bucket, job_id, file_id, filename)`에 업로드 | 동시 세션 수 = 스레드풀 크기로 고정(`ardp/ingest-conn` 태그가 커넥션당 중복 런 방지). `store.exists(target)`이면 재업로드 skip(재시도 안전성 — file_id가 같은 행이면 같은 키). sha256 체크섬은 계산 안 함 — 변조·손상 감지 수단 없음 |
| `extract_submit_job` / `analyze_submit_job` | in-flight 예산(`ceiling - 현재 SUBMITTED 건수`)만큼만, 0이면 이번 사이클 스킵 | 제출 직후 `*_job_ref`·`*_submitted_at`만 기록, `*_SUBMITTED`로 전이 | **제출 응답(작업번호)은 기다리지만 실제 처리 완료(1분~1시간)는 안 기다린다** — 완료 여부는 poll이 나중에 따로 확인. 외주가 429를 주면 `Overloaded`로 구분해 claim만 놓고 재시도 횟수는 안 올림(백프레셔는 실패가 아니다) |
| `extract_poll_job` / `analyze_poll_job` | `*_SUBMITTED` 상태 파일을 여러 Job에서 섞어 청크(기본 500), 콜백 온 것 우선 | 외주 job_ref 리스트를 한 번에 벌크 조회(`POST /jobs/status`) | **ARDP Job 경계가 없다.** 응답 없거나 `running`이면 전이 없이 `polled_at`만 갱신(`hold=True`) → 백오프 지나면 재시도열에 다시 걸림. 타임아웃 넘은 제출은 폴링 전에 `_expire()`가 먼저 `FAILED`로 정리 |
| `finalize_job` | `claim_jobs_ready_to_finalize()` — 파일 전부 `ANALYZED`/`FAILED`인 `RUNNING` Job | `FINALIZING` 선점 → 성공 파일만 lineage·extract·analyze 읽어 tar 하나로 묶고, 실패는 manifest에 사유만 | **유일하게 Job 단위로 움직인다.** 목적지 배포 성공하면 `DONE`, `delivered_uri` 기록 |

## 핵심 트레이드오프

원 설계는 「배리어 없음」(파일 단위 개별 배포)이 원칙이었으나, 실제 요구는
「Job 하나 = 배포 단위 하나」였다. 그래서 파일 단위 컨베이어는 `ANALYZED`
(또는 `FAILED`)에서 멈추고, `job_finalize`가 Job 전체를 보고 한 번에 마무리한다.

대가: Job에 파일이 1만~100만 건 있을 때, 파일 하나가 3시간 타임아웃까지
버티면 나머지 전체 배포가 그만큼 늦어진다. 실수가 아니라 명시적으로 받은
요구사항이다. 자세한 배경은 `state.py` 모듈 docstring을 본다.

## 콜백 vs 폴링

외주 완료를 최대한 빨리 받기 위해 콜백을 비동기로 받는다. **콜백이 결과
(산출물 위치)까지 싣고 오면 그 자리에서 바로 전이한다** — 폴링을 안 기다린다.

- **결과 있는 콜백**: `stages/external.py: resolve_callback()` → `repo.
  resolve_callback()`이 `WHERE status = 제출 상태` 조건부 UPDATE로 즉시
  `EXTRACTED`/`ANALYZED`로 전이. 리니지 이벤트도 같은 트랜잭션에서 기록
- **결과 없는 콜백**(진행 신호뿐): `repo.note_callback()`이 `*_callback_at`
  타임스탬프만 찍는다 — 전이는 없고, 대신 폴링 대상 선정 쿼리(`poll_
  candidates`)가 이 파일을 백오프 없이 우선순위 맨 앞으로 올린다

**전이 경로가 둘(폴링·콜백)인데 왜 안 갈라지는가:** 둘 다 같은 조건부 UPDATE
패턴(`WHERE status = 제출 상태`)을 거친다. 먼저 반영되는 쪽이 상태를 바꾸고
`status`가 바뀌는 순간 그 조건에 더 이상 안 걸리므로, 나중에 도착하는 쪽은
자동으로 무시된다 — 별도 잠금 없이 DB의 WHERE 절 하나로 레이스가 막힌다.

콜백이 유실돼도(결과 있든 없든) 백오프 시간(`ARDP_PIPELINE_POLL_MIN_
INTERVAL_MINUTES`)이 지나면 폴링이 다시 그 파일을 집어 확인한다 — **영구
정지는 없다.**

**현재 구현 상태:** `repo.resolve_callback()`·`repo.note_callback()` 둘 다
있지만, 이걸 부르는 콜백 수신 HTTP 엔드포인트는 아직 없다 (`fastapi`/
`uvicorn`은 `tools/fake_component.py`—가짜 외주 컴포넌트 전용으로만 들어가
있다). `resolve_callback()`의 전이·멱등성·리니지 기록 로직은 개발서버에
직접 값을 넣어 검증했다 — 지금까지의 1만 건 규모 테스트는 **폴링만으로**
끝까지 통과시킨 것이다.

## 스토리지 키 설계

버킷을 4개(raw/extract/analyze/bundle)로 나누던 것을 그만두고 **`ardp` 버킷
하나**로 합친다. 그 아래는 sha256이 아니라 **`job_id → file_id` 기준 폴더링**
이고, `file_id` 폴더 밑에 실제 파일명을 그대로 둔다.

```
ardp/job/{job_id}/raw/{file_id}/{원본파일명}
ardp/job/{job_id}/extract/{file_id}/{원본파일명}
ardp/job/{job_id}/analyze/{file_id}/{원본파일명}
ardp/job/{job_id}/bundle.tar.gz
```

**왜 sha256 대신 file_id인가:** `file_id`는 `pipeline_file`의 PK라 이미
job_id에 종속돼 있고, 재시도해도 같은 행이라 같은 키에 덮어쓴다 — sha256이
주던 재시도 안전성을 그대로 유지한다.

**sha256은 코드에서 완전히 삭제했다.** 처음엔 저장 경로에서만 빼고 체크섬·
리니지 용도로 남겨뒀는데, 그 용도 자체가 안 쓰인다는 게 확인돼서 계산·저장을
전부 제거했다 — `ingest.py`의 해시 계산, `pipeline_file.sha256`/
`pipeline_file_event.checksum` 컬럼, `lineage.json`의 `sha256`/`checksum`
필드, `manifest.json`의 `sha256` 필드 전부. **대가: 파일 내용 변조·손상을
감지할 수단이 없어졌다.** 나중에 필요해지면 다시 붙여야 한다.

**포기하는 것:** 스토리지 레벨 raw 재업로드 스킵(`ingest.py`의
`store.exists(target)` dedup)이 사라진다. 다만 `pipeline_file_identity`
유니크 제약(`connection_id, source_uri, source_version`) 때문에 같은 소스
경로는 애초에 한 번만 등록되므로, 실제로 막아주던 건 "다른 경로인데 내용이
우연히 같은 경우" 정도의 좁은 케이스였다.

**구현 상태:** `uri.py`·`settings.py`(`bucket` 단일 설정)·`ingest.py`·
`external.py`·`finalize.py`·`lineage.py`·`state.py`·`repository.py`에
반영 완료. 개발서버 DB·S3를 통째로 지우고 검증까지 끝났다(1만 건 + sha256
삭제 후 50건 재검증) — 결과는 README의 "검증 결과" 참고.

## Job 시작 게이트 (apply vs start)

Job은 `create_job()` 직후 **`DRAFT`** 로 생긴다 — UI 의 "apply" 가 여기서
멈춘다. `discover` 의 대기열 쿼리(`claim_job_files()`·`pending_job_files()`)
가 `ardp.job` 을 조인해 **`status = 'RUNNING'`인 Job의 파일만** 집어가므로,
`DRAFT` 상태로는 그 뒤 어떤 단계도 시작되지 않는다.

`discover` 가 유일하게 `pipeline_file` 을 만드는 지점이라, 게이트를 여기
하나에만 걸어도 ingest~finalize 전체가 자동으로 막힌다 — 나머지 단계는
건드릴 필요가 없었다. `repo.start_job(job_id)` (CLI: `start --job-id`)가
`DRAFT → RUNNING` 전이 전부이고, UI 의 "start" 액션이 이 자리를 부르면 된다.
멱등이다 — 이미 `RUNNING`인 Job에 다시 불러도 조용히 `False`만 돌아온다.
