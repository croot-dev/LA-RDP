# ardp-handler Job 생애주기 — 한 장 순서도

> **1 절은 신규 Job 이 등록되고 시작돼서 끝날 때까지만** 자세히 그린 순서도다. 재수행 · 검수 · 취소 등 모든 경로를 그린 큰 순서도는 맨 아래 부록에 있다.
> 각 단계에서 `orc_job.status` · `orc_run.status` 가 어떻게 바뀌는지 노드마다 표시한다.
> 기준: 브랜치 `feature/ardp-handler` (2026-10-27). 설계 근거는 [0008](design/0008-handler-execution-standby-and-dispatch.md).
> 상태 전이표의 정본은 코드 [`state.py`](../backend/ardp-handler/src/state.py) 의 `RUN_TRANSITIONS` · `JOB_TRANSITIONS` 이고,
> [`test_state_transitions.py`](../backend/ardp-handler/integration-tests/test_state_transitions.py) 가 코드와 표가 같은지 양방향으로 검사한다.

---

## 0. 읽는 법

| 모양 | 뜻 |
|---|---|
| `([ ▶ … ])` 초록 | **시작** — 흐름이 들어오는 입구 네 개 (사용자 · Dagster 센서 · 컴포넌트 콜백 · 스윕) |
| `([ ■ … ])` 회색 | **끝** — HTTP 응답을 돌려주거나 런이 끝난 자리 |
| `([ ⛔ … ])` 빨강 | **거절** — 아무것도 바꾸지 않고 4xx/5xx 로 돌려보냄 |
| `[ … ]` 흰 사각형 | **처리** — 함수 호출 |
| `{ … }` 노랑 마름모 | **판단** |
| `[( … )]` 파랑 원통 | **저장** — DB(`ardp.orc_*`) · S3 쓰기 중 상태 코드가 아닌 것 |
| `{{ JOB … }}` 주황 육각형 | **Job 상태 변경** (`orc_job.status` UPDATE) |
| `[/ RUN … /]` 보라 평행사변형 | **run 상태 변경** (`orc_run.status` UPDATE 또는 새 시도 행 INSERT) |
| `[[ Dagster … ]]` 청록 | **Dagster 런 상태** (엔진의 run — 우리 `orc_run` 과 다르다) |
| `> … ]` 연노랑 깃발 | **연결자** — 다른 레인으로 «건너간다». `→ Ⓐ close_run` 이면 ⑥ 레인의 `Ⓐ` 노드로 가서 처리하고 돌아온다 |
| 실선 화살표 | **곧바로 다음** — 같은 요청 · 같은 실행 안에서 이어서 일어난다 |
| 점선 화살표 | **곧바로 이어지지 않음** — 시간이 지나 다른 계기로 (사용자가 나중에 · 다음 센서 확인) · 다른 쪽에서 따로 (202 뒤 컴포넌트 작업) · 오류일 때만 · 곁가지 결말 (그 Job 의 끝). 부록 순서도에서는 연결자 호출 · pass 칸 연쇄도 점선이다 |

연결자 기호 (⑥ 레인의 공통 처리 — 여러 곳에서 불리므로 한 번만 그린다):

| 기호 | 함수 | 하는 일 |
|---|---|---|
| Ⓐ | `close_run` | run 이 끝난 뒤처리. 성공이면 다음 칸, 실패면 뒤 배리어 판정, 마지막에 Ⓓ |
| Ⓑ | `open_next` | 다음 단계 run 을 연다 (1-file 은 바로, n-file 은 배리어) |
| Ⓒ | `_pass` | pass 칸 — 기존 결과를 채택한 시도를 넣고 Ⓐ 로 곧장 잇는다 |
| Ⓓ | `_settle` → `settle_job` | Job 을 `DONE` 으로 닫거나 `STANDBY` 로 세운다 — **Job 을 닫는 유일한 자리** |
| Ⓔ | `fail` | 시도 하나를 실패로 닫고, 한도 안이면 다음 시도 행을 연다 |
| Ⓕ | `abandon_unsent` | 120분 넘게 못 보낸 run 을 확정 실패로 접는다 (② 레인) |
| ① ② ⑤ | 레인 입구 | 다음 사용자 요청 · 다음 센서 틱 · 스윕 |

`∅ ➜ X` 는 «새 행이 X 로 생김»이다. run 은 **시도 1회 = 행 1개** (`run_id`, `attempt_seq`) 라서 재시도 · 재수행 · 패스는
옛 행을 고치지 않고 같은 `run_id` 에 `attempt_seq + 1` 행을 새로 넣는다.

레인 번호:
① 화면 요청 (handler-api) · ② Dagster 센서와 전송 · ③ 컴포넌트 · ④ 콜백 · ⑤ 스윕 · ⑥ 공통 처리(서브루틴)

---

## 1. 신규 Job — 등록하고 시작해서 끝날 때까지

새 Job 에는 standby 칸이 없고(`standby_stages = {}`) 재수행도 없다. 그래서 모든 run 이 **대기열(`REQUESTED`) → 전송 → 처리 →
콜백 → 다음 칸 열기** 를 반복하고, 마지막 run 이 끝나면 Job 이 닫힌다. 가운데 원 **「대기열」** 로 돌아오는 화살표가 곧 다음 바퀴다.

단계 순서 — 수집(1-file) → 추출(1-file) → 의미 분석(1-file) → **관계 분석(n-file)** → **봉인(n-file)** → **발행(n-file)**.
1-file 은 문서마다 하나씩, n-file 은 앞 단계가 전부 끝난 뒤 Job 당 하나다(«모아서 하는 단계», 배리어). 판 스냅샷(governance)은 사슬 밖에서 Job 당 하나 돈다.

**상태는 세 가지가 따로 움직인다.** 노드 안의 «… 상태:» 글자로 구분한다.

| 노드 | 무엇의 상태 | 누가 바꾸나 |
|---|---|---|
| 주황 육각형 «Job 상태: 전 ➜ 후» | 우리 Job — `ardp.orc_job.status` | handler-api · 우리 함수 |
| 보라 평행사변형 «run 상태: 전 ➜ 후» | 우리 run (시도 1회 = 행 1개) — `ardp.orc_run.status` | handler-api · 우리 함수 |
| 청록 이중 사각형 «Dagster 실행: 전 ➜ 후» | Dagster 가 잡을 한 번 실행한 기록 (Dagster 화면 :3070 의 Runs) — 우리 run 과 다르다 | 센서(새로 만들 때만) · Dagster |

노드 끝의 작은 글자(`J1` · `R4` · `G3q` …)는 아래 「상태 변경 목록」 표의 번호다. G = Dagster 실행, J = Job, R · O · RF · RN = run.

