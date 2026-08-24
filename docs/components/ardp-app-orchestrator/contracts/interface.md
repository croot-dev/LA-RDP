# ARDP 인터페이스 명세서

- 버전: **0.4** (ADR 0012 §1 개정 · 0013 §4 개정 반영 · `ARDP-CN-001-001` 절 신설)
- 작성일: 2026-08-21 (개정 2026-08-24)
- 상태: **정본.** 어긋나면 이 문서가 옳다 ([ADR 0009 §3 개정](../docs/adr/0009-api-as-gateway.md)).
  아직 못 정한 것은 **「미정」으로 명시**한다 — 빈 칸으로 두면 다음 사람이 「합의된 것」으로 읽는다.

## 개요 및 의미

[`docs/ARDP_화면설계서_20260821.pptx`](../docs/ARDP_화면설계서_20260821.pptx) 의 화면 ID 별
FrontOffice / BackOffice 구획을 근거로 삼는다.

- FrontOffice 가 부르는 것은 **전부 `ardp-app-api` 를 지난다.** 화면은 컴포넌트 주소를 모른다.
- BackOffice(컴포넌트) 의 작업 등록·상태 조회는 **`ardp-app-orchestrator` 가 직접** 부른다.
  `ardp-app-api` 를 지나지 않는다.
- FrontOffice 와 BackOffice 에 **겹치는 기능**은 컴포넌트 안에서 같은 서비스가 처리한다 —
  인바운드가 둘이지 로직이 둘이 아니다 ([ADR 0008 §9](../docs/adr/0008-data-connector.md)).

## 이 문서의 활용 — 문서 체인

```
docs/ARDP_화면설계서_20260821.pptx      화면 ID · FrontOffice/BackOffice 구획
        │
        ▼
contracts/interface.md                  ← 이 문서. FRONT ↔ BACKEND 계약의 정본
        │
        ▼
docs/guide/<컴포넌트>.md                작업지시서(=가이드) — 「무엇을 하라」
        │
        ▼
docs/components/<컴포넌트>/plan.md      작업계획서 — 「어떻게 할 것인가」 (코드 «전»)
        │
        ▼
docs/components/<컴포넌트>/result.md    작업결과서 — 「실제로 어떻게 됐나」 (코드 «후»)
                                        └─ 「어긋남」 절 → 회의 안건 → ADR 수정
```

| 규칙 | 왜 |
|---|---|
| **네 문서를 «작업 ID» 하나로 가로질러 읽을 수 있어야 한다** | 「이 코드가 어느 화면 때문에 있나」에 ID 만 보고 답한다 |
| **delete 는 없다. insert 로 버전을 올린다** | 계획을 지우면 `result.md` 의 「어긋남」 절이 비교할 대상을 잃는다 |
| **`IF-ID` 가 계약의 키다** | `ardp-app-api` 의 중계 표 한 줄이 이 문서 한 줄이다 ([ADR 0009 §2](../docs/adr/0009-api-as-gateway.md)) |
| **`IF-ID` 는 체인 전체에서 «같은 철자»로 유지된다** | 이 문서 → 지시서 → `plan.md` → `result.md`. 한 곳에서만 바꾸면 그 인터페이스의 진행 상황을 추적할 수 없게 된다 (§3 추적표) |

**작업 ID 규칙** — `ARDP-CN-001-001-CONN-01`
= `화면 ID` + `컴포넌트`(CONN·EXTR·DAGT·GVNC·PACK·API·UI) + `순번`.

---

## 0. 이 문서를 누가 읽는가

| 읽는 사람 | 무엇을 위해 |
|---|---|
| 컴포넌트 개발사(외주) | `ardp-app-api` 와 오케스트레이터가 부를 API 를 만들기 위해. **컴포넌트는 형제 모듈을 import 할 수 없다** — 이 문서가 유일한 계약이다 |
| 프론트엔드 | `ardp-app-api` 가 여는 경로와 응답 모양. 타입은 `contracts/openapi.json` 에서 생성한다 |
| 우리 백엔드 | 컴포넌트별 기능 구현. 프론트와의 중계는 `ardp-app-api` 가 한다 |

