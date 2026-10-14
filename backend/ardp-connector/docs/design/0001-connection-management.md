# `ardp-connector` — 설계문서 ①: 커넥션과 스캔

| | |
|---|---|
| 작성일 | 2026-08-24 |
| 상태 | **승인됨.** 구현 계획 대기 |
| 대상 | 첫 마일스톤. 커넥션 관리(등록·테스트·목록·단건·수정·삭제) + **스캔(목록 만들기·선택)** |
| 근거 | [`docs/ARDP_화면설계서_20260824.pptx`](../../../../docs/ARDP_화면설계서_20260824.pptx) 슬라이드 6~9 · Job 생성 화면 |
| 화면 캡처 | [`screens/`](screens/). **다섯 장이다.** 이 폴더 안에 사본을 둔다 (§4) |

---

## 1. 왜 새로 짓나

기존 `backend/ardp-connector` 는 **그대로 둔다.** 지우지도 고치지도 않는다.
새로 짓는 이유는 코드가 틀려서가 아니라, **컴포넌트가 독립 배포 단위라는 말이 구조로
지켜지지 않고 있었기** 때문이다.

| 기존 | 업계표준 MSA 라면 |
|---|---|
| 공유 uv 워크스페이스, **락파일 하나**(`uv.lock`) | 서비스가 자기 의존성을 **자기가 잠근다** |
| 루트 `.env` 하나를 여섯이 나눠 읽는다 | 서비스마다 자기 환경변수 (12-factor) |
| 테스트가 루트 `tests/unit/test_ardp_connector.py` 에 산다 | 테스트는 **서비스 안에** |
| Dockerfile 이 `build/Dockerfile.engine` 하나 | 서비스마다 자기 Dockerfile |
| DDL 이 파이썬 문자열(`adapters/postgres.py`), 마이그레이션 도구 없음 | **버전 관리되는 마이그레이션** |
| `ardp-core` 공유 패키지를 import | 공유 라이브러리는 배포 결합을 만든다 |
| 루트 `Makefile` 이 전 모듈을 조율 | 서비스가 자기 빌드·테스트 명령을 갖는다 |

**이 일곱을 뒤집는 것이 이 서비스의 존재 이유다.** 기능은 그 다음이다.

---

## 2. 이 서비스는 무엇인가

**바깥의 원천에 붙어서, 거기에 무엇이 있는지 목록을 만들어 주는 서비스.**

두 가지를 한다.

```
커넥션   어디에 · 어떻게 붙는가        호스트 · 계정 · 자격증명
스캔     거기 무엇이 있는가            항목 목록(파일 · 테이블 …) · 그중 무엇을 고를 것인가
```

**바이트를 옮기지 않는다.** 스캔은 목록만 만든다. 목업의 `237개 파일 (1.2 GB)` 는
본 파일들의 크기 합이지 우리가 옮긴 양이 아니다. 실제 수집은 다음 마일스톤이다.

### 커넥션은 경로를 소유하지 않는다

화면 근거가 이 정의를 강제한다. Job 생성의 Source 추가 모달은 **커넥션을 고르고
경로를 따로 입력한다** (`PRJ_TF FTP` + `/ardp/output`). 그리고 Source 설정 표에는
같은 유형의 원천이 **경로만 다르게** 여러 줄 있다.

```
커넥션 하나  ─┬─ /data/consulting   → 스캔 A
              ├─ /data/share        → 스캔 B
              └─ /                  → 스캔 C
```

기존 코드의 `connection.root_path` 는 접속과 경로를 한 행에 섞어 두었고, 그래서
같은 서버의 다른 폴더를 보려면 커넥션을 하나 더 만들어야 했다.

> FTP 폼의 기본 경로는 예외가 아니라 **기본값**이다. 스캔이 경로를 지정하지 않으면 쓰는 값이지,
> 그 커넥션이 그 경로에만 묶인다는 뜻이 아니다.

---

## 3. 범위 — 첫 마일스톤

**커넥션과 스캔을 세로로 관통한다.** 등록부터 237개 중 236개를 고르는 지점까지가
배포 가능한 상태로 선다.

| 넣는다 | 안 넣는다 |
|---|---|
| 커넥션 등록 · 연결 테스트 · 목록 · 단건 · 수정 · 삭제 | 실제 수집(바이트 옮기기) · 배포(outbound) |
| **같은 경로의 최근 스캔 이어 쓰기** (§7) | Job 생성 · Job 이름·상태·실행 이력 · **`scans.job_id`** |
| **스캔. 시작 · 진행 조회 · 취소 · 재실행 · 항목 목록 · 선택** | 버려진 스캔 **자동 정리** (§17) |
| 유형 **`postgres` · `ftp`** 실제 구현 | 나머지 7종 (구조만 열어 둔다) |
| 저장소 · 마이그레이션 · 헬스 · OpenAPI · Dockerfile | 상태 감시 워커 · **CI** (§17) |
| 자기 `docker-compose.yml` 로 도는 통합 테스트 | 오케스트레이터 연동 (`/jobs`) |

**유형을 둘만 만드는 근거가 있다.** 화면설계서 슬라이드 7 은 유형을 `(postgres, ftp)` 로 적었고
슬라이드 8·9 가 그 둘의 접속 정보 화면이다. 다만 목록 목업에는 **9종**이 보인다
(PostgreSQL · MySQL · Oracle · MS SQL · FTP · SFTP · NAS · S3 · API).
**늘어나는 것이 확실하므로 구조는 9종을 견디게 짓고, 구현은 둘만 한다.**

> 이 어긋남(슬라이드 7 = 2종 vs 목록 목업 = 9종)은 **회의 안건이다.** §18 에 열어 둔다.

---

## 4. 독립성 — 이 서비스가 지키는 것

**떼어내면 그대로 저장소가 된다**는 것이 판정 기준이다. 이 폴더를 통째로 복사해 다른 곳에
두었을 때 그대로 서지 않으면 독립이 아니다.

| 규칙 | 틀렸다면 무엇을 보고 아는가 |
|---|---|
| 루트 `pyproject.toml` 의 워크스페이스 **멤버가 아니다** | `members` 목록에 이 폴더가 들어가 있다 |
| 루트 `Makefile` 의 `MODULES` 에 **없다** | `make install-modules` 가 이 폴더를 건드린다 |
| **자기 `.env`** 를 읽는다. 루트 `.env` 를 안 본다 | 루트 `.env` 를 지웠는데 이 서비스가 뜬다 |
| **`ardp-core` 를 import 하지 않는다** | `pyproject.toml` 의 의존성에 `ardp-core` 가 있다 |
| **자기 `uv.lock`** 을 갖는다 | 이 폴더에 `uv.lock` 이 없다 |
| 테스트가 **이 폴더 안**에서 완결된다 | `pytest` 를 이 폴더에서 돌렸는데 리포 루트를 찾는다 |
| 화면설계 근거를 **자기 `docs/` 에 사본으로** 갖는다 | 설계문서가 리포 루트의 pptx 를 상대경로로 가리킨다 |

**`backend/` 안에 있지만 멤버가 아니다.** 폴더 위치가 그 사실을 못 말하므로
**두 곳에 명시한다**: 루트 `pyproject.toml` 의 `[tool.uv.workspace] exclude` 한 줄과
이 서비스의 `README.md` 첫 문단.

> `members` 는 글롭이 아니라 여섯 개를 명시한 목록이고 `MODULES` 도 그렇다.
> 그래서 폴더를 더해도 자동으로 빨려 들어가지는 않는다. `exclude` 는 안전장치가
> 아니라 **선언**이다. 적지 않으면 다음 사람이 `backend/` 안에 있다는 이유로 멤버로 읽는다.

**기존 `backend/ardp-connector` 와 포트가 겹치지 않게 한다** (`8100` → 이 서비스는 `8110`).
교체는 나중에 `.env` 의 URL 한 줄로 한다.

---

## 5. 폴더와 스택

```
backend/ardp-connector/
├── CLAUDE.md                  이 서비스의 지침서 (여기서 작업할 때 읽힌다)
├── README.md                  무엇인가 · 어떻게 띄우나 · 실패 모드 · «멤버가 아니다»
├── pyproject.toml             자기 의존성 (배포명 ardp-connector, 임포트명 src)
├── uv.lock                    자기 락파일
├── .env.example               자기 설정
├── Dockerfile                 멀티스테이지
├── docker-compose.yml         로컬 의존물 — Postgres. 통합 테스트가 이 위에서 돈다
│                              (FTP 는 인프라를 안 쓴다 — pyftpdlib 로 테스트 프로세스 안에서 뜬다)
├── schema/                    001_….sql · 002_….sql — 앞으로만 더한다. 패키지 «밖»이다
├── docs/
│   ├── contract/api.md        API 계약 명세 (사람이 쓰는 정본)
│   └── design/                설계문서 + screens/ (화면 캡처 사본)
├── src/
│   ├── api/app.py             앱 조립 · 라이프사이클 (기동 시 스캔 복구, §12)
│   ├── config.py              pydantic-settings
│   ├── db.py                  asyncpg 풀 · 트랜잭션
│   ├── migrate.py             .sql 파일을 순서대로 적용 (§8)
│   ├── domain.py              dataclass — 프레임워크를 모른다
│   ├── enums.py               ConnectionStatus · ScanStatus
│   ├── schemas.py             요청/응답 (pydantic)
│   ├── api/                   connections · connection_types · scans · health · errors
│   ├── services/              connections · scans
│   ├── repositories/          SQL 상수 + 행→도메인 매핑
│   ├── drivers/               base · registry · postgres · ftp
│   └── logging.py             구조화 로그 · request-id
└── tests/{unit,integration,contract}/
```

**임포트명은 `src` 다.** 패키지를 `src/` 자체로 두어 `ardp-app-api` 와 배치를 맞췄다.
배포명만 `ardp-connector` 다.

| | 선택 | 왜 |
|---|---|---|
| 런타임 | **Python 3.12** | 기존 3.11 에 묶일 이유가 없다 |
| 웹 | **FastAPI + pydantic v2** | OpenAPI 가 코드에서 나오므로 계약을 손으로 유지하지 않는다 |
| DB | **asyncpg + SQL 직접** | ORM 을 두지 않는다. SQL 이 코드에 그대로 보이는 것이 이 서비스의 선택이다 (§8) |
| 마이그레이션 | **번호 매긴 `.sql` + 자체 `migrate` 명령** | Alembic 은 SQLAlchemy 위에 선다. ORM 을 빼면서 그것만 남기면 SQLAlchemy 를 다시 끌고 온다 |
| `postgres` 드라이버 | **asyncpg 를 그대로 쓴다** | 우리 DB 에 이미 쓰는 것이다. probe 전용으로 하나 더 들이면 같은 일을 하는 라이브러리가 두 벌이 된다 |
| `ftp` 드라이버 | `ftplib` (표준 라이브러리) | **blocking 이다** → `asyncio.to_thread` 로 감싼다. 안 감싸면 FTP 하나가 안 붙는 동안 이벤트 루프가 멈춘다. **`sftp` 는 별개 유형이다.** 목업의 TYPE 배지에 `FTP` 와 `SFTP` 가 따로 있다 |
| ID 생성 | `bigint GENERATED ALWAYS AS IDENTITY` | DB 가 발급하므로 앱이 빠뜨릴 수 없다. 애초에 UUID v7 을 고른 이유(시간순이라 인덱스가 안 쪼개진다)는 20만 행 규모에서 v4 와 차이가 없었다(20.10s vs 19.97s). 인덱스가 통째로 메모리에 들어가 삽입 순서가 비용이 되지 않기 때문이다. id 에서 생성 시각을 읽는다는 장점도 `created_at` 이 이미 있어 값이 없다 |
| 검사 | **pytest · testcontainers · ruff · mypy** | 테스트가 자기 컨테이너를 띄우므로 떼어내면 그대로 동작한다는 것이 실증된다 |