```mermaid
flowchart TD
    classDef start fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20,font-weight:bold
    classDef stop fill:#eceff1,stroke:#455a64,color:#263238,font-weight:bold
    classDef err fill:#ffebee,stroke:#c62828,color:#b71c1c
    classDef dec fill:#fff8e1,stroke:#f9a825,color:#5d4037
    classDef db fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef job fill:#fff3e0,stroke:#ef6c00,color:#e65100,font-weight:bold
    classDef run fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c,font-weight:bold
    classDef dg fill:#e0f7fa,stroke:#00838f,color:#006064,font-weight:bold
    classDef sensor fill:#ffffff,stroke:#00838f,color:#006064
    classDef ext fill:#f5f5f5,stroke:#616161,color:#212121,stroke-dasharray:4 3
    classDef queue fill:#ede7f6,stroke:#4527a0,color:#311b92,font-weight:bold

    S(["▶ 시작 — 사용자가 화면에서<br/>스캔 결과 · 목적지 · 이름을 골라 「등록」"]):::start

    subgraph Z1["① Job 등록 — 사용자 → handler-api"]
        direction TB
        A1["사용자가 「등록」 → POST /jobs<br/>(ardp-app-api 가 handler-api 로 넘김)"]
        A1d{"등록할 수 있나?<br/>(끝난 스캔 · 선택 파일 1건 이상<br/>· 목적지가 destination 커넥션)"}:::dec
        A1x(["⛔ 거절 400 · 404 · 422<br/>Job 을 만들지 않음"]):::err
        J1{{"Job 이 새로 생김<br/>Job 상태: 없음 ➜ DRAFT <small>J1</small>"}}:::job
        DB1[("접속 정보 사본 저장<br/>원천 · 목적지 (orc_job_connection)")]:::db
        R1[/"선택한 파일마다 수집 run 이 생김<br/>run 상태: 없음 ➜ REGISTERED <small>R1</small><br/>REGISTERED 는 대기열이 아니다"/]:::run
        A1e(["■ 201 응답 — Job DRAFT 생성 완료<br/>Job · 접속 사본 · run 을 한 번에 저장<br/>아직 아무것도 실행 안 함"]):::stop
    end

    subgraph Z2["② Job 시작 — 사용자 → handler-api"]
        direction TB
        A2["사용자가 「시작」<br/>POST /jobs/{id}/start"]
        A2d{"아직 시작 전인가?<br/>(Job = DRAFT)"}:::dec
        A2x(["⛔ 409 이미 시작됨 · 404 없는 Job"]):::err
        J2{{"Job 시작<br/>Job 상태: DRAFT ➜ RUNNING <small>J2</small>"}}:::job
        A2e(["■ 200 응답 — Job RUNNING<br/>run 은 아직 REGISTERED<br/>(센서가 대기열에 올린다)"]):::stop
    end

    subgraph Z3["③ 활성화 — Dagster activate_jobs (10초마다)"]
        direction TB
        T3["activate_jobs 센서가 확인 — 10초마다"]:::sensor
        T3a{"이 센서가 띄운 실행이<br/>이미 시작을 기다리나?<br/>(QUEUED · NOT_STARTED)"}:::dec
        T3b{"시작은 눌렸는데 아직<br/>대기열에 안 올린 Job 이 있나?<br/>(run 이 REGISTERED 로 남은 Job<br/>· 또는 대상이 0건인 Job)"}:::dec
        T3s(["■ 이번엔 건너뜀<br/>Dagster 실행을 만들지 않음 — 10초 뒤 다시"]):::stop
        G3q[["Dagster 에 activate_jobs 실행 1건이<br/>새로 생겨 실행 대기<br/>Dagster 실행: 없음 ➜ QUEUED <small>G3q</small>"]]:::dg
        G3d{"Dagster 에 실행 자리가 났나?<br/>(전체 실행 10개 미만<br/>· 이 센서의 실행은 한 번에 1개)"}:::dec
        G3s[["Dagster 가 실행을 시작<br/>Dagster 실행: QUEUED ➜ STARTING ➜ STARTED <small>G3s</small>"]]:::dg
        P3["start_jobs() 실행<br/>대기열에 올릴 Job 을 최대 200개 가져와<br/>Job 마다 처리"]
        R3[/"그 Job 의 수집 run 전부를 대기열에 올림<br/>run 상태: REGISTERED ➜ REQUESTED <small>R3</small><br/>(개수 상한 없음 — 한 번에 전부)"/]:::run
        R3p[/"판 스냅샷 run 1건 생성<br/>(governance — 이 Job 의 정책을 고정)<br/>run 상태: 없음 ➜ REQUESTED <small>R3p</small>"/]:::run
        P3z{"대상이 0건인 Job 이<br/>섞여 있나?"}:::dec
        J3{{"대상 0건 Job 을 실패로 닫음 (방어용)<br/>Job 상태: RUNNING ➜ FAILED <small>J3</small>"}}:::job
        G3ok[["Dagster 실행 정상 종료<br/>Dagster 실행: STARTED ➜ SUCCESS <small>G3ok</small>"]]:::dg
        G3f[["Dagster 실행 실패 (오류 · 25분 초과)<br/>Dagster 실행: STARTED ➜ FAILURE <small>G3f</small>"]]:::dg
    end

    Q(("대기열<br/>run 상태 REQUESTED")):::queue

    subgraph Z4["④ 전송 — Dagster dispatch_* (단계마다 · 10초마다)"]
        direction TB
        T4["단계별 전송 센서가 확인 — 10초마다<br/>(수집 · 추출 · 의미 분석 · 관계 분석<br/>· 판 스냅샷 · 봉인 · 발행 — 센서 7개)"]:::sensor
        T4a{"이 센서가 띄운 실행이<br/>이미 시작을 기다리나?<br/>(QUEUED · NOT_STARTED)"}:::dec
        T4b{"지금 보낼 run 이 있나?<br/>(대기열에 집을 run 있음<br/>· 컴포넌트 동시 처리 한도 여유)"}:::dec
        T4s(["■ 이번엔 건너뜀<br/>run 은 대기열에 그대로"]):::stop
        G4q[["Dagster 에 전송 실행 1건이<br/>새로 생겨 실행 대기<br/>Dagster 실행: 없음 ➜ QUEUED <small>G4q</small>"]]:::dg
        G4d{"Dagster 에 실행 자리가 났나?<br/>(전체 실행 10개 미만<br/>· 이 센서의 실행은 한 번에 1개)"}:::dec
        G4s[["Dagster 가 실행을 시작<br/>Dagster 실행: QUEUED ➜ STARTING ➜ STARTED <small>G4s</small>"]]:::dg
        P4h{"컴포넌트가 살아 있나?<br/>(GET /health 200 · 이 모듈을 엶)"}:::dec
        P4t{"120분 넘게 못 보낸 run 이 있나?<br/>(DISPATCH_TIMEOUT)"}:::dec
        RF0[/"오래 못 보낸 run 을 실패로 확정<br/>run 상태: REQUESTED ➜ FAILED <small>RF0</small>"/]:::run
        P4c[("보낼 run 을 집음 (선점) — 한도만큼<br/>우선순위 높은 Job 먼저<br/>· 같은 우선순위는 Job 마다 돌아가며<br/>run 상태는 REQUESTED 그대로 (집었다는 표시만)")]:::db
        P4n["집은 run 을 하나씩 처리"]
        P4x{"이 run 은 지금 보내면 안 되나?<br/>(사용자가 보류 · 상태가 바뀜<br/>· 앞 건이 429)"}:::dec
        P4p{"의미 분석인데<br/>판(gov.json)이 아직 준비 안 됐나?"}:::dec
        P4g[("판 스냅샷이 끝났으면<br/>gov.json 을 이 run 폴더로 복사")]:::db
        P4s["컴포넌트에 작업 요청<br/>POST /v1/{module}/execute<br/>(입력 위치 · 출력 위치 · 콜백 주소 · 옵션)"]
        P4r{"컴포넌트의 응답은?"}:::dec
        REL[("이번엔 안 보내고 놓아줌 — 다음에 다시 집음<br/>run 상태는 REQUESTED 그대로 · 시도 횟수 안 셈<br/>(429 면 컴포넌트가 말한 시간 뒤에)")]:::db
        R4[/"컴포넌트가 접수함 (202)<br/>run 상태: REQUESTED ➜ RUNNING <small>R4</small>"/]:::run
        RF4[/"요청이 잘못돼 바로 실패 확정<br/>(4xx · 계약 위반 — 재시도 안 함)<br/>run 상태: REQUESTED ➜ FAILED <small>RF4</small>"/]:::run
        RF5[/"컴포넌트 오류 (5xx) — 이번 시도 실패<br/>run 상태: REQUESTED ➜ FAILED <small>RF5</small>"/]:::run
        F5{"다시 시도할 수 있나?<br/>(시도 횟수 &lt; MAX_ATTEMPT)"}:::dec
        RN5[/"같은 run 으로 새 시도 생성<br/>(시도 번호 + 1 · 잠시 뒤 집힘)<br/>run 상태: 없음 ➜ REQUESTED <small>RN5</small>"/]:::run
        P4m{"이번에 집은 run 이<br/>더 남았나?"}:::dec
        G4ok[["Dagster 실행 정상 종료<br/>(보낸 건이 0이어도 정상)<br/>Dagster 실행: STARTED ➜ SUCCESS <small>G4ok</small>"]]:::dg
        G4f[["Dagster 실행 실패 (오류 · 25분 초과)<br/>집은 run 은 30분 뒤 다시 집힘<br/>Dagster 실행: STARTED ➜ FAILURE <small>G4f</small>"]]:::dg
    end

    subgraph Z5["⑤ 컴포넌트 작업 · 스윕 (콜백이 안 올 때)"]
        direction TB
        C5["컴포넌트가 작업 중 — 1분 ~ 1시간<br/>결과 파일을 출력 위치에 씀"]:::ext
        C5d{"컴포넌트가 끝났다고<br/>알려 왔나? (콜백)"}:::dec
        T5["스윕 — 10분마다 (기본 꺼짐)"]:::sensor
        G5q[["Dagster 에 sweep_runs 실행 1건이<br/>새로 생겨 실행 대기<br/>Dagster 실행: 없음 ➜ QUEUED <small>G5q</small>"]]:::dg
        G5s[["Dagster 가 실행을 시작<br/>Dagster 실행: QUEUED ➜ STARTING ➜ STARTED <small>G5s</small>"]]:::dg
        P5{"콜백 없이 너무 오래<br/>처리 중인 run 이 있나?<br/>(RUNNING 이 모듈별 120분 초과)"}:::dec
        RF6[/"콜백 없이 120분 지난 시도를 실패 처리<br/>run 상태: RUNNING ➜ FAILED <small>RF6</small>"/]:::run
        F6{"다시 시도할 수 있나?<br/>(시도 횟수 &lt; MAX_ATTEMPT)"}:::dec
        RN6[/"같은 run 으로 새 시도 생성<br/>run 상태: 없음 ➜ REQUESTED <small>RN6</small>"/]:::run
        G5ok[["Dagster 실행 정상 종료<br/>Dagster 실행: STARTED ➜ SUCCESS <small>G5ok</small>"]]:::dg
    end

    subgraph Z6["⑥ 콜백 — 컴포넌트 → handler-api"]
        direction TB
        K6["컴포넌트가 «끝났다» 고 알림<br/>POST /callback/{run_id}"]
        K6v{"올바른 콜백인가?<br/>(토큰 · 아는 run · status 값<br/>· 결과가 정해 준 폴더 안)"}:::dec
        K6x(["⛔ 404 · 422 — 아무것도 안 바뀜"]):::err
        K6a{"이 시도가 아직 결과를 기다리나?<br/>(REQUESTED · RUNNING<br/>— 아니면 중복 · 옛 콜백)"}:::dec
        K6e(["■ 200 응답 — 이미 처리한 콜백<br/>(중복 · 옛 시도) 결과는 버림"]):::stop
        K6d{"컴포넌트가 알린 결과는?"}:::dec
        R6[/"성공으로 기록 (결과 위치 · 컴포넌트 버전 저장)<br/>run 상태: RUNNING ➜ COMPLETED <small>R6</small><br/>(202 보다 콜백이 먼저 오면 REQUESTED ➜ COMPLETED)"/]:::run
        RF7[/"실패로 기록 — 이번 시도<br/>run 상태: RUNNING ➜ FAILED <small>RF7</small>"/]:::run
        F7{"다시 시도할 수 있나?<br/>(시도 횟수 &lt; MAX_ATTEMPT)"}:::dec
        RN7[/"같은 run 으로 새 시도 생성<br/>run 상태: 없음 ➜ REQUESTED <small>RN7</small>"/]:::run
        K6ok(["■ 200 응답 — 콜백 처리 완료<br/>run 결과 · 다음 run · Job 종료 여부를 한 번에 저장"]):::stop
    end

    subgraph Z7["⑦ 다음 단계 열기 — 문서마다 (1-file)"]
        direction TB
        N7{"방금 성공한 run 은<br/>어느 단계인가?"}:::dec
        O7[/"다음 단계 run 생성 — 문서마다 (추출 · 의미 분석)<br/>입력 = 방금 끝난 run 의 결과<br/>run 상태: 없음 ➜ REQUESTED <small>O7</small>"/]:::run
        DB7[("부모 → 자식 연결 기록<br/>(계보 · orc_run_edge)")]:::db
    end

    subgraph Z8["⑧ 실패 확정 · 모아서 하는 단계 (n-file 배리어)"]
        direction TB
        FX["실패 확정 뒤처리<br/>실패한 run 은 결과가 없어 다음 단계를 못 연다"]
        FXd{"이 단계 뒤에 «모아서 하는» 단계가 있나?<br/>(관계 분석 · 봉인 · 발행)"}:::dec
        B8["모아서 하는 단계를 열지 판정<br/>(같은 판정이 동시에 돌지 않게 잠금)"]
        B8d{"앞 단계에 아직 안 끝난 run 이 있나?<br/>(앞의 모든 단계 · 대기 · 처리 중 포함)"}:::dec
        B8s{"앞 단계에 성공한 run 이<br/>하나라도 있나?"}:::dec
        B8t{"발행 단계인데<br/>목적지 정보가 없나?"}:::dec
        J8a{{"앞 단계가 전부 실패 → Job 을 실패로 닫음<br/>Job 상태: RUNNING ➜ FAILED <small>J8a</small>"}}:::job
        J8b{{"목적지 정보가 없음 → Job 을 실패로 닫음<br/>Job 상태: RUNNING ➜ FAILED <small>J8b</small>"}}:::job
        O8[/"모아서 하는 단계 run 1건 생성 — Job 당 하나<br/>(관계 분석 · 봉인 · 발행)<br/>입력 = 앞 단계 결과 폴더<br/>run 상태: 없음 ➜ REQUESTED <small>O8</small>"/]:::run
    end

    subgraph Z9["⑨ Job 닫기"]
        direction TB
        S9{"이 Job 에 안 끝난 run 이<br/>하나도 없나? (settle_job)"}:::dec
        J9{{"Job 완료 — 실패한 run 이 있어도 완료<br/>Job 상태: RUNNING ➜ DONE <small>J9</small>"}}:::job
        G9(["Job 은 RUNNING 그대로<br/>다른 run 이 아직 도는 중"]):::stop
        E9(["■ 끝 — Job DONE"]):::stop
        EF(["■ 끝 — Job FAILED"]):::stop
    end

    %% ── 흐름 ──
    S --> A1 --> A1d
    A1d -- 아니오 --> A1x
    A1d -- 예 --> J1 --> DB1 --> R1 --> A1e
    A1e -. "사용자가 나중에" .-> A2
    A2 --> A2d
    A2d -- 아니오 --> A2x
    A2d -- 예 --> J2 --> A2e
    A2e -. "다음 센서 확인" .-> T3

    T3 --> T3a
    T3a -- 예 --> T3s
    T3a -- 아니오 --> T3b
    T3b -- 없음 --> T3s
    T3b -- 있음 --> G3q --> G3d
    G3d -- "아니오 — 실행 대기 유지" --> G3d
    G3d -- 예 --> G3s --> P3 --> R3 --> R3p --> P3z
    P3z -- 예 --> J3
    J3 -- "실행은 계속 — 정상 종료" --> G3ok
    P3z -- 아니오 --> G3ok
    P3 -. "오류" .-> G3f
    J3 -. "이 Job 은 여기서 끝" .-> EF
    R3p -. "대기열에 들어감" .-> Q

    Q --> T4 --> T4a
    T4a -- 예 --> T4s
    T4a -- 아니오 --> T4b
    T4b -- 아니오 --> T4s
    T4s -.-> Q
    T4b -- 예 --> G4q --> G4d
    G4d -- "아니오 — 실행 대기 유지" --> G4d
    G4d -- 예 --> G4s --> P4h
    P4h -- "아니오 — 집지 않음" --> P4t
    P4t -- 아니오 --> G4ok
    P4t -- 예 --> RF0 --> G4ok
    RF0 -.-> FX
    P4h -- 예 --> P4c --> P4n --> P4x
    P4x -- 예 --> REL
    P4x -- 아니오 --> P4p
    P4p -- "예 — 판을 기다림" --> REL
    P4p -- 아니오 --> P4g --> P4s --> P4r
    P4r -- "202 접수" --> R4
    P4r -- "429 바쁨 · 503 · 연결 끊김" --> REL
    P4r -- "4xx · 계약 위반" --> RF4
    P4r -- "5xx" --> RF5 --> F5
    F5 -- 예 --> RN5
    F5 -- "아니오 — 확정" --> P4m
    F5 -. "확정" .-> FX
    RF4 -.-> FX
    REL --> P4m
    R4 --> P4m
    RF4 --> P4m
    RN5 --> P4m
    P4m -- 예 --> P4n
    P4m -- 아니오 --> G4ok
    P4c -. "처리 중 오류" .-> G4f
    REL -. "다음 확인" .-> Q
    RN5 -. "잠시 뒤" .-> Q

    R4 -. "202 뒤 연결 끊김" .-> C5
    C5 --> C5d
    C5d -- 예 --> K6
    C5d -- "안 옴 — 컨테이너 죽음 · 유실" --> T5
    T5 --> G5q --> G5s --> P5
    P5 -- 예 --> RF6 --> F6
    F6 -- 예 --> RN6 --> G5ok
    F6 -- "아니오 — 확정" --> G5ok
    F6 -. "확정" .-> FX
    RN6 -. "잠시 뒤" .-> Q
    P5 -- 아니오 --> G5ok

    K6 --> K6v
    K6v -- 아니오 --> K6x
    K6v -- 예 --> K6a
    K6a -- 아니오 --> K6e
    K6a -- 예 --> K6d
    K6d -- "성공 COMPLETED" --> R6 --> N7
    K6d -- "실패 FAILED" --> RF7 --> F7
    F7 -- 예 --> RN7 --> K6ok
    RN7 -. "잠시 뒤" .-> Q
    F7 -- "아니오 — 확정" --> FX

    N7 -- "수집 · 추출" --> O7 --> DB7
    N7 -- "의미 분석 · 관계 분석 · 봉인" --> B8
    N7 -- "발행 · 판 스냅샷 — 다음 없음" --> S9
    DB7 --> S9
    DB7 -. "다음 확인" .-> Q

    FX --> FXd
    FXd -- 예 --> B8
    FXd -- 아니오 --> S9

    B8 --> B8d
    B8d -- "있음 — 마지막에 끝나는 run 이 연다" --> S9
    B8d -- 없음 --> B8s
    B8s -- 아니오 --> J8a --> EF
    B8s -- 예 --> B8t
    B8t -- 예 --> J8b --> EF
    B8t -- 아니오 --> O8 --> DB7

    S9 -- 예 --> J9 --> E9
    S9 -- 아니오 --> G9
    J9 -.-> K6ok
    G9 -. "콜백이면" .-> K6ok

    style Z1 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z2 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z3 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z4 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z5 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z6 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z7 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z8 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
    style Z9 fill:#fafafa,stroke:#90a4ae,stroke-width:2px,color:#37474f
```