---

## 1. 인터페이스 전제

**컴포넌트는 각자 독립적으로 가동되고 서로는 오직 HTTP 로만 만난다.**
컴포넌트를 교체한다는 것은 `.env` 의 주소 한 줄을 바꾸는 것이다.

```
브라우저 ──▶ ardp-app-api(:8000) ──▶ 각 컴포넌트
오케스트레이터 ──────────────────▶ 각 컴포넌트   (ardp-app-api 를 지나지 않는다)
```

| 컴포넌트 | 주소 설정 키 | 기본 포트 | 소유 |
|---|---|---|---|
| `ardp-app-orchestrator` | — (프론트가 부르지 않는다) | 3070 | 우리 |
| `ardp-app-api` | `ARDP_APP_API_URL` (브라우저: `NEXT_PUBLIC_ARDP_APP_API_URL`) | 8000 | 우리 |
| `ardp-connector` | `ARDP_CONNECTOR_URL` | 8100 | 우리 |
| `ardp-extractor` | `ARDP_EXTRACTOR_URL` | 8101 | 외주 |
| `ardp-domainAgent` | `ARDP_DOMAIN_AGENT_URL` | 8102 | 외주 |
| `ardp-governance` | `ARDP_GOVERNANCE_URL` | 8103 | 우리 |
| `ardp-packager` | `ARDP_PACKAGER_URL` | 8104 | 우리 |

> 키 이름은 **컴포넌트 이름과 같다** (`ARDP_<이름>_URL`, CLAUDE.md 5장).
> 0.3 판의 `ARDP_API_BASE_URL` 은 그 규칙을 벗어나 있었다 — `ARDP_APP_API_URL` 로 고쳤다.

### 실행 단위 — `job_id × component_id × run_id` ([ADR 0012 §1](../docs/adr/0012-execution-unit-job-file.md))

| 축 | 무엇 | 누가 발급 |
|---|---|---|
| `job_id` | 사용자가 UI 의 LNB → Job 에서 생성한 배포 지시서 | `ardp-app-orchestrator` |
| `component_id` | 어느 컴포넌트의 일인가 — `CONN` · `EXTR` · `DAGT` · `GVNC` · `PACK` | 고정값 |
| `run_id` | 그 컴포넌트의 처리 단위 한 건 | 오케스트레이터 |

`run_level` 은 그 run 이 **무엇을 묶었는지**를 말한다 — `1-file`(connector · extractor) ·
`n-file`(domainAgent · governance · packager) · `block`(domainAgent).
**`run_level` 은 PK 로 쓰지 않는다.** 식별자는 `run_id` 하나다.

`file_id` 는 축이 아니라 **계보의 잎**이다 (`pipeline_file_event`).

---

## 2. 공통 계약 — 헬스 체크와 작업 등록

### 2.1 `GET /health` — **자기 자신만 말한다**

컴포넌트는 자기가 담당하는 애플리케이션의 상태만 답한다. 뒤쪽을 모아 보여주지 않는다 —
모으면 자기 건강이 남의 건강에 묶인다.

| 코드 | 뜻 | 오케스트레이터가 하는 일 |
|---|---|---|
| **200** | 요청을 받을 수 있다 | 작업을 보낸다 |
| **429** | 백프레셔 — 지금은 보내지 마라 | **실패가 아니다.** `attempt_count` 를 올리지 않고 다음 주기에 다시 본다 |
| **503** | 떠 있으나 당장 처리할 수 없다 | **작업을 보내지 않는다.** 다음 주기에 다시 본다. `attempt_count` 를 올리지 않는다 |
| **5xx (503 제외)** | 있는데 깨졌다 | 실패로 센다 |
| **(응답 없음 · 연결 거부 · 타임아웃)** | 안 떠 있다 | **실패가 아니다.** 다음 주기에 다시 낸다 |