### 설정 — **코드에 박힌 숫자를 두지 않는다**

소스는 **이 폴더의 `.env` 하나**다 (§4). `pydantic-settings` 로만 읽고 `os.getenv` 를 쓰지 않는다.
접두사는 `CONNECTOR_`. **여기 있는 키는 전부 `.env.example` 에도 적는다.**
안 적으면 다음 사람이 그 키의 존재를 코드를 읽어서 알게 된다.

**기본값이 없는 것 = 없으면 안 뜬다.** 조용히 기동하는 쪽이 더 나쁘다. 로컬에서만 동작하는 상태가 되기 때문이다.

| 키 | 기본 | 무엇 |
|---|---|---|
| `CONNECTOR_PG_DSN` | **없음** | 이 서비스의 저장소. 계정과 호스트가 전부 여기 실린다 |
| `ARDP_CONNECTOR_PG_POOL_MIN` · `_MAX` | `1` · `10` | 커넥션 풀 |
| `ARDP_CONNECTOR_PORT` | `8110` | 기존 `ardp-connector`(8100)와 겹치지 않게 |
| `ARDP_CONNECTOR_LOG_LEVEL` | `INFO` | |
| `ARDP_CONNECTOR_SOURCE_TIMEOUT_SECONDS` | `10` | 연결 테스트와 스캔이 원천에 붙잡고 있는 최대 시간 |
| `ARDP_CONNECTOR_PROBE_WARN_LATENCY_MS` | `1000` | **이 값을 넘으면 `status = warning`** 이다. 목업의 `응답 지연 1.8s` (§6) |
| `ARDP_CONNECTOR_MAX_CONCURRENT_SCANS` | `4` | 동시에 도는 스캔 수 (§12) |
| `ARDP_CONNECTOR_SCAN_BATCH_SIZE` | `500` | 배치 크기 (§12) |
| `ARDP_CONNECTOR_SCAN_FLUSH_SECONDS` | `5` | **취소 버튼의 최대 반응 시간이기도 하다** (§12) |
| `ARDP_CONNECTOR_SCAN_MAX_ITEMS` | `200000` | 넘으면 스캔을 `failed` 로 끊는다. 아래 참고 |
| `ARDP_CONNECTOR_SCAN_MAX_DEPTH` | `20` | 디렉터리 깊이 상한 |
| `ARDP_CONNECTOR_PAGE_SIZE_DEFAULT` | `10` | 목업의 페이지당 10개 |
| `ARDP_CONNECTOR_PAGE_SIZE_MAX` | `200` | 상한이 없으면 목록 하나가 메모리를 정한다 |

**전용 스키마 이름(`connector`)은 설정이 아니라 결정이다.** §8 이 이미 그렇게
정했고, 아무도 바꾸지 않을 값을 위해 식별자 보간(SQL 문자열 조립)의 비용을
치를 이유가 없어 `.env` 로 빼지 않는다.

**상한을 두는 이유가 있다.** 고객이 `/` 를 경로로 넣으면 스캔이 끝나지 않는다. 목업의
Source 설정 표에 **경로가 `/` 인 줄이 실제로 있다**(`백업 NAS`). 상한 없이 두면
그 스캔 하나가 커넥터를 붙잡는다. 넘으면 **`failed` 로 끊고 이유를 남긴다.**
조용히 잘라내고 237개라고 응답하면 그것은 거짓 정보다.

> **호스트 화이트리스트를 두지 않는다.** 고객이 Host 를 직접 넣고 우리 서버가
> 그 주소로 접속하러 가므로, 화면이 원리상 포트 스캐너가 될 수 있다(SSRF).
> 그럼에도 두지 않는 이유는 **등록하는 사람이 이미 그 망의 운영자**이기 때문이다.
> 자기가 접근할 수 있는 망을 자기가 두드리는 것이라 얻는 것이 없고,
> 비어 있으면 전부 거절하는 방식은 설정하지 않은 환경에서 아무것도 등록 못 하는 마찰만 남는다.
>
> **이 판단은 전제 하나에 걸려 있다.** 등록하는 사람이 그 망에 이미 접근할 수 있다는 전제다.
> 여러 고객이 같이 쓰게 되거나 등록 권한이 넓어지면 **다시 필요하다.** §18 에 적어 둔다.

---

## 6. 도메인 모델 — 커넥션

| 필드 | 뜻 |
|---|---|
| `id` | `bigint GENERATED ALWAYS AS IDENTITY`. DB 가 발급하며 앱은 id 를 만들지 않는다 |
| `name` | 유일하다. 화면이 이름으로 찾는다 |
| `connection_type` | `postgres` · `ftp` 등이며 **레지스트리가 검증한다** (§9) |
| `direction_type` | `source` · `destination`. 수집해 오는 원천인지 결과를 내보내는 목적지인지다 |
| `config` | 유형별 접속정보. **비밀번호는 여기 없다** |
| `secret` | 비밀번호·액세스 키. **`config` 밖에** 분리해서 저장한다. MVP 범위에서는 평문이다 (§18) |
| `status` | `unverified` · `ok` · `warning` · `error` |
| `last_tested_at` · `last_latency_ms` · `last_error` | 마지막 연결 테스트의 결과 |
| `description` · `created_at` · `updated_at` | |

### 상태 네 값을 어떻게 채우나

화면은 `정상 · 확인 필요 · 오류 · 미확인` 넷을 보여주는데, 서버가 실제로 아는 것은
**마지막 테스트 결과 하나**다. 그 하나에서 넷을 만든다.

| 화면 | 값 | 서버가 아는 근거 |
|---|---|---|
| 미확인 | `unverified` | `last_tested_at is null` 이며 목업의 연결 테스트 전 상태다 |
| 정상 | `ok` | 마지막 테스트 성공 |
| 오류 | `error` | 마지막 테스트 실패 + `last_error` (목업의 `401 Unauthorized`) |
| 확인 필요 | `warning` | 성공했지만 **응답이 `ARDP_CONNECTOR_PROBE_WARN_LATENCY_MS` 초과** (목업의 `응답 지연 1.8s`) |

**목업의 `Credential 만료 예정`은 첫 판에서 만들지 않는다.** 만료일을 어디서도
받지 않으므로 서버가 알 방법이 없다. **모르는 것을 화면에 채우지 않는 것**이
여기서의 규칙이다. 채우면 그 결과는 거짓이다.

`status` 는 **저장한다**(매번 파생하지 않는다). 화면에 상태 전체 필터가 있어 DB 에서
걸러야 하고, 기록하는 경로가 테스트 결과를 남길 때 **하나뿐**이라 두 진실이 생기지 않는다.

---

## 7. 도메인 모델 — 스캔

### 스캔 하나 = (커넥션, 경로) 를 한 번 훑은 것 + 사용자가 고른 것

화면의 Source 설정 표 한 줄이 스캔 하나다.

| 화면 열 | 스캔의 무엇 |
|---|---|
| Source 이름 | 커넥션 이름 (조인해서 낸다) |
| 경로 | `scan.source_path` |
| 상태 | `scan.status` 이며 `완료` · `연결 오류` · `스캔중` 이다 |
| 요약 | `237개 파일 (1.2 GB)` = `item_count` · `total_bytes` |

### `ScanStatus`

```
queued ──▶ running ──┬──▶ done         목록이 다 만들어졌다
                     ├──▶ failed       원천에 못 붙었다 · 훑다가 깨졌다
                     └──▶ cancelled    사용자가 「취소」를 눌렀다

                        ──▶ interrupted  프로세스가 죽어서 끊겼다 (§12)
```

**`failed` 와 `interrupted` 를 나눈다.** 앞의 것은 원천에 문제가 있다는 뜻이고 뒤의 것은
우리가 재시작했다는 뜻이다. 화면이 보여줄 말이 다르고, 사람이 할 일도 다르다.
앞엣것은 접속 정보를 고쳐야 하고 뒤엣것은 그냥 다시 누르면 된다.

### 스캔은 **관찰이고, 관찰은 덮어쓰지 않는다**

Source 추가를 누를 때마다 `con_scans` 행이 하나 생긴다. 같은 (커넥션, 경로) 여도
**공유하지 않는다.** 공유하면 Job A 에서 4개를 고르고 Job B 에서 다른 걸 고를 때
선택이 서로를 덮어쓴다.

**Scan 재실행도 새 행을 만든다.** 같은 행 안에서 항목을 갈아엎지 않는다.

```
2026-08-24  Job A 가 이 스캔의 236개로 돌았다
2026-09-01  누가 같은 경로를 재실행했다
```

같은 행을 갈아엎으면 **두 번째 줄이 첫 번째 줄의 작업 내역을 지운다.**
Job A 가 그때 어떤 결과로 실행됐는지 아무도 답할 수 없게 된다.
스캔은 **그 시점에 무엇이 있었는가의 기록**이고, 기록은 덮어쓰는 것이 아니다.

재실행 응답은 새 `scan_id` 를 돌려주고, 새 행의 항목은 전부 선택된 상태로
시작한다 (아래).

### 커넥터는 Job 을 모른다 — 그리고 그것을 흉내내지 않는다

`con_scans` 에 `job_id` 를 **두지 않는다.** 스캔은 Job 없이 완결되는 동작이다.
원천에 접속해서 무엇이 있는지 보고 고른다는 것은 그 자체로 말이 된다.

**브라우저를 꺼도 이어서 작업하는 것을 `job_id` 로 풀려는 유혹이 있는데, 그것은 안 된다.**
Job 생성 마법사에 있는 것을 세어 보면 여섯이고 그중 **둘만 커넥터의 것**이다.

| 마법사의 단계 | 누구 것 |
|---|---|
| Job 이름 | 커넥터는 모른다 |
| **Source 설정 (스캔)** | **커넥터** |
| **파일 선택** | **커넥터** |
| 수집 옵션 | 압축 포함은 조회 필터(위)이고, 자동 실행은 Job 의 것이다 |
| 분석 옵션 · Destination 설정 | 커넥터는 모른다 |

스캔에 소유자를 줘도 **나머지 넷을 잃으면 마법사는 못 이어진다.** 이어하기가
진짜 필요하면 **Job 이 draft 로 서버에 있어야** 하고, 그것은 Job 을 소유한 쪽의
설계다. 커넥터가 컬럼 하나로 흉내 낼 수 있는 것이 아니다.

