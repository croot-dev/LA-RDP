# ARDP 아키텍처 — 전체 그림

> **이 문서는 «지금»을 그린다.** 결정의 이유는 [`adr/`](adr/), 컴포넌트별 상세는
> [`guide/`](guide/)(개발 전)와 [`components/`](components/)(개발 후)에 있다.
>
> **범례** — 실선은 실제로 도는 것, **점선은 아직 없는 것**이다.
> 「있다」와 「있어야 한다」를 같은 선으로 그리면 그림이 거짓말을 한다.

---

## 1. 컴포넌트 지도

```mermaid
flowchart TB
    subgraph BROWSER["브라우저"]
        PORTAL["portal :3000<br/>Next.js · 화면만<br/>BFF 없음"]
    end

    subgraph GATE["유일한 문"]
        API["ardp-app-api :8000<br/>리버스 프록시 · 게이트웨이<br/>인증 · 라우팅표 · CORS · 트레이스 뿌리"]
    end

    subgraph OURS["우리 컴포넌트"]
        CONN["ardp-connector :8100<br/>바깥과 파일을 주고받는다<br/>inbound + outbound"]
        GOV["ardp-governance :8103<br/>판정 + 근거 + policy_version"]
        PACK["ardp-packager :8104<br/>팩 봉인"]
        ORCH["ardp-app-orchestrator :3070<br/>순서 · 트리거 · 상태 기계"]
    end

    subgraph VENDOR["외주 컨테이너"]
        EXT["ardp-extractor :8101<br/>파싱 · 청크 · 임베딩"]
        DA["ardp-domainAgent :8102<br/>의미 · 관계"]
    end

    subgraph STATE["상태 있는 것 — 개발서버에 이미 떠 있다"]
        PG[("PostgreSQL<br/>ardp · dagster")]
        S3[("SeaweedFS S3<br/>버킷 ardp")]
    end

    CORE{{"ardp-core<br/>doctor·demo 뼈대 · 로깅 형식 (203줄)<br/>계약은 여기 없다"}}

    PORTAL -- "fetch · 아는 주소는 이것 하나" --> API

    API -- httpx --> CONN
    API -. "아직 중계 없음" .-> GOV
    API -. "아직 중계 없음" .-> PACK
    API -. "Job 지시서 · 아직 없음" .-> ORCH

    ORCH -- "제출 · 폴링" --> CONN
    ORCH -. "컨테이너 아직 없음" .-> EXT
    ORCH -. "컨테이너 아직 없음" .-> DA
    ORCH -. "서비스 전환 전" .-> PACK

    ORCH --- PG
    CONN --- PG
    CONN --- S3
    PACK --- S3
    EXT -.-> S3
    DA -.-> S3

    CORE -.->|import| API
    CORE -.->|import| CONN
    CORE -.->|import| GOV
    CORE -.->|import| PACK
    CORE -.->|import| ORCH

    classDef vendor stroke-dasharray:5 5
    classDef missing stroke-dasharray:5 5,opacity:0.6
    class EXT,DA vendor
```

**세 가지가 이 그림의 전부다.**

1. **화면이 아는 주소는 `ardp-app-api` 하나**다. 컴포넌트가 늘어도 안 는다.
2. **오케스트레이터는 `ardp-app-api` 를 지나지 않는다.** 실행 경로와 화면 경로는 다르다.
3. **`ardp-core` 는 호출되지 않는다.** 화살표가 점선인 이유 — 부르는 관계가 아니라
   **import 하는 관계**다. 그래서 이것만 바꾸면 여섯이 전부 재배포된다.

---

## 2. 거버넌스의 방향 — 판정은 «조건»이지 «단계»가 아니다

```mermaid
flowchart LR
    CONN["ardp-connector"]
    EXT["ardp-extractor"]
    DA["ardp-domainAgent"]
    PACK["ardp-packager"]
    GOV["ardp-governance :8103<br/>정책 번들 · policy_version"]
    UI["화면"]
    API["ardp-app-api"]

    CONN -- "일하기 «전» 판정 요청" --> GOV
    EXT  -- "판정 요청" --> GOV
    PACK -- "판정 요청" --> GOV
    DA   -- "판정 요청" --> GOV

    DA -- "신규 «후보» 규칙 생성" --> GOV
    UI -- "승인 · 반려" --> API
    API -- "중계" --> GOV

    GOV -- "Decision + reason + policy_version" --> CONN
```