> **컴포넌트가 자기 `/health` 로 502 를 내는 일은 없다.** 502 는 뒤가 없을 때
> **`ardp-app-api` 가** 내는 코드다 ([ADR 0009 §4](../docs/adr/0009-api-as-gateway.md)).
> 「컴포넌트가 죽었다」의 관측 결과는 **응답 없음**이지 502 가 아니다.
>
> **429·503·연결 거부에 시한을 두지 않는다.** 0.3 판의 「5분이 지나면 작업 종료」는
> [ADR 0011](../docs/adr/0011-replaceable-without-downtime.md) 의 「429 는 실패가 아니다」를
> 정면으로 뒤집는다 — 잠깐 바빴다는 이유로 작업이 죽는다. 삭제했다.

응답 본문 (모든 컴포넌트 공통):

```json
{ "status": "ok", "component": "ardp-connector", "component_version": "0.4.1" }
```

### 2.2 작업 등록과 폴링 — **제출은 건당, 조회는 벌크**

```
제출  POST /jobs
      { "job_id": "...", "component_id": "CONN", "run_id": "...", "run_level": "1-file",
        "input_uri": "s3://...", "output_uri": "s3://..." }
   →  { "job_ref": "conn-99182", "component_version": "0.4.1" }

조회  POST /jobs/status
      { "job_refs": [ ... 최대 500 ] }
   →  { "runs": [ { "job_ref": "conn-99182", "state": "DONE",
                    "output_uri": "s3://...", "component_version": "0.4.1" } ] }
```

| 규칙 | 왜 |
|---|---|
| **`job_ref` ≠ `job_id`** | `job_id` 는 우리 Job, `job_ref` 는 **컴포넌트가 발급한** 작업번호다. 같게 두면 외주가 우리 번호를 되돌려줘도 계약을 지킨 것이 된다 |
| **조회는 벌크** | 건당 조회는 규모를 못 버틴다 (10만 건 × 2분 주기 = 초당 800 요청) |
| **`output_uri` 는 부르는 쪽이 정해 넘긴다** | 중복 제출이 생겨도 같은 자리에 같은 결과가 쓰인다 → 멱등키가 필요 없다 |
| **응답에 데이터를 싣지 않는다** | 산출물은 오브젝트 스토리지에 쓰고 **주소만** 돌려준다 |
| **`component_version` 을 응답에 싣는다** | 없으면 계보가 「기록」이 아니라 「사후 추정」이 된다. 협상 조건이다 |

`state` 의 값은 셋 + 실패 하나다 — `SUBMITTED`(작업등록) · `RUNNING`(작업중) ·
`DONE`(작업완료) · `FAILED`. **모르는 값을 받아도 죽지 않는다** (ADR 0011 §2).

---

## 3. `ardp-connector` — 인터페이스 목록

**화면 ID `ARDP-CN-001` · `ARDP-CN-001-001` 이 근거다.**
`구획` 열은 화면설계서의 FrontOffice / BackOffice 구획을 가리킨다.