**커넥터가 할 일은 그보다 작다. 스캔을 잃지 않게 두고 다시 찾을 수 있게 해 주는 것이다.**

### 같은 경로의 최근 스캔을 **이어 쓴다**

스캔이 도는 중에 브라우저를 닫아도 **스캔은 서버에서 끝까지 돈다** (§12).
결과는 남는데 화면이 `scan_id` 를 잃어서 아무도 보지 못한다. 그것을 이렇게 푼다.

```
Source 추가 → 커넥션「고객상담 NAS」· 경로「/data/consulting」→ 선택
   ↓
GET /scans?connection_id=cn-1&source_path=/data/consulting&status=done
   ↓
「이 경로를 2시간 전에 스캔한 결과가 있습니다 — 237개 파일 (1.2 GB).
  [이어서 쓰기]   [새로 스캔]」
```

| | |
|---|---|
| **어느 것이 내 스캔인지 헷갈릴 일이 없다** | 커넥션과 경로가 이미 특정되어 있다. 스캔 목록을 통째로 보여주는 것이 아니다 |
| **고아가 쓰레기가 아니라 캐시가 된다** | 10분짜리 NAS 스캔을 다시 안 돌려도 된다 |
| **낡았는지는 서버가 정하지 않는다** | 2시간 전이라는 정보를 함께 주고 **사용자가 판단한다.** 서버가 기준을 정하면 그것이 또 하나의 설정이 되고, 원천마다 답이 다르다 |

**이 동선은 화면설계서에 없다.** 작은 추가지만 없으면 스캔이 보이지도 지워지지도
않는 값이 되므로, §16 에 근거 없음으로 적고 §18 에 올린다.

### 이 결정을 언제 뒤집나

**Job 이 draft 로 서버에 사는 것이 정해지는 날**이다. 그때 `scans.job_id` 컬럼을
더하면 되고, 그것은 앞으로 가는 마이그레이션이라 안전하다 (§8).
지금 미리 넣어 봐야 **채울 사람이 없고**, 채울 사람이 생기는 시점에 그쪽 설계도
같이 정해진다.

### 선택은 커넥터가 저장한다

`scan_items.is_selected` 컬럼이다. 프론트가 들고 있게 하면 새로고침·브라우저 닫기에
237개 중 236개를 다시 고르게 된다.

> 대가는 이렇다. Job 이 생기기 전에 무엇을 처리할 것인가가 커넥터에 존재하게 된다.
> Job 이 생긴 뒤에는 그것이 두 곳에 있게 된다. 그때 어느 쪽이 정본인지는 §18 에 미정으로 올린다.

### 재실행하면 모든 항목이 다시 선택된 상태로 시작한다

**사용자 결정이다.** `scan_items.is_selected` 의 기본값이 `true` 다
(§8, 마이그레이션 006). 새 스캔이 만든 항목은 선택된 채로 들어오고,
재실행도 다르지 않다.

**예외가 하나 있다. 압축 파일은 선택되지 않은 채로 들어온다.** 압축은 목록에서
기본으로 숨기는데(조회 필터, 아래) 선택까지 켜 두면 화면이 파일 200개를
보여주면서 선택 236개라고 표시한다. 그러면 **사용자가 한 번도 본 적 없는
36개가 선택된 채로 다음 단계에 넘어간다.** 숨기는 것과 고르는 것이 어긋나면
보여주는 수와 실제가 영원히 안 맞는다.

기본값이 선택하지 않는 것일 뿐 선택할 수 없는 것은 아니다. 필터를 켜면 목록에 나오고 직접
고를 수 있다. 컬럼 기본값은 `true` 로 둔다. 일반 항목은 선택된 상태로
시작한다는 규칙은 여전히 유효하고, `_INSERT_ITEMS` 가 압축이라는 예외를 명시한다.

이전에는 재실행할 때 이전 스캔의 선택을 `source_path` 로 맞춰 옮겨 담았다
(`copy_selection`). 기본값이 `true` 로 바뀐 뒤에는 그 로직이 **오히려 틀린
결과**를 낸다. 이전에 일부러 해제해 둔 항목까지 다시 선택되기 때문이다.
그래서 이어받기 자체를 없앴다. 필요해지면 되돌린다. §18 에 미정으로 남긴다.

### 압축 파일 포함 여부는 스캔 옵션이 아니라 **조회 필터**다

목업의 수집 옵션 가운데 압축 파일 포함 토글은 File 선택 목록 **아래**에 있다.
이것을 스캔 옵션으로 만들면 토글 한 번에 237개를 다시 훑어야 한다.

**스캔은 압축 파일도 다 담고, `is_archive` 로 표시만 해 둔다.** 목록 조회가
`include_archives=false` 면 거른다. 토글이 즉시 반영되고 재스캔이 없다.

> 함께 있는 자동 실행 토글은 **커넥터의 것이 아니다.** 스캔이 끝나면 Job 을 자동으로
> 실행하는 것은 Job 의 행동이다. 여기서는 아무것도 하지 않는다.

### 스캔이 찾는 것은 파일이 아니라 **항목(item)** 이다

**DB 커넥션이면 파일 목록이 아니라 테이블 목록이 나와야 한다.**
그래서 이름을 `scan_files` 가 아니라 **`scan_items`** 로 둔다. 9종 중에는
파일도 테이블도 아닌 것(`API`)도 있고, 코드가 파일이라고 부르는 순간
읽는 사람이 매번 번역해야 한다.

### 컬럼은 **공통 여섯**이다 — 유형별 테이블도 jsonb 도 두지 않는다

이 서비스가 하는 일은 **목록을 보여주는 것**이다. 수집은 다음 마일스톤의
별도 모듈이다 (§17). 그러면 화면이 요구하는 것을 세면 여섯이고,
**두 유형이 그 여섯 안에 다 들어간다.**

| 컬럼 | 무엇 | `ftp` | `postgres` |
|---|---|---|---|
| `source_path` | **원천 안에서의 주소.** 스캔 안에서 유일하다 | 절대 경로 | `schema.table` |
| `name` | 화면의 주 이름 | 파일 이름 | 테이블 이름 |
| `item_type` | 종류다. **소문자로 저장하며** 화면이 대문자로 보여준다 | `csv` · `json` · `zip` | `table` · `view` |
| `size_bytes` | 크기. **모르면 `null`** | 바이트 | `pg_total_relation_size` |
| `modified_at` | 마지막 변경. **모르면 `null`** | mtime | **`null`** |
| `is_archive` | 압축인가 | `zip`·`tar` 이면 true | 언제나 false |

**전부 진짜 컬럼이다.** 필터·정렬·합계·조인이 전부 SQL 로 되고, 인덱스를 건다.

| 안 하는 것 | 왜 |
|---|---|
| **유형별 자식 테이블** (`scan_file_items`·`scan_table_items`) | 지금 유형별로 다른 필드가 없다. 만들면 선택·재스캔·취소 로직이 유형 수만큼 복제되거나 조인이 늘 붙는다 |
| **`attributes` jsonb** | 여섯이 전부 진짜 컬럼으로 표현된다. jsonb 는 인덱스도 타입 검증도 못 준다 |

**나중에 유형 고유 필드가 정말 필요해지면 컬럼을 더한다.** 컬럼 추가는
앞으로 가는 마이그레이션이라 안전하다 (§8). 지금 없는 요구에 맞춰 구조를
먼저 짓지 않는다. 그런 구조는 요구가 왔을 때 대체로 맞지 않는다.

> **`row_estimate`(행 수)를 지금 넣지 않는 이유가 그것이다.** 그것이 필요해지는
> 것은 DB 수집이 CSV 로 간다는 다음 마일스톤이고, 그때 CSV 예상 크기를 어떻게
> 셀지와 같이 정해야 한다. §18 에 미정으로 올린다.

### 샘플 — 같은 테이블에 두 유형이 어떻게 앉나

**FTP 커넥션을 `/data/consulting` 으로 스캔**

| source_path | name | item_type | size_bytes | modified_at | is_archive | is_selected |
|---|---|---|---|---|---|---|
| `/data/consulting/customer_2026_07.csv` | `customer_2026_07.csv` | `csv` | 260046848 | `2026-07-20 10:15` | false | **true** |
| `/data/consulting/상담이력_2026_06.json` | `상담이력_2026_06.json` | `json` | 117440512 | `2026-07-18 14:22` | false | **true** |
| `/data/consulting/archive_2025.zip` | `archive_2025.zip` | `zip` | 536870912 | `2025-12-31 23:59` | **true** | false |

**PostgreSQL 커넥션을 `public` 으로 스캔**

| source_path | name | item_type | size_bytes | modified_at | is_archive | is_selected |
|---|---|---|---|---|---|---|
| `public.customers` | `customers` | `table` | 260046848 | **null** | false | **true** |
| `public.orders` | `orders` | `table` | 88080384 | **null** | false | **true** |
| `public.v_active_users` | `v_active_users` | `view` | **null** | **null** | false | false |

**모르는 것을 0 이나 오늘로 채우지 않는다.** 0 바이트와 알 수 없다는 것은 다른 사건이고,
채우면 합계(`237개 · 1.2 GB`)가 조용히 틀려진다. 화면은 빈 칸을 보여주면 된다.

### 화면은 이 여섯을 유형마다 다른 이름으로 보여준다

컬럼은 같아도 부르는 말이 다르다. 그래서 드라이버가 **무엇을 어떤 이름으로 보여줄지**를
선언하고, `GET /connection-types` 가 폼 스키마와 같이 내보낸다 (§9a).

```python
Column = {"field": "modified_at", "label": "수정일", "type": "datetime"}
#  field ∈ scan_items 의 컬럼 이름
#  type  ∈ text | bytes | datetime | number   — 화면이 포맷을 정하는 근거
```

| | 드라이버가 선언하는 표 |
|---|---|
| `ftp` | 파일명(`name`) · 경로(`source_path`) · 형식(`item_type`) · 크기(`size_bytes`) · 수정일(`modified_at`) |
| `postgres` | 테이블명(`name`) · 스키마.테이블(`source_path`) · 종류(`item_type`) · 크기(`size_bytes`) 이며 **수정일은 뺀다** |

**`postgres` 가 수정일 컬럼을 아예 안 보여주는 것**이 여기서 얻는 것이다.
언제나 빈 칸인 열이 화면에 남지 않는다. 그리고 화면 코드에는
`if type == 'postgres'` 가 없다.

---

## 8. DB 스키마

**전용 schema `ardp`** 에 산다. 같은 Postgres 인스턴스를 쓰되 다른 스키마의
테이블을 보지 않는다. 기존 `public.connection` 과 이름이 부딪히지 않고, 전용 계정으로
접근 범위를 좁힐 수 있다.

### 이름 규칙 — **일곱 개로 고정한다**

이름이 제각각이면 컬럼을 쓸 때마다 그 테이블에서 뭐라고 불렀는지 확인하게 된다.
**API 필드 이름도 컬럼 이름과 같게 둔다.** 다르면 매핑 표가 하나 더 생기고,
그 표가 낡는 순간 조용히 거짓이 된다.