| | |
|---|---|
| **넷이 판정을 «받는다»** | connector · extractor · domainAgent · packager |
| **규칙을 «제안»하는 것은 domainAgent 하나** | 직접 바꾸지 않는다 — 후보를 만든다 |
| **승인은 사람이 한다** | 화면 → `ardp-app-api` → governance |

> **컨베이어에 `GOVERNED` 상태를 끼우지 않는다.** 판정은 일이 아니라 **일의 조건**이다.
> 단계로 만들면 「판정만 통과하고 아무 일도 안 한」 파일이 생긴다.
>
> **거버넌스가 안 뜨면 멈춘다.** 판정 없이 통과한 데이터는 판정받은 적 없는 데이터다.
> 이것이 대전제(독립 가동)에 **의도적으로 양보하는 유일한 지점**이다.

---

## 3. 상태 기계 — 전이는 DB `status` 로만 이어진다

```mermaid
stateDiagram-v2
    [*] --> DISCOVERED : discover<br/>job_file → pipeline_file

    DISCOVERED --> INGESTED : ingest<br/>connector 가 원본을 raw/ 에
    INGESTED --> EXTRACT_SUBMITTED : extract_submit<br/>POST /jobs
    EXTRACT_SUBMITTED --> EXTRACTED : extract_poll<br/>POST /jobs/status
    EXTRACTED --> ANALYZE_SUBMITTED : analyze_submit
    ANALYZE_SUBMITTED --> ANALYZED : analyze_poll

    ANALYZED --> DELIVERED : job_finalize<br/>«Job 전체»가 끝나야 한다

    DISCOVERED --> FAILED : 재시도 한계 초과
    INGESTED --> FAILED
    EXTRACT_SUBMITTED --> FAILED
    EXTRACTED --> FAILED
    ANALYZE_SUBMITTED --> FAILED

    DELIVERED --> [*]
    FAILED --> [*]

    note right of ANALYZED
        여기가 컨베이어의 끝이다.
        「끝났다」가 아니라
        「Job 의 나머지 파일을 기다린다」
    end note

    note right of EXTRACT_SUBMITTED
        429 · 연결 거부 · 타임아웃은
        «실패가 아니다» — 선점만 놓고
        attempt_count 를 올리지 않는다
    end note
```

**단계가 다음 단계에 값을 넘기지 않는다.** 행 하나의 `status` 가 바뀌는 것이 곧 전이다.
그래서 봉투(handoff)가 필요 없다.

| 장치 | 왜 |
|---|---|
| `FOR UPDATE SKIP LOCKED` + **즉시 커밋** | 잠금을 처리 내내 쥐면 490번째에서 죽었을 때 앞의 489건이 롤백된다 |
| `stale_claim_minutes`(설정 키) 만료 회수 | 죽은 런이 물고 있던 작업을 **별도 청소 작업 없이** 되찾는다 |
| 콜백·폴링이 **둘 다** 전이 | 같은 조건부 UPDATE(`WHERE status = 제출상태`)를 거치므로 먼저 반영되는 쪽만 이긴다. **별도 잠금을 만들지 않는다** |
| in-flight 예산 | `*_SUBMITTED` 행 수가 곧 「컴포넌트가 물고 있는 작업 수」 |

---

## 4. 제출과 폴링 — 왜 나뉘는가

```mermaid
sequenceDiagram
    participant O as ardp-app-orchestrator
    participant DB as pipeline_file
    participant C as 컴포넌트<br/>(extractor 등)
    participant S as 오브젝트 스토리지

    Note over O,DB: 제출 — 건당
    O->>DB: claim (SKIP LOCKED) + «즉시 커밋»
    O->>C: POST /jobs {job_id, file_id, input_uri, output_uri}
    C-->>O: {job_id: "ext-99182"}  ← 작업번호만
    O->>DB: status = EXTRACT_SUBMITTED, job_ref 저장

    Note over C,S: 실제 처리 — 1분 ~ 1시간
    C->>S: 산출물을 output_uri 에 쓴다

    Note over O,DB: 폴링 — 벌크 (최대 500)
    O->>C: POST /jobs/status {job_ids: [...]}
    C-->>O: [{job_id, state, output_uri, component_version}]
    O->>DB: status = EXTRACTED, attempt_count = 0
```