| IF-ID | 구획 | 화면 ID | 메서드 · 경로 (컴포넌트) | `ardp-app-api` 중계 경로 | 무엇 | 작업 ID |
|---|---|---|---|---|---|---|
| `CN-IF-001` | Front | `ARDP-CN-001` | `GET /connections` | `GET /api/v1/data-connector/connections` | 커넥션 목록 조회 | `ARDP-CN-001-CONN-01` |
| `CN-IF-002` | Front | `ARDP-CN-001-001` | `POST /connections/test` | `POST /api/v1/data-connector/connections/test` | **연결 테스트** (저장 안 함) | `ARDP-CN-001-001-CONN-01` |
| `CN-IF-003` | Front | `ARDP-CN-001-001` | `POST /connections` | `POST /api/v1/data-connector/connections` | **커넥션 등록** | `ARDP-CN-001-001-CONN-02` |
| `CN-IF-004` | Front | `ARDP-CN-001` | `GET /connections/{connection_id}` | `GET /api/v1/data-connector/connections/{connection_id}` | 커넥션 단건 조회 | `ARDP-CN-001-CONN-02` |
| `CN-IF-005` | 공통 | — | `GET /health` | 열지 않는다 | 헬스 체크 (§2.1) | — |
| `CN-IF-006` | Back | — | `POST /jobs` | **열지 않는다** | 수집/배포 작업 등록 (§2.2) | 미정 |
| `CN-IF-007` | Back | — | `POST /jobs/status` | **열지 않는다** | 작업 상태 벌크 조회 (§2.2) | 미정 |

> **`CN-IF-006` · `007` 은 `ardp-app-api` 에 열지 않는다.** 그것은 오케스트레이터가
> 보내는 자리다. `ardp-app-api` 가 여는 것은 **화면이 부르는 것**뿐이다 (CLAUDE.md 3장).
>
> **화면설계서의 「Connection명 입력」·「Connection유형 선택」·「Connection 등록 취소」는
> BackOffice 해당사항이 없다** — 인터페이스가 생기지 않는다. 목록에 없는 것이 곧 그 뜻이다.

### 추적표 — 이 인터페이스 하나를 누가 어디서 구현하나

**`IF-ID` 는 계약의 키다.** 같은 `IF-ID` 가 세 컴포넌트의 `plan.md` · `result.md` 에
**같은 철자로** 나타나야 한다. 그래야 「이 인터페이스가 어디까지 됐나」를 한 줄로 읽는다.

| IF-ID | `ardp-connector` (제공) | `ardp-app-api` (중계) | `portal` (호출) |
|---|---|---|---|
| `CN-IF-001` | `ARDP-CN-001-CONN-01` | `ARDP-CN-001-001-API-01` · `ARDP-CN-001-001-API-02` | `ARDP-CN-001-001-UI-01` |
| `CN-IF-002` | `ARDP-CN-001-001-CONN-01` | `ARDP-CN-001-001-API-01` · `ARDP-CN-001-001-API-02` | `ARDP-CN-001-001-UI-03` |
| `CN-IF-003` | `ARDP-CN-001-001-CONN-02` | `ARDP-CN-001-001-API-01` · `ARDP-CN-001-001-API-02` | `ARDP-CN-001-001-UI-04` |
| `CN-IF-004` | `ARDP-CN-001-CONN-02` | `ARDP-CN-001-001-API-01` · `ARDP-CN-001-001-API-02` | 미정 — 화면설계서에 단건 조회 화면이 없다 |
| `CN-IF-005` | 승격 전 (`/health` 는 이미 있다) | 열지 않는다 | 부르지 않는다 |
| `CN-IF-006` · `CN-IF-007` | 미정 | **열지 않는다** | 부르지 않는다 |

**「〃」·「~」·「001~004」 같은 축약을 쓰지 않는다.** 이 표는 사람이 읽는 것이자
**`grep` 으로 체인을 따라가는 자리**다. 축약하면 그 칸만 검색에서 빠지고,
빠진 칸이 곧 추적이 끊긴 인터페이스가 된다.

**IF 를 갖지 않는 작업도 있다** — DDL(`…-CONN-03`) · `doctor`(`…-CONN-04`) ·
`make codegen`(`…-API-03`) · 폼 자체(`…-UI-02`) · 등록 취소(`…-UI-05`).
그 자리는 비우지 않고 **「IF 없음」**이라고 적는다. 빈 칸은 「누가 안 적었나」로 읽히고,
「IF 없음」은 「그런 게 없다」로 읽힌다.

**작업 항목의 제목 형식은 고정이다:**