| # | 규칙 | 예 | 어긴 모습 |
|---|---|---|---|
| 1 | **단위를 이름에 담는다** | `size_bytes` · `total_bytes` · `last_latency_ms` · `..._seconds` | `size` 는 바이트인지 KB 인지 코드를 읽어야 안다 |
| 2 | **시각은 `_at` 으로 끝난다** | `created_at` · `last_tested_at` · `finished_at` · `modified_at` | `create_time` |
| 3 | **불린은 `is_` 로 시작한다** | `is_archive` · `is_selected` | `selected` 는 값인지 상태인지 모호하다 |
| 4 | **세는 것은 `_count`, 더한 것은 `total_`** | `item_count` · `selected_count` / `total_bytes` | `total_items` 는 `total_` 이 끝난 개수로 읽혀서 진행 중에 사실과 달라진다 |
| 5 | **줄임말을 쓰지 않는다** | `description` | `desc` |
| 6 | **남의 개념과 헷갈릴 것은 `<개체>_type`** | `connection_type` · `item_type` | `type` 과 `kind` 가 각각 다른 테이블에 |
| 7 | **원천이 부르는 이름에는 `source_`** | `scans.source_path` · `scan_items.source_path` | `path` 와 `source_path` 가 섞여 있기 |

**규칙 6 이 `connections.connection_type` 이라는 겹말을 만드는 것은 알고 있다.**
그래도 그렇게 두는 이유는 두 가지다. 화면이 그것을 **Connection 유형**이라고
부르고, API 응답에서 `{"connection_type": "postgres"}` 가 `{"type": "postgres"}` 보다
**어느 type 인지 묻지 않아도 된다.**

**규칙 7 이 `con_scans` 와 `con_scan_items` 에 같은 이름을 두는 것도 의도한 것이다.**
스캔의 것은 시작점이고 항목의 것은 도착점이지만, **둘 다 원천 안에서의 주소**다.
다른 이름을 주면 그 둘이 다른 개념으로 읽힌다.

```sql
CREATE SCHEMA IF NOT EXISTS ardp;

CREATE TABLE ardp.con_connections (
    connection_id     bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name              text        NOT NULL,
    connection_type   text        NOT NULL,
    direction_type    text        NOT NULL DEFAULT 'source' CHECK (direction_type IN ('source', 'destination')),
    config            jsonb       NOT NULL DEFAULT '{}'::jsonb,
    secret            text,
    description       text        NOT NULL DEFAULT '',
    status            text        NOT NULL DEFAULT 'unverified',
    last_tested_at    timestamptz,
    last_latency_ms   integer,
    last_error        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX connections_name_key  ON ardp.con_connections (name);
CREATE INDEX connections_by_type    ON ardp.con_connections (connection_type);
CREATE INDEX con_connections_by_direction ON ardp.con_connections (direction_type);
CREATE INDEX connections_by_status  ON ardp.con_connections (status);
CREATE INDEX connections_by_created ON ardp.con_connections (created_at DESC);

CREATE TABLE ardp.con_scans (
    scan_id        bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    connection_id  bigint      NOT NULL,
    source_path    text        NOT NULL DEFAULT '',
    status         text        NOT NULL DEFAULT 'queued',
    item_count     integer     NOT NULL DEFAULT 0,
    total_bytes    bigint      NOT NULL DEFAULT 0,
    unknown_size_count integer  NOT NULL DEFAULT 0,
    error          text,
    started_at     timestamptz,
    finished_at    timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX scans_by_connection ON ardp.con_scans (connection_id);
CREATE INDEX scans_by_status     ON ardp.con_scans (status);
CREATE INDEX scans_resumable     ON ardp.con_scans (connection_id, source_path, created_at DESC)
                                 WHERE status = 'done';   -- 「이어 쓰기」가 이것을 탄다

CREATE TABLE ardp.con_scan_items (
    item_id      bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    scan_id      bigint      NOT NULL,
    source_path  text        NOT NULL,   -- 파일이면 경로, 테이블이면 schema.table
    name         text        NOT NULL,
    item_type    text        NOT NULL DEFAULT '',  -- csv | json | zip | table | view
    size_bytes   bigint,                 -- 모를 수 있다. 0 으로 채우지 않는다
    modified_at  timestamptz,            -- 모를 수 있다. DB 유형은 언제나 null
    is_archive   boolean     NOT NULL DEFAULT false,
    is_selected  boolean     NOT NULL DEFAULT true,
    created_at   timestamptz NOT NULL DEFAULT now(),
    updated_at   timestamptz NOT NULL DEFAULT now()   -- is_selected 를 바꾼 시각을 답한다
);

CREATE UNIQUE INDEX scan_items_source_path_key ON ardp.con_scan_items (scan_id, source_path);
CREATE INDEX scan_items_by_type ON ardp.con_scan_items (scan_id, item_type);
CREATE INDEX scan_items_selected ON ardp.con_scan_items (scan_id) WHERE is_selected;
```

**위 블록은 지금 스키마입니다.** 최초 상태가 아닙니다.

전에는 이 자리에 최초 생성 시점의 DDL 을 두고 그 아래 변경 이력 표로 차이를
설명했습니다. 그 구조가 조용히 낡았습니다. `004` 가 더한 `unknown_size_count`
가 표에 안 들어갔고, 아무도 몰랐습니다. **스키마를 파악하러 온 사람이 두 곳을
읽고 머릿속에서 합쳐야 하는 구조는 한쪽이 낡는 순간 틀린 답을 줍니다.**

이제 `tests/integration/test_migrate.py` 가 이 블록을 **실제 DB 스키마와** 대조합니다.
마이그레이션 파일과 비교하지 않습니다. `ALTER` 로 바뀐 것을 볼 수 없기 때문입니다.

무엇이 왜 바뀌어 왔는지는 남깁니다. 결정의 기록이고, 지워지면 왜 평문으로 두었는지에
답할 수 없게 됩니다.

| 무엇 | 최초 | 지금 | 어느 마이그레이션 |
|---|---|---|---|
| `connections.encrypted_secret` | `bytea` (Fernet 암호문) | `secret` `text` (평문, MVP 범위) | `005` 에서 자격증명 암호화를 걷어냈다 (§18) |
| `scans.unknown_size_count` | 없었다 | `integer NOT NULL DEFAULT 0` | `004` 에서 크기를 모르는 항목 수를 따로 세게 했다 (§7) |
| `scan_items.is_selected` 기본값 | `false` | `true` | `006` 에서 재실행 시 선택 이어받기를 없애며 함께 정했다 (§18) |

**FK 제약을 두지 않았습니다.** 처음에는 `scans.connection_id` 와 `scan_items.scan_id`
에 `REFERENCES ... ON DELETE CASCADE` 를 걸었지만, 실제 구현에서는 뺐습니다. 커넥션을
삭제할 때 애플리케이션이 트랜잭션 하나로 항목, 스캔, 커넥션 순서로 직접 지우기 때문에
CASCADE 가 굳이 필요하지 않고, FK 가 없으면 삭제 순서를 코드가 명시적으로 통제할 수
있어 어떤 테이블이 언제 지워지는지 쿼리만 보고 알 수 있습니다. 이 삭제 로직은
`repositories/connections.py` 와 `repositories/scans.py` 에 있습니다.

| 결정 | 왜 |
|---|---|
| **`connection_type` 이 DB enum 이 아니다** | enum 이면 **유형을 추가할 때마다 마이그레이션**이다. 플러그인 설계가 무의미해진다 |
| **`config` 가 jsonb 다** | 유형별로 컬럼을 쪼개면 유형 추가마다 마이그레이션이고, 9종이면 컬럼이 수십 개다 |
| **`secret` 가 `config` 밖에 있다** | 자격증명이 나머지 접속 정보와 섞이면 응답에서 빼는 일이 필드 단위 화이트리스트가 된다. 분리하면 **컬럼 하나를 안 읽으면 끝**이다 |
| **`UNIQUE (scan_id, source_path)`** | 재스캔 때 `source_path` 로 맞춰 선택을 살린다 (§7). 그리고 같은 항목이 두 번 들어오는 것을 DB 가 막는다 |
| **부분 인덱스 `WHERE is_selected`** | 고른 것만 읽는 쿼리가 이 서비스의 목적이다. 237개 중 4개일 때 전체 스캔을 안 한다 |
| **FK 없이 애플리케이션이 자식부터 지운다** | 커넥션을 지우면 스캔과 항목이 같이 가야 한다. FK CASCADE 대신 한 트랜잭션 안에서 순서를 코드가 갖는다 |
| **앞으로만 더한다** | 컬럼 삭제·의미 변경은 파괴적이다. 더하고 두 세대 뒤에 지운다 |

### SQL 을 직접 쓴다 — ORM 을 두지 않는다

**쿼리가 코드에 그대로 보인다.** ORM 을 쓰면 이 화면이 어떤 SQL 을 실행하는지에
답하려고 생성된 쿼리를 로그로 봐야 하고, N+1 은 부하가 걸린 뒤에 발견된다.

| 규칙 | 왜 |
|---|---|
| **SQL 은 `repositories/` 안에 상수로 모은다** | 흩어지면 어떤 쿼리가 도는지 코드를 다 읽어야 안다 |
| **행 → 도메인 매핑을 손으로 쓴다** | ORM 이 해주던 일이다. 컬럼을 더할 때 매핑도 같이 고쳐야 한다 |
| **문자열 조립으로 SQL 을 만들지 않는다** | 값은 언제나 `$1` 파라미터다. 검색어가 들어오는 자리라 더 그렇다 |
| **동적 조건은 있는 것만 덧붙인다** | `q`·`connection_type`·`direction_type`·`status` 는 선택이다. `WHERE ($1 = '' OR …)` 로 뭉치면 인덱스를 못 탄다 |

**폴더 이름이 `repositories/` 인 것은 패턴 이름이지 이 폴더의 성질이 아니다.** 여기가
지키는 성질은 SQL 이 여기에만 있다는 것이고, 그것은 Repository 보다 DAO 의 관심사에
가깝다. Repository 는 원래 저장 방식을 감추는 이름인데 우리는 반대로 드러낸다.
그래도 이름을 바꾸지 않는다. 도메인 객체를 돌려주므로 패턴 기준은 만족하고, 폴더
이름을 바꾸면 기존 문서·테스트·아키텍처 검사가 전부 따라 움직여야 하는데 그 값으로
얻는 것이 이름 하나뿐이다.

### 마이그레이션 — 번호 매긴 `.sql` 과 `migrate` 명령

```
schema/
├── 001_create_schema.sql
├── 002_create_connections.sql
├── 003_create_scans.sql
└── …
```

`python -m src migrate` 가 `ardp.con_migrations` 테이블을 보고
**아직 안 돌린 것만 번호 순서대로** 적용한다. 파일 하나가 한 트랜잭션이다.

| 규칙 | 왜 |
|---|---|
| **DDL 이 `.sql` 파일이다** | 스키마 변경이 diff 로 그대로 보인다 |
| **적용된 번호를 DB 에 기록한다** | 이 DB 가 몇 번까지 적용됐는지를 추측하지 않는다 |
| **이미 적용한 파일은 고치지 않는다** | 고치면 이미 돌린 환경과 새 환경의 스키마가 갈린다. 새 번호로 더한다 |
| **이미지에 같이 실린다** | 배포 전에 그 이미지로 `migrate` 를 돌린다. 패키지 밖이라 휠에는 안 실리고 `Dockerfile` 이 따로 싣는다 |

