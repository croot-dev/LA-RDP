# `ardp-connector` (:8100) — 개발 가이드

> 만들기 «전»에 정한 것. 사실은 [`../components/ardp-connector/`](../components/ardp-connector/),
> 계획은 [`plan.md`](../components/ardp-connector/plan.md), 결과와 어긋남은 [`result.md`](../components/ardp-connector/result.md).

## 1. 맡는 것

**바깥과 파일을 주고받는 컴포넌트.**

「수집 컴포넌트」가 아니다 — ADR 0014 로 `source` 와 `destination` 이 하나의
`connection` 으로 합쳐지면서 **원천에서 받는 것과 목적지로 보내는 것을 둘 다** 맡는다.
이름이 이미 그 뜻이었고 좁게 쓰고 있었을 뿐이다.

### 경계

| 여기가 한다 | 여기가 안 한다 |
|---|---|
| connection 등록 (양방향) | 「무엇을 언제까지 보낼 것인가」 (orchestrator 의 `job`) |
| 스캔·수집 정의 확정 — **`inbound` 에만** | `outbound` 의 스캔·확정 — **그런 것이 없다** (ADR 0014 §1) |
| 원본을 `raw/` 에 올린다 (inbound) | 파싱·분석 (외주) |
| 번들을 목적지로 내보낸다 (outbound) | 번들을 «만드는» 일 (packager) |
| 허용 루트 검사 — **보안 경계** | 진행 상태 관리 |

## 2. 규칙이 여기서 뜻하는 것

| 규칙 | 여기서는 |
|---|---|
| **2** — 설정은 `.env` 하나 | `pydantic-settings` 로만 읽는다. `os.getenv` 금지. 새 키는 `.env.example` 에도 |
| **4** — 형제 import 금지 | governance 를 부를 때도 `httpx` 다 |
| **11** — `doctor` 진입점 | 항목을 **개별로** 표시한다. inbound 와 **outbound 를 각각** |
| **12** — 교체해도 제품은 선다 | 무상태 · 진행 상태는 DB·S3 에 |

## 3. ADR 이 요구하는 것

### ADR 0014 — connection 은 방향을 갖는다

- `connection` 하나에 `direction`(`inbound`/`outbound`) 컬럼.
  **`source` 와 `destination` 이라는 두 개의 1급 개념을 없앤다.**
- **드라이버는 한 벌이다.** `filesystem`·`ftp`·`s3`·`postgres` 각각이 `read()` 와 `write()` 를
  둘 다 갖는다. 방향마다 클래스를 나누면 접속·인증 코드가 두 벌이 되고,
  그중 한쪽만 고쳐지는 사고가 난다.
- **`direction` 분기는 드라이버 «안»에서 끝난다.** 밖에 `if direction == …` 이 생기면
  방향을 합친 값이 사라진다. `probe()` 도 마찬가지다 — `inbound` 는 읽기,
  `outbound` 는 **쓰기**를 확인하는데 그 분기가 드라이버 안에 있다.
- **`scan` · `spec` · `spec_file` 은 `inbound` 에만 매달린다.** `outbound` connection 은
  자식 행이 없는 **잎**이다. 스캔 API 는 `outbound` 를 받으면 분기하지 않고 `422` 로 거절한다.
- **배포(outbound)를 여기가 한다** — packager 는 번들을 S3 에 놓는 데서 끝난다.

### ADR 0012 — 실행 단위와 해시

- `POST /jobs` 로 받고 `POST /jobs/status` 로 답한다 (`contracts/interface.md` §2).
- **`input_uri` 에 적힌 것만 읽는다.** 저장소를 뒤져 「그럴듯한 이전 결과」를 찾지 않는다.
- **`output_uri` 는 부르는 쪽이 정해서 준다.** 그래서 멱등키가 필요 없다.
- **§5(a) `spec_file.source_hash` 를 지운다.** 재시도 안전성은 `job_id/file_id` 경로가 대신한다.

### ADR 0013 — 판정을 받는다

자기 일을 하기 **전**에 `POST /governance/decide`. 결과는 `policy_version` 과 함께 기록.
**거버넌스가 안 뜨면 멈춘다** — 판정 없이 통과한 데이터는 판정받은 적 없는 데이터다.

### ADR 0011 — 교체를 견딘다

무상태 · 작업번호가 재시작을 견딘다 · SIGTERM 에 진행 중 응답은 끝낸다 ·
같은 `output_uri` 에 두 번 써도 안전 · `replicaCount ≥ 2`.

### ADR 0008 — 제어면과 데이터면을 나눈다

제어면(연결·스캔·정의)은 Postgres, 데이터면(원본)은 오브젝트 스토리지.

## 4. 만들 때 순서

1. `schema/` 에 DDL — `connection`(+`direction`) · `scan` · `spec` · `spec_file`.
2. `migrate` 명령 (`doctor`·`demo` 옆).
3. 드라이버 — 하나가 `read()`/`write()` 둘 다.
4. `POST /jobs` · `POST /jobs/status` · `GET /health`.
5. 화면용 경로 (`/data-connector/*`) → `ardp-app-api` 중계표.
6. `doctor` 에 **outbound 항목 추가**.
7. `make install-modules && make doctor && make check`.

## 5. 하면 안 되는 것

- **`ARDP_CONNECTOR_ALLOWED_ROOTS` 가 비었을 때 「전부 허용」으로 다룬다** —
  **전부 거절**이다. 고객이 경로를 정하는 구조라 화이트리스트가 없으면
  임의 경로 열람과 같은 말이다.
