# ardp-connector

데이터 원천(FTP · PostgreSQL)에 접속해 **그 안에 무엇이 있는지 목록을 만들고, 고른 것을
오브젝트 스토리지로 옮겨 주는 서비스**입니다.

| 하는 일 | 무엇을 하나 | 필요한 설정 |
|---|---|---|
| 스캔 | 이름 · 경로 · 크기 · 수정일 같은 목록 정보만 모읍니다 | `ARDP_PG_DSN` |
| 수집 | 파일이나 테이블의 내용을 실제로 옮깁니다 | 위에 더해 오브젝트 스토리지 4개 |

**오브젝트 스토리지를 설정하지 않아도 서비스는 뜹니다.** 그때는 `/main/execute` 만 503 을
반환하고 커넥션 관리와 스캔은 그대로 동작합니다.

> **이 폴더는 루트 uv 워크스페이스의 멤버가 아닙니다.**
> `backend/` 안에 있지만 루트 `pyproject.toml` 의 `[tool.uv.workspace] exclude` 에 등록되어
> 있고, 루트 `Makefile` 의 `MODULES` 에도 없습니다. 자기 `pyproject.toml` · `uv.lock` ·
> `.env` · `tests` · `Dockerfile` 을 갖고 있어서 이 폴더만 떼어내도 그대로 동작합니다.
> 루트 `.env` 를 읽지 않고 `ardp-core` 를 import 하지 않습니다.

---

## 준비물

| | 버전 | 확인 |
|---|---|---|
| Python | 3.12 이상 | `python --version` |
| uv | 0.12 이상 | `uv --version` |
| Docker | 로컬 DB 를 띄울 때만 필요합니다 | `docker --version` |

uv 가 없으면 먼저 설치합니다.

```powershell
# Windows (PowerShell)
winget install --id=astral-sh.uv -e
```