> `down`(되돌리기)은 만들지 않는다. 운영에서 되돌리는 마이그레이션은 거의 언제나
> 데이터를 잃고, 그 사실은 되돌린 뒤에 안다. 되돌릴 일이 생기면 **앞으로 가는 새 파일**을 쓴다.

### 비밀번호

- 저장: **평문**(사용자 결정, MVP 범위). 이전에는 앱 레벨 대칭 암호화(Fernet)를 뒀으나
  걷어냈다. 운영 배포 전에 되돌려야 하고, 그때 키를 어디서 받을지도 같이 정해야
  한다. §18 에 미정으로 올린다.
- 응답: **필드 자체가 없다.** 마스킹(`****`)이 아니라 **부재**다. 마스킹은 값이 있다는 사실을
  알려주고, 그 다음 사람이 그 자리에 진짜 값을 채워 로그에 흘린다. 평문으로 저장한다고
  응답에 실을 이유는 없다.
- 수정: 비밀번호가 **안 오면 기존 것을 유지**한다. 안 그러면 이름만 고치려다 자격증명이 날아간다.

---

## 9. 드라이버 레지스트리

**유형 하나 = 파일 하나.** 서비스 층은 유형을 모르고 레지스트리에 묻는다.

```python
class Driver(Protocol):
    type: str                          # "postgres"
    label: str                         # "PostgreSQL"  — 화면 뱃지에 그대로
    config_model: type[BaseModel]      # 접속정보 스키마 (secret 은 SecretStr)

    def list_columns(self) -> list[Column]:
        """스캔 목록을 어떤 표로 그릴 것인가 (§7)."""

    def summarize(self, config) -> ConnectionInfo:
        """목록의 두 줄.  ('10.20.14.21:5432', 'Database: telecom_prod')"""

    async def probe(self, config, secret, *, path: str | None = None) -> ProbeResult:
        """붙는가.  path 가 있으면 그 경로까지."""

    def walk(self, config, secret, *, path: str) -> AsyncIterator[ScannedItem]:
        """거기 무엇이 있는가.  «목록만» 만든다 — 바이트를 읽지 않는다."""
```

여기서 네 가지가 따라 나온다.

### (a) `GET /connection-types` 가 **폼과 목록 컬럼을 둘 다** 내보낸다

```json
{ "types": [ { "type": "postgres", "label": "PostgreSQL",
               "config_schema": { … },        // 등록 폼을 그린다
               "list_columns": [ … ] } ] }    // 스캔 목록 표를 그린다
```

**화면은 둘 다 서버 선언에서 그린다.** 유형이 9종이면 폼 9벌 + 표 9벌을 프론트에
손으로 박는 것이 곧 두 벌 관리이고, 필드 하나가 늘 때마다 양쪽을 고치게 된다.
그리고 한쪽만 고쳐지는 사고가 난다.

**`list_columns` 가 여기 함께 있는 이유가 있다.** 화면은 커넥션의 유형을 이미 알고 있고,
스캔 목록을 열기 전에 표의 머리를 그려야 한다. 목록 응답마다 컬럼을 실어 보내면
같은 것이 237번 왕복한다.

### 유형별 `config` 필드

`connections.config` 는 jsonb이고, 유형마다 실제 모양은 각 드라이버의
`config_model` 이 정합니다.

- **정본은 `config_model` 입니다.** 아래 표는 그것을 읽기 쉽게 옮긴 것이고,
  코드와 어긋나면 코드가 옳습니다. 실행 중인 서버에서는 `GET /connection-types` 가
  같은 내용을 JSON Schema로 돌려줍니다.
- **비밀번호는 `config` 에 없습니다.** 별도 컬럼에 저장되며 응답에도 나오지
  않습니다.

#### `ftp` — `src/drivers/ftp.py` 의 `FtpConfig`

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `host` | string | O | | 예: ftp.company.internal |
| `port` | integer | X | `21` | |
| `base_path` | string | O | | 예: /incoming/data |
| `username` | string | O | | 예: data_user |
| `is_passive` | boolean | X | `true` | 방화벽 환경에서 서버가 전달한 포트를 쓴다 |

#### `postgres` — `src/drivers/postgres.py` 의 `PostgresConfig`

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `host` | string | O | | 예: db.company.internal |
| `port` | integer | X | `5432` | |
| `database` | string | O | | 예: customer_db |
| `schema_name` | string | X | `public` | 예: sales. 등록할 때 읽기 권한을 이 스키마로 확인합니다 |
| `username` | string | O | | 예: readonly_user |
| `is_ssl` | boolean | X | `true` | 암호화된 연결을 사용합니다 |

**스키마는 여기 없다.** 이 DB 에 이 계정으로 접속한다는 것과 그 안의 어느 스키마를
볼 것인가는 다른 질문이고, 뒤엣것은 스캔할 때마다 달라진다. 그래서 스키마는
`POST /scans` 의 `source_path` 로 받고, 생략하면 `public` 을 본다.

커넥션에 두면 스키마 하나당 커넥션을 하나씩 등록하게 된다. 같은 DB 를 가리키는
커넥션이 여럿 생기면 **비밀번호가 바뀔 때 몇 개를 고쳐야 하는지 아무도 모른다.**

여기서 따라 나오는 것이 하나 더 있다. `probe(path=None)` 은 **스키마를 보지
않는다.** 대신 `public` 을 확인하면 public 이 없는 DB 가 접속 실패로 보고되고,
화면은 그것을 접속 정보가 틀린 것으로 읽어 비밀번호를 다시 입력하게 한다.

#### `jira` — `src/drivers/jira.py` 의 `JiraConfig`

| 필드 | 타입 | 필수 | 기본값 | 설명 |
|---|---|---|---|---|
| `host` | string | O | | 예: jira.company.internal. 호스트명만 넣습니다 |
| `port` | integer | X | `443` | |
| `context_path` | string | X | `""` | 브라우저 주소가 …/jira/secure/Dashboard.jspa 면 `/jira` 입니다 |
| `username` | string | O | | 예: docbot |
| `is_ssl` | boolean | X | `true` | https 로 접속합니다 |
| `verify_ssl` | boolean | X | `true` | 서버 인증서를 검증합니다. 체인이 불완전한 서버는 끕니다 |
| `project` | string | O | | 예: XM. 등록할 때 읽기 권한을 이 프로젝트로 확인합니다 |
| `statuses` | array | X | `[]` | 수집할 이슈 상태입니다. 비우면 모든 상태입니다 |

**프로젝트가 여기 있다.** PostgreSQL 의 스키마와 다르다. 저쪽은 DB 하나에 스키마가
여럿이라 커넥션이 늘어나는 것을 막으려고 뺐지만, 여기서는 프로젝트마다 커넥션을
두는 것이 의도한 모델이다. 등록할 때 그 프로젝트를 읽을 수 있는지 확인한다.

**비밀번호는 `secret` 으로 따로 간다.** 이 서버는 6.4.9 라 API 토큰이 없고 아이디와
비밀번호를 쓴다.

### (b) `summarize()` 가 목록의 두 줄을 서버가 만든다

목록의 `10.20.14.21:5432` / `Database: telecom_prod` 는 유형마다 모양이 다르다.
유형을 아는 곳이 서버뿐이므로 화면이 조립하면 **유형별 분기가 프론트에 생긴다.**

### (c) `probe(path=…)` — 연결 테스트는 두 층이다

Job 화면의 선택 시 경로까지 테스트한다는 안내가 그 사실을 말한다.

| | 무엇을 확인 |
|---|---|
| `path` 없음 | 접속되는지 확인한다. 접속과 인증까지다 |
| `path` 있음 | **그 경로를 쓸 수 있는지 확인한다.** 목록을 읽을 수 있는가 |

### (d) `walk()` 이 **제너레이터**다 — 목록을 통째로 모으지 않는다

파일을 하나씩 흘려보내고, 서비스가 배치로 모아 DB 에 쌓는다 (§12).
리스트로 돌려주면 20만 개짜리 원천에서 커넥터가 그 목록 때문에 죽는다.

**심볼릭 링크를 따라가지 않는다.** NAS 에는 상위를 가리키는 링크가 흔하고,
따라가면 같은 파일이 여러 경로로 중복되거나 순환에 빠진다.

**유형별 분기는 드라이버 안에서 끝난다.** 서비스 층에 `if type == …` 이 생기면
레지스트리를 둔 값이 사라진다.

### 새 유형을 더할 때

1. `drivers/<유형>.py` 하나를 쓴다 (`config_model` · `summarize` · `probe` · `walk`).
2. `registry.py` 에 한 줄 등록.
3. **마이그레이션 없음. 프론트 수정 없음.**

---

## 10. API — 커넥션

**리소스가 기본이고, CRUD 로 표현되지 않는 것만 동작 이름을 쓴다.**

| 메서드 · 경로 | 무엇 | 화면 근거 |
|---|---|---|
| `GET /connection-types` | 유형 목록 + 폼 스키마 | 유형을 선택하면 입력 항목이 표시된다 |
| `POST /connections/test` | 연결 테스트이며 **저장하지 않는다** | 등록 폼의 연결 테스트 |
| `POST /connections` | 등록 | 등록 버튼 |
| `GET /connections` | 목록이며 `q` · `connection_type` · `direction_type` · `status` · `page` · `size` 를 받는다 | 목록 화면 |
| `GET /connections/{id}` | 단건 조회 | 수정을 클릭할 때 폼을 채운다 |
| `PATCH /connections/{id}` | 수정 | 수정 버튼 |
| `DELETE /connections/{id}` | **삭제하며 실제로 지운다** | 화면 근거 없음 (§16) |
| `POST /connections/{id}/test` | 등록된 커넥션 재테스트 (`path` 선택) | Job 화면의 선택 시 경로까지 테스트 |
| `GET /health` · `GET /ready` | liveness 와 readiness | 해당 없음 |

**경로가 곧 이름이다.** 오퍼레이션마다 손으로 이름을 따로 붙이지 않고, 별도 번호
체계(`CN-IF-001` 류)도 두지 않는다. 같은 것에 이름이 둘이 되면 어긋나는 날
어느 쪽이 옳은지 실행해 봐야 알게 된다.

> `operationId` 는 OpenAPI 의 필수 요소라 **안 적어도 FastAPI 가 만든다**
> (`create_connection_connections_post` 형태). 그것을 기본값 그대로 쓴다.

**경로에 버전을 붙이지 않는다.** 이 서비스는 리소스 이름부터 시작한다 (`/connections`).
게이트웨이가 앞에 무엇을 붙여 중계하든 그것은 게이트웨이의 일이고, 서비스가 자기 경로에
그 사정을 적으면 **같은 것이 두 곳에 적힌다.** 대가(호환을 깰 때 도망갈 자리가 없다)는
§18 에 미정으로 올린다.

### 페이지네이션은 오프셋이다