```
### <순번> · `<작업 ID>` · `<IF-ID>` — <제목>
### CN-02 · `ARDP-CN-001-001-CONN-01` · `CN-IF-002` — 연결 테스트
### UI-05 · `ARDP-CN-001-001-UI-05` · IF 없음 — 「등록 취소」
```

`plan.md` 와 `result.md` 의 같은 항목은 **제목이 글자 그대로 같다.** 다르면 짝을 잃는다.

### 스캔·수집 정의 (`ARDP-CN-002` 이후) — **`inbound` 전용**

**미정.** 화면설계서에 해당 화면(`ARDP-CN-002`~)이 아직 없다.
[ADR 0008](../docs/adr/0008-data-connector.md) 이 「연결 → 선택 → 확정」 3단계를 정해 두었으므로
화면이 나오면 `CN-IF-01x` 로 이어 붙인다.

> **`outbound` 에는 스캔·확정이 없다** ([ADR 0014 §1](../docs/adr/0014-connection-has-a-direction.md)).
> 목적지에 무엇이 있는지는 우리 관심이 아니고, 「무엇을 보낼 것인가」는 `job` 이 정한다.
> 그래서 스캔 API 는 `outbound` connection 을 받으면 **분기하지 않고 거절한다** —
> `422 {"error":"scan_not_applicable_for_outbound"}`.
> 화면도 `outbound` 로 등록한 커넥션에는 「스캔」 동선을 열지 않는다.

---

## 4. `ardp-connector` — 인터페이스 명세

### `CN-IF-002` — 연결 테스트  `POST /connections/test`

**저장하지 않는다.** 화면의 「연결테스트」 버튼이 부르고, 결과만 돌려준다.

요청

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `conn_type` | `enum` | ✅ | `filesystem` · `ftp` · `s3` · **`postgres`** |
| `direction` | `enum` | ✅ | `inbound` · `outbound` ([ADR 0014](../docs/adr/0014-connection-has-a-direction.md)) |
| `config` | `object` | ✅ | 드라이버별 접속 정보. `conn_type` 마다 모양이 다르다 |
| `config.root_path` | `string` | `filesystem` 일 때 ✅ | 허용 루트 검사 대상 |
| `config.host` · `port` · `username` | — | `ftp`·`s3`·`postgres` 일 때 ✅ | `postgres` 기본 포트 5432 |
| `config.database` | `string` | `postgres` 일 때 ✅ | 접속할 데이터베이스 이름 |
| `config.schema` | `string` | | `postgres`. 없으면 `public` |
| `config.sslmode` | `enum` | | `postgres`. `disable`·`require`·`verify-full`. 없으면 `require` |
| `config.secret` | `string` | 조건부 | 비밀번호·액세스 키. **응답에 절대 되돌려주지 않는다** |

**`conn_type` 값의 근거는 화면설계서가 아니라 드라이버 목록이다.**
화면설계서 슬라이드 7 은 「Connection유형 선택」이라고만 적고 목록을 갖지 않는다.
목록의 정본은 여기이고, [ADR 0014](../docs/adr/0014-connection-has-a-direction.md) §1 의
「드라이버는 한 벌」 원칙이 그것을 규율한다 — **드라이버 하나가 `read()` 와 `write()` 를 둘 다 갖는다.**

응답 `200`

```json
{ "reachable": true, "checked_at": "2026-08-24T02:11:00Z",
  "detail": "root_path 아래 12개 항목을 읽었다", "component_version": "0.4.1" }
```

| 상황 | 코드 | 본문 |
|---|---|---|
| 닿았다 | `200` | `reachable: true` |
| **못 닿았다** | `200` | `reachable: false` + `detail`. **에러가 아니다** — 「테스트해 봤더니 안 되더라」는 정상 응답이다 |
| 허용 목록 밖 | `403` | `{"error":"path_not_allowed"}` (`filesystem`) · `{"error":"host_not_allowed"}` (`ftp`·`s3`·`postgres`) |
| 요청이 틀림 | `422` | 필드 검증 실패 |

