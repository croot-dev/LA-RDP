# `ardp-connector` — 작업계획서

> **작업지시서** — [`docs/guide/ardp-connector.md`](../../guide/ardp-connector.md) §7
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) §3~§5
> **결과 · 어긋남** — [`result.md`](result.md)

**「어떻게 할 것인가」를 적는 자리다.** 지우지 않는다 — 계획이 바뀌면 새 작업 ID
(`…-01-r2`)로 **insert** 한다. 지시서를 여기 베껴 적지 않고 **참조**한다.

---

## `ARDP-CN-001-001` — Connection 등록

| | |
|---|---|
| 화면 ID | `ARDP-CN-001-001` (화면설계서 슬라이드 7) |
| 제공하는 IF-ID | `CN-IF-001` · `CN-IF-002` · `CN-IF-003` · `CN-IF-004` |
| 상태 | **계획 수립 (2026-08-24)** — 착수 전 |

### CN-01 · `ARDP-CN-001-001-CONN-03` · IF 없음 — 스키마부터 만든다

**순서가 여기서 시작하는 이유** — 지금 DDL 이 `adapters/postgres.py` 의 파이썬 문자열
안에 있다 ([D-2](result.md)). 그 위에 API 를 얹으면 `direction` 컬럼 추가가
코드 diff 로 안 보이는 상태가 그대로 굳는다.

| 무엇 | 어떻게 |
|---|---|
| `backend/ardp-connector/schema/001_connection.sql` 신설 | `connection` 테이블 DDL. `interface.md` §5 ERD 그대로 |
| `002_connection_direction.sql` | `direction` 컬럼 추가. **기본값 `inbound`** — 기존 행이 전부 원천이다 ([D-4](result.md)) |
| `adapters/postgres.py` 의 `CREATE TABLE …` 문자열 제거 | 읽기만 남긴다 |
| `python -m ardp.connector migrate` 신설 | `doctor`·`demo` 옆. 배포 전에 이미지로 돌린다 |
| `infra/compose/postgres/init/10-apply-component-schemas.sh` 가 `schema/` 를 부르게 | 로컬 콜드스타트용. **정본은 컴포넌트 안이다** |

**유일성 제약은 `(direction, name)`** 이다. `name` 단독이 아니다 — 같은 이름의
inbound/outbound 쌍은 운영에서 자연스럽다.

**`scan` · `spec` · `spec_file` DDL 은 이번에 만들지 않는다** (아래 「안 하는 것」).
만들 때는 `scan.connection_id` 에 **`inbound` 만 허용하는 제약**을 같이 건다 —
ADR 0014 §1 이 「`outbound` 는 잎이다」로 정했고, 제약이 없으면 그 결정이
코드 리뷰에서만 지켜진다.

### CN-02 · `ARDP-CN-001-001-CONN-01` · `CN-IF-002` — 연결 테스트

| 무엇 | 어떻게 |
|---|---|
| 드라이버 인터페이스 | `filesystem`·`ftp`·`s3`·`postgres` 각각이 `probe()`·`read()`·`write()` 를 **한 클래스에** 갖는다 (ADR 0014) |
| `probe()` 가 방향을 받는다 | `inbound` 는 **읽기**, `outbound` 는 **쓰기**를 확인한다. 분기는 드라이버 안이다 (ADR 0014 §1) |
| `postgres` 의 `probe()` | `inbound` 는 `SELECT 1`. **`outbound` 는 미정** — `write()` 의 뜻이 안 정해졌다 (`interface.md` §4) |
| `POST /connections/test` | 요청을 드라이버에 넘기고 결과만 돌려준다. **DB 를 건드리지 않는다** |
| 허용 목록 검사 | `filesystem` 은 `ARDP_CONNECTOR_ALLOWED_ROOTS`, `ftp`·`s3`·`postgres` 는 **`ARDP_CONNECTOR_ALLOWED_HOSTS`**(신설). 둘 다 `pydantic-settings` 로 읽고 **빈 값 = 전부 거절** |
| 새 `.env` 키 | `ARDP_CONNECTOR_ALLOWED_HOSTS` 를 **`.env.example` 에도 적는다** (규칙 2). 안 적으면 `test_02_config` 가 깨진다 |
| 실패 표현 | 못 닿으면 `200 {reachable:false, detail}`. 5xx 를 내지 않는다 |
| 응답에서 뺄 것 | `config.secret` — 응답 모델에 **필드를 두지 않는다.** 마스킹이 아니라 부재다 |