- **`direction` 분기를 드라이버 밖에 둔다.**
- **`outbound` connection 에 `scan` · `spec` 행을 만든다** — 「무엇을 보낼 것인가」의
  정본이 `job` 말고 하나 더 생긴다 (ADR 0012 §4 소유 위반).
- **연결 테스트가 방향에 상관없이 «읽기»만 본다** — 읽기 전용 계정의 `outbound` 가
  등록 때는 초록이고 배포 당일에 죽는다.
- **`destination` 이라는 이름의 테이블·모델을 다시 만든다.**
- **DDL 을 파이썬 문자열에 넣는다** — 스키마 변경이 diff 로 안 보인다.
- **부분 성공을 성공으로 보고한다.**
- **판정 없이 진행한다.**

## 6. 완료 판정

| 무엇이 초록이면 | |
|---|---|
| `tests/architecture/test_13_component_entrypoints.py` | `doctor` 가 있다 |
| `python -m ardp.connector doctor` 가 **`[자기 환경]`** 으로 초록 | 배포 가능 |
| `doctor` 가 inbound·outbound 를 **각각** 표시 | 배포 경로가 「믿는 것」이 아니다 |
| 계약 테스트 — `connection.direction` 값이 둘뿐 | ADR 0014 |
| 계약 테스트 — 드라이버 하나가 `read()`·`write()` 둘 다 | 〃 |
| `make check` | 전체 |

---

## 7. 작업지시서 — `ARDP-CN-001-001` (Connection 등록)

> **근거** — [`docs/ARDP_화면설계서_20260821.pptx`](../ARDP_화면설계서_20260821.pptx) 슬라이드 7 ·
> [`contracts/interface.md`](../../contracts/interface.md) §3~§5.
> 계획은 [`plan.md`](../components/ardp-connector/plan.md), 결과는
> [`result.md`](../components/ardp-connector/result.md).

### 무엇을 하라

| 작업 ID | IF-ID | 무엇 | 완료의 뜻 |
|---|---|---|---|
| `ARDP-CN-001-001-CONN-01` | `CN-IF-002` | `POST /connections/test` — **연결 테스트.** 저장하지 않는다 | 못 닿아도 `200 {reachable:false}`. 허용 루트 밖이면 `403` |
| `ARDP-CN-001-001-CONN-02` | `CN-IF-003` | `POST /connections` — **커넥션 등록** | `201` + `connection_id`. 이름 중복 `409`, 허용 루트 밖 `403` |
| `ARDP-CN-001-CONN-01` | `CN-IF-001` | `GET /connections` — 목록 조회 | `items` + `next_cursor`. 비어 있으면 `items: []` |
| `ARDP-CN-001-CONN-02` | `CN-IF-004` | `GET /connections/{id}` — 단건 조회 | 없으면 `404` |
| `ARDP-CN-001-001-CONN-03` | IF 없음 | `connection` 테이블 DDL 을 `backend/ardp-connector/schema/001_connection.sql` 에 | `migrate` 로 적용된다. 파이썬 문자열 안에 두지 않는다 |
| `ARDP-CN-001-001-CONN-04` | IF 없음 | `doctor` 가 항목을 **개별로** 표시 — outbound 목적지 · 허용 호스트 포함 | 「연결 실패」 한 줄로 끝내지 않는다. `doctor` 는 CLI 이지 HTTP 표면이 아니다 |

> **IF-ID 열을 비우지 않는다.** 인터페이스가 없는 작업은 **「IF 없음」**이라고 적는다 —
> 빈 칸은 다음 사람이 「누가 안 적었나」로 읽고, 「IF 없음」은 「그런 게 없다」로 읽힌다.

### 화면설계서가 「해당사항 없음」이라 적은 것

**「Connection명 입력」·「Connection유형 선택」·「Connection 등록 취소」에는 인터페이스가 없다.**
화면 안에서 끝난다. 여기에 API 를 만들면 계약에 없는 표면이 생긴다 —
**목록에 없는 것이 곧 「만들지 않는다」의 뜻이다.**

### 이 작업에서 특히 조심할 것

| | 왜 |
|---|---|
| **`config.secret` 을 응답에 싣지 않는다** | 등록 응답과 목록 응답 둘 다. 한쪽만 막으면 다른 쪽으로 샌다 |
| **연결 테스트 실패는 `200` 이다** | 「테스트해 봤더니 안 되더라」는 정상 응답이다. 5xx 로 만들면 화면이 「우리가 깨졌다」로 보여준다 |
| **허용 루트 검사는 «등록 시점»에** | 목록이 나온 뒤에 막으면 이미 파일 이름이 화면에 나간 뒤다 (ADR 0008 §5) |
| **등록 전 연결 테스트를 강제하지 않는다** | 서버가 「테스트했는가」를 들고 있으면 무상태가 깨진다 (ADR 0011) |
| **`direction` 은 이 화면에서도 필수다** | ADR 0014 — `inbound`/`outbound` 가 하나의 `connection` 이다. 화면이 안 물어보면 기본값을 «화면이» 정해 보낸다 |

### 완료 판정 (이 작업 한정)

- `python -m ardp.connector demo` 가 **커넥션 한 건을 등록하고 목록에 나타나는 것**을 보여준다.
- 계약 테스트 — `CN-IF-001` · `CN-IF-002` · `CN-IF-003` · `CN-IF-004` 의 4xx/5xx 표가 그대로 재현된다.
- `ARDP_CONNECTOR_ALLOWED_ROOTS` 가 **빈 값일 때 등록이 전부 거절된다.**