**화면을 그대로 옮긴 것이 아니라 근거가 있다.** 화면이 `1 2 3 4 5` 와 `총 42개` 를
그리려면 **총 개수와 페이지 점프**가 필요하고, 커서는 둘 다 못 준다. 그리고 커넥션은
사람이 손으로 등록하는 것이라 수만 건이 될 일이 없어 오프셋의 성능 문제가 생기지 않는다.

```json
{ "items": [ … ], "page": 1, "size": 10, "total": 42, "total_pages": 5 }
```

### 연결 테스트의 응답

```json
{ "connected": true, "latency_ms": 96, "checked_at": "2026-08-24T02:11:00Z",
  "detail": "…", "path_checked": true }
```

**접속하지 못해도 `200` 이다.** 테스트해 봤는데 되지 않았다는 것도 정상 응답이다. 5xx 로 만들면
화면이 서버가 고장 난 것으로 보여준다. 실제로는 고객의 설정 문제인데도 그렇다.

### 검색

`q` 는 **이름 또는 접속 정보**를 본다 (목업의 Connection 이름 또는 접속 정보 검색에 해당한다).
구현은 `name ILIKE` **OR** `config::text ILIKE`. 자격증명은 `config` 밖에 있으므로
검색이 비밀번호를 조회하지 않는다. §8 에서 분리한 것이 여기서 값을 한다.

### 삭제 — 진짜로 지운다

`DELETE /connections/{id}` → `204`. 없으면 `404`. **`deleted_at` 을 찍는 soft delete 가
아니다.** 지운 것이 목록에 보이지 않으면서 이름 유니크 제약은 계속 잡고 있는 상태가 되고,
고객은 지웠는데 같은 이름으로 다시 만들 수 없는 상황을 만난다.

스캔과 항목은 FK `CASCADE` 가 아니라 **애플리케이션이 한 트랜잭션 안에서 항목,
스캔, 커넥션 순으로 직접 지운다.** FK 를 두지 않은 이유는 §8 을 본다.

**쓰고 있는 Job 이 있는지에 대해 이 서비스는 답할 수 없다.** Job 은 다른 서비스의 것이고,
여기서 그것을 물어보면 커넥션 삭제가 그 서비스의 가용성에 묶인다. 그래서 첫 판은
**조건 없이 지운다.** 참조 무결성을 누가 지킬 것인지는 §18 에 미정으로 올린다.

---

## 11. API — 스캔

| 메서드 · 경로 | 무엇 | 화면 근거 |
|---|---|---|
| `POST /scans` | 스캔 시작이며 `{connection_id, source_path}` 를 받아 `202` 를 낸다 | Source 추가의 선택 |
| `GET /scans/{id}` | 진행 상태이며 화면이 폴링한다 | 파일을 스캔하고 있습니다 · 스캔중 |
| `POST /scans/{id}/cancel` | 취소 | 스캔 중 취소 버튼 |
| `POST /scans/{id}/rerun` | 재실행이며 **새 `scan_id`** 를 준다 (이전 것은 남는다) | Scan 재실행 |
| `GET /scans/{id}/items` | 항목 목록이며 `q` · `include_archives` · `page` · `size` 를 받는다 | File 선택 표 · 검색 · 페이지네이션 |
| `PATCH /scans/{id}/items` | **선택 변경 (벌크)** | 체크박스 · 전체 선택 |
| `GET /scans` | 목록이며 `connection_id` · `source_path` · `status` 로 거른다 | Source 설정 표 · **이어 쓰기** (§7) |
| `DELETE /scans/{id}` | 스캔 지우기 | Source 설정 표에서 한 줄 빼기 |

### `POST /scans` — 접수하고 즉시 돌려준다

```json
요청  { "connection_id": 42, "source_path": "/data/consulting" }
응답  202  { "scan_id": 501, "status": "queued" }
```

동기로 처리하면 파일이 많은 원천에서 요청이 프록시 타임아웃으로 끊기고,
**화면은 스캔이 실패한 것으로 읽는다. 실제로는 실행 중인데도 그렇다.**

`source_path` 를 안 주면 커넥션의 기본 경로를 쓴다 (§2).
**커넥션 상태가 `error` 여도 스캔을 거절하지 않는다.** 목업이 연결 상태에 오류가
있는데 계속 선택할지 묻고, 선택할 수 있도록 열어 두었다. 상태는 **경고이지 차단이 아니다.**

### `GET /scans/{id}` — 진행 중에도 숫자가 는다

```json
{ "scan_id": 501, "connection_id": 42, "source_path": "/data/consulting",
  "status": "running", "item_count": 812, "total_bytes": 4210999,
  "error": null, "started_at": "…", "finished_at": null }
```

`item_count` 는 **지금까지 쌓인 수**다. 배치마다 갱신되므로 화면이 진행을 보여줄 수 있다.

### `GET /scans/{id}/items` — 목록

**응답 모양은 유형과 무관하게 같다.** 컬럼이 여섯으로 공통이기 때문이다.
다른 것은 어느 컬럼을 어떤 이름으로 보여줄지뿐이고, 그것은
`GET /connection-types` 의 컬럼 선언이 정한다 (§7).

```json
ftp
{ "items": [ { "item_id": 9001,
               "source_path": "/data/consulting/customer_2026_07.csv",
               "name": "customer_2026_07.csv",
               "item_type": "csv",
               "size_bytes": 260046848,
               "modified_at": "2026-07-20T10:15:00Z",
               "is_archive": false, "is_selected": true } ],
  "page": 1, "size": 10, "total": 237, "total_pages": 24,
  "selected_count": 236 }

postgres
{ "items": [ { "item_id": 9002,
               "source_path": "public.customers",
               "name": "customers",
               "item_type": "table",
               "size_bytes": 260046848,
               "modified_at": null,
               "is_archive": false, "is_selected": true } ],
  … }
```

`selected_count` 를 함께 준다. 목업의 선택 **236개**가 그것이고,
페이지 안에서는 셀 수 없다.

`include_archives=false`(기본) 면 `is_archive` 인 것을 거른다 (§7).
**아카이브 개념이 없는 유형은 언제나 `false`** 이므로 이 필터가 아무것도 거르지 않는다.
화면도 그 유형에는 토글을 안 보여주면 된다 (컬럼 선언에 아카이브가 없으므로 알 수 있다).

### `PATCH /scans/{id}/items` — 선택은 벌크로

```json
{ "is_selected": true, "item_ids": [9001, 9002] }        지정한 것만
{ "is_selected": true, "all": true, "q": "csv" }         지금 필터에 맞는 전부
응답  { "changed": 236, "selected_count": 236 }
```

**`all: true` 를 두는 이유가 있다.** 헤더의 전체 체크박스를 누를 때 237개 id 를 요청 본문에
싣지 않기 위해서다. 현재 필터에 맞는 항목 전체를 서버가 `UPDATE … WHERE` 한 번으로 처리한다.

### `POST /scans/{id}/rerun` — **새 스캔을 만든다**

```json
응답  202  { "scan_id": 502, "previous_scan_id": 501, "status": "queued" }
```

이전 스캔은 **그대로 남는다** (§7). 새 행의 항목은 **전부 선택된 상태로**
들어온다. 이전 스캔에서 무엇을 골랐는지는 옮겨 담지 않는다 (§7).
이미 `running` 인 스캔에 부르면 `409 scan_already_running`.
화면은 응답의 새 `scan_id` 로 그 Source 행을 갱신한다.

### `POST /scans/{id}/cancel` — 협조적 취소

`status` 를 `cancelled` 로 쓴다. 스캔 루프가 배치마다 그것을 보고 멈춘다 (§12).
프로세스를 죽이거나 태스크를 강제 종료하지 않는다. 그러면 절반만 쓰인 배치가 남는다.

**사용자 결정으로 취소하면 그 스캔의 항목도 함께 지운다.** 항목만 지우고
`item_count` 등 집계를 남기면 화면이 237개라고 표시하면서 목록은 비어 있는
상태가 된다. 삭제와 집계 초기화를 한 트랜잭션으로 묶는 이유다. 되돌릴
수 없는 동작이라 API 계약에도 명시한다 (`docs/contract/api.md`).

---

## 12. 스캔은 어떻게 도는가

### 같은 프로세스, 백그라운드 태스크

`POST /scans` 가 행을 `queued` 로 만들고 `asyncio.create_task` 로 실행한다.
**별도 워커도 큐도 두지 않는다.** 스캔은 파일 내용을 옮기지 않고 목록만 만들므로
CPU 를 거의 안 쓰고, 대부분의 시간은 원천의 응답을 기다리는 I/O 다.

### 배치로 쌓는다 — **500개가 차거나 5초가 지나거나, 먼저 오는 쪽**

```
walk() 이 파일을 하나씩 뱉는다
   → 버퍼에 담는다
   → 500개가 찼거나 마지막으로 쓴 지 5초가 지났으면 «비운다»:
        한 트랜잭션으로 INSERT + scans.item_count/total_bytes 갱신
        그때 scans.status 를 다시 읽어 «취소됐나» 확인
   → 끝나면 남은 것을 비우고 status = done, finished_at
```

**개수 하나로만 정하면 작은 원천에서 아무것도 안 보인다.** 목업의 대표 사례가
237개인데 배치가 500이면 **끝날 때까지 진행률이 0 이고 취소도 안 듣는다.**
반대로 시간 하나로만 정하면 20만 개짜리에서 5초 동안 쌓인 것이 메모리를 채운다.

**취소한 순간과 러너가 그것을 알아차리는 순간 사이에 틈이 있다.** 위
그림의 순서를 보면, INSERT 가 먼저 끝나고 그 다음에 상태를 읽는다. 그래서
사용자가 취소 버튼을 누른 바로 그 배치는 이미 커밋된 뒤일 수 있다. 그래서
항목 삭제를 **취소 요청을 받는 자리(즉시)와 러너가 취소를 알아차리는
자리(마지막) 둘 다**에 둔다. 앞엣것이 대기 중이던 항목을 지우고, 뒤엣것이
그 사이에 한 번 더 들어간 항목을 정리한다. 둘 다 멱등이라 겹쳐 불러도
안전하다.

| 크기 | 5초 규칙이 하는 일 |
|---|---|
| 237개 (목업) | 5초마다 비운다 → 숫자가 늘고 취소가 듣는다 |
| 20만 개 | 500개마다 비운다 → 5초 규칙은 거의 안 걸린다 |

| 결정 | 왜 |
|---|---|
| **한 건씩 INSERT 하지 않는다** | 20만 개면 왕복이 20만 번이다 |
| **다 모아서 한 번에도 안 한다** | 진행 중 `item_count` 가 0 이면 화면은 멈춘 것으로 읽는다 |
| **취소 확인이 배치 경계에 있다** | 파일마다 확인하면 그것도 왕복이다. **취소 반응이 최대 5초**이며, 그것이 이 숫자의 실제 의미다 |
| **재실행은 새 행에 넣는다** | 옛 행을 갈아엎으면 그것을 쓴 Job 의 작업내역이 사라진다 (§7). 새 행의 항목은 전부 선택된 상태로 시작한다 |