**`direction` 분기는 드라이버 안에서 끝낸다.** 서비스 층에 `if direction == …` 이
생기면 ADR 0014 가 방향을 합친 값이 사라진다.

### CN-03 · `ARDP-CN-001-001-CONN-02` · `CN-IF-003` — 커넥션 등록

| 무엇 | 어떻게 |
|---|---|
| `POST /connections` | 허용 루트 검사 → `INSERT` → `201` |
| 이름 중독 | DB 유니크 제약 위반을 잡아 `409 {"error":"duplicate_name"}`. **미리 SELECT 해서 확인하지 않는다** — 경쟁 상태가 남는다 |
| 허용 루트 밖 | `403 {"error":"path_not_allowed"}`. **등록 시점에** 막는다 |
| 테스트 강제 | **안 한다.** 서버는 「테스트했는가」를 들고 있지 않는다 (무상태) |

### CN-04 · `ARDP-CN-001-CONN-01` · `CN-IF-001` — 커넥션 목록 조회

| 무엇 | 어떻게 |
|---|---|
| `GET /connections` | 커서 페이지네이션. `limit` 기본 50 · 최대 200 |
| 빈 목록 | `{"items": [], "next_cursor": null}` — **404 가 아니다** |
| 응답 공통 | `component_version` 을 싣는다 (계약, `interface.md` §2.2) |

### CN-05 · `ARDP-CN-001-CONN-02` · `CN-IF-004` — 커넥션 단건 조회

| 무엇 | 어떻게 |
|---|---|
| `GET /connections/{connection_id}` | 응답은 목록의 `items` 한 건과 **같은 모양**. 여기서만 다른 모양을 쓰면 화면이 타입을 두 벌 갖는다 |
| 없으면 | `404` |

### CN-06 · `ARDP-CN-001-001-CONN-04` · IF 없음 — `doctor` 에 항목을 개별로

> 지시서 §6 · 어긋남 [D-1](result.md). `doctor` 는 CLI 이지 HTTP 표면이 아니다 — 그래서 IF 가 없다.

| 항목 | 확인 |
|---|---|
| 설정 | `.env` 필수 키가 다 있는가 |
| Postgres | 붙는가 · `connection` 테이블이 있는가 |
| 오브젝트 스토리지 | 버킷에 닿는가 |
| **inbound 허용 루트** | 비어 있지 않은가 · 각 루트가 실제로 읽히는가 |
| **outbound 목적지** | **새로 넣는다** — 지금 없다 |
| 거버넌스 주소 | `ARDP_GOVERNANCE_URL` 에 `/health` 가 닿는가 |

**「연결 실패」 한 줄로 끝내지 않는다.** 여섯 중 무엇이 문제인지 모르면 설정을 여섯 번 고친다.
실행된 venv 가 `[자기 환경]` 인지 `[공유 환경]` 인지도 스스로 말한다.

### 이 계획이 «안» 하는 것

| 안 한다 | 왜 |
|---|---|
| `POST /jobs` · `POST /jobs/status` (`CN-IF-006`·`CN-IF-007`) | `ARDP-CN-001-001` 은 화면 등록까지다. 파이프라인 실행은 Job 화면(미정)이 나올 때 |
| 스캔·확정 (`scan`·`spec`·`spec_file`) | 해당 화면이 화면설계서에 아직 없다 (`interface.md` §3 「미정」) |
| **`postgres` 의 처리 단위·`write()` 결정** | 등록 화면은 `connection` 한 행까지다. 「무엇이 한 건인가」는 스캔·수집 단계의 질문이고 `interface.md` §4 에 「미정」으로 서 있다 |
| **`outbound` 쪽 후속 구조** | 만들 것이 없다. `outbound` 는 `connection` 한 행이 전부이고 그 뒤는 `job` 이 매단다 (ADR 0014 §1) |
| `POST /governance/decide` 호출 | 등록은 「일」이 아니라 「설정」이다. 판정은 수집이 실제로 도는 시점에 |
| graceful shutdown ([D-3](result.md)) | 승격 7단계(`deploy/chart`)에서 `terminationGracePeriodSeconds` 와 같이 |

### 완료 판정

지시서 §7 의 완료 판정 셋 + `make check`.
**빈 집합 위에서 통과하는 검사를 만들지 않는다** — 계약 테스트는 「경로가 하나 이상 있다」를
같이 확인한다.

---

## 다음 항목은 여기에 insert 한다

계획이 바뀌면 `ARDP-CN-001-001-CONN-01-r2` 처럼 새 ID 로 아래에 덧붙인다.
위 항목은 **고치지 않는다.**