```bash
# macOS · Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**가상환경을 직접 만들 필요가 없습니다.** `uv` 가 `pyproject.toml` 을 보고 `.venv` 를
알아서 만들고 `uv run` 이 그 환경에서 명령을 실행합니다. `activate` 를 하지 않아도 됩니다.

---

## 처음 한 번만 하면 되는 것

### 1. 의존성을 설치합니다

```bash
cd backend/ardp-connector
uv sync --extra dev
```

`--extra dev` 는 테스트와 검사 도구까지 함께 설치합니다. 서비스를 띄우기만 할 것이라면
`uv sync` 만 해도 됩니다.

### 2. `.env` 를 만듭니다

`.env` 는 커밋되지 않습니다. 각자 만듭니다.

```powershell
# Windows (PowerShell)
Copy-Item .env.example .env
```

```bash
# macOS · Linux · Git Bash
cp .env.example .env
```

**반드시 채워야 하는 것은 `ARDP_PG_DSN` 하나**이고, 수집까지 쓰려면 오브젝트 스토리지
3개가 더 필요합니다. 나머지는 기본값으로 동작합니다. 각 설정이 무엇인지는
[`.env.example`](.env.example) 에 항목마다 적어 두었습니다.

키는 두 갈래입니다. DB 와 오브젝트 스토리지처럼 컴포넌트가 공용으로 쓰는 인프라는
루트 `.env` 와 같은 `ARDP_` 이름이고, 이 서비스 고유 설정은 `CONNECTOR_` 접두사입니다.
루트 `.env` 를 먼저 읽고 이 폴더의 `.env` 가 있으면 그것이 덮어씁니다. 저장소 루트에서
`.env` 를 이미 채웠다면 이 폴더에 다시 만들 것이 없습니다.

#### 개발서버 DB 를 볼 때 (권장)

```ini
# .env
ARDP_PG_DSN=postgresql://ardp:비밀번호@10.240.1.10:5500/ardp
```

비밀번호는 팀에 문의합니다. 이 DB 안에서 이 서비스가 쓰는 것은 **`ardp` 스키마 하나**이고,
팀의 기존 테이블이 있는 `ardp_bak` 스키마와 `public` 은 건드리지 않습니다.

#### 로컬에 DB 를 띄워서 볼 때

```bash
docker compose up -d postgres
```

`.env.example` 의 기본값이 이 컨테이너를 가리키고 있어서 `.env` 를 고칠 것이 없습니다.
포트는 **55433** 입니다. 5432 · 5433 · 15432 는 이 PC 의 다른 Postgres 가 쓰고 있어서 피했습니다.

#### 수집까지 쓸 때 (오브젝트 스토리지)

수집한 파일이 놓일 곳입니다. 개발서버에 SeaweedFS 가 떠 있습니다.

```ini
# .env
ARDP_S3_ENDPOINT=http://10.240.1.10:8333
ARDP_S3_BUCKET=ardp
ARDP_S3_ACCESS_KEY=ardp
ARDP_S3_SECRET_KEY=ardp-secret
ARDP_S3_REGION=us-east-1
```

**전송 위치는 설정이 아니라 요청이 정합니다.** 오케스트레이터가 `output_uri` 로 자리를
주고 커넥터는 그 아래에 씁니다. `ARDP_S3_BUCKET` 은 `doctor` 가 버킷이 실제로 있는지
확인하고 `demo` 가 쓰는 데만 씁니다.

##### 임시 디스크가 얼마나 필요한가

전송 중인 파일은 로컬 임시 파일을 거쳐 스토리지로 올라갑니다. 그래서 필요한 공간은
이렇게 계산합니다.

```
필요한 임시 디스크 = ARDP_CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS × 가장 큰 파일 크기
```

기본값이 8이므로 원천에 1GB 짜리 파일이 있으면 최악의 경우 8GB 가 필요합니다. 놓이는
곳은 `ARDP_CONNECTOR_COLLECT_TEMP_DIR` 이고, 비우면 시스템 임시 디렉터리를 씁니다.
`python -m src doctor` 가 그 경로에 쓸 수 있는지와 남은 공간을 알려 줍니다.

### 3. 스키마를 적용합니다

```bash
uv run python -m src migrate
```

```
  적용  001_create_schema.sql
  적용  002_create_connections.sql
  ...
```

이미 적용되어 있으면 `이미 최신입니다. 적용할 마이그레이션이 없습니다.` 가 나옵니다.
**두 번 돌려도 안전합니다.** 적용한 마이그레이션 이름을 `con_migrations` 테이블에
기록해 두고 안 한 것만 실행합니다.

### 4. 제대로 섰는지 확인합니다

```bash
uv run python -m src doctor
```

```
ardp-connector doctor
  [정상] 설정: 루트 .env 와 이 폴더 .env, 포트 8110, 로그 INFO
  [정상] 데이터베이스: 10.240.1.10:5500/ardp
  [미설정] 오브젝트 스토리지: 수집 API 가 503 을 냅니다. 커넥션 관리와 스캔은 그대로입니다
  [정상] 오케스트레이터 job_connection: ardp.orc_job_connection 을 읽을 수 있다
  [정상] 임시 디렉터리 — /tmp (시스템 임시 디렉터리) — 남은 공간 114.9GB, 동시 전송 8개 × 가장 큰 파일 크기가 필요하다