**제출이 완료를 기다리지 않는 이유** — 처리가 1분~1시간이고 예측 불가라, 붙잡고 있으면
런이 실행 슬롯을 그만큼 점유한다.

**조회가 벌크인 이유** — 10만 건을 2분 주기로 «건당» 물으면 초당 800 요청이다.

**`output_uri` 를 우리가 정해 넘기는 이유** — 중복 제출이 생겨도 같은 자리에 같은 결과가
쓰인다. 그래서 컴포넌트에 멱등키를 요구하지 않는다.

---

## 5. 소유 — 「누가 쓰는가」보다 「누가 소유하는가」

```mermaid
flowchart LR
    subgraph C["ardp-connector"]
        T1["connection<br/>(+ direction)"]
        T2["scan"]
        T3["spec"]
        T4["spec_file"]
    end

    subgraph O["ardp-app-orchestrator"]
        T5["job"]
        T6["job_file"]
        T7["pipeline_file"]
        T8["pipeline_file_event<br/>«리니지의 정본»"]
    end

    subgraph G["ardp-governance"]
        T9["정책 번들"]
    end

    O -. "읽기만" .-> T1
```

**DDL 정본은 컴포넌트 안**(`backend/ardp-<이름>/schema/`)이다.
컴포넌트를 교체하면 스키마 변경이 **같이** 와야 하기 때문이다.
`infra/compose/postgres/init/` 는 로컬 콜드스타트에서 그것을 «부르는» 얇은 진입점일 뿐이다 —
거기에만 두면 **데이터 디렉터리가 비어 있을 때만** 돌아서 운영에는 영원히 안 간다.

### 스토리지 경로

```
s3://ardp/job/{job_id}/raw/{file_id}/{원본파일명}       ← connector 가 쓴다
s3://ardp/job/{job_id}/extract/{file_id}/{원본파일명}   ← extractor
s3://ardp/job/{job_id}/analyze/{file_id}/{원본파일명}   ← domainAgent
s3://ardp/job/{job_id}/bundle.tar.gz                    ← packager
```

**`job_id`/`file_id` 로 폴더링하는 것이 재시도 안전성의 전부다.**
(파일이 단위가 아닌 컴포넌트는 `{run_id}` 를 폴더로 쓴다 — ADR 0012 §1. 축은 `file_id` 그대로다.) 내용 해시를 계산하지 않으므로
「같은 파일이면 같은 자리」를 보장하는 것은 이 경로 규칙뿐이다.
**잃는 것 — 파일 변조·손상을 감지할 수단이 없다.**

---

## 6. connection 은 방향을 갖는다

```mermaid
flowchart LR
    SRC[("원천<br/>FTP · NAS · S3 · DB")]
    DST[("목적지")]
    CONN["ardp-connector"]
    S3[("s3://ardp/job/…")]
    PACK["ardp-packager"]

    SRC -- "direction: inbound<br/>read()" --> CONN
    CONN -- "raw/" --> S3
    S3 -- "bundle.tar.gz" --> CONN
    CONN -- "direction: outbound<br/>write()" --> DST
    PACK -- "번들을 놓는다" --> S3
```

**source 와 destination 은 같은 것이다.** FTP 에서 받는 것과 FTP 로 보내는 것은
같은 드라이버의 두 방향이고, 접속 정보·인증·실패 처리가 전부 같다. 다른 것은 화살표뿐이다.

그래서 **배포도 connector 가 한다** — packager 는 번들을 스토리지에 놓는 데서 끝난다.
connection 을 소유하지 않은 컴포넌트가 거기 쓰려면 형제 DB 공유나 import 가 필요하고,
둘 다 대전제 위반이다.

---

## 7. 교체 — 무엇이 무중단이고 무엇이 아닌가