`ARDP_CONNECTOR_SCAN_BATCH_SIZE`(기본 500) · `ARDP_CONNECTOR_SCAN_FLUSH_SECONDS`(기본 5).
**둘 다 설정이다.** 원천의 성격에 따라 조절할 값이지 코드에 박을 값이 아니다.

### 브라우저를 닫아도 스캔은 돈다

폴링하던 것은 화면이지 스캔을 돌린 것이 아니다. **스캔은 서버의 태스크이고 끝까지 돈다.**
취소도 오지 않는다. 사용자가 눌러야 하는데 창을 닫았기 때문이다.

| | |
|---|---|
| 결과는 **남는다** | `status = done` · `con_scan_items` 가 다 쌓인다. 그것을 **다시 찾는 길이 §7 의 이어 쓰기**다 |
| 도는 동안 **슬롯을 먹는다** | `MAX_CONCURRENT_SCANS` 중 하나. `/` 같은 경로면 `SCAN_MAX_ITEMS` 에 닿을 때까지 |

**끝까지 돌게 두는 쪽을 택한다.** 중간에 끊으면 절반짜리 목록이 `done` 으로 남거나,
누가 보고 있는지를 서버가 추적해야 한다. 무상태 원칙이 깨진다.

### 재시작을 견딘다

프로세스가 죽으면 `running` 인 스캔은 아무도 안 돌린다. **그것을 조용히 두지 않는다.**

기동할 때(`api/app.py` 의 라이프사이클) `queued`·`running` 인 행을 전부 **`interrupted`** 로
바꾼다. 화면은 그 상태에 Scan 재실행 버튼을 보여준다. 목업에 이미 그 버튼이 있다.

> **자동으로 재개하지 않는다.** 재개하면 파드가 여러 개일 때 같은 스캔을 둘이 돌린다.
> 그것을 막으려면 선점(lock)이 필요하고, 그건 워커와 큐를 다시 부르는 길이다.
> 사람이 버튼을 누르는 것이 지금 크기에 맞는 답이다.

**이것이 조용한 실패를 만들지 않는다는 원칙의 실체다.** 중단된 스캔이 `running` 인 채로
남으면 화면은 계속 스캔 중으로 표시한다.

### 동시에 도는 스캔의 수를 제한한다

`ARDP_CONNECTOR_MAX_CONCURRENT_SCANS`(기본 4). 세마포어로 잡는다.
Source 를 열 개 추가하면 열 개가 동시에 원천을 두드리고, 그 원천이 고객의 운영 FTP 다.

---

## 13. 에러

**RFC 9457 (`application/problem+json`)**

```json
{ "type": "/errors/duplicate-name",
  "title": "Connection name already exists",
  "status": 409,
  "detail": "이미 같은 이름의 커넥션이 있다",
  "code": "duplicate_name" }
```

`code` 를 따로 두는 이유는, 화면이 사람이 읽을 문장을 파싱해 분기하면 문구를 고치는 순간 깨진다.

| 상황 | 코드 | 비고 |
|---|---|---|
| 등록됨 | `201` + `Location` | |
| 이름 중복 | `409 duplicate_name` | **DB 유니크 위반을 잡는다.** 미리 SELECT 하면 경쟁 상태가 남는다 |
| 모르는 유형 | `422 unknown_type` | 레지스트리에 없다 |
| 접속정보 필드 오류 | `422 invalid_config` | 어느 필드인지 같이 준다 |
| 스캔이 상한을 넘었다 | 해당 없음 | `scan.status = failed` + `error` 에 이유. 조용히 자르지 않는다 (§5) |
| **연결 테스트 못 닿음** | **`200`** | `connected: false` 와 `code` 를 준다. 오류가 아니다 (아래) |
| 스캔 접수됨 | `202` | |
| 이미 도는 스캔을 재실행 | `409 scan_already_running` | |
| 스캔이 아직 안 끝났는데 목록 조회 | **`200`** | 지금까지 쌓인 것을 준다. 에러가 아니다 |
| 없음 | `404` | |

### 연결 테스트의 `code` — 200 안의 다른 이름공간

위 표의 `code` 는 4xx·5xx 응답의 것이다. 연결 테스트는 **200 으로 나가므로 그
체계를 지나가지 않는다.** 그래서 `ProbeOut` 이 자기 `code` 를 갖는다 (`ProbeCode`).

**섞지 않는 이유가 있다.** 한 이름공간에 두면 화면이 이 코드가 오류인지 결과인지를
HTTP 상태로 다시 판단해야 한다. `problem.py` 의 `_TITLES` 에 등록하지 않는다.

**나누는 기준은 사용자가 무엇을 고쳐야 하는가다.** 원천의 예외를 그대로 옮기지
않는다. `error_perm` 이나 `InvalidPasswordError` 는 우리 어휘가 아니라 남의 어휘고,
화면이 그것으로 안내 문구를 고를 수는 없다.

| `ProbeCode` | 고칠 곳 |
|---|---|
| `ok` | 해당 없음 |
| `auth_failed` | 아이디·비밀번호 |
| `path_not_found` | 경로·스키마 |
| `database_not_found` | `database` 칸 (postgres 전용) |
| `unreachable` · `timeout` | 호스트·포트 |
| `unknown` | 분류하지 못했다. 화면이 `detail` 을 그대로 보여준다 |

**FTP 는 예외 종류로 못 나눈다.** 인증 실패도 경로 없음도 `error_perm` 이고
응답 코드만 530·550 으로 갈린다. 그래서 드라이버가 `connect`·`login`·`cwd` 를
**단계별로 잡는다.** 어느 명령에서 발생했는지가 곧 답이고, 그것은 우리가 아는 사실이라
서버의 응답 숫자를 추측할 필요가 없다.

**비밀번호가 틀린 경우와 계정이 없는 경우는 합친다.** 고칠 곳이 같고, 원천도 그 둘을
구분해 알려주지 않는다 (530 Login incorrect 하나로 온다).

**모르는 값을 만나도 멈추지 않는다.** 화면은 처음 보는 `code` 를 `unknown` 처럼
다룬다. 나중에 분류를 하나 더 세분화했다는 이유로 화면이 멈추면 안 된다.

---

## 14. 검사

| 층 | 무엇을 | 대역을 쓰나 |
|---|---|---|
| `unit` | 드라이버 `summarize()` · config 검증 · 상태 규칙 · **선택 보존 규칙** | 순수 함수이며 **가짜 구현을 쓰지 않는다** |
| `integration` | 저장소 · API 전체 · **스캔이 끝까지 도는가** | **testcontainers 로 진짜 Postgres · 진짜 FTP.** 대역을 안 쓴다 |
| `contract` | OpenAPI 스냅샷 | 계약이 조용히 바뀌면 깨진다 |

**저장소를 가짜 구현으로 두지 않는다.** 가짜 위에서 통과한 결과는 그 가짜가 그렇게 동작한다는 것밖에 뜻하지
않는다. 컨테이너를 띄우는 비용은 그 애매함을 없애는 값이다.

**스캔에서 반드시 초록이어야 하는 것:**

| | |
|---|---|
| 재스캔해도 **선택이 살아남는다** | 고객이 가장 먼저 신고하는 버그다 |
| 취소가 **배치 경계에서 듣는다** | 눌렀는데 안 멈추면 아무도 안 누른다 |
| `interrupted` 복구 | `running` 인 채로 재시작한 뒤 그 행이 `interrupted` 가 된다 |
| 압축 파일 토글이 **재스캔 없이** 목록을 바꾼다 | 스캔 옵션이 아니라 조회 필터라는 결정의 검사다 |

**빈 집합 위에서 통과하는 검사를 만들지 않는다.** 목록을 순회하는 테스트는
목록이 비어 있지 않은지를 함께 확인한다.

---

## 15. 문서와 지침서

```
docs/
├── contract/api.md        API 계약 명세 — 사람이 쓰는 정본
└── design/                설계문서 + screens/ (화면 캡처 사본)
```

`CLAUDE.md` 는 **이 서비스의 지침서**다. 완전히 독립되어 있으므로 자기 규칙을 자기가 갖는다.
리포 루트의 `CLAUDE.md` 를 참조하지 않는다. 참조하면 그 순간 독립이 아니다.

**계약이 코드와 어긋나면 `docs/contract/api.md` 가 옳다.** 전에 같이 두었던
`openapi.json` 은 지웠다 — 코드에서 나오는 생성물이라 아무도 정본으로 읽지 않았고,
갱신 명령을 커밋마다 하나 더 돌려야 했다. 계약 검사는 코드에서 만든 스펙을
`api.md` 와 바로 대조한다.

---

## 16. 화면 근거 대조표

**설계 결정 하나하나가 어느 화면에서 왔는지** 적는다. 근거 없이 들어온 것이 있으면
여기서 빈칸으로 드러난다.

> **⚠ Job 생성 화면은 화면설계서(`ARDP_화면설계서_20260824.pptx`)에 없다.**
> 그 문서가 담은 것은 슬라이드 4 의 화면 목록 세 개뿐이다.
> `ARDP-CM-001`(로그인) · `ARDP-CN-001`(Connection 목록) · `ARDP-CN-001-001`(Connection 등록).
> **Job 생성 화면은 화면 ID 가 없다.**
>
> 그런데 아래 표에서 이 서비스의 **스캔 설계 전부**(§7 · §11 · §12)가 그 화면을 근거로 삼는다.
> 캡처는 [`screens/05-job-create-scan.png`](screens/05-job-create-scan.png) 에 두었으므로
> §4 의 자기 docs 에 사본을 둔다는 규칙은 지켜졌다. 남은 것은 **화면설계서에 그 화면과 화면 ID 를 올리는 것**이다.
> 안 그러면 다음 사람이 `con_scans` 테이블이 왜 이렇게 생겼는지의 근거를 정본에서 찾지 못한다 (§18).