```

의존하는 것에 **하나씩** 닿아 보고 항목마다 한 줄을 찍습니다. 한 줄로 뭉쳐서
`연결 실패` 라고만 하면 다섯 중 무엇이 문제인지 알 수 없어 설정을 여러 번 고치게 됩니다.

**미설정은 실패가 아닙니다.** 그 기능만 안 돌 뿐이고 종료 코드는 0 입니다. 형제
컴포넌트가 하나도 없어도 혼자 뜬다는 것이 이 저장소의 전제입니다. 실제로 닿아야 하는데
못 닿은 항목이 있을 때만 `[실패]` 와 함께 종료 코드 1 이 됩니다.

대표 동작을 한 번 보고 싶으면 `demo` 를 씁니다. 우리 DB 를 원천으로 삼아 연결 테스트,
목록 조회, 수집 한 건까지 실제로 돌려 보여 줍니다. 밖에서 준비할 것이 없습니다.

```bash
uv run python -m src demo
```

```
3) 수집 한 건
  옮겼다  s3://ardp/demo/5f1c…/ardp.con_migrations.csv
          378바이트 · sha256:b74fb73cd7b4771f4685381e60798822bd28cea5ae8b31e834c048865b92db53
```

오브젝트 스토리지가 설정되어 있지 않으면 마지막 단계를 건너뛰고 그 이유를 한 줄로
알려 줍니다. 옮기는 대상은 `ardp.con_migrations` 로 고정되어 있습니다.
`ardp.con_connections` 에는 고객 자격증명이 들어 있어서 demo 가 그것을 스토리지로 내보내면
안 됩니다.

---

## 서비스 실행

```bash
uv run python -m src serve
```

```
INFO:     Started server process [12345]
INFO:     Application startup complete.
INFO:     Uvicorn running on http://0.0.0.0:8110
```

브라우저에서 **<http://localhost:8110/docs>** 를 열면 Swagger UI 가 뜹니다.
여기서 API 를 직접 호출해 볼 수 있습니다.

잘 떴는지 확인하는 두 가지입니다.

```bash
curl http://localhost:8110/health   # {"status":"ok","component":"ardp-connector", …}
curl http://localhost:8110/ready    # {"status":"ready"}
```

`/health` 는 프로세스가 살아 있는지만 답하고, `/ready` 는 DB 까지 닿는지 확인합니다.
`/ready` 가 503 이면 `.env` 의 `ARDP_PG_DSN` 을 확인합니다.

포트를 바꾸려면 `.env` 에 `ARDP_CONNECTOR_PORT=8111` 을 적습니다.
**이미 쓰는 포트면 서비스가 다른 포트로 옮겨 뜨지 않고 그대로 실패합니다.**

---

## 처음 한 번 써 보기

Swagger UI 에서 순서대로 눌러 보면 됩니다.

| 순서 | API | 무엇을 하나 |
|---|---|---|
| 1 | `GET /connection-types` | 유형별로 등록 폼에 어떤 입력칸이 필요한지 받아옵니다 |
| 2 | `POST /connections/test` | 등록하기 전에 접속이 되는지 확인합니다 |
| 3 | `POST /connections` | 커넥션을 등록합니다 |
| 4 | `POST /scans` | 스캔을 요청합니다. 즉시 응답하고 수집은 백그라운드에서 돕니다 |
| 5 | `GET /scans/{scan_id}` | 진행 상태를 조회합니다 |
| 6 | `GET /scans/{scan_id}/items` | 수집된 항목 목록을 봅니다 |
| 7 | `POST /main/execute` | 오케스트레이터가 항목 1건씩 옮겨 달라고 요청합니다. 끝나면 `callback_url` 로 결과를 보냅니다. 화면이 부르는 API 가 아닙니다 |

PostgreSQL 커넥션에는 **스키마를 넣지 않습니다.** 어느 스키마를 볼지는 스캔을 요청할 때
`source_path` 로 정하고, 생략하면 `public` 을 봅니다. FTP 는 `source_path` 를 생략하면
커넥션의 `base_path` 부터 수집합니다.

---

## 테스트

```bash
uv run --extra dev pytest -q
```

**`--extra dev` 를 붙이는 이유** — `uv run` 은 명령을 실행하기 전에 환경을 `pyproject.toml`
기준으로 맞춥니다. 이때 `--extra dev` 가 없으면 그 순간 pytest 가 환경에서 빠지고,
바로 `program not found` 가 납니다. 이 세션에서 실제로 한 번 겪었습니다.

**환경변수를 export 할 필요가 없습니다.** 테스트는 `.env` 가 아니라 이 폴더에 커밋된
[`.env.test`](.env.test) 를 읽고, 거기에 로컬 컨테이너 주소가 적혀 있습니다.

```bash
docker compose up -d postgres
uv run --extra dev pytest -q
```

Docker 가 없으면 이미 떠 있는 로컬 Postgres 를 가리키도록 셸에서 `CONNECTOR_TEST_PG_DSN`
을 지정합니다. 그 값도 없으면 testcontainers 가 컨테이너를 직접 띄웁니다.

> **테스트는 전용 DB 를 가리켜야 합니다.**
> 매번 `DROP SCHEMA ardp CASCADE` 를 실행하기 때문입니다. 그래서 `.env.test` 의 주소가
> localhost · 127.0.0.1 · ::1 이 아니면 **테스트가 시작조차 하지 않습니다.**
> `.env` 에 개발서버 주소가 있어도 테스트는 그 파일을 읽지 않으므로 안전합니다.

커밋 전에는 검사를 전부 돌립니다.

```bash
uv run --extra dev ruff check .          # 린트
uv run --extra dev ruff format --check . # 포맷
uv run --extra dev mypy src              # 타입
uv run --extra dev pytest -q             # 테스트
```

---

## 명령 정리

Makefile 은 두지 않습니다. 명령이 두 벌이 되면 한쪽만 고쳐지고, 어느 쪽이 실제로
도는지 확인하려고 매번 두 파일을 열어야 합니다. 아래가 전부입니다.

| 하는 일 | 명령 |
|---|---|
| 의존성 설치 | `uv sync --extra dev` |
| 로컬 DB 기동 | `docker compose up -d postgres` |
| 로컬 DB 정지 | `docker compose down` |
| 스키마 적용 | `uv run python -m src migrate` |
| 의존물 점검 | `uv run python -m src doctor` |
| 대표 동작 시연 | `uv run python -m src demo` |
| 서비스 실행 | `uv run python -m src serve` |
| 테스트 | `uv run --extra dev pytest -v` |
| 린트 | `uv run --extra dev ruff check . && uv run --extra dev ruff format --check .` |
| 타입 검사 | `uv run --extra dev mypy src` |

**커밋 전에는 아래 넷을 차례로 돌립니다.** 하나라도 빨가면 커밋하지 않습니다.

```bash
uv run --extra dev ruff check .
uv run --extra dev ruff format --check .
uv run --extra dev mypy src
uv run --extra dev pytest -q
```

라우트나 경로를 고쳤으면 **[`docs/contract/api.md`](docs/contract/api.md) 를 같이
고칩니다.** 계약 검사가 코드에서 만든 스펙과 그 문서를 대조하므로, 안 고치면
테스트가 실패합니다.

---

## 컨테이너로 실행

마이그레이션 파일이 이미지에 함께 실려 있어서, 배포 전에 이 이미지로 스키마를 적용할 수 있습니다.

```bash
docker build -t ardp-connector .
docker run --rm --env-file .env ardp-connector python -m src migrate
docker run --rm --env-file .env -p 8110:8110 ardp-connector
```

---

## 잘 안 될 때

| 증상 | 원인 | 어떻게 하나 |
|---|---|---|
| 기동하자마자 `ValidationError` 로 죽습니다 | `.env` 가 없거나 `ARDP_PG_DSN` 이 비었습니다 | `.env.example` 을 복사하고 DSN 을 채웁니다. **조용히 뜨는 것보다 낫습니다** |
| `address already in use` | 8110 을 이미 다른 프로세스가 쓰고 있습니다 | 그 프로세스를 끄거나 `.env` 에 `ARDP_CONNECTOR_PORT` 를 다르게 적습니다 |
| `/ready` 가 503 입니다 | DB 에 못 닿습니다 | DSN 의 host · port · 비밀번호를 확인합니다. 로컬이면 `docker compose ps` 로 컨테이너가 떠 있는지 봅니다 |
| 연결 테스트가 `reachable: false` 입니다 | 원천에 못 닿는 것이지 서버 오류가 아닙니다 | 응답의 `detail` 에 이유가 있습니다. **HTTP 상태는 200 이 맞습니다** |
| 테스트가 `RuntimeError` 로 시작도 안 합니다 | 테스트 DSN 이 로컬이 아닙니다 | `.env.test` 의 주소를 로컬로 되돌립니다. 그 검사가 개발서버 데이터를 지키고 있습니다 |
| 스캔이 `failed` 로 끝납니다 | 원천이 끊겼거나 항목이 상한을 넘었습니다 | `GET /scans/{scan_id}` 의 `error` 를 봅니다. **상한을 넘으면 조용히 자르지 않고 실패합니다** |
| 스캔이 `interrupted` 입니다 | 수집 도중 프로세스가 재시작됐습니다 | `POST /scans/{scan_id}/rerun` 으로 다시 실행합니다 |
| `POST /main/execute` 가 503 입니다 | 오브젝트 스토리지 설정이 비어 있거나 오케스트레이터의 `job_connection` 표를 읽지 못합니다 | `.env` 에 `ARDP_S3_*` 를 채우고 `doctor` 로 확인합니다. 표가 없으면 오케스트레이터 `migrate` 를 먼저 돌립니다. **접수를 막는 것이 맞습니다** — 옮길 곳이 없는데 받아 두면 전부 실패로 기록됩니다 |
| 접수는 됐는데 아무것도 안 옮겨집니다 | 서비스가 뜰 때 스토리지가 비어 있어서 전송 워커를 안 띄웠습니다 | 설정을 채우고 서비스를 다시 띄웁니다. 로그에 그 사실이 경고로 남아 있습니다 |
| 항목이 `unknown` 으로 실패합니다 | 임시 디렉터리에 못 씁니다 | `doctor` 의 임시 디렉터리 줄을 봅니다. **`unknown` 은 재시도 대상이 아니라서** 이 실수 하나로 많은 항목이 한 번에 죽습니다 |
| 항목이 `disk_full` 로 실패합니다 | 임시 디스크가 모자랍니다 | 동시 전송 수 × 가장 큰 파일 크기만큼 필요합니다. `ARDP_CONNECTOR_COLLECT_MAX_CONCURRENT_TRANSFERS` 를 낮추거나 `ARDP_CONNECTOR_COLLECT_TEMP_DIR` 을 여유 있는 디스크로 옮깁니다 |
| 한국어 로그가 깨집니다 | Windows 콘솔이 cp949 입니다 | 서비스는 UTF-8 로 다시 설정하므로 대부분 괜찮습니다. `curl` 출력이 깨지면 `chcp 65001` 을 실행합니다 |

---

## 폴더 구조

```
ardp-connector/
├── src/                    서비스 코드. import 이름은 `src`
│   ├── __main__.py         명령 4개 (migrate · doctor · demo · serve)
│   ├── config.py           `.env` 에서 설정 읽기
│   ├── db.py               PostgreSQL 연결 풀
│   ├── migrate.py          schema/ 의 .sql 을 번호 순으로 적용
│   ├── domain.py           커넥션 · 스캔 · 항목의 데이터 클래스
│   ├── enums.py            상태값 (스캔 상태 · 커넥션 상태 · 실패 이유)
│   ├── schemas.py          API 요청 · 응답 모델
│   ├── errors.py           오류 종류. 응답 `code` 의 출처
│   ├── logging.py          JSON 한 줄 로그 · 요청 id
│   ├── storage.py          오브젝트 스토리지 업로드 · 다운로드
│   ├── api/                HTTP 라우트 (/connections · /scans · /main/execute)
│   ├── services/           요청 한 건의 처리 절차
│   ├── repositories/       DB 읽기 · 쓰기. SQL 은 여기에만
│   └── drivers/            FTP · PostgreSQL 접속
├── schema/                 테이블을 만드는 .sql. 번호를 매겨 앞으로만 추가
├── tests/                  architecture · unit · integration · contract
├── docs/                   설계문서 · API 계약 · 진행 상황
├── pyproject.toml          의존성 · 빌드 선언
├── uv.lock                 이 서비스만의 락파일
├── Dockerfile              멀티스테이지 이미지
├── docker-compose.yml      테스트용 로컬 Postgres
├── .env.example            이 서비스가 읽는 설정 전부
└── CLAUDE.md               고치기 전에 읽는 규칙
```

### 요청 하나가 지나가는 길

`POST /scans` 를 예로 들면 이렇습니다.

```
api/scans.py             요청 수신 · 형식 확인
   ↓