> **허용 목록이 비어 있으면 «전부 거절»이다.** 「전부 허용」이 아니다 (CLAUDE.md 5장).
> 고객이 대상을 정하는 구조라, 화이트리스트가 없으면 임의 접근과 같은 말이다.
>
> | `conn_type` | 보안 경계 | 설정 키 |
> |---|---|---|
> | `filesystem` | 허용 루트 (경로) | `ARDP_CONNECTOR_ALLOWED_ROOTS` |
> | `ftp` · `s3` · **`postgres`** | 허용 호스트 | **`ARDP_CONNECTOR_ALLOWED_HOSTS`** — 신설 필요 |
>
> **`postgres` 에 호스트 화이트리스트가 없으면 고객이 우리 내부망의 아무 DB나 겨눌 수 있다.**
> [ADR 0008 §5](../docs/adr/0008-data-connector.md) 가 경로에 대해 정한 것과 **같은 사건**이고,
> 같은 답을 쓴다. 새 키이므로 `.env.example` 에도 같이 적는다 (규칙 2).

### `CN-IF-003` — 커넥션 등록  `POST /connections`

화면의 「Connection 정보 등록」 버튼. **커넥션 목록 테이블에 저장한다.**

요청 — `CN-IF-002` 의 필드에 다음을 더한다.

| 필드 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `name` | `string(1..100)` | ✅ | Connection 명. **같은 `direction` 안에서 유일하다** |
| `description` | `string` | | |

응답 `201`

```json
{ "connection_id": "cn_01J...", "name": "본사 NAS",
  "conn_type": "filesystem", "direction": "inbound",
  "created_at": "2026-08-24T02:11:00Z", "component_version": "0.4.1" }
```

| 상황 | 코드 |
|---|---|
| 등록됨 | `201` |
| 이름 중복 | `409 {"error":"duplicate_name"}` |
| 허용 루트 밖 | `403 {"error":"path_not_allowed"}` — **등록 시점에 막는다.** 목록이 나온 뒤에 막으면 이미 파일 이름이 화면에 나간 뒤다 (ADR 0008 §5) |
| 요청이 틀림 | `422` |

> **`config.secret` 은 응답에 실리지 않는다.** 저장은 하되 돌려주지 않는다.
> 화면이 다시 필요하면 사용자가 다시 입력한다.
>
> **등록 전에 연결 테스트를 «강제하지» 않는다.** 화면 흐름상 순서가 있을 뿐이고,
> 서버가 그것을 상태로 들고 있으면 무상태가 깨진다 (ADR 0011).

### `CN-IF-001` — 커넥션 목록 조회  `GET /connections`

쿼리 — `direction`(선택) · `conn_type`(선택) · `limit`(기본 50, 최대 200) · `cursor`(선택).

응답 `200`

```json
{ "items": [ { "connection_id": "cn_01J...", "name": "본사 NAS",
               "conn_type": "filesystem", "direction": "inbound",
               "last_tested_at": null, "created_at": "..." } ],
  "next_cursor": null, "component_version": "0.4.1" }
```

**뒤가 없어도 화면은 빈 채로 뜬다** (`apiOr`, ADR 0011 §4). `items: []` 와 502 는 다른 사건이고,
화면은 둘을 다르게 보여준다.

### 방향에 따라 연결 테스트가 «다른» 것을 본다

| `direction` | `probe()` 가 확인하는 것 |
|---|---|
| `inbound` | **읽을 수 있는가** — 목록을 한 번 읽어 본다 |
| `outbound` | **쓸 수 있는가** — 쓰고 지울 수 있는 임시 이름으로 시험한다 |

**읽기만 보고 통과시키면 안 된다.** 읽기 전용 계정으로 등록한 `outbound` 는
등록 화면에서 초록이고 **배포 당일에 죽는다.** 조용한 실패이고, 그때는 팩이 이미 만들어져 있다.

