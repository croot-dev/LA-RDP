# `ardp-connector` (:8100) — 개발 가이드

> 만들기 «전»에 정한 것. 사실은 [`../components/ardp-connector/`](../components/ardp-connector/),
> 차이는 [`drift.md`](../components/ardp-connector/drift.md).

## 1. 맡는 것

**바깥과 파일을 주고받는 컴포넌트.**

「수집 컴포넌트」가 아니다 — ADR 0014 로 `source` 와 `destination` 이 하나의
`connection` 으로 합쳐지면서 **원천에서 받는 것과 목적지로 보내는 것을 둘 다** 맡는다.
이름이 이미 그 뜻이었고 좁게 쓰고 있었을 뿐이다.

### 경계

| 여기가 한다 | 여기가 안 한다 |
|---|---|
| connection 등록·스캔·수집 정의 확정 | 「무엇을 언제까지 보낼 것인가」 (orchestrator 의 `job`) |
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
- **드라이버는 한 벌이다.** `filesystem`·`ftp`·`s3` 각각이 `read()` 와 `write()` 를
  둘 다 갖는다. 방향마다 클래스를 나누면 접속·인증 코드가 두 벌이 되고,
  그중 한쪽만 고쳐지는 사고가 난다.
- **`direction` 분기는 드라이버 «안»에서 끝난다.** 밖에 `if direction == …` 이 생기면
  방향을 합친 값이 사라진다.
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