services/scans.py        커넥션 조회 · 절차 진행
   ├─▶ drivers/registry   유형에 맞는 드라이버 선택
   │      └─▶ drivers/ftp   FTP 접속 · 파일 목록 읽기
   └─▶ repositories/scans  DB 에 저장
```

계층마다 아는 것이 다릅니다. `api/` 는 HTTP 를 알고 DB 를 모릅니다. `drivers/` 는
원천을 알고 우리 DB 를 모릅니다. `repositories/` 는 SQL 을 알고 원천을 모릅니다.

### 여기에 넣지 않는 것

| 폴더 | 넣지 않는 것 | 넣으면 무엇이 나빠지나 |
|---|---|---|
| `api/` | SQL | 어떤 쿼리가 실행되는지 알려면 라우트를 전부 읽어야 합니다 |
| `services/` | SQL · HTTP 응답 조립 | 같은 이유입니다 |
| `drivers/` | 우리 테이블 조회 | 드라이버가 고객 DB 와 우리 DB 를 둘 다 만지게 됩니다 |
| 어디든 | `if connection_type == …` | 원천 유형을 하나 더할 때 고칠 자리가 여러 곳이 됩니다 |

세 규칙 모두 [`tests/architecture/test_rules.py`](tests/architecture/test_rules.py) 가
확인합니다. 사람이 매번 기억해야 하는 규칙은 잊히기 때문입니다.

### `schema/` 가 `src/` 밖에 있는 이유

`schema/` 는 코드가 아니라 배포 전에 `migrate` 로 실행하는 운영 자산입니다. 그래서
패키지 밖에 둡니다.

대신 두 곳에 함께 실립니다. 휠에는 `pyproject.toml` 의 `force-include` 가
`src/schema` 로 싣고, 컨테이너에는 `Dockerfile` 이 `/app/schema` 로 싣습니다.
`migrate.SCHEMA_DIR` 이 두 자리를 모두 확인합니다.

---

## 문서

| 알고 싶은 것 | 어디 |
|---|---|
| **지금 어디까지 됐나 · 무엇이 정해졌나** | [`docs/STATUS.md`](docs/STATUS.md) |
| 왜 그렇게 정했나 (커넥션 · 스캔) | [`docs/design/0001-connection-management.md`](docs/design/0001-connection-management.md) |
| 왜 그렇게 정했나 (수집) | [`docs/design/0002-collection.md`](docs/design/0002-collection.md) |
| 남이 나를 부르는 법 | [`docs/contract/api.md`](docs/contract/api.md) |
| 실행 중인 서비스의 API 문서 | <http://localhost:8110/docs> |
| 무엇을 어떤 순서로 만들었나 | [`docs/plan/0001-connection-and-scan.md`](docs/plan/0001-connection-and-scan.md) · [`docs/plan/0002-collection.md`](docs/plan/0002-collection.md) |
| 여기를 고치기 전에 읽을 규칙 | [`CLAUDE.md`](CLAUDE.md) |