이 분기는 **드라이버 «안»에서 끝난다** — `probe(direction)` 이 받아서 처리한다.
서비스 층에 `if direction == …` 이 생기면 ADR 0014 위반이다.

### `postgres` 에서 아직 안 정한 것 — **미정**

파일 기반 세 드라이버와 달리 `postgres` 는 「무엇이 한 건인가」가 정해져 있지 않다.
**`ARDP-CN-001-001`(등록)에는 영향이 없다** — 등록은 `connection` 한 행을 만드는 것까지이고,
아래는 전부 스캔·수집(`ARDP-CN-002`~, 화면 없음) 단계에서 정해진다.

| 미정 | 무엇을 정해야 하나 |
|---|---|
| **처리 단위** | 테이블 하나인가 · 쿼리 결과 하나인가 · 파티션인가. 이것이 `spec_file` 한 행의 뜻과 `file_id` 의 발급 기준을 정한다 |
| **`spec_file.relative_path`** | 파일 경로가 없다. `schema.table` 로 채우나, 별도 컬럼을 두나 |
| **`run_level`** | 테이블이 크면 한 테이블이 `1-file` 이 아니라 `n-file` 일 수 있다 (§1) |
| **outbound(`write()`)의 뜻** | 고객 DB 테이블에 팩을 적재하는 것인가, `postgres` 는 inbound 전용인가. ADR 0014 는 「드라이버 하나가 둘 다 갖는다」이므로 **전용으로 두려면 그 예외를 ADR 0014 에 적어야 한다** |
| **스캔이 무엇을 훑나** | `information_schema` 인가, 사용자가 준 쿼리인가 |

**빈 칸으로 두지 않고 「미정」으로 적는다** — 빈 칸은 다음 사람이 「합의된 것」으로 읽는다.

### `CN-IF-004` — 커넥션 단건 조회  `GET /connections/{connection_id}`

응답은 `CN-IF-001` 의 `items` 한 건과 같은 모양. 없으면 `404`.

### `ardp-app-api` 가 이 넷에 대해 하는 일

| | 규칙 |
|---|---|
| 선언하지 **않은** 필드 | `extra="allow"` 로 **그대로 통과** |
| 선언한 필드가 없거나 타입이 틀림 | **502** — 「뒤가 계약을 어겼다」 |
| 요청 본문 | 그대로 넘긴다. 손대지 않는다 |
| 컴포넌트의 4xx | **그대로 4xx.** 500 으로 바꾸지 않는다 |
| 컴포넌트가 안 뜸 | **502** |

---

## 5. `ardp-connector` — 관련 ERD

```mermaid
erDiagram
    connection ||--o{ scan : "스캔한다 (inbound 전용)"
    scan       ||--o{ spec : "확정한다"
    spec       ||--o{ spec_file : "포함한다"

    connection {
        text        connection_id PK
        text        name          "같은 direction 안에서 유일"
        text        conn_type     "filesystem | ftp | s3 | postgres"
        text        direction     "inbound | outbound  (ADR 0014)"
        jsonb       config        "secret 은 응답에 안 실린다"
        text        description
        timestamptz last_tested_at
        timestamptz created_at
        timestamptz updated_at
    }
    scan {
        text        scan_id       PK
        text        connection_id FK
        text        status
        timestamptz created_at
    }
    spec {
        text        spec_id       PK
        text        scan_id       FK
        bool        confirmed     "빈 확정은 거절한다 (ADR 0008 §2)"
        timestamptz confirmed_at
    }
    spec_file {
        text        file_id       PK
        text        spec_id       FK
        text        relative_path "원천 구조는 «키»가 아니라 이 컬럼이 갖는다"
        bigint      size_bytes
    }
```