```mermaid
flowchart TB
    subgraph OK["무중단 교체 가능"]
        A1["ardp-connector"]
        A2["ardp-extractor"]
        A3["ardp-domainAgent"]
        A4["ardp-governance"]
        A5["ardp-packager"]
        A6["ardp-app-orchestrator"]
    end

    subgraph CAREFUL["단일 장애점 — 여러 벌로 떠야 한다"]
        B1["ardp-app-api<br/>replicaCount ≥ 2"]
        B2["portal<br/>replicaCount ≥ 2"]
    end

    subgraph NEVER["무중단이 «불가능»한 자리"]
        C1["ardp-core<br/>바뀌면 여섯이 전부 재배포"]
    end

    C1 -- "그래서 앞뒤 호환으로만 바꾼다" --> OK
```

| 층 | 지킬 것 |
|---|---|
| **컴포넌트** | 무상태 · **발급한 작업번호가 재시작을 견딘다** · SIGTERM 에 진행 중 응답은 끝낸다 · 같은 `output_uri` 에 두 번 써도 안전 |
| **`ardp-core`** | 필드 추가는 optional + 기본값 · 삭제·의미변경 금지 · **모르는 enum 값에 죽지 않는다** |
| **오케스트레이터** | 진행 상태는 DB 에 · 선점은 만료로 회수 · **연결 거부는 `attempt_count` 를 올리지 않는다** · 성공하면 리셋 |
| **`ardp-app-api`** | 무상태 · `replicaCount ≥ 2` · 뒤가 죽어도 502 만 내고 자기는 안 죽는다 |
| **배포** | `readiness` ≠ `liveness` · `maxUnavailable: 0` · PDB · `terminationGracePeriod` |

> **「down 된다」는 두 가지다.** 화면이 안 뜨는 것은 즉시 알지만,
> **처리 중이던 파일이 조용히 `FAILED` 로 죽는 것은 아무도 모른다.**
> 컴포넌트 교체는 첫째를 거의 안 건드리고 **둘째를 정확히 파괴한다.**

---

## 8. 지금 «없는» 것 — 그림과 현실의 차이

위 그림의 점선이 여기 대응한다. 상세는 각 컴포넌트의 `result.md` 「어긋남」 절.

| 무엇 | 상태 | 어디 |
|---|---|---|
| `ardp-extractor` · `ardp-domainAgent` 컨테이너 | 계약만 있다. 외주 합의 전 | 컴포넌트 폴더 아직 없다 |
| `ardp-governance` · `ardp-packager` 서비스 표면 | 라이브러리다. 프로세스로 못 뜬다 | 컴포넌트 폴더 아직 없다 |
| 새 상태 기계의 Dagster 배선 | 부품은 섰고 배선이 없다 | 컴포넌트 폴더 아직 없다 |
| `contracts/interface.md` 의 컴포넌트별 절 | connector 만 채워졌다. 나머지 넷은 **미정** | [interface.md](../contracts/interface.md) |
| `ardp-app-api` 의 응답 모델 | 없다. **어느 층도 런타임 검증을 안 한다** | [app-api](components/ardp-app-api/result.md) |
| `deploy/chart/` | **존재하지 않는다.** 무중단 설정이 놓일 자리가 없다 | [app-api A-4](components/ardp-app-api/result.md) |
| `.env.example` 의 컴포넌트 주소 | 옛 어휘(`PARSER`·`CHUNKER`·`EMBEDDER`·`ANALYZER`)로 남아 있다. 지도는 `ARDP_EXTRACTOR_URL` 등을 쓴다 | — |
| 규칙 10 집행 테스트 | 9개 중 1개만 존재 | [ADR 0011](adr/0011-replaceable-without-downtime.md) |

---

## 9. 더 읽을 것

| 어디 | 무엇 |
|---|---|
| [`../CLAUDE.md`](../CLAUDE.md) | 횡단 규칙 10개와 그것을 집행하는 테스트 |
| [`adr/`](adr/) | 왜 그렇게 정했는가 |
| [`guide/`](guide/) | 컴포넌트별 개발 «전» 가이드 |
| [`components/`](components/) | 컴포넌트별 `plan.md`(계획) · `result.md`(결과 · 어긋남) |
| [`../contracts/interface.md`](../contracts/interface.md) | 인터페이스 명세 — **정본.** 아직 못 정한 절은 「미정」으로 표시된다 |