### 상태 변경 목록 — 순서도에 나온 것 전부

| 번호 | 무슨 일 | 무엇의 상태 | 전 → 후 | 누가 · 언제 | 코드 |
|---|---|---|---|---|---|
| `J1` | Job 이 새로 생김 | Job | 없음 → `DRAFT` | handler-api — 등록 요청 | `create_job` |
| `R1` | 선택한 파일마다 수집 run 이 생김 | run (수집) | 없음 → `REGISTERED` | handler-api — 등록과 같은 저장 | `register_targets` |
| `J2` | Job 시작 | Job | `DRAFT` → `RUNNING` | handler-api — 시작 요청 | `start_job` |
| `G3q` | Dagster 에 activate_jobs 실행 1건이 새로 생겨 실행 대기 | Dagster 실행 | 없음 → `QUEUED` | activate 센서 — 대기열에 올릴 Job 이 있을 때 | `activate_jobs_sensor` |
| `G3s` | Dagster 가 그 실행을 시작 | Dagster 실행 | `QUEUED` → `STARTING` → `STARTED` | Dagster — 실행 자리가 나면 | Dagster 내장 (`dagster-local.yaml`) |
| `R3` | 그 Job 의 수집 run 전부를 대기열에 올림 | run (수집) | `REGISTERED` → `REQUESTED` | activate 실행 — 개수 상한 없이 한 번에 | `activate` |
| `R3p` | 판 스냅샷 run 1건 생성 | run (판 스냅샷) | 없음 → `REQUESTED` | activate 실행 — Job 당 1건 | `_open_policy` |
| `J3` | 대상 0건 Job 을 실패로 닫음 (방어용) | Job | `RUNNING` → `FAILED` | activate 실행 | `abort_job` |
| `G3ok` · `G3f` | Dagster 실행이 끝남 · 실패 | Dagster 실행 | `STARTED` → `SUCCESS` / `FAILURE` | Dagster — 정상 종료 / 오류 · 25분 초과 | Dagster 내장 |
| `G4q` | Dagster 에 전송 실행 1건이 새로 생겨 실행 대기 | Dagster 실행 | 없음 → `QUEUED` | 단계별 전송 센서 — 보낼 run 이 있을 때 | `*_sensor` |
| `G4s` | Dagster 가 그 실행을 시작 | Dagster 실행 | `QUEUED` → `STARTING` → `STARTED` | Dagster | Dagster 내장 |
| (집음) | 보낼 run 을 집음 — 집었다는 표시만 | run | `REQUESTED` 그대로 | 전송 실행 | `claim` |
| (놓아줌) | 이번엔 안 보내고 놓아줌 (429 · 503 · 보류 · 판 대기) | run | `REQUESTED` 그대로 | 전송 실행 | `release` |
| `RF0` | 120분 넘게 못 보낸 run 을 실패로 확정 | run | `REQUESTED` → `FAILED` | 전송 실행 — 컴포넌트가 계속 안 닿을 때 | `abandon_unsent` |
| `R4` | 컴포넌트가 접수함 (202) | run | `REQUESTED` → `RUNNING` | 전송 실행 | `mark_running` |
| `RF4` | 요청이 잘못돼 바로 실패 확정 (4xx) | run | `REQUESTED` → `FAILED` | 전송 실행 | `fail(permanent)` |
| `RF5` → `RN5` | 컴포넌트 오류(5xx) → 같은 run 으로 새 시도 | run | `REQUESTED` → `FAILED`, 없음 → `REQUESTED` | 전송 실행 — 시도 횟수가 남았을 때 | `fail` |
| `G4ok` · `G4f` | Dagster 실행이 끝남 · 실패 | Dagster 실행 | `STARTED` → `SUCCESS` / `FAILURE` | Dagster | Dagster 내장 |
| `G5q` · `G5s` · `G5ok` | 스윕 실행이 생기고 · 시작하고 · 끝남 | Dagster 실행 | 없음 → `QUEUED` → `STARTED` → `SUCCESS` | 스윕 스케줄 · Dagster | `sweep_schedule` |
| `RF6` → `RN6` | 콜백 없이 120분 지난 시도를 실패 처리 → 새 시도 | run | `RUNNING` → `FAILED`, 없음 → `REQUESTED` | 스윕 실행 | `run_sweep` · `fail` |
| `R6` | 성공으로 기록 | run | `RUNNING`(또는 `REQUESTED`) → `COMPLETED` | handler-api — 성공 콜백 | `settle` |
| `RF7` → `RN7` | 실패로 기록 → 새 시도 | run | `RUNNING` → `FAILED`, 없음 → `REQUESTED` | handler-api — 실패 콜백 | `settle` · `fail` |
| `O7` | 다음 단계 run 생성 (문서마다) | run | 없음 → `REQUESTED` | 콜백 처리 안에서 | `open_next` · `_open` |
| `O8` | 모아서 하는 단계 run 1건 생성 | run | 없음 → `REQUESTED` | 콜백 처리 안에서 — 앞 단계가 전부 끝났을 때 | `_open_barrier` |
| `J8a` · `J8b` | 앞 단계 전부 실패 · 목적지 없음 → Job 실패 | Job | `RUNNING` → `FAILED` | 콜백 처리 안에서 | `abort_job` |
| `J9` | Job 완료 | Job | `RUNNING` → `DONE` | run 이 끝나는 모든 자리 — 안 끝난 run 이 0건일 때 | `settle_job` |

- **Dagster 실행 상태 중 센서가 만드는 것은 `QUEUED` 뿐이다.** `STARTING · STARTED · SUCCESS · FAILURE` 는 Dagster 가 바꾼다.
  센서별로 한 번에 1개만 돌기 때문에, 같은 센서의 앞 실행이 돌고 있으면 새 실행은 `QUEUED` 로 기다린다 (제자리 화살표).
- **Dagster 실행이 `SUCCESS` 여도 우리 run 이 다 나갔다는 뜻은 아니다.** 컴포넌트 다운 · 전부 놓아줌이어도 실행은 정상 종료한다.
  우리 run 이 어떻게 됐는지는 `orc_run` 을 본다. 둘을 잇는 것은 `orc_run.dispatch_engine_run_id` 한 칸이다.