| 화면 | 무엇을 보고 | 설계에 무엇이 됐나 |
|---|---|---|
| 목록 ([01](screens/01-connection-list.png)) | `NAME·TYPE·CONNECTION INFO·STATUS·CREATED AT·ACTION` | 목록 응답 필드 |
| 〃 | `1 2 3 4 5` · `1–10 / 총 42개` | **오프셋 페이지네이션** (§10) |
| 〃 | `정상·확인 필요·오류·미확인` | `status` 네 값 (§6) |
| 〃 | `응답 18ms` · `401 Unauthorized` · `연결 테스트 전` | `last_latency_ms` · `last_error` · `last_tested_at` |
| 〃 | `10.20.14.21:5432` / `Database: telecom_prod` | **`summarize()` 를 서버가** (§9b) |
| 〃 | 이름 또는 접속 정보 검색과 유형/상태 필터 | `q` · `connection_type` · `status` |
| 〃 | 수정은 있고 **삭제는 없다** | `PATCH` 이며 **`DELETE` 는 화면 밖에서 왔다**(아래) |
| **(근거 없음)** | 목업 어디에도 삭제가 없다 | **`DELETE /connections/{id}`** 이며 화면이 아니라 **결정으로** 넣었다. 잘못 등록한 커넥션을 지울 길이 없으면 목록이 쓰레기로 찬다. **그 판단이 여기 적혀 있다** |
| 등록 ([02](screens/02-connection-register.png)) | 유형을 선택하면 입력 항목이 표시된다 | **`GET /connection-types`** 가 폼 스키마를 (§9a) |
| 〃 | 연결 테스트가 등록과 **별개 버튼**이다 | `POST /connections/test` 이며 저장하지 않는다 |
| PostgreSQL ([03](screens/03-postgres-fields.png)) | Host·Port(5432)·Database·사용자 ID·비밀번호·**SSL 사용** | `postgres` 드라이버의 `config_model` |
| FTP ([04](screens/04-ftp-fields.png)) | FTP 유형·Host·Port(21)·기본 경로·사용자 ID·비밀번호·**Passive Mode** | `ftp` 드라이버의 `config_model` |
| Job 생성 ([05](screens/05-job-create-scan.png)) | Source 추가는 **커넥션과 경로**로 이뤄진다 | **커넥션은 경로를 소유하지 않는다** (§2) |
| 〃 | 선택 시 경로까지 테스트한다 | `probe(path=…)` 이며 두 단계다 (§9c) |
| 〃 | 연결 상태에 오류가 있는데 계속 선택할지 묻는다 | 상태는 **경고이지 차단이 아니며** 스캔을 거절하지 않는다 (§11) |
| 〃 | Source 설정 표의 경로 · 상태 · `237개 파일 (1.2 GB)` | `con_scans` 테이블 (§7) |
| 〃 | 스캔중 · 연결 오류 · 완료 | `ScanStatus` (§7) |
| 〃 | 파일을 스캔하고 있다는 안내와 취소 버튼 | `202` 와 폴링, 그리고 배치 경계에서 멈추는 취소 (§11 · §12) |
| 〃 | Scan 결과가 없습니다와 Scan 재실행 | `/rerun` 이며 `interrupted` 가 이 화면을 쓴다 (§12) |
| 〃 | File 선택 표의 파일명 · 경로 · 형식 · 크기 · 수정일 | `con_scan_items` + **드라이버가 선언하는 컬럼** (§7) |
| **(근거 없음)** | 스캔 중 브라우저를 닫으면 결과를 다시 찾을 화면이 없다 | **같은 경로의 최근 스캔을 이어 쓴다.** 그것이 없으면 스캔이 보이지도 지워지지도 않는 값이 된다. 화면이 아니라 **결정으로** 넣었다 (§7) |
| **(근거 없음)** | DB 유형의 목록 화면 목업이 없다 | **드라이버가 컬럼 이름을 선언한다.** 저장은 공통 6개 컬럼이지만 부르는 말이 다르고, `postgres` 는 언제나 빈 칸인 수정일을 아예 보여주지 않는다. 화면이 없어 **결정으로** 넣었다 (§7) |
| 〃 | 선택 236개 표시와 헤더 전체 체크박스 | `selected_count` · `PATCH … {all: true}` (§11) |
| 〃 | 총 237개 표시와 `1 2 3 … 12` 페이지 번호 | 항목 목록도 오프셋 페이지네이션 |
| 〃 | 압축 파일 포함 토글 | **스캔 옵션이 아니라 조회 필터** (§7) |
| 〃 | 자동 실행 토글 | **커넥터의 것이 아니라** Job 의 행동이다 (§7) |

---

## 17. 이 설계가 안 하는 것

| 안 한다 | 왜 |
|---|---|
| 실제 수집 (바이트 옮기기) | **다음 마일스톤의 별도 모듈이다.** 스캔은 목록까지다. 이 결정이 §7 의 공통 6개 컬럼을 정당화한다 |
| 배포(outbound) | 〃 |
| Job 생성 · Job 관리 | 오케스트레이터의 것 |
| 삭제할 때 **참조 확인** | 쓰고 있는 Job 이 있는지를 이 서비스가 물으면 삭제가 남의 가용성에 묶인다 (§10). 삭제 자체는 **한다** |
| 스캔 **자동 재개** | 파드가 여러 개면 같은 스캔을 둘이 돈다. 선점이 필요해지고 그건 워커·큐를 부르는 길이다 (§12) |
| 스캔 결과 **자동 정리** | 이어 쓰기가 있으면 그것들은 캐시다 (§7). 다만 무한히 쌓이므로 **언제 · 누가 지우는지**는 §18 |
| 상태 감시 워커 | 주기적 커넥션 테스트. 무상태가 깨지고 첫 마일스톤이 커진다 |
| `Credential 만료 예정` 사유 | 만료일을 받는 곳이 없다 (§6) |
| 나머지 7종 드라이버 | 구조만 열어 둔다 (§3) |
| **`scans.job_id`** | 스캔에 소유자를 줘도 마법사의 여섯 중 둘만 살아난다 (§7). 이어하기는 Job 이 draft 로 서버에 살 때 풀리고, 그때 컬럼을 더한다 |
| **CI 파이프라인** | 아직 구성하지 않는다. 러너가 Gitea Actions 인지도 안 정해졌다. **`uv run --extra dev pytest` 하나로 로컬에서 전부 돌아가는 것**이 먼저이고, CI 는 그 명령을 부르기만 하면 되므로 나중에 붙여도 늦지 않다 |
| OpenTelemetry | 구조화 로그 + `X-Request-Id` 부터. 추적은 여러 서비스가 붙을 때 |
| 기존 `backend/ardp-connector` 수정 | **손대지 않는다** (§1) |

---

## 18. 미정 항목은 빈칸으로 두지 않고 미정이라고 적는다

| 미정 | 무엇을 정해야 하나 | 누가 |
|---|---|---|
| **유형이 2종인가 9종인가** | 슬라이드 7 은 `postgres·ftp`, 목록 목업은 9종. 구조는 9종을 견디게 짓지만 **어느 것을 언제 만들지**는 정해야 한다 | 회의 |
| **선택의 정본** | 지금은 커넥터가 `scan_items.is_selected` 를 갖는다. Job 이 생긴 뒤에는 무엇을 처리할 것인가가 두 곳에 있게 된다. 어느 쪽이 정본인가 | 회의 |
| **재실행 시 선택 이어받기** | 사용자 결정으로 없앴다 (§7). `is_selected` 기본값이 `true` 가 되면서 이전 스캔의 선택을 옮겨 담는 로직(`copy_selection`)이 오히려 틀린 결과를 냈기 때문이다. 필요해지면 되돌린다 | 회의 |
| **Job 이 draft 로 서버에 사는가** | 마법사를 이어서 하려면 그래야 한다 (§7). 정해지면 `scans.job_id` 를 더하고, 버려진 스캔 정리와 커넥션 삭제의 참조 확인이 **같이** 풀린다 | 회의 |
| **이어 쓰기 동선을 화면에 넣는 것** | §7 이 요구하는데 화면설계서에 없다. 어디에 어떻게 보여줄지 | 회의 |
| **버려진 스캔을 언제 지우나** | 이어 쓰기가 있으면 캐시라 급하지 않다. 다만 계속 쌓인다. 며칠 뒤에 지울 것인가, 누가 실행하는가 | 회의 |
| **API 버저닝** | 경로에 버전을 안 붙였다 (§10). 호환을 깨는 변경이 생길 때 무엇을 하나 | 그때 |
| **커넥션을 지우면 스캔도 애플리케이션이 같이 지운다** | 그것이 Job 이 쓰던 스캔일 수 있고 **커넥터는 모른다** (§7). `job_id` 가 없는 동안 남는 실제 위험이다. 막는 쪽이 화면인가 오케스트레이터인가 | 회의 |
| **`ardp-app-api` 중계** | 이 서비스로 갈아탈 때 중계표를 어떻게 바꾸나. 두 커넥터가 같이 떠 있는 기간이 있나 | 회의 |
| **`postgres` 의 처리 단위** | §7 은 테이블 하나를 항목 하나로 보았다. 큰 테이블을 파티션으로 쪼갤 것인지는 수집 단계의 질문이다 | 다음 마일스톤 |
| **DB 수집이 CSV 로 간다** | 테이블 하나가 CSV 하나가 되면 크기에 무엇을 보여줄지가 갈린다. DB 안의 크기(`pg_total_relation_size`)와 CSV 예상 크기는 다르다. 그때 `row_estimate` 컬럼이 필요해질 수 있다 (§7) | 다음 마일스톤 |
| **outbound(쓰기)** | 이 서비스가 목적지로 내보내는 일도 하나. 한다면 `probe` 가 **쓰기**를 확인해야 한다 | 회의 |
| **자격증명 암호화** | MVP 범위에서 평문으로 저장한다. 운영 전에 암호화를 되돌려야 하며, 그때 키를 어디서 받을지도 함께 정해야 한다. git 이력에 이전 구현이 남아 있다 | 회의 |
| **Job 생성 화면이 정본에 없다** | 캡처는 `screens/05-job-create-scan.png` 에 두었다. 다만 화면설계서에 그 화면과 화면 ID 가 없다 (§16). 그 문서에 올릴 것인가 별도 문서로 둘 것인가 | 회의 |
| **호스트 화이트리스트가 필요한 때** | 지금은 안 둔다 (§5). 전제는 등록하는 사람이 그 망에 이미 접근할 수 있다는 것이다. 여러 고객이 함께 쓰거나 등록 권한이 넓어지면 뒤집힌다. **그 전제가 언제까지 참인가** | 회의 |
| **스캔 실패 사유에 안정적인 코드가 없다** | 스캔은 백그라운드에서 돌기 때문에 실패가 HTTP 응답으로 안 나온다. `scans.error` 에 `"ScanSourceLost: …"` 처럼 예외 클래스 이름이 붙은 문자열만 남는다. 화면이 경로를 찾지 못한 경우와 연결이 끊긴 경우를 다르게 보여주려면 그 문자열을 파싱해야 하는데, 이 서비스는 바로 그것을 피하려고 `code` 필드를 두었다 (§13). `scans.error_code` 컬럼을 더할 것인가 | 회의 |
| **하위 폴더를 건너뛴 스캔을 완료로 보고해도 되는가** | 뿌리를 못 읽으면 실패로 끝내지만, 하위 폴더 하나에 권한이 없으면 건너뛰고 계속한다. 그렇게 끝난 스캔은 `done` 인데 목록이 불완전하다. 지금은 건너뛴 사실이 로그에만 남는다. 상태를 나누거나 건너뛴 수를 응답에 실을 것인가 | 회의 |
| **동시에 온 두 재실행** | `POST /scans/{id}/rerun` 이 동시에 두 번 오면 스캔 행이 둘 생기고 둘 다 실행된다. `cancel` 과 달리 조건부 UPDATE 로 막을 수 없다. 여기서 기록하는 것이 검사한 행이 아니라 새 행의 INSERT 이기 때문이다. 막으려면 `(connection_id, source_path)` 의 비종료 스캔에 부분 유니크 인덱스가 필요한데, 그것은 §7 의 같은 경로여도 공유하지 않는다는 규칙과 부딪힌다 | 회의 |

**미정은 빈칸이 아니다.** 여기 이름이 있고 상태가 미정이라는 것은
아직 정하지 않았다는 뜻이지 그런 것이 없다는 뜻이 아니다.