| 소유 규칙 | |
|---|---|
| **`connection` · `scan` · `spec` · `spec_file` 은 `ardp-connector` 가 소유한다** | ADR 0012 §4 |
| **`job` · `job_run` · `pipeline_file` · `pipeline_file_event` 는 오케스트레이터가 소유한다** | 〃. connector 는 읽지 않는다 |
| **`source_hash` 컬럼은 없다** | ADR 0012 §5(a) 로 삭제. 재시도 안전성은 `job_id/file_id` 경로가 대신한다 |
| **`scan`·`spec`·`spec_file` 은 `inbound` 에만 매달린다** | ADR 0014 §1. `outbound` connection 은 **잎**이다 — 자식 행이 없다 |
| **DDL 정본은 `backend/ardp-connector/schema/`** | 파이썬 문자열에 넣지 않는다 (CLAUDE.md 8장) |

`ARDP-CN-001-001` 이 실제로 쓰는 것은 **`connection` 한 테이블뿐이다.**
`postgres` 도 여기까지는 다른 셋과 똑같다 — 한 행이 늘 뿐이다.
갈라지는 것은 `spec_file` 부터이고, 그것은 위 「미정」 표가 정해질 때다.

**`outbound` 는 거기서도 안 갈라진다 — 갈 자리가 없기 때문이다.**
`outbound` 로 등록한 커넥션은 `connection` 한 행이 전부이고, 그 뒤로 매달리는 것은
`job` 이다 (오케스트레이터 소유, ADR 0012 §4).

```
inbound   connection ─ scan ─ spec ─ spec_file ─▶ job 이 그 파일들을 집는다
outbound  connection ─────────────────────────◀─ job 이 여기로 번들을 보낸다
```
나머지 셋은 스캔·확정 화면(`ARDP-CN-002`~, 미정)이 나올 때 채워진다.

---

## 6. 나머지 컴포넌트

| 컴포넌트 | 상태 |
|---|---|
| `ardp-extractor` | **미정** — 외주 합의 전. §2 의 공통 계약(`/health` · `/jobs` · `/jobs/status`)만 확정 |
| `ardp-domainAgent` | **미정** — 〃. `run_level: block` 을 쓰는 유일한 컴포넌트 |
| `ardp-governance` | **미정** — `POST /governance/decide` · `POST /governance/bundle/candidate` · `PUT /governance/bundle` 세 경로만 확정 ([ADR 0013 §4](../docs/adr/0013-governance-is-a-service.md)) |
| `ardp-packager` | **미정** — §2 의 공통 계약만 확정 |
| `ardp-app-orchestrator` | **미정** — 화면이 부르는 것(Job 생성·조회)은 `ardp-app-api` 가 중계한다 (ADR 0012 §4) |

**「미정」은 빈 칸이 아니다.** 여기 이름이 있고 상태가 「미정」이라는 것은
「아직 안 정했다」이지 「그런 게 없다」가 아니다.

---

## 7. 이 명세를 바꾸려면

1. [`docs/ARDP_화면설계서_20260821.pptx`](../docs/ARDP_화면설계서_20260821.pptx) 를 고친다 — 근거가 먼저다.
2. **이 문서**의 해당 `IF-ID` 절을 고친다. 지우지 않고 버전을 올린다.
3. [`docs/guide/<컴포넌트>.md`](../docs/guide/) 의 작업지시서를 고친다.
4. [`docs/components/<컴포넌트>/plan.md`](../docs/components/) 에 새 작업 ID 로 계획을 **insert** 한다.
5. 코드 → `docs/components/<컴포넌트>/result.md` 에 결과를 **insert**.
6. `ardp-app-api` 라우트가 바뀌었으면 **`make codegen`**.
7. 3~5 사이에 어긋난 것은 `result.md` 의 **「어긋남」 절**에 적고 **회의에서 정한다** —
   어긋남 자체는 잘못이 아니다. 잘못은 어긋난 채로 두는 것이다.