- **대기열에 올리는 양에는 상한이 없다** (`R3`). 속도는 ④ 에서 컴포넌트별 동시 처리 한도로 조절한다.
- **⑥ ~ ⑨ 는 한 번에 저장된다.** 콜백이 run 을 닫고, 다음 단계를 열고, Job 닫기를 시도하는 것까지 한 트랜잭션이다.
- **실패한 run 이 있어도 Job 은 `DONE` 이다** (`J9`). Job 이 `FAILED` 가 되는 것은 대상 0건 · 앞 단계 전부 실패 · 목적지 없음 세 경우뿐이다.
- `.env.example` 기본값은 `ARDP_MAX_ATTEMPT_COUNT=1` 이라 «다시 시도할 수 있나?» 는 첫 실패에서 바로 「아니오 — 확정」으로 간다.
- 재수행 · 검수 대기(standby) · 승인 · 반려 · 취소 · 보류 · 재발행까지 포함한 전체 흐름은 [부록](#부록--전체-순서도) 에 있다.

---

## 2. 상태 코드

### 2.1 Job — `ardp.orc_job.status`

| 상태 | 뜻 | 화면에서 할 수 있는 것 |
|---|---|---|
| `DRAFT` | 등록만 됨. run 은 `REGISTERED` (대기열 아님) | 시작 · 삭제 |
| `RUNNING` | 열린 run 이 있고 하나 이상이 움직인다 | 보류 · 취소 · 단계 재실행 · run 정지 · run 재시도 |
| `STANDBY` | 열린 run 이 **전부** 검수 대기(`STANDBY`) | 승인 · 반려 · 취소 · 대기 칸 앞까지 범위 재수행 (**삭제 불가**) |
| `DONE` | 열린 run 0건 | 범위 재수행 · 단계 재실행 · run 재시도 · 재발행 · 새 버전 · 삭제 |
| `FAILED` | 대상 0건 · 앞 단계 전부 실패 · 목적지 없음으로 닫힘 | 범위 재수행 · 단계 재실행 · run 재시도 · 새 버전 · 삭제 |

| 전 → 후 | 어디서 (부록 순서도 노드) | 코드 |
|---|---|---|
| ∅ → `DRAFT` | 등록 `A1j` · 새 버전 `A12j` | `create_job` |
| `DRAFT` → `RUNNING` | 시작 `A2j` · 새 버전 `A12j` | `start_job` |
| `RUNNING` → `DONE` | `H42` | `settle_job` |
| `RUNNING` → `STANDBY` | `H44` | `settle_job` |
| `RUNNING` → `FAILED` | 대상 0건 `D5j` · 앞 단계 전부 실패 `H34` · 목적지 없음 `H36` | `abort_job` |
| `STANDBY` → `RUNNING` | 승인 `A5j` · 범위 재수행 `A3j` | `wake_job` · `start_rerun` |
| `STANDBY` → `DONE` | 반려 · 취소로 열린 run 이 없어짐 `H42` | `settle_job` |
| `DONE` → `RUNNING` | 범위 재수행 `A3j` · 단계 재실행 `A10j` · 재발행 `A11j` | `start_rerun` · `resume_job` |
| `FAILED` → `RUNNING` | 범위 재수행 `A3j` · 단계 재실행 `A10j` | `start_rerun` · `resume_job` |

**보류(hold)는 상태가 아니다.** Job 은 `RUNNING` 그대로이고 `orc_job_hold` 에 행이 생길 뿐이다 (`A8db`).
`CANCELED` 는 enum 에 남아 있지만 지금 어떤 경로도 만들지 않는다 — 취소는 run 을 `ABORTED` 로 접고 Job 은 `DONE` 이 된다.

### 2.2 run — `ardp.orc_run.status` (시도 1회 = 행 1개)

| 상태 | 열림/끝 | 뜻 |
|---|---|---|
| `REGISTERED` | 열림 | 등록된 1단계 대상. 시작 전이라 센서가 집지 않는다 |
| `REQUESTED` | 열림 | **대기열.** 센서가 집어 보낸다. 선점(`requested_at`)돼도 상태는 그대로 |
| `STANDBY` | 열림 | **검수 대기.** hold 칸에 도착했거나 실행 중 hold 를 켰다. 승인해야 `REQUESTED` |
| `RUNNING` | 열림 | 컴포넌트가 202 로 받았다. 콜백 · 타임아웃 · 취소를 기다린다 |
| `COMPLETED` | 끝 | 콜백 성공 또는 **패스(기존 결과 채택, `status_msg = PASSED ← …`)** |
| `FAILED` | 끝 | 이 시도의 실패. 한도 안이면 같은 run_id 의 다음 시도 행이 이미 `REQUESTED` |
| `ABORTED` | 끝 | 취소 · 검수 반려. 늦게 온 콜백은 `already` 로 버린다 |

| 전 → 후 | 어디서 (부록 순서도 노드) |
|---|---|
| ∅ → `REGISTERED` | 등록 `A1r` · 새 버전 `A12r` |
| ∅ → `REQUESTED` | 다음 칸 열기 `H17` · 판 스냅샷 `D4p` `D14o` · 재시도 `H53` · 재수행 `A3r` `H16` · 단계 재실행 `A10r` · 재발행 `A11r` |
| ∅ → `STANDBY` | hold 칸에 도착 `H17` · 재수행으로 hold 칸 다시 열기 `H16` |
| ∅ → `COMPLETED` | pass 칸에서 기존 결과 채택 `H23` |
| ∅ → `FAILED` | pass 칸인데 채택할 결과 없음 `H24` |
| `REGISTERED` → `REQUESTED` | Job 활성화 `D4r` |
| `REQUESTED` → `RUNNING` | 202 Accepted `D16r` |
| `REQUESTED` → `STANDBY` | 실행 중 hold 켜기 `A4rh` |
| `REQUESTED` → `COMPLETED` | 실행 중 pass 켜기 `A4rp` · 202 전에 콜백이 먼저 옴 `K7` |
| `REQUESTED` → `FAILED` | 4xx · 5xx `H51` · 전송 못 한 채 120분 `D9r` |
| `REQUESTED` → `ABORTED` | 취소 `A7r` · run 정지 (`POST /runs/{run_id}/cancel`) |
| `STANDBY` → `REQUESTED` | 승인 `A5r` |
| `STANDBY` → `ABORTED` | 반려 `A6r` · 취소 `A7r` · run 정지 |
| `RUNNING` → `COMPLETED` | 성공 콜백 `K7` |
| `RUNNING` → `FAILED` | 실패 콜백 · 실행 타임아웃 `H51` |
| `RUNNING` → `ABORTED` | 취소 `A7r` · run 정지 (좀비 — 컴포넌트는 계속 처리) |

재시도 · 재수행 · 재발행이 «끝난 행을 다시 여는» 것처럼 보여도, 실제로는 옛 행은 그대로 두고
`attempt_seq + 1` 행을 새로 넣는다 (`∅ → REQUESTED`). 같은 run_id 에 열린 시도는 하나뿐이다 —
부분 유니크 인덱스 `orc_run_one_open_attempt_idx` (열린 = `REGISTERED · REQUESTED · RUNNING · STANDBY`) 가 막는다.

### 2.3 Dagster 런 — 엔진의 실행 기록 (우리 run 과 별개)

| Dagster 런 | 언제 |
|---|---|
| 런이 안 생김 (`SkipReason`) | 같은 잡의 런이 이미 `QUEUED` · `NOT_STARTED` (`D1`) · 보낼 것 없음 · in-flight 한도 (`D6`) |
| `QUEUED → STARTED` | 센서가 `RunRequest` 를 냄 (`D3r` · `D6r` · `W1`) |
| `STARTED → SUCCESS` | op 가 끝까지 돎 — **보낸 건이 0이어도 SUCCESS** (health 실패 · 전부 release) |
| `STARTED → FAILURE` | 상태 반영 중 DB 예외 (`DFAIL`). 그 run 의 선점은 `STALE_CLAIM_MINUTES`(30) 뒤 다시 집힌다 |

우리 run 과 Dagster 런의 연결은 `orc_run.dispatch_engine_run_id` 한 칸뿐이다 — 어느 Dagster 런이 그 시도를 선점했는지.
센서 · 스케줄은 **기본 STOPPED** 다 (`dagster dev` 만 띄워서는 아무것도 안 나간다).

---

## 3. 경우의 수 전부 (경로는 부록 순서도의 노드)

| # | 상황 | 경로 | Job | run | 응답 · 결과 |
|---|---|---|---|---|---|
| 1 | 등록 | `A1 → A1j → A1db → A1r` | ∅ → DRAFT | ∅ → REGISTERED × N | 201 |
| 2 | 등록 검사 실패 (스캔 미완료 · 0건 · 목적지 아님 · 카탈로그 없음) | `A1d → A1x` | — | — | 400 · 404 · 503 |
| 3 | 시작 | `A2j` → 센서 `D3r → D4r → D4p` | DRAFT → RUNNING | REGISTERED → REQUESTED, 판 스냅샷 ∅ → REQUESTED | 200, 다음 틱에 전송 |
| 4 | 대상 0건으로 시작 | `D5 → D5j` | RUNNING → FAILED | — | `status_msg` 에 사유 |
| 5 | 정상 전송 | `D6 → D10 → D15 → D16r` | — | REQUESTED → RUNNING | Dagster 런 SUCCESS |
| 6 | 성공 콜백 → 다음 칸 (1-file) | `K7 → H1 → H10 → H13 → H17` | — | RUNNING → COMPLETED, 다음 칸 ∅ → REQUESTED | 200 |
| 7 | 성공 콜백 → 배리어 아직 | `H30 → H31 → H32` | — | 다음 칸 안 열림 | 마지막 형제가 연다 |
| 8 | 마지막 성공 콜백 → 배리어 열림 | `H31 → H33 → H35 → H13 → H17` | — | n-file run ∅ → REQUESTED (Job 당 1건) | — |
| 9 | 발행 성공 → 끝 | `H11 → H12 → H40 → H42` | RUNNING → DONE | RUNNING → COMPLETED | 200 |
| 10 | 앞 단계 전부 실패 | `H33 → H34` | RUNNING → FAILED | — | — |
| 11 | 목적지 사본 없음 | `H35 → H36` | RUNNING → FAILED | — | OR-203 |
| 12 | 실패 콜백 · 한도 안 | `K5 → H50 → H51 → H53` | — | RUNNING → FAILED, ∅ → REQUESTED (attempt+1, 백오프) | 200 |
| 13 | 실패 콜백 · 한도 소진 | `H52 → H1 → H4 → H30` | 남은 열린 run 이 없으면 DONE | RUNNING → FAILED 확정 | 뒤 배리어 판정 |
| 14 | 4xx · accepted:false · 200 | `D16 → H50(permanent)` | — | REQUESTED → FAILED 확정 | 1회에 확정 |
| 15 | 5xx | `D16 → H50` | — | REQUESTED → FAILED (+ 다음 시도) | 백오프 뒤 재시도 |
| 16 | 429 바쁨 | `D16 → D12` | — | REQUESTED 그대로, `not_before = Retry-After` | 배치 나머지도 멈춤 |
| 17 | 503 · 연결 끊김 | `D16 → D12` | — | REQUESTED 그대로 | 시도로 안 셈 |
| 18 | 컴포넌트가 안 떠 있음 | `D8 → D9` | — | 120분 전까지 REQUESTED, 넘으면 FAILED 확정 | 집지 않음 |
| 19 | 주소가 다른 컴포넌트 | `D8 → D9` | — | 18과 같음 | — |
| 21 | 선점 뒤 보류 · 검수 대기 · 패스됨 | `D11 → D12` | — | 그대로 (선점만 해제) | 시도로 안 셈 |
| 22 | 판 스냅샷 아직 · 없음 | `D14 → D12` (없으면 `D14o`) | — | 의미 분석 REQUESTED 유지 | 끝나면 보냄 |
| 23 | 판 스냅샷 실패 | `D14 → D15` | — | — | 의미 분석은 판 없이 (DC-IF-001) |
| 24 | 콜백 유실 · 컨테이너 죽음 | `C3 → W2 → H50` | — | RUNNING → FAILED (+ 다음 시도) | 모듈별 타임아웃 |
| 25 | 중복 콜백 · 옛 시도의 늦은 콜백 | `K5 → K6 → K6e` | — | 변화 없음 | 200 already |
| 26 | 토큰 틀림 · 모르는 run | `K1x` | — | — | 404 재시도 금지 |
| 27 | output_uri 틀림 | `K2x` | — | — | 422 |
| 28 | 덮어쓰기 성공 콜백 | `K3 → K3db → K4` | — | — | 옛 객체 삭제 후 반영 |
| 29 | 덮어쓰기 정리 실패 | `K3db → K3x` | — | — | 503, 컴포넌트가 다시 보냄 |
| 30 | 202 직후 mark_running 전에 콜백 | `K7` | — | REQUESTED → COMPLETED | 정상 |
| 31 | op 가 선점 후 죽음 | `DFAIL` | — | REQUESTED 유지 | 30분 뒤 다시 집힘 |
| 32 | 범위 재수행 (from = extract 등) | `A3 → A3j → A3db → A3p → H10 → H13 → H15 → H16` | DONE/FAILED → RUNNING | 끝난 시도 → 새 시도 REQUESTED | 202 |
| 33 | 범위 재수행 from = ingest | `A3d6 → A3t → A3r` | DONE/FAILED → RUNNING | 수집 run 새 시도 REQUESTED | 202 |
| 34 | 재수행이 to 칸을 마침 | `H3 → H5 → H40` | → DONE | 다음 칸 안 열림 | 뒤쪽 지난 결과는 그대로 |
| 35 | 재수행 중 실패 확정 | `H4` (to 를 넘는 배리어는 안 염) | → DONE | — | — |
| 36 | 재수행 거절 | `A3x1 ~ A3x5` | — | — | 422 · 404 · 409 (아무것도 안 바뀜) |
| 37 | 범위 전부가 pass | `A3s → H40 → H42` | RUNNING → DONE (같은 요청 안) | ∅ → COMPLETED (PASSED) 연쇄 | 202 |
| 38 | pass 칸 도착 · 결과 있음 | `H14 → H20 → H22 → H23 → H1` | — | ∅ → COMPLETED (PASSED) | 컴포넌트 호출 없음, 다음 칸 연쇄 |
| 39 | pass 칸 도착 · 결과 없음 | `H22 → H24 → H1` | — | ∅ → FAILED | 그 문서만 |
| 40 | hold 칸 도착 | `H14 → H17 (STANDBY)` | 열린 run 이 전부 STANDBY 면 RUNNING → STANDBY | ∅ → STANDBY | 사람 차례 |
| 41 | 실행 중 hold 켜기 | `A4 → A4onh → A4rh → H40` | RUNNING → STANDBY 가능 | REQUESTED → STANDBY | RUNNING 은 끝까지 |
| 42 | 실행 중 pass 켜기 | `A4 → A4onp → A4rp → H1` | — | REQUESTED → COMPLETED | 다음 칸 연쇄 |
| 43 | pass 켜기 거절 | `A4d3 → A4x3` | — | — | 409 |
| 44 | standby 끄기 | `A4off` | — | 변화 없음 | 이후 도착분만 |
| 45 | 검수 승인 | `A5 → A5r → A5j` | STANDBY → RUNNING | STANDBY → REQUESTED | 다음 틱 전송 |
| 46 | 검수 반려 | `A6 → A6r → H40` | STANDBY → DONE (열린 것 없으면) | STANDBY → ABORTED | 다음 칸 안 열림 |
| 47 | 승인 · 반려할 것 없음 | `A5x` · `A6x` | — | — | 409 |
| 48 | 취소 | `A7 → A7r → H40 → H42` | RUNNING/STANDBY → DONE | 열린 것 전부 → ABORTED | 200 |
| 49 | 취소된 run 의 늦은 콜백 | `K5 → K6 → K6db` | — | 변화 없음, 좀비 셈 끝 | 200 already, 취소 뒤 객체 삭제 |
| 50 | 닫힌 Job 취소 | `A7x` | — | — | 409 |
| 51 | 보류 · 해제 | `A8db` · `A9db` | 그대로 | 그대로 (claim 이 거름) | 201 · 200 |
| 52 | 단계 재실행 | `A10 → A10m → A10r → A10j` | DONE/FAILED → RUNNING | FAILED → 새 시도 REQUESTED (ABORTED 는 건너뜀) | 200 |
| 52a | run 정지 (1-file 단계만) | `cancel_run → close_run` | 그대로 · 열린 것 없으면 DONE · 살아남은 문서 없으면 FAILED | 그 run 만 → ABORTED | 200, 마지막 열린 run 이었으면 뒤 배리어가 나머지 문서로 열림 |
| 52b | run 재시도 (1-file 단계만) | `retry_run → retry_failed` | DONE/FAILED/STANDBY → RUNNING | FAILED · ABORTED → 새 시도 REQUESTED | 200 |
| 52c | 보낸 뒤 접은 run 을 곧바로 재시도 | `retry_run` | — | — | 409 (늦은 콜백 · 실행 타임아웃 뒤에 열림) |
| 52d | n-file 단계 run 의 정지 · 재시도 | `_document_run` | — | — | 409 |
| 53 | 재발행 | `A11 → A11r → A11j` | DONE → RUNNING | 발행 COMPLETED → 새 시도 REQUESTED | 202 |
| 54 | 새 버전으로 다시 | `A12 → A12j → A12r` | 새 Job ∅ → DRAFT → RUNNING | 새 run ∅ → REGISTERED | 201 |
| 55 | 삭제 | `A13 → A13db` | (행 삭제) | (행 삭제) | 204 · RUNNING/STANDBY 면 409 |

---

## 4. 저장되는 곳

| 자리 | 쓰는 노드 | 무엇 |
|---|---|---|
| `orc_job.status` · `status_msg` · `status_changed_at` | 주황 육각형 전부 | Job 상태 |
| `orc_job.rerun_to_stage` · `rerun_started_at` | `A3db` | 마지막 범위 재수행. 다음 재수행이 덮어쓴다 (이력 없음) |
| `orc_job.standby_stages` | `A4onp` `A4onh` `A4off` | Job 별 standby 칸 |
| `orc_job_connection` | `A1db` | 원천 · 목적지 접속 정보 사본 |
| `orc_job_hold` | `A8db` `A9db` | 보류 |
| `orc_run` (`status` · `attempt_seq` · `retry_limit` · `not_before` · `requested_at` · `dispatch_engine_run_id` · `aborted_at` · `output_uri`) | 보라 평행사변형 전부 · `D10` · `D12` · `K6db` | run 시도 |
| `orc_run_edge` | `H18` · `D14c` | 부모 → 자식 계보 (재시도 시 새 시도로 복사) |
| S3 `s3://ardp/job/{job}/{component}/{run}/` | 컴포넌트 `C1` · `D14c` · `K3db` · `K6db` | 산출물 · gov.json 복사 · 덮어쓰기 정리 |

---

## 5. 흐름을 바꾸는 설정 (`.env`)

| 키 | 기본(.env.example) | 어디에 걸리나 |
|---|---|---|
| `ARDP_MAX_ATTEMPT_COUNT` | 1 | `H52` 시도 한도 |
| `ARDP_RETRY_BACKOFF_BASE_SECONDS` · `_MAX_SECONDS` | 30 · 1800 | `H53` 다음 시도 지연 (0이면 바로) |
| `ARDP_DISPATCH_TIMEOUT_MINUTES` | 120 | `D9` 못 보낸 채 접기 |
| `ARDP_EXECUTE_TIMEOUT_MINUTES[_<컴포넌트>[_<모듈>]]` | 120 | `W2` 콜백 없음 판정 · 취소된 좀비를 in-flight 로 세는 시간 |
| `ARDP_STALE_CLAIM_MINUTES` | 30 | `D10` 죽은 선점을 다시 집는 시간 |
| `ARDP_CHUNK_SIZE` | 200 | `D10` 한 번에 집는 수 |
| `ARDP_IN_FLIGHT_LIMIT[_<컴포넌트>]` | 500 (dce 20 · packager 10 …) | `D6` `D10` — 같은 컨테이너의 모듈 전부를 합쳐 센다 |

---

## 6. 코드 위치

| 레인 | 함수 | 파일 |
|---|---|---|
| ① | `create_job` · `start_job` · `rerun_range` · `set_standby` · `approve_stage` · `reject_stage` · `cancel_job` · `hold_job` · `release_job` · `retry_stage` · `publish_job` · `rerun_job` · `delete_job` | [api.py](../backend/ardp-handler/src/api.py) |
| ① | `rerun_range` · `_reopen_target` · `set_standby` · `approve_stage` · `reject_stage` · `cancel_job` · `reopen_stage` · `_open_missing` | [external.py](../backend/ardp-handler/src/stages/external.py) |
| ② | 센서 8개 · `sweep_schedule` · `_already_waiting` | [definitions.py](../backend/ardp-handler/src/definitions.py) |
| ② | `start_jobs` · `has_jobs_to_start` · `has_work` · `run_submit` · `abandon_unsent` · `_sender` · `_deliver_policy` · `_in_flight` | [external.py](../backend/ardp-handler/src/stages/external.py) |
| ② | `run_stage` · `_apply` (Transient → release, 예외 → fail) | [runner.py](../backend/ardp-handler/src/stages/runner.py) |
| ② | `health` · `execute` · 응답 해석 (`Transient` · `Overloaded` · `Permanent` · `ContractViolation`) | [component.py](../backend/ardp-handler/src/adapters/component.py) |
| ④ | `callback` · `_prune_old_outputs` · `_prune_late_outputs` | [api.py](../backend/ardp-handler/src/api.py) |
| ⑤ | `run_sweep` | [external.py](../backend/ardp-handler/src/stages/external.py) |
| ⑥ | `close_run` · `_settle` · `open_next` · `_open_barrier` · `_open_barrier_after_failure` · `_open` · `_stale` · `_pass` | [external.py](../backend/ardp-handler/src/stages/external.py) |
| ⑥ | `fail` · `settle` · `claim` · `release` · `settle_job` · `abort_job` · `wake_job` · `start_rerun` · `reopen_for_rerun` · `insert_closed` · `pass_requested` · `move_runs` · `abort_open_runs` · `late_callback_for_abort` | [transitions.py](../backend/ardp-handler/src/adapters/transitions.py) |
| 표 | 단계 표 `PIPELINE` · 칸 `stage_id` · `standby`(pass/hold) · `ends_range` · `beyond` | [table.py](../backend/ardp-handler/src/stages/table.py) |
| 표 | `RunStatus` · `JobStatus` · `RUN_OPEN` · `RUN_TRANSITIONS` · `JOB_TRANSITIONS` | [state.py](../backend/ardp-handler/src/state.py) |

---

## 7. 코드를 따라가다 발견한 것 (검토 필요)

1. **`STANDBY` Job 에 단계 재실행을 하면 Job 이 `STANDBY` 로 남는다.** `retry_failed` 가 `REQUESTED` 행을 열어도
   `resume_job` 은 `DONE · FAILED` 만 `RUNNING` 으로 바꾼다. 열린 run 은 그대로 전송 · 정산되고 끝나면 `settle_job` 이
   닫으므로 멈추지는 않지만, 그동안 화면에는 「검수 대기」로 보인다. 막을지(409) 깨울지(`wake_job`) 정해야 한다.
2. **`CANCELED` 는 만드는 경로가 없다.** 취소가 `ABORTED + DONE` 으로 정해졌으므로 enum · 삭제 조건 · retry 의 409 조건에 남은
   `CANCELED` 는 옛 데이터용이다. 지울지 정해야 한다.
3. **`ARDP_MAX_ATTEMPT_COUNT=1` 이면 백오프가 걸릴 자리가 없다** (`H52` 가 첫 실패에서 확정). 백오프 설정을 켜 둔 것과 맞지 않는다.
4. **포털이 새 상태를 모른다.** `STANDBY` · `standby` 카운트가 생성 타입에 들어가 포털 typecheck 가 6개 파일에서 깨진다
   (포털 소스는 이번 작업 범위 밖).

---

## 부록 — 전체 순서도

재수행 · standby(pass/hold) · 검수 승인/반려 · 취소 · 보류 · 단계 재실행 · 재발행 · 삭제까지 «모든» 경로를 한 장에 그린 것이다.
아래 2 · 3 절 표의 노드 이름(`A3j` · `H44` …)은 이 순서도의 것이다. 읽는 법은 0 절.

```mermaid
flowchart TD
    classDef start fill:#e8f5e9,stroke:#2e7d32,color:#1b5e20,font-weight:bold
    classDef stop fill:#eceff1,stroke:#455a64,color:#263238
    classDef err fill:#ffebee,stroke:#c62828,color:#b71c1c
    classDef dec fill:#fff8e1,stroke:#f9a825,color:#5d4037
    classDef db fill:#e3f2fd,stroke:#1565c0,color:#0d47a1
    classDef job fill:#fff3e0,stroke:#ef6c00,color:#e65100,font-weight:bold
    classDef run fill:#f3e5f5,stroke:#6a1b9a,color:#4a148c,font-weight:bold
    classDef dg fill:#e0f7fa,stroke:#00838f,color:#006064
    classDef ref fill:#fffde7,stroke:#8d6e63,color:#4e342e
    classDef ext fill:#f5f5f5,stroke:#616161,color:#212121,stroke-dasharray:4 3

    U0(["▶ 시작 ① 사용자 — 포털 화면 버튼"]):::start
    D0(["▶ 시작 ② Dagster 센서 틱 — 10초마다 · 센서 8개"]):::start
    K0(["▶ 시작 ④ 컴포넌트가 POST /callback/{run_id}?a=&t="]):::start
    W0(["▶ 시작 ⑤ sweep_schedule — 10분마다"]):::start

    %% ════════════════ ① 화면 요청 ════════════════
    subgraph L1["① 화면 요청 — ardp-app-api 는 중계만, handler-api 는 상태만 바꾸고 바로 응답 (컴포넌트를 직접 부르지 않는다)"]
        direction TB
        U1["ardp-app-api 중계<br/>/api/v1/jobs/definitions/* → handler-api :3071"]
        U2{"어떤 요청?"}:::dec

        %% 등록
        A1["POST /jobs — create_job"]
        A1d{"카탈로그 있음 · 스캔 완료<br/>선택 ≥ 1 · 목적지가 destination?"}:::dec
        A1x(["⛔ 400 · 404 · 503"]):::err
        A1j{{"JOB  ∅ ➜ DRAFT"}}:::job
        A1db[("orc_job_connection<br/>원천 · 목적지 사본 INSERT")]:::db
        A1r[/"RUN  ∅ ➜ REGISTERED × 대상 수<br/>1단계 connector/main · doc_id = run_id<br/>REGISTERED 는 대기열이 아니다"/]:::run
        A1e(["■ 201 {job_id, DRAFT, file_count}"]):::stop

        %% 시작
        A2["POST /jobs/{id}/start"]
        A2d{"Job = DRAFT?"}:::dec
        A2x(["⛔ 404 · 409"]):::err
        A2j{{"JOB  DRAFT ➜ RUNNING"}}:::job
        A2e(["■ 200 RUNNING<br/>run 은 activate 센서가 옮긴다"]):::stop

        %% 범위 재수행
        A3["POST /jobs/{id}/steps/rerun-range<br/>{from, to} — rerun_range()"]
        A3d1{"from · to 가 화면 칸?<br/>from ≤ to?"}:::dec
        A3x1(["⛔ 422"]):::err
        A3d2{"Job 상태?"}:::dec
        A3x2(["⛔ 404 없음 · 409 DRAFT / RUNNING<br/>STANDBY 는 범위가 대기 칸에 닿을 때"]):::err
        A3d3{"from 바로 앞 칸에<br/>COMPLETED run 있나?<br/>from = ingest 면 등록 대상"}:::dec
        A3x3(["⛔ 409 이전 컴포넌트 결과 없음"]):::err
        A3d4{"범위 안 pass 칸 — 도착할 문서마다<br/>채택할 기존 결과가 있나?"}:::dec
        A3x4(["⛔ 409 패스할 결과 없음 + missing 목록"]):::err
        A3d5{"to = package 인데<br/>목적지 사본 없음?"}:::dec
        A3x5(["⛔ 409 목적지 없음"]):::err
        A3j{{"JOB  DONE / FAILED / STANDBY ➜ RUNNING"}}:::job
        A3db[("orc_job.rerun_to_stage = to<br/>orc_job.rerun_started_at = now()<br/>다음 재수행이 덮어쓴다")]:::db
        A3d6{"from = ingest?"}:::dec
        A3t{"ingest 칸이 pass?"}:::dec
        A3r[/"RUN  끝난 시도 ➜ 새 시도 REQUESTED<br/>같은 run_id · attempt_seq + 1<br/>retry_limit = 새 seq + MAX − 1"/]:::run
        A3p["앞 칸 COMPLETED run 마다<br/>open_next(parent)"]
        A3s["_settle()"]
        A3e(["■ 202 {reopened, skipped, started_at}<br/>보내는 것은 센서"]):::stop

        %% standby 설정
        A4["PUT /jobs/{id}/steps/{stage}/standby {on}"]
        A4d0{"칸 · Job 있음?"}:::dec
        A4x0(["⛔ 404"]):::err
        A4d1{"on?"}:::dec
        A4off[("standby_stages 에서 칸 제거")]:::db
        A4offe(["■ 200 — 이후 도착분은 그냥 실행<br/>이미 STANDBY 인 run 은 승인·반려로만"]):::stop
        A4d2{"칸 종류?<br/>ingest·extract·semantic = pass<br/>relation·package = hold"}:::dec
        A4d3{"DRAFT 이거나 도착할 문서 중<br/>기존 결과 없는 문서?"}:::dec
        A4x3(["⛔ 409 패스할 결과 없음"]):::err
        A4onp[("standby_stages 에 칸 추가")]:::db
        A4rp[/"RUN  REQUESTED ➜ COMPLETED<br/>대기열 시도를 기존 결과로 채택<br/>status_msg = PASSED ← 원 시도"/]:::run
        A4onh[("standby_stages 에 칸 추가")]:::db
        A4rh[/"RUN  REQUESTED ➜ STANDBY<br/>보낸 RUNNING 은 끝까지 돈다"/]:::run
        A4e(["■ 200 {standby_stages}"]):::stop

        %% 승인 · 반려
        A5["POST /jobs/{id}/steps/{stage}/approve"]
        A5d{"그 칸에 STANDBY run?"}:::dec
        A5x(["⛔ 404 · 409 검수 대기 없음 · 앞 칸 재수행 진행 중"]):::err
        A5r[/"RUN  STANDBY ➜ REQUESTED"/]:::run
        A5j{{"JOB  STANDBY ➜ RUNNING<br/>wake_job"}}:::job
        A5e(["■ 200 — 다음 센서 틱에 전송"]):::stop
        A6["POST /jobs/{id}/steps/{stage}/reject"]
        A6d{"그 칸에 STANDBY run?"}:::dec
        A6x(["⛔ 404 · 409 검수 대기 없음"]):::err
        A6r[/"RUN  STANDBY ➜ ABORTED<br/>검수 반려 — 다음 칸을 열지 않는다"/]:::run
        A6e(["■ 200 {moved, job_status}"]):::stop

        %% 취소
        A7["POST /jobs/{id}/cancel"]
        A7d{"Job RUNNING 또는 STANDBY?"}:::dec
        A7x(["⛔ 404 · 409 진행 중이 아님"]):::err
        A7r[/"RUN  REQUESTED · STANDBY · RUNNING ➜ ABORTED<br/>보낸 것(RUNNING)은 aborted_at 기록 = 좀비<br/>컴포넌트에는 아무것도 안 보냄"/]:::run
        A7e(["■ 200 {aborted, job_status: DONE}"]):::stop

        %% 보류 · 해제
        A8["POST /jobs/{id}/holds {stage_id | null}"]
        A8d{"Job = RUNNING?"}:::dec
        A8x(["⛔ 404 · 409"]):::err
        A8db[("orc_job_hold INSERT<br/>상태 변화 없음 — JOB RUNNING 그대로<br/>claim 이 보류 run 을 거른다")]:::db
        A8e(["■ 201 {holds}"]):::stop
        A9["DELETE /jobs/{id}/holds/{all | stage}"]
        A9db[("orc_job_hold DELETE<br/>all = Job 전체 보류만")]:::db
        A9e(["■ 200 — 다음 센서 틱에 다시 집힘"]):::stop

        %% 단계 재실행
        A10["POST /jobs/{id}/steps/{stage}/retry"]
        A10d{"DRAFT · CANCELED Job?"}:::dec
        A10x(["⛔ 404 · 409"]):::err
        A10m["_open_missing() — 부모는 COMPLETED 인데<br/>자식이 없는 자리를 연다"]
        A10r[/"RUN  FAILED ➜ 새 시도 REQUESTED<br/>retry_failed · retry_limit = seq + MAX<br/>ABORTED 는 건너뜀"/]:::run
        A10d2{"하나라도 열었나?"}:::dec
        A10j{{"JOB  DONE / FAILED ➜ RUNNING<br/>resume_job"}}:::job
        A10e(["■ 200 {reopened, opened, held}"]):::stop

        %% 재발행
        A11["POST /jobs/{id}/publish"]
        A11d{"Job DONE · 발행 run COMPLETED<br/>· 열린 시도 없음?"}:::dec
        A11x(["⛔ 404 · 409 · 503"]):::err
        A11r[/"RUN(발행)  COMPLETED ➜ 새 시도 REQUESTED"/]:::run
        A11j{{"JOB  DONE ➜ RUNNING"}}:::job
        A11e(["■ 202 {run_id, attempt_seq}"]):::stop

        %% 새 Job 으로 다시
        A12["POST /jobs/{id}/rerun — 새 버전 Job"]
        A12d{"옛 Job DONE · FAILED · CANCELED<br/>· 목적지 사본 · 1단계 대상 있음?"}:::dec
        A12x(["⛔ 404 · 409 · 503"]):::err
        A12j{{"새 JOB  ∅ ➜ DRAFT ➜ RUNNING<br/>한 트랜잭션 · supersedes_job_id"}}:::job
        A12r[/"새 RUN  ∅ ➜ REGISTERED × N"/]:::run
        A12e(["■ 201 {new job_id, RUNNING}"]):::stop

        %% 삭제
        A13["DELETE /jobs/{id}"]
        A13d{"Job RUNNING 또는 STANDBY?"}:::dec
        A13x(["⛔ 404 · 409 지울 수 없다"]):::err
        A13db[("orc_job · orc_run · orc_run_edge<br/>· orc_job_connection DELETE")]:::db
        A13e(["■ 204"]):::stop
        R1_H20>"→ Ⓒ _pass"]:::ref
        R2_H10>"→ Ⓑ open_next"]:::ref
        R3_H40>"→ Ⓓ _settle"]:::ref
        R4_H1>"성공으로 닫힘<br/>→ Ⓐ close_run"]:::ref
        R5_H40>"→ Ⓓ _settle"]:::ref
        R6_H40>"→ Ⓓ _settle"]:::ref
        R7_H40>"→ Ⓓ _settle<br/>열린 run 0 → DONE"]:::ref
        R8_H10>"→ Ⓑ open_next"]:::ref
    end

    U0 --> U1 --> U2
    U2 -- "등록" --> A1 --> A1d
    A1d -- 아니오 --> A1x
    A1d -- 예 --> A1j --> A1db --> A1r --> A1e
    U2 -- "시작" --> A2 --> A2d
    A2d -- 아니오 --> A2x
    A2d -- 예 --> A2j --> A2e
    U2 -- "범위 재수행" --> A3 --> A3d1
    A3d1 -- 아니오 --> A3x1
    A3d1 -- 예 --> A3d2
    A3d2 -- "없음 · DRAFT · RUNNING · STANDBY" --> A3x2
    A3d2 -- "DONE · FAILED" --> A3d3
    A3d3 -- 없음 --> A3x3
    A3d3 -- 있음 --> A3d4
    A3d4 -- "빠진 문서 있음" --> A3x4
    A3d4 -- "전부 있음 / pass 칸 없음" --> A3d5
    A3d5 -- 예 --> A3x5
    A3d5 -- 아니오 --> A3j --> A3db --> A3d6
    A3d6 -- "예 (수집 run 마다)" --> A3t
    A3t -- 아니오 --> A3r --> A3s
    A3t -- 예 --> R1_H20 --> A3s
    A3d6 -- 아니오 --> A3p
    A3p -.-> R2_H10
    A3p --> A3s
    A3s -.-> R3_H40
    A3s --> A3e
    U2 -- "standby 켜기/끄기" --> A4 --> A4d0
    A4d0 -- 아니오 --> A4x0
    A4d0 -- 예 --> A4d1
    A4d1 -- "off" --> A4off --> A4offe
    A4d1 -- "on" --> A4d2
    A4d2 -- "pass" --> A4d3
    A4d3 -- 예 --> A4x3
    A4d3 -- 아니오 --> A4onp --> A4rp
    A4rp -.-> R4_H1
    A4rp --> A4e
    A4d2 -- "hold" --> A4onh --> A4rh
    A4rh -.-> R5_H40
    A4rh --> A4e
    U2 -- "검수 승인" --> A5 --> A5d
    A5d -- 없음 --> A5x
    A5d -- 있음 --> A5r --> A5j --> A5e
    U2 -- "검수 반려" --> A6 --> A6d
    A6d -- 없음 --> A6x
    A6d -- 있음 --> A6r
    A6r -.-> R6_H40
    A6r --> A6e
    U2 -- "취소" --> A7 --> A7d
    A7d -- 아니오 --> A7x
    A7d -- 예 --> A7r
    A7r -.-> R7_H40
    A7r --> A7e
    U2 -- "보류" --> A8 --> A8d
    A8d -- 아니오 --> A8x
    A8d -- 예 --> A8db --> A8e
    U2 -- "보류 해제" --> A9 --> A9db --> A9e
    U2 -- "단계 재실행" --> A10 --> A10d
    A10d -- 예 --> A10x
    A10d -- 아니오 --> A10m
    A10m -.-> R8_H10
    A10m --> A10r --> A10d2
    A10d2 -- 예 --> A10j --> A10e
    A10d2 -- 아니오 --> A10e
    U2 -- "재발행" --> A11 --> A11d
    A11d -- 아니오 --> A11x
    A11d -- 예 --> A11r --> A11j --> A11e
    U2 -- "새 버전으로 다시" --> A12 --> A12d
    A12d -- 아니오 --> A12x
    A12d -- 예 --> A12j --> A12r --> A12e
    U2 -- "삭제" --> A13 --> A13d
    A13d -- 예 --> A13x
    A13d -- 아니오 --> A13db --> A13e

    %% ════════════════ ② Dagster 센서와 전송 ════════════════
    subgraph L2["② Dagster — 센서가 «보낼 것이 있을 때만» 런을 띄우고, op 가 컴포넌트로 보낸다 (보내는 자리는 여기 하나)"]
        direction TB
        D1{"이 잡의 Dagster 런이 이미<br/>QUEUED · NOT_STARTED?"}:::dec
        D1s(["■ SkipReason — 런을 쌓지 않음"]):::stop
        D2{"어느 센서?"}:::dec

        D3{"has_jobs_to_start()<br/>RUNNING 인데 REGISTERED 남은 Job<br/>또는 run 0건 Job?"}:::dec
        D3r[["Dagster 런 activate_jobs<br/>QUEUED ➜ STARTED"]]:::dg
        D4r[/"RUN  REGISTERED ➜ REQUESTED<br/>activate — Job 마다 한 트랜잭션"/]:::run
        D4p[/"RUN(governance/policy_snapshot)  ∅ ➜ REQUESTED<br/>Job 당 1건 — 판(gov.json) 고정"/]:::run
        D5{"run 0건인 RUNNING Job?"}:::dec
        D5j{{"JOB  RUNNING ➜ FAILED<br/>OR-103 대상 파일 없음"}}:::job

        D6{"has_work(component, module)"}:::dec
        D6r[["Dagster 런 dispatch_{component}_{module}<br/>QUEUED ➜ STARTED"]]:::dg
        D8{"GET /health"}:::dec
        D9{"Ⓕ abandon_unsent<br/>DISPATCH_TIMEOUT(120분) 넘게<br/>못 나간 REQUESTED 가 있나?"}:::dec
        D9r[/"RUN  REQUESTED ➜ FAILED 확정<br/>N분 동안 전송 못 함 (permanent)"/]:::run
        D10[("claim(): 한도만큼 선점 — 즉시 COMMIT<br/>requested_at = now() · dispatch_engine_run_id<br/>우선순위 → Job 별 라운드로빈<br/>대상: REQUESTED ∧ 미선점/선점 30분 지남<br/>∧ not_before 지남 ∧ 보류 없음")]:::db
        D11{"run 마다 — 선점 뒤 보류됨?<br/>이미 REQUESTED 아님(검수대기·패스)?<br/>앞 건이 429?"}:::dec
        D12[("release(): 선점만 해제<br/>429 면 not_before = Retry-After<br/>시도로 안 셈 — RUN REQUESTED 그대로")]:::db
        D13{"의미 분석(needs_policy)?"}:::dec
        D14{"판 스냅샷 run 상태?"}:::dec
        D14o[/"RUN(policy_snapshot)  ∅ ➜ REQUESTED<br/>배포 전 시작된 Job — 지금 연다"/]:::run
        D14c[("S3 서버 쪽 복사 gov.json → 이 run 폴더<br/>orc_run_edge 판 → 분석")]:::db
        D15["POST [/v1]/{module}/execute<br/>{input_uri, output_uri, callback_url?a=&t=, parameters}<br/>/v1 이 404 면 /{module} 로 한 번 더"]
        D16{"응답?"}:::dec
        D16r[/"RUN  REQUESTED ➜ RUNNING<br/>requested_at = now() — 실행 타임아웃 기점"/]:::run
        DOK[["Dagster 런  STARTED ➜ SUCCESS"]]:::dg
        DFAIL[["Dagster 런  STARTED ➜ FAILURE<br/>반영 중 DB 예외 — 그 run 트랜잭션만 롤백<br/>선점은 30분 뒤 다시 집힘"]]:::dg
        DE(["■ 런 끝 — 다음 틱"]):::stop
        R9_H1>"실패 확정<br/>→ Ⓐ close_run"]:::ref
        R10_H50>"400·401·403·404·409·422<br/>200 · accepted:false<br/>→ Ⓔ fail (permanent)"]:::ref
        R11_H50>"5xx<br/>→ Ⓔ fail"]:::ref
    end

    D0 --> D1
    D1 -- 예 --> D1s
    D1 -- 아니오 --> D2
    D2 -- "activate_jobs_sensor" --> D3
    D3 -- 없음 --> D1s
    D3 -- 있음 --> D3r --> D4r --> D4p --> D5
    D5 -- 예 --> D5j --> DOK
    D5 -- 아니오 --> DOK
    D2 -- "dispatch_* 센서 7개<br/>connector · extractor · semantic · relation<br/>· policy_snapshot · bundling · publishing" --> D6
    D6 -- "카탈로그 없음<br/>· in-flight 한도 · 집을 것 없음" --> D1s
    D6 -- 있음 --> D6r --> D8
    D8 -- "연결 실패 · 200 아님" --> D9
    D8 -- "200 인데 이 모듈을 안 엶" --> D9
    D9 -- 있음 --> D9r
    D9r -.-> R9_H1
    D9r --> DOK
    D9 -- 없음 --> DOK
    D8 -- "200" --> D10 --> D11
    D11 -- 예 --> D12 --> DOK
    D11 -- 아니오 --> D13
    D13 -- 예 --> D14
    D14 -- "없음" --> D14o --> D12
    D14 -- "아직 열림" --> D12
    D14 -- "COMPLETED" --> D14c --> D15
    D14 -- "FAILED · ABORTED → 판 없이" --> D15
    D13 -- 아니오 --> D15 --> D16
    D16 -- "202 accepted:true" --> D16r --> DOK
    D16 -- "429 바쁨 → 배치 나머지도 멈춤" --> D12
    D16 -- "503 · 연결 끊김" --> D12
    D16 -.-> R10_H50
    D16 -.-> R11_H50
    D16 -.->|"반영 중 예외"| DFAIL
    DOK --> DE
    DFAIL --> DE

    %% ════════════════ ③ 컴포넌트 ════════════════
    subgraph L3["③ 백엔드 컴포넌트 — handler 는 기다리지 않는다 (HTTP 연결은 202 에서 끊김)"]
        direction TB
        C1["컴포넌트 처리 1분 ~ 1시간<br/>output_uri 밑에 산출물을 쓴다"]:::ext
        C2{"끝났나?"}:::dec
        C3["콜백이 오지 않음<br/>컨테이너 죽음 · 유실"]:::ext
        R12_W0>"시간이 지나면<br/>→ ⑤ 스윕이 회수"]:::ref
    end
    D16r -.->|"처리 시작"| C1
    C1 --> C2
    C2 -- "COMPLETED / FAILED 콜백" --> K0
    C2 -- "응답 없음" --> C3
    C3 -.-> R12_W0

    %% ════════════════ ④ 콜백 ════════════════
    subgraph L4["④ 콜백 — POST /callback/{run_id}?a={attempt}&t={token} — 전이 + 다음 run 생성이 한 트랜잭션"]
        direction TB
        K1{"토큰 = HMAC(run_id, secret, a)?<br/>run 이 있나?"}:::dec
        K1x(["⛔ 404 모르는 run — 재시도 금지"]):::err
        K2{"status ∈ COMPLETED · FAILED?<br/>output_uri 가 s3:// 이고 우리가 준 run 폴더 밑?<br/>COMPLETED 인데 output_uri 없음?"}:::dec
        K2x(["⛔ 422 고쳐서 다시"]):::err
        K3{"성공 · 두 번째 이후 시도<br/>(덮어쓰기) · S3 설정됨?"}:::dec
        K3db[("S3 정리 — 그 run 폴더에서<br/>이번 시도 전송 시각 − 1분 이전 객체 삭제<br/>gov.json 은 남김")]:::db
        K3x(["⛔ 503 정리 실패 — 컴포넌트가 다시 보냄"]):::err
        K4["settle(run_id, a)<br/>그 시도가 열려 있을 때만 FOR UPDATE"]
        K5{"결과?"}:::dec
        K6{"취소(ABORTED)된 시도의<br/>늦은 콜백인가?"}:::dec
        K6db[("aborted_at 해제 → 좀비 셈 끝<br/>S3: 취소 뒤에 쓰인 객체 삭제")]:::db
        K6e(["■ 200 outcome=already — 결과 버림"]):::stop
        K7[/"RUN  RUNNING(또는 REQUESTED) ➜ COMPLETED<br/>output_uri · component_version 기록"/]:::run
        K8(["■ 200 ok — COMMIT"]):::stop
        R13_H1>"성공<br/>→ Ⓐ close_run"]:::ref
        R14_H50>"FAILED<br/>→ Ⓔ fail"]:::ref
    end
    K0 --> K1
    K1 -- 아니오 --> K1x
    K1 -- 예 --> K2
    K2 -- 틀림 --> K2x
    K2 -- 맞음 --> K3
    K3 -- 예 --> K3db
    K3db -- 실패 --> K3x
    K3db -- 성공 --> K4
    K3 -- 아니오 --> K4
    K4 --> K5
    K5 -- "already<br/>중복 · 옛 시도 · 취소됨" --> K6
    K6 -- 예 --> K6db --> K6e
    K6 -- 아니오 --> K6e
    K5 -- "COMPLETED" --> K7
    K7 -.-> R13_H1
    K7 --> K8
    K5 -.-> R14_H50
    K5 -- "FAILED" --> K8

    %% ════════════════ ⑤ 스윕 ════════════════
    subgraph L5["⑤ 스윕 — 콜백 유실을 되돌리는 유일한 장치 (기본 STOPPED)"]
        direction TB
        W1[["Dagster 런 sweep_runs<br/>QUEUED ➜ STARTED"]]:::dg
        W2{"RUNNING 인데 requested_at 이<br/>모듈별 EXECUTE_TIMEOUT 을 넘었나?"}:::dec
        W4[["Dagster 런  ➜ SUCCESS"]]:::dg
        WE(["■ 런 끝"]):::stop
        R15_H50>"N분 동안 콜백 없음<br/>→ Ⓔ fail"]:::ref
    end
    W0 --> W1 --> W2
    W2 -.->|"예"| R15_H50
    W2 --> W4 --> WE

    %% ════════════════ ⑥ 공통 처리 ════════════════
    subgraph L6["⑥ 공통 처리 — 점선으로 불리고 호출자에게 돌아간다. 커밋은 호출자가 한다"]
        direction TB
        H50["Ⓔ fail(run, 이 시도) — 진짜 고장만<br/>4xx · 5xx · 실패 콜백 · 타임아웃 · 미전송"]
        H51[/"RUN  REQUESTED / RUNNING ➜ FAILED<br/>사유는 그 시도 행에 남는다"/]:::run
        H52{"permanent 이거나<br/>attempt_seq ≥ retry_limit(MAX_ATTEMPT)?"}:::dec
        H53[/"RUN  ∅ ➜ REQUESTED (같은 run_id · attempt + 1)<br/>not_before = min(최대, 기본 × 2^(n−1)) × 지터<br/>입력 간선 복사 — 이 행이 곧 재제출 대기열"/]:::run
        H54(["↩ 미확정 — Job 은 그대로"]):::stop

        H1["Ⓐ close_run(run, 성공 | 실패)<br/>run 이 끝나는 모든 경로가 지난다"]
        H2{"성공?"}:::dec
        H3{"범위 재수행 중이고<br/>이 칸 = to? (ends_range)"}:::dec
        H4{"뒤쪽 첫 n-file 배리어가 있고<br/>to 를 넘지 않나?"}:::dec
        H5["_settle() 호출"]

        H10["Ⓑ open_next(run)"]
        H11{"다음 단계?"}:::dec
        H12(["↩ 파이프라인 끝 — 발행 · 판 스냅샷"]):::stop

        H30["_open_barrier(job, stage)<br/>앞 단계 advisory lock — 형제 콜백 직렬화"]
        H31{"배리어 앞 «모든» 단계에 열린 run?<br/>REGISTERED · REQUESTED · RUNNING · STANDBY"}:::dec
        H32(["↩ 대기 — 마지막에 끝나는 run 이 연다"]):::stop
        H33{"앞 단계 COMPLETED run ≥ 1?"}:::dec
        H34{{"JOB  RUNNING ➜ FAILED<br/>앞 단계가 전부 실패"}}:::job
        H35{"발행 단계인데 목적지 사본 없음?"}:::dec
        H36{{"JOB  RUNNING ➜ FAILED<br/>OR-203 목적지 없음"}}:::job

        H13["_open(stage, input_uri, parents)<br/>run_id = UUIDv5(job, module, connection, input_uri)<br/>1-file: input = 앞 run output_uri · doc_id 승계<br/>n-file: input = 컴포넌트 폴더 · Job 폴더 · 번들 파일"]
        H14{"이 칸이 Job 의 standby_stages 에?"}:::dec
        H20["Ⓒ _pass() — 컴포넌트를 부르지 않는다"]
        H21{"이미 열린 시도 또는<br/>이번 재수행에서 이미 넣음?"}:::dec
        H22{"그 문서의 이 단계<br/>최신 성공 결과?"}:::dec
        H23[/"RUN  ∅ ➜ COMPLETED (새 시도)<br/>output_uri = 채택한 결과<br/>status_msg = PASSED ← 원 시도"/]:::run
        H24[/"RUN  ∅ ➜ FAILED<br/>패스할 결과 없음"/]:::run
        H15{"범위 재수행 중이고 기존 시도가<br/>rerun_started_at 전에 끝난 «지난 결과»?"}:::dec
        H16[/"RUN  끝난 시도 ➜ 새 시도 REQUESTED · hold 칸이면 STANDBY<br/>같은 run_id · attempt + 1 = 덮어쓰기<br/>판 스냅샷은 다시 열지 않음"/]:::run
        H17[/"RUN  ∅ ➜ REQUESTED · hold 칸이면 STANDBY<br/>INSERT … ON CONFLICT DO NOTHING<br/>형제 콜백의 중복은 접힘"/]:::run
        H18[("orc_run_edge INSERT 부모 → 자식<br/>계보 · documents 재료")]:::db
        H19(["↩ 호출자에게"]):::stop

        H40["Ⓓ _settle() → settle_job()<br/>Job 을 닫는 유일한 자리"]
        H41{"열린 run 0건?<br/>REGISTERED · REQUESTED · RUNNING · STANDBY"}:::dec
        H42{{"JOB  RUNNING / STANDBY ➜ DONE"}}:::job
        H43{"Job RUNNING 이고<br/>열린 run 이 전부 STANDBY?"}:::dec
        H44{{"JOB  RUNNING ➜ STANDBY<br/>검수 대기 — 지울 수 없음"}}:::job
        H45(["↩ Job 상태 그대로"]):::stop
        HE1(["■ 끝 — Job DONE<br/>범위 재수행 · 재실행 · 재발행으로 다시 RUNNING 가능"]):::stop
        HE2(["⏸ 사람 차례 — 승인 · 반려 · 취소를 기다림"]):::stop
        HE3(["■ 끝 — Job FAILED<br/>범위 재수행 · 단계 재실행으로 다시 RUNNING 가능"]):::stop
        R17_D0>"REQUESTED 면<br/>→ ② 다음 센서 틱"]:::ref
        R18_D0>"REQUESTED 면<br/>→ ② 다음 센서 틱"]:::ref
        R19_D0>"not_before 지나면<br/>→ ② 다음 센서 틱"]:::ref
        R20_U0>"→ ① 승인 · 반려 · 취소"]:::ref
    end

    H50 --> H51 --> H52
    H52 -- 아니오 --> H53 --> H54
    H52 -- "예 — 확정" --> H1

    H1 --> H2
    H2 -- 성공 --> H3
    H3 -- "예 — 여기서 멈춤" --> H5
    H3 -- 아니오 --> H10
    H2 -- 실패 --> H4
    H4 -- 예 --> H30
    H4 -- 아니오 --> H5
    H5 --> H40

    H10 --> H11
    H11 -- 없음 --> H12
    H11 -- "1-file" --> H13
    H11 -- "n-file (배리어)" --> H30
    H12 --> H5

    H30 --> H31
    H31 -- 남음 --> H32 --> H5
    H31 -- "없음" --> H33
    H33 -- 아니오 --> H34 --> HE3
    H33 -- 예 --> H35
    H35 -- 예 --> H36 --> HE3
    H35 -- 아니오 --> H13

    H13 --> H14
    H14 -- "pass 칸<br/>ingest · extract · semantic" --> H20 --> H21
    H21 -- 예 --> H19
    H21 -- 아니오 --> H22
    H22 -- 있음 --> H23 --> H18
    H23 -.->|"close_run 성공 — 다음 칸으로 곧바로"| H1
    H22 -- 없음 --> H24 --> H18
    H24 -.->|"close_run 실패"| H1
    H14 -- "hold 칸 relation · package<br/>또는 standby 아님" --> H15
    H15 -- 예 --> H16 --> H18
    H15 -- 아니오 --> H17 --> H18
    H18 --> H19
    H19 --> H5

    H40 --> H41
    H41 -- 예 --> H42 --> HE1
    H41 -- 아니오 --> H43
    H43 -- 예 --> H44 --> HE2
    H43 -- 아니오 --> H45

    H17 -.-> R17_D0
    H16 -.-> R18_D0
    H53 -.-> R19_D0
    HE2 -.-> R20_U0

    %% 레인을 위에서 아래로 쌓는다 (보이지 않는 연결)
    L1 ~~~ D0
    L2 ~~~ L3
    L3 ~~~ K0
    L4 ~~~ W0
    L5 ~~~ L6
```

> 순서도가 크다 — 레인 ①~⑥ 이 위에서 아래로 계단처럼 이어지고, 각 레인은 위→아래로 읽는다. 뷰어의 확대 · 이동으로 본다. 레인 ⑥ 은 함수 하나가 여러 곳에서 불리므로
> 한 번만 그리고 연결자(Ⓐ~Ⓕ)로 잇는다 — `close_run → open_next → _open → (pass 면) close_run …` 처럼 **pass 칸이
> 이어지면 컴포넌트를 부르지 않고 한 트랜잭션 안에서 다음 칸까지 연쇄**된다.
