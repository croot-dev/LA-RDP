# ardp-connector-v2 첫 마일스톤 구현 계획

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 원천(FTP · PostgreSQL)에 붙는 커넥션을 관리하고, 그 안에 무엇이 있는지 목록을 만들어 고를 수 있게 하는 독립 서비스를 만든다.

**Architecture:** FastAPI + asyncpg. ORM 없이 SQL 을 직접 쓴다. 유형(FTP·PostgreSQL)은 드라이버 플러그인이고 서비스 층은 유형을 모른다. 스캔은 같은 프로세스의 백그라운드 태스크로 돌면서 배치로 DB 에 쌓는다.

**Tech Stack:** Python 3.12 · FastAPI · pydantic v2 · pydantic-settings · asyncpg · cryptography(Fernet) · uuid-utils · pytest · testcontainers · pyftpdlib · ruff · mypy

**Spec:** [`../design/0001-connection-management.md`](../design/0001-connection-management.md)

## Global Constraints

- **Python 3.12** 이상.
- **완전 독립** — 루트 `pyproject.toml` 의 `[tool.uv.workspace] members` 에 등록하지 않는다. 루트 `Makefile` 의 `MODULES` 에도 넣지 않는다. `ardp-core` 를 import 하지 않는다. 이 폴더 안에서 `pytest` 가 완결된다.
- **설정은 이 폴더의 `.env` 하나.** `pydantic-settings` 로만 읽고 `os.getenv` 를 쓰지 않는다. 접두사 `CONNECTOR_`. 추가한 키는 반드시 `.env.example` 에도 적는다.
- **ORM 을 쓰지 않는다.** SQL 은 `repositories/` 안에 모듈 상수로 모은다. 값은 언제나 `$1` 파라미터다 — 문자열 조립으로 SQL 을 만들지 않는다.
- **DDL 은 `migrations/NNN_*.sql` 파일이다.** 파이썬 문자열에 넣지 않는다. 이미 적용한 파일은 고치지 않고 새 번호를 더한다. `down` 은 만들지 않는다.
- **이름 규칙 일곱** (spec §8): 단위는 이름에(`_bytes`·`_ms`·`_seconds`) · 시각은 `_at` · 불린은 `is_` · 세는 것은 `_count` 더한 것은 `total_` · 줄임말 금지 · 헷갈릴 것은 `<개체>_type` · 원천이 부르는 이름은 `source_`.
- **API 필드 이름 = DB 컬럼 이름.** 다르면 매핑 표가 하나 더 생긴다.
- **경로에 버전을 붙이지 않는다** (`/connections`, `/v1/connections` 아님).
- **에러는 RFC 9457** `application/problem+json` + 안정적인 `code` 필드.
- **자격증명은 응답에 «필드 자체가 없다».** 마스킹이 아니라 부재다.
- **모르는 값을 0 이나 오늘로 채우지 않는다.** `size_bytes` · `modified_at` 은 nullable.
- 포트 기본값 **8110** (기존 `ardp-connector` 의 8100 과 겹치지 않게).
- 문서 · 주석 · 커밋 메시지는 **한국어**.

---

## 파일 구조

```
backend/ardp-connector-v2/
├── pyproject.toml              의존성 · 도구 설정 (ruff · mypy · pytest)
├── .env.example                설정 키 목록 (spec §5)
├── docker-compose.yml          로컬 Postgres — 개발용
├── Makefile                    run · test · lint · typecheck · migrate · openapi
├── Dockerfile                  멀티스테이지
├── README.md                   무엇인가 · 띄우는 법 · «워크스페이스 멤버가 아니다»
├── CLAUDE.md                   이 서비스의 지침서
├── migrations/
│   ├── 001_create_schema.sql   connector 스키마 + schema_migrations
│   ├── 002_create_connections.sql
│   └── 003_create_scans.sql    scans + scan_items
├── src/connector/
│   ├── __init__.py
│   ├── __main__.py             python -m connector {serve,migrate}
│   ├── config.py               Settings (pydantic-settings)
│   ├── db.py                   asyncpg 풀 · 트랜잭션 헬퍼
│   ├── migrate.py              .sql 파일을 순서대로 적용
│   ├── crypto.py               자격증명 암·복호화 (Fernet)
│   ├── ids.py                  UUID v7 발급
│   ├── enums.py                ConnectionStatus · ScanStatus
│   ├── domain.py               dataclass — 프레임워크를 모른다
│   ├── errors.py               도메인 예외 (ConnectorError 계열)
│   ├── schemas.py              요청/응답 pydantic 모델
│   ├── drivers/
│   │   ├── base.py             Driver 프로토콜 · Column · ProbeResult · ScannedItem
│   │   ├── registry.py         유형 → 드라이버
│   │   ├── ftp.py              FTP 드라이버
│   │   └── postgres.py         PostgreSQL 드라이버
│   ├── repositories/
│   │   ├── connections.py      SQL 상수 + 행→도메인 매핑
│   │   └── scans.py            〃
│   ├── services/
│   │   ├── connections.py      유즈케이스
│   │   └── scans.py            스캔 실행 · 배치 적재
│   └── api/
│       ├── app.py              FastAPI 조립 · lifespan
│       ├── deps.py             요청에서 풀·서비스 꺼내기
│       ├── problem.py          RFC 9457 핸들러
│       ├── health.py           /health · /ready
│       ├── connection_types.py GET /connection-types
│       ├── connections.py      커넥션 CRUD + :test
│       └── scans.py            스캔 API
└── tests/
    ├── conftest.py             testcontainers Postgres · 마이그레이션 적용
    ├── unit/                   순수 함수 — 대역 없음
    └── integration/            진짜 Postgres · 진짜 FTP(pyftpdlib)
```

**각 파일의 책임 경계**

| 파일 | 무엇만 한다 | 무엇을 모른다 |
|---|---|---|
| `domain.py` | 값의 모양 | FastAPI · asyncpg · 드라이버 |
| `repositories/` | SQL 과 행→도메인 매핑 | HTTP · 드라이버 |
| `services/` | 유즈케이스 | HTTP · SQL 문자열 |
| `drivers/` | 유형별 접속·훑기 | DB · HTTP |
| `api/` | HTTP ↔ 서비스 호출 | SQL · 유형별 분기 |

**유형별 분기(`if connection_type == …`)는 `drivers/` 안에서만 존재한다.** 다른 어디에도 나오면 안 된다.

---

## Task 1: 서비스 뼈대 — 프로젝트 · 설정 · 헬스

**Files:**
- Create: `backend/ardp-connector-v2/pyproject.toml`
- Create: `backend/ardp-connector-v2/.env.example`
- Create: `backend/ardp-connector-v2/src/connector/__init__.py`
- Create: `backend/ardp-connector-v2/src/connector/config.py`
- Create: `backend/ardp-connector-v2/src/connector/api/__init__.py`
- Create: `backend/ardp-connector-v2/src/connector/api/health.py`
- Create: `backend/ardp-connector-v2/src/connector/api/app.py`
- Create: `backend/ardp-connector-v2/tests/__init__.py`
- Create: `backend/ardp-connector-v2/tests/unit/__init__.py`
- Create: `backend/ardp-connector-v2/tests/integration/__init__.py`
- Test: `backend/ardp-connector-v2/tests/unit/test_config.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_health.py`
- Modify: `pyproject.toml` (리포 루트 — `[tool.uv.workspace] exclude` 한 줄)

**Interfaces:**
- Consumes: 없음 (첫 태스크)
- Produces:
  - `connector.config.Settings` — pydantic-settings 클래스. `pg_dsn: str` · `pg_pool_min: int` · `pg_pool_max: int` · `secret_key: str` · `port: int` · `log_level: str` · `source_timeout_seconds: int` · `probe_warn_latency_ms: int` · `max_concurrent_scans: int` · `scan_batch_size: int` · `scan_flush_seconds: int` · `scan_max_items: int` · `scan_max_depth: int` · `page_size_default: int` · `page_size_max: int`
  - `connector.config.get_settings() -> Settings` — `functools.lru_cache` 로 감싼 싱글턴
  - `connector.api.app.create_app() -> FastAPI`
  - `connector.api.health.router` — `APIRouter`, **`GET /health` 만**.
    `/ready` 는 DB 를 보므로 풀이 생기는 Task 5 의 것이다 (spec 10장)

- [ ] **Step 1: `pyproject.toml` 을 만든다**

`backend/ardp-connector-v2/pyproject.toml`:

```toml
[project]
name = "ardp-connector-v2"
version = "0.1.0"
description = "원천에 붙어 무엇이 있는지 목록을 만들어 주는 서비스"
requires-python = ">=3.12"

# 이 서비스가 «직접» 쓰는 것만 적는다. 형제 컴포넌트도 ardp-core 도 없다.
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.32",
    "pydantic>=2.9",
    "pydantic-settings>=2.6",
    "asyncpg>=0.30",
    "cryptography>=43",
    "uuid-utils>=0.10",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3",
    "pytest-asyncio>=0.24",
    "httpx>=0.27",
    # Docker 가 있을 때만 쓴다 — CONNECTOR_TEST_PG_DSN 을 주면 이것 없이도 돈다
    "testcontainers[postgres]>=4.8",
    "pyftpdlib>=1.5",
    "ruff>=0.8",
    "mypy>=1.13",
]

[project.scripts]
connector = "connector.__main__:main"

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/connector"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
asyncio_mode = "auto"

[tool.ruff]
line-length = 100
src = ["src", "tests"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "B", "S", "ASYNC"]
# S101: pytest 는 assert 를 쓴다
ignore = ["S101"]

[tool.mypy]
python_version = "3.12"
strict = true
mypy_path = "src"
```

- [ ] **Step 2: 실패하는 설정 테스트를 쓴다**

`backend/ardp-connector-v2/tests/unit/test_config.py`:

```python
"""설정은 «이 폴더의» .env 하나에서 온다 (spec §5)."""

import pytest
from pydantic import ValidationError

from connector.config import Settings


def test_settings_read_required_values_from_env(monkeypatch):
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://u:p@localhost:5432/db")
    monkeypatch.setenv("CONNECTOR_SECRET_KEY", "k" * 44)

    settings = Settings()

    assert settings.pg_dsn == "postgresql://u:p@localhost:5432/db"
    assert settings.secret_key == "k" * 44


def test_settings_without_dsn_refuses_to_start(monkeypatch):
    """기본값이 없는 것 = 없으면 안 뜬다. 조용히 뜨는 쪽이 더 나쁘다."""
    monkeypatch.delenv("CONNECTOR_PG_DSN", raising=False)
    monkeypatch.setenv("CONNECTOR_SECRET_KEY", "k" * 44)

    with pytest.raises(ValidationError):
        Settings()


def test_settings_defaults_match_the_spec(monkeypatch):
    """코드에 박힌 숫자를 두지 않는다 — 기본값은 여기 한 곳에만 있다."""
    monkeypatch.setenv("CONNECTOR_PG_DSN", "postgresql://u:p@localhost:5432/db")
    monkeypatch.setenv("CONNECTOR_SECRET_KEY", "k" * 44)

    settings = Settings()

    assert settings.port == 8110
    assert settings.probe_warn_latency_ms == 1000
    assert settings.max_concurrent_scans == 4
    assert settings.scan_batch_size == 500
    assert settings.scan_flush_seconds == 5
    assert settings.scan_max_items == 200_000
    assert settings.scan_max_depth == 20
    assert settings.page_size_default == 10
    assert settings.page_size_max == 200
```

- [ ] **Step 3: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_config.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.config'`

- [ ] **Step 4: `config.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/config.py`:

```python
"""이 서비스가 읽는 설정 전부. 소스는 «이 폴더의» .env 하나다.

os.getenv 를 쓰지 않는다 — 설정 조회가 흩어지면 어느 값이 실제로 쓰이는지
코드를 다 읽어야 알게 된다. 키 이름은 env_prefix + 필드명이고,
.env.example 이 그 목차다.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CONNECTOR_", env_file=".env", extra="ignore"
    )

    #: 기본값을 두지 않는다 — 코드에 박힌 접속 정보가 되고, 키를 빠뜨려도 조용히 뜬다.
    pg_dsn: str
    #: 자격증명 암호화 키. 없으면 안 뜬다 — 평문 저장으로 조용히 떨어지면 안 된다.
    secret_key: str

    pg_pool_min: int = 1
    pg_pool_max: int = 10

    port: int = 8110
    log_level: str = "INFO"

    source_timeout_seconds: int = 10
    #: 이 값을 넘으면 status = warning (spec §6)
    probe_warn_latency_ms: int = 1000

    max_concurrent_scans: int = 4
    scan_batch_size: int = 500
    #: 취소 버튼의 «최대 반응 시간» 이기도 하다 (spec §12)
    scan_flush_seconds: int = 5
    scan_max_items: int = 200_000
    scan_max_depth: int = 20

    page_size_default: int = 10
    page_size_max: int = 200


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

- [ ] **Step 5: 설정 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_config.py -v`
Expected: PASS — 3 passed

- [ ] **Step 6: 실패하는 헬스 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_health.py`:

```python
"""/health 와 /ready 는 «다른» 질문에 답한다 (spec §10).

합치면 DB 가 잠깐 끊길 때 쿠버네티스가 멀쩡한 파드를 죽인다.
"""

from fastapi.testclient import TestClient

from connector.api.app import create_app


def test_health_answers_without_touching_the_database():
    """liveness — 프로세스가 살아 있는가. 의존물을 «안» 본다."""
    client = TestClient(create_app())

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "ardp-connector-v2"}
```

- [ ] **Step 7: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_health.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.api.app'`

- [ ] **Step 8: `health.py` 와 `app.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/api/health.py`:

```python
"""자기 자신만 말한다. 뒤쪽을 모아 보여주지 않는다."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, str]:
    """liveness — 프로세스가 살아 있는가. **의존물을 보지 않는다.**

    DB 를 여기서 확인하면 DB 가 잠깐 끊길 때 오케스트레이터가
    멀쩡한 파드를 죽인다.
    """
    return {"status": "ok", "service": "ardp-connector-v2"}
```

`backend/ardp-connector-v2/src/connector/api/app.py`:

```python
"""FastAPI 조립. 여기서만 조립한다 — 서비스는 포트만 알고 어댑터는 자기 일만 안다."""

from __future__ import annotations

from fastapi import FastAPI

from connector.api import health


def create_app() -> FastAPI:
    app = FastAPI(
        title="ARDP Connector",
        version="0.1.0",
        description="원천에 붙어 무엇이 있는지 목록을 만들어 준다.",
    )
    app.include_router(health.router)
    return app
```

`backend/ardp-connector-v2/src/connector/__init__.py` · `api/__init__.py` · `tests/__init__.py` · `tests/unit/__init__.py` · `tests/integration/__init__.py` 는 **빈 파일**로 만든다.

- [ ] **Step 9: 헬스 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest -v`
Expected: PASS — 4 passed

- [ ] **Step 10: `.env.example` 을 쓴다**

`backend/ardp-connector-v2/.env.example`:

```bash
# ardp-connector-v2 — 이 서비스가 읽는 설정 전부
#
# 루트 .env 를 «안» 본다. 이 폴더의 .env 하나가 소스다.
# 기본값이 없는 것(PG_DSN · SECRET_KEY)은 없으면 서비스가 뜨지 않는다.

# ── 저장소 ───────────────────────────────────────────────
CONNECTOR_PG_DSN=postgresql://ardp:ardp@localhost:5433/connector
CONNECTOR_PG_POOL_MIN=1
CONNECTOR_PG_POOL_MAX=10

# ── 자격증명 암호화 ──────────────────────────────────────
# Fernet 키. 만드는 법:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
CONNECTOR_SECRET_KEY=

# ── 서버 ─────────────────────────────────────────────────
# 8100 은 기존 ardp-connector 가 쓴다
CONNECTOR_PORT=8110
CONNECTOR_LOG_LEVEL=INFO

# ── 연결 테스트 ──────────────────────────────────────────
CONNECTOR_SOURCE_TIMEOUT_SECONDS=10
# 이 값을 넘으면 status 가 warning 이 된다
CONNECTOR_PROBE_WARN_LATENCY_MS=1000

# ── 스캔 ─────────────────────────────────────────────────
CONNECTOR_MAX_CONCURRENT_SCANS=4
CONNECTOR_SCAN_BATCH_SIZE=500
# 취소 버튼의 최대 반응 시간이기도 하다
CONNECTOR_SCAN_FLUSH_SECONDS=5
CONNECTOR_SCAN_MAX_ITEMS=200000
CONNECTOR_SCAN_MAX_DEPTH=20

# ── 목록 ─────────────────────────────────────────────────
CONNECTOR_PAGE_SIZE_DEFAULT=10
CONNECTOR_PAGE_SIZE_MAX=200
```

- [ ] **Step 11: 루트 워크스페이스에서 «제외»한다**

리포 루트 `pyproject.toml` 의 `[tool.uv.workspace]` 블록에 `exclude` 를 더한다:

```toml
[tool.uv.workspace]
members = [
    "backend/ardp-core",
    "backend/ardp-connector",
    "backend/ardp-governance",
    "backend/ardp-packager",
    "backend/ardp-app-api",
    "backend/ardp-app-orchestrator",
]
# 워크스페이스 멤버가 «아니다». backend/ 안에 있다는 이유로 멤버로 읽히지 않게
# 여기에 적어 둔다 — 안전장치가 아니라 선언이다.
exclude = ["backend/ardp-connector-v2"]
```

- [ ] **Step 12: 루트 검사가 여전히 초록인지 확인한다**

Run: `cd ../.. && uv sync --dry-run`
Expected: `backend/ardp-connector-v2` 가 워크스페이스에 안 들어간다 (에러 없음)

- [ ] **Step 13: 커밋**

```bash
git add backend/ardp-connector-v2 pyproject.toml
git commit -m "feat: ardp-connector-v2 뼈대 — 설정과 헬스

pydantic-settings 로 이 폴더의 .env 하나만 읽는다. 기본값이 없는 것
(PG_DSN · SECRET_KEY)은 없으면 뜨지 않는다 — 조용히 뜨는 쪽이 더 나쁘다.

/health 는 liveness 라 의존물을 보지 않는다. DB 를 여기서 확인하면
DB 가 잠깐 끊길 때 멀쩡한 파드가 죽는다.

루트 pyproject 의 workspace exclude 에 적어 둔다. backend/ 안에 있다는
이유로 멤버로 읽히지 않게 하는 선언이다."
```

---

## Task 1.5: 규칙을 «기계»로 집행한다

> **왜 이 태스크가 두 번째인가** — `CLAUDE.md` 의 절대 규칙 10개는 사람이 읽는 것이고,
> 이 계획은 태스크마다 다른 사람(또는 다른 에이전트)이 구현한다. **사람이 읽는 규칙은
> 잊히고 테스트는 안 잊힌다.** 규칙을 나중에 넣으면 그때는 이미 어겨져 있다.

**Files:**
- Create: `backend/ardp-connector-v2/tests/architecture/__init__.py`
- Create: `backend/ardp-connector-v2/tests/architecture/test_rules.py`

**Interfaces:**
- Consumes: Task 1 의 폴더 구조
- Produces: 없음 (검사만 한다). 이후 모든 태스크가 이 테스트를 통과해야 한다

- [ ] **Step 1: 규칙 검사 테스트를 쓴다**

`backend/ardp-connector-v2/tests/architecture/test_rules.py`:

```python
"""`CLAUDE.md` 의 절대 규칙을 «기계»로 집행한다.

사람이 읽는 규칙은 잊힌다. 이 파일은 안 잊는다.

**빈 집합 위에서 통과하는 검사를 만들지 않는다** — 각 검사는 「볼 파일이
하나 이상 있다」를 같이 확인한다. 소스가 없어서 초록인 것은 초록이 아니다.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "connector"
MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def python_files() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_there_is_something_to_check():
    """이 파일의 나머지 검사가 «빈 집합 위에서» 통과하지 않게 한다."""
    assert len(python_files()) >= 3


# ── 규칙 2: 설정은 이 폴더의 .env 하나 ────────────────────────────────
def test_nobody_reads_the_environment_directly():
    """`os.getenv` 가 흩어지면 어느 값이 실제로 쓰이는지 코드를 다 읽어야 안다."""
    offenders = [
        path.name
        for path in python_files()
        if re.search(r"\bos\.(getenv|environ)\b", read(path))
    ]

    assert offenders == [], f"pydantic-settings 로만 읽는다: {offenders}"


def test_the_env_file_is_this_folder_not_the_repo_root():
    """루트 `.env` 를 읽으면 그 순간 독립이 아니다."""
    config = read(SRC / "config.py")

    assert 'env_file=".env"' in config
    assert "../" not in config


# ── 규칙 3: DDL 은 .sql 파일 ──────────────────────────────────────────
def test_no_ddl_hides_in_python():
    """스키마 변경이 diff 로 보이려면 DDL 이 파일이어야 한다."""
    offenders = [
        path.name
        for path in python_files()
        if re.search(r"\bCREATE\s+(TABLE|INDEX)\b", read(path), re.IGNORECASE)
        and path.name != "migrate.py"  # 부트스트랩 두 줄만 예외다
    ]

    assert offenders == [], f"DDL 은 migrations/*.sql 에 둔다: {offenders}"


def test_migration_numbers_are_unique_and_gapless():
    """번호가 겹치면 어느 것이 먼저인지 모른다."""
    numbers = sorted(int(p.name.split("_", 1)[0]) for p in MIGRATIONS.glob("*.sql"))

    assert numbers, "마이그레이션이 하나도 없다"
    assert len(numbers) == len(set(numbers)), f"번호가 겹친다: {numbers}"
    assert numbers == list(range(1, len(numbers) + 1)), f"번호가 비었다: {numbers}"


# ── 규칙 4: SQL 은 repositories/ 안에만 ───────────────────────────────
def test_sql_lives_only_in_repositories():
    """흩어지면 어떤 쿼리가 도는지 코드를 다 읽어야 안다."""
    allowed = {"repositories", "migrate.py"}
    pattern = re.compile(r"\b(SELECT|INSERT INTO|UPDATE|DELETE FROM)\b")

    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if path.parent.name not in allowed
        and path.name not in allowed
        and pattern.search(read(path))
    ]

    assert offenders == [], f"SQL 은 repositories/ 안 상수로 모은다: {offenders}"


def test_no_sql_is_built_by_string_formatting_of_values():
    """값은 언제나 $n 파라미터다. f-string 으로 «값»을 넣으면 주입이 된다."""
    repositories = sorted((SRC / "repositories").glob("*.py"))
    assert repositories, "저장소가 하나도 없다"

    for path in repositories:
        for node in ast.walk(ast.parse(read(path))):
            if not isinstance(node, ast.JoinedStr):
                continue
            rendered = "".join(
                part.value for part in node.values if isinstance(part, ast.Constant)
            )
            if not re.search(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", rendered, re.I):
                continue
            # 허용되는 보간은 «자리표»뿐이다 — $1, $2 를 세는 것과 WHERE 조각 조립.
            assert "$" in rendered or "{where}" in rendered or "WHERE" in rendered, (
                f"{path.name}: SQL 에 값을 문자열로 넣지 않는다"
            )


# ── 규칙 5: 유형별 분기는 drivers/ 안에서 끝난다 ──────────────────────
def test_no_type_branching_outside_drivers():
    """서비스 층에 `if connection_type == ...` 이 생기면 레지스트리를 둔 값이 사라진다."""
    pattern = re.compile(r"connection_type\s*==|item_type\s*==")

    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if path.parent.name != "drivers" and pattern.search(read(path))
    ]

    assert offenders == [], f"유형별 분기는 드라이버 안에서 끝난다: {offenders}"


# ── 규칙 6: 자격증명은 응답에 «필드 자체가 없다» ──────────────────────
def test_no_response_model_declares_a_secret():
    """마스킹이 아니라 부재다. 마스킹은 「값이 있다」를 알려준다."""
    tree = ast.parse(read(SRC / "schemas.py"))
    checked = 0

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        if not (node.name.endswith("Out") or node.name.endswith("Page")):
            continue
        checked += 1
        fields = {
            stmt.target.id
            for stmt in node.body
            if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name)
        }
        assert not fields & {"secret", "password", "encrypted_secret"}, node.name

    assert checked >= 1, "응답 모델이 하나도 없다"


# ── 규칙 8: 경로에 버전을 안 붙인다 ───────────────────────────────────
def test_no_route_carries_a_version_prefix():
    """게이트웨이가 앞에 무엇을 붙이든 그것은 게이트웨이의 일이다."""
    api = sorted((SRC / "api").glob("*.py"))
    assert api, "API 모듈이 하나도 없다"

    offenders = [path.name for path in api if re.search(r'["\']/v\d', read(path))]

    assert offenders == [], f"경로에 버전을 붙이지 않는다: {offenders}"


# ── 규칙 1: 완전 독립 ─────────────────────────────────────────────────
def test_nothing_imports_a_sibling_component():
    """`ardp-core` 를 import 하면 그 순간 독립 배포가 아니다."""
    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if re.search(r"^\s*(from|import)\s+ardp\b", read(path), re.MULTILINE)
    ]

    assert offenders == [], f"형제 컴포넌트를 import 하지 않는다: {offenders}"


# ── 선언만 되고 «아무도 안 읽는» 설정 ─────────────────────────────────
#: 아직 쓰이지 않는 설정과 그것을 배선할 태스크. **이 목록은 «줄어들기만» 한다.**
#: 여기 이름이 남아 있는 한 그 설정은 거짓말이다 — `.env` 에서 바꿔도 아무 일이 안 일어난다.
PENDING_SETTINGS = {
    "max_concurrent_scans": "Task 13",
    "scan_batch_size": "Task 13",
    "scan_flush_seconds": "Task 13",
    "scan_max_items": "Task 13",
    "scan_max_depth": "Task 12",
}


def test_no_setting_is_declared_and_then_ignored():
    """**선언했는데 아무도 안 읽는 설정은 거짓말이다.**

    `.env` 에 적혀 있고 문서에 있고 기본값까지 있는데 바꿔도 아무 일이 안 일어난다.
    그것을 발견하는 자리는 대개 「왜 안 먹지」로 한 시간을 쓴 뒤다.

    `==` 로 비교하는 이유 — 배선이 끝났는데 목록에서 안 지우면 **여기서 빨개진다.**
    `<=` 였다면 조용히 낡는다.
    """
    config_source = read(SRC / "config.py")
    declared = set(re.findall(r"^    ([a-z_]+):", config_source, re.MULTILINE))
    assert declared, "설정이 하나도 없다"

    elsewhere = "".join(read(path) for path in python_files() if path.name != "config.py")
    unread = {name for name in declared if name not in elsewhere}

    assert unread == set(PENDING_SETTINGS), (
        f"안 읽히는 설정이 목록과 다르다. 실제={sorted(unread)} "
        f"목록={sorted(PENDING_SETTINGS)} — 배선했으면 목록에서 지우고, "
        f"새로 생겼으면 배선하거나 설정을 지운다"
    )


# ── 규칙 7: 모르는 값을 0 이나 오늘로 안 채운다 ───────────────────────
@pytest.mark.parametrize("field", ["size_bytes", "modified_at"])
def test_unknown_values_are_not_filled_in(field: str):
    """0 바이트와 「모른다」는 다른 사건이고, 채우면 합계가 조용히 틀려진다.

    **«쓰는 자리»만 본다.** `sum(item.size_bytes or 0 for ...)` 같은 합산은 정당하다 —
    None 을 0 으로 «세는» 것이지 0 을 «저장»하는 것이 아니다.
    """
    offenders = [
        str(path.relative_to(SRC))
        for path in python_files()
        if re.search(rf"{field}=0\b", read(path))
        or re.search(rf"{field}=datetime\.(now|today)", read(path))
    ]

    assert offenders == [], f"{field} 를 0 으로 채우지 않는다: {offenders}"
```

- [ ] **Step 2: 테스트를 돌린다 — 지금은 소스가 적어 대부분 초록이다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/architecture -v`
Expected: PASS — **`test_migration_numbers_are_unique_and_gapless` 만 FAIL** (마이그레이션이 아직 없다)

- [ ] **Step 3: 그 하나를 Task 2 가 채울 때까지 xfail 로 «표시»한다**

`test_migration_numbers_are_unique_and_gapless` 위에 데코레이터를 붙인다:

```python
@pytest.mark.xfail(
    strict=True,
    reason="Task 2 가 migrations/ 를 만든다. **구현되는 순간 «예상 밖 통과»로 빨개지고**, "
    "그때 이 데코레이터를 지우는 것이 Task 2 의 마지막 한 줄이다",
)
def test_migration_numbers_are_unique_and_gapless():
```

**`skip` 이 아니라 `xfail(strict=True)` 인 이유** — `skip` 은 구현이 끝나도 영원히
조용하다. 조용한 실패다. `xfail(strict)` 은 마이그레이션이 생기는 순간
「예상 밖 통과」로 CI 를 빨갛게 만들어 **데코레이터를 지우라고 말한다.**

- [ ] **Step 4: 전부 초록인지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest -v`
Expected: PASS — architecture 9 passed, 1 xfailed

- [ ] **Step 5: `Makefile` 이 아직 없으므로 `pytest` 가 이 폴더도 보는지 확인한다**

`pyproject.toml` 의 `testpaths = ["tests"]` 가 `tests/architecture` 를 포함한다.
Run: `cd backend/ardp-connector-v2 && uv run pytest --collect-only -q | tail -3`
Expected: architecture 테스트가 수집 목록에 있다

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "test: 규칙을 기계로 집행한다

CLAUDE.md 의 절대 규칙 10개는 사람이 읽는 것이고, 이 계획은 태스크마다 다른
사람이 구현한다. 사람이 읽는 규칙은 잊히고 테스트는 안 잊는다. 규칙을 나중에
넣으면 그때는 이미 어겨져 있다.

검사하는 것: os.getenv 부재 · env_file 이 이 폴더 · DDL 이 .py 에 없음 ·
마이그레이션 번호의 유일성과 연속성 · SQL 이 repositories 밖에 없음 ·
f-string 으로 값을 넣지 않음 · 유형별 분기가 drivers 밖에 없음 ·
응답 모델에 secret 없음 · 경로에 /v 없음 · ardp import 없음 ·
모르는 값을 0 으로 안 채움.

빈 집합 위에서 통과하지 않게 각 검사가 「볼 파일이 하나 이상」을 같이 본다.
소스가 없어서 초록인 것은 초록이 아니다.

마이그레이션 번호 검사만 xfail(strict) 이다. Task 2 가 migrations/ 를 만드는
순간 «예상 밖 통과»로 빨개지고, 그 데코레이터를 지우는 것이 Task 2 의 마지막
한 줄이다. skip 이면 구현이 끝나도 영원히 조용하다."
```

---

## Task 2: 마이그레이션 — `.sql` 파일과 `migrate` 명령

**Files:**
- Create: `backend/ardp-connector-v2/migrations/001_create_schema.sql`
- Create: `backend/ardp-connector-v2/migrations/002_create_connections.sql`
- Create: `backend/ardp-connector-v2/migrations/003_create_scans.sql`
- Create: `backend/ardp-connector-v2/src/connector/db.py`
- Create: `backend/ardp-connector-v2/src/connector/migrate.py`
- Create: `backend/ardp-connector-v2/src/connector/__main__.py`
- Create: `backend/ardp-connector-v2/docker-compose.yml`
- Create: `backend/ardp-connector-v2/tests/conftest.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_migrate.py`

**Interfaces:**
- Consumes: `connector.config.Settings` · `get_settings()` (Task 1)
- Produces:
  - `connector.db.create_pool(settings: Settings) -> asyncpg.Pool`
  - `connector.migrate.MIGRATIONS_DIR: Path`
  - `connector.migrate.pending(applied: set[str]) -> list[Path]` — 아직 안 돌린 파일을 번호 순으로
  - `connector.migrate.apply_all(pool: asyncpg.Pool) -> list[str]` — 적용한 파일 이름 목록 (멱등)
  - `connector.__main__.main(argv: list[str] | None = None) -> int` — `serve` · `migrate`

- [ ] **Step 1: DDL 세 파일을 쓴다**

`migrations/001_create_schema.sql`:

```sql
-- 전용 스키마. 같은 인스턴스를 쓰되 다른 스키마의 테이블을 보지 않는다.
CREATE SCHEMA IF NOT EXISTS connector;

-- 「이 DB 가 몇 번까지 왔나」를 추측하지 않는다.
CREATE TABLE IF NOT EXISTS connector.schema_migrations (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
```

`migrations/002_create_connections.sql`:

```sql
CREATE TABLE connector.connections (
    id                uuid        PRIMARY KEY,
    name              text        NOT NULL,
    connection_type   text        NOT NULL,
    config            jsonb       NOT NULL DEFAULT '{}'::jsonb,
    encrypted_secret  bytea,
    description       text        NOT NULL DEFAULT '',
    status            text        NOT NULL DEFAULT 'unverified',
    last_tested_at    timestamptz,
    last_latency_ms   integer,
    last_error        text,
    created_at        timestamptz NOT NULL DEFAULT now(),
    updated_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT connections_name_key UNIQUE (name)
);

CREATE INDEX connections_by_type    ON connector.connections (connection_type);
CREATE INDEX connections_by_status  ON connector.connections (status);
CREATE INDEX connections_by_created ON connector.connections (created_at DESC);
```

`migrations/003_create_scans.sql`:

```sql
CREATE TABLE connector.scans (
    id             uuid        PRIMARY KEY,
    connection_id  uuid        NOT NULL REFERENCES connector.connections(id) ON DELETE CASCADE,
    source_path    text        NOT NULL DEFAULT '',
    status         text        NOT NULL DEFAULT 'queued',
    item_count     integer     NOT NULL DEFAULT 0,
    total_bytes    bigint      NOT NULL DEFAULT 0,
    error          text,
    started_at     timestamptz,
    finished_at    timestamptz,
    created_at     timestamptz NOT NULL DEFAULT now(),
    updated_at     timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX scans_by_connection ON connector.scans (connection_id);
CREATE INDEX scans_by_status     ON connector.scans (status);
-- 「같은 경로의 최근 스캔 이어 쓰기」가 이것을 탄다
CREATE INDEX scans_resumable     ON connector.scans (connection_id, source_path, created_at DESC)
                                 WHERE status = 'done';

CREATE TABLE connector.scan_items (
    id           uuid        PRIMARY KEY,
    scan_id      uuid        NOT NULL REFERENCES connector.scans(id) ON DELETE CASCADE,
    source_path  text        NOT NULL,
    name         text        NOT NULL,
    item_type    text        NOT NULL DEFAULT '',
    size_bytes   bigint,
    modified_at  timestamptz,
    is_archive   boolean     NOT NULL DEFAULT false,
    is_selected  boolean     NOT NULL DEFAULT false,
    CONSTRAINT scan_items_source_path_key UNIQUE (scan_id, source_path)
);

CREATE INDEX scan_items_by_scan ON connector.scan_items (scan_id, source_path);
CREATE INDEX scan_items_by_type ON connector.scan_items (scan_id, item_type);
CREATE INDEX scan_items_selected ON connector.scan_items (scan_id) WHERE is_selected;
```

- [ ] **Step 2: `docker-compose.yml` 을 쓴다**

`backend/ardp-connector-v2/docker-compose.yml`:

```yaml
# 이 서비스가 로컬에서 서려면 필요한 것. 떼어내면 그대로 리포다.
# 포트가 5433 인 이유 — 5432 는 다른 Postgres 가 이미 쓸 수 있다.
services:
  postgres:
    image: postgres:16-alpine
    environment:
      POSTGRES_USER: ardp
      POSTGRES_PASSWORD: ardp
      POSTGRES_DB: connector
    ports:
      - "5433:5432"
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ardp -d connector"]
      interval: 3s
      timeout: 3s
      retries: 10
```

- [ ] **Step 3: 실패하는 마이그레이션 테스트를 쓴다**

`backend/ardp-connector-v2/tests/conftest.py`:

```python
"""통합 테스트는 «진짜» Postgres 위에서 돈다.

저장소를 대역으로 두면 초록이 「대역이 그렇게 행동한다」밖에 뜻하지 않는다.
그 애매함을 없애는 것이 여기서 치르는 값이다.

── Postgres 를 «어디서» 구하나 ─────────────────────────────────────
둘 다 받는다. Docker 가 있으면 아무것도 안 해도 되고, 없으면 이미 떠 있는
DB 를 가리키면 된다.

    CONNECTOR_TEST_PG_DSN 이 있다   → 그 DB 를 쓴다 (Docker 불필요)
    없다                            → testcontainers 로 띄운다

**전용 DB 여야 한다.** 아래 `pool` 픽스처가 `DROP SCHEMA connector CASCADE` 를
돌린다 — 팀 데이터가 있는 DB 를 가리키면 그것을 지운다.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator

import asyncpg
import pytest
import pytest_asyncio

from connector.config import Settings
from connector.db import create_pool
from connector.migrate import apply_all

#: 테스트용 Fernet 키. **32바이트여야 한다** — 형식이 틀리면 SecretBox 생성이 죽는다.
#: base64.urlsafe_b64encode(b"ardp-connector-v2-test-key-32byt")
TEST_SECRET_KEY = "YXJkcC1jb25uZWN0b3ItdjItdGVzdC1rZXktMzJieXQ="  # noqa: S105 — 테스트용 키다

#: **`os.environ` 금지 규칙의 대상이 아니다.** 그 규칙은 «서비스가 읽는 설정»을
#: 한 곳으로 모으는 것이고(`src/connector/config.py`), 이것은 「테스트가 어느 DB 를
#: 쓸 것인가」라는 테스트 실행 환경의 문제다. 아키텍처 검사도 `src/` 만 훑는다.
_DSN_ENV = "CONNECTOR_TEST_PG_DSN"


@pytest.fixture(scope="session")
def postgres_dsn() -> Iterator[str]:
    given = os.environ.get(_DSN_ENV)
    if given:
        yield given
        return

    # Docker 가 없으면 여기서 명확하게 죽는다 — 「왜 안 되지」를 헤매지 않게.
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError as exc:  # pragma: no cover
        raise RuntimeError(
            f"{_DSN_ENV} 가 없고 testcontainers 도 없다. 둘 중 하나가 필요하다"
        ) from exc

    with PostgresContainer("postgres:16-alpine", driver=None) as container:
        yield container.get_connection_url()


@pytest.fixture()
def settings(postgres_dsn: str) -> Settings:
    return Settings(pg_dsn=postgres_dsn, secret_key=TEST_SECRET_KEY)


@pytest_asyncio.fixture()
async def pool(settings: Settings) -> AsyncIterator[asyncpg.Pool]:
    """스키마를 «매 테스트마다» 새로 만든다. 테스트끼리 행을 물려주지 않는다."""
    created = await create_pool(settings)
    async with created.acquire() as conn:
        await conn.execute("DROP SCHEMA IF EXISTS connector CASCADE")
    await apply_all(created)
    try:
        yield created
    finally:
        await created.close()
```

`backend/ardp-connector-v2/tests/integration/test_migrate.py`:

```python
"""마이그레이션은 «멱등»이다 — 두 번 돌려도 안전해야 파드가 둘이어도 된다."""

from __future__ import annotations

import asyncio

import asyncpg

from connector.config import Settings
from connector.db import create_pool
from connector.migrate import apply_all, pending


async def test_apply_all_creates_every_table(pool: asyncpg.Pool) -> None:
    rows = await pool.fetch(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'connector'"
    )
    tables = {row["table_name"] for row in rows}

    assert tables == {"schema_migrations", "connections", "scans", "scan_items"}


async def test_apply_all_is_idempotent(pool: asyncpg.Pool) -> None:
    """두 번째 호출은 아무것도 안 한다 — 이미 적용한 번호를 DB 가 기억한다."""
    second = await apply_all(pool)

    assert second == []


async def test_pending_orders_by_number_not_alphabetically() -> None:
    """010 이 002 보다 «뒤»여야 한다. 문자열 정렬이면 010 이 앞에 온다."""
    files = pending(applied=set())

    numbers = [int(path.name.split("_", 1)[0]) for path in files]
    assert numbers == sorted(numbers)


async def test_two_migrations_at_once_do_not_collide(settings: Settings) -> None:
    """**동시에 돌려도 둘 다 예외 없이 끝난다** — advisory lock 이 그것을 보장한다.

    락이 없으면 진 쪽이 `relation already exists` 로 «설명 없이» 죽는다.
    그리고 그것이 드러나는 자리가 하필 배포 자동화라 가장 디버깅하기 어렵다.
    """
    first = await create_pool(settings)
    second = await create_pool(settings)
    try:
        async with first.acquire() as conn:
            await conn.execute("DROP SCHEMA IF EXISTS connector CASCADE")

        both = await asyncio.gather(apply_all(first), apply_all(second))

        # 한 쪽이 전부 돌리고 다른 쪽은 아무것도 안 돌린다 — 둘 다 «성공»한다.
        assert sorted(len(done) for done in both)[0] == 0
        assert sorted(len(done) for done in both)[1] >= 3

        applied = await first.fetchval(
            "SELECT count(*) FROM connector.schema_migrations"
        )
        assert applied >= 3
    finally:
        await first.close()
        await second.close()


async def test_a_fresh_database_gets_every_migration(settings: Settings) -> None:
    """빈 집합 위에서 통과하는 검사를 만들지 않는다 — 목록이 «비어 있지 않음»을 같이 본다."""
    fresh = await create_pool(settings)
    try:
        async with fresh.acquire() as conn:
            await conn.execute("DROP SCHEMA IF EXISTS connector CASCADE")
        applied = await apply_all(fresh)

        assert len(applied) >= 3
        assert applied == sorted(applied, key=lambda name: int(name.split("_", 1)[0]))
    finally:
        await fresh.close()
```

- [ ] **Step 4: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_migrate.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.db'`

- [ ] **Step 5: `db.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/db.py`:

```python
"""asyncpg 풀. ORM 을 두지 않는다 — SQL 이 코드에 그대로 보이는 쪽을 택했다."""

from __future__ import annotations

import asyncpg

from connector.config import Settings


async def create_pool(settings: Settings) -> asyncpg.Pool:
    """요청을 «동시에» 받으므로 연결 하나를 공유하지 않는다.

    공유하면 두 요청이 같은 커서를 밟고, 그 증상은 부하가 있을 때만 나타난다.
    """
    pool = await asyncpg.create_pool(
        settings.pg_dsn,
        min_size=settings.pg_pool_min,
        max_size=settings.pg_pool_max,
    )
    if pool is None:  # pragma: no cover — asyncpg 계약상 None 이 올 수 있다
        raise RuntimeError("커넥션 풀을 만들지 못했다")
    return pool
```

- [ ] **Step 6: `migrate.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/migrate.py`:

```python
"""번호 매긴 .sql 을 순서대로 적용한다.

DDL 을 파이썬 문자열에 넣지 않는 이유 — 스키마 변경이 diff 로 안 보이고,
리뷰에서 「무엇이 바뀌었나」를 읽을 수 없게 된다.

down(되돌리기)은 만들지 않는다. 운영에서 되돌리는 마이그레이션은 거의 언제나
데이터를 잃고, 그 사실은 되돌린 뒤에 안다. 되돌릴 일이 생기면 앞으로 가는 새 파일을 쓴다.
"""

from __future__ import annotations

from pathlib import Path

import asyncpg

#: 패키지 밖의 형제 폴더다. 이미지에 «같이» 실려야 배포 전에 이 이미지로 돌릴 수 있다.
MIGRATIONS_DIR = Path(__file__).resolve().parent.parent.parent / "migrations"

_BOOTSTRAP = """
CREATE SCHEMA IF NOT EXISTS connector;
CREATE TABLE IF NOT EXISTS connector.schema_migrations (
    filename    text        PRIMARY KEY,
    applied_at  timestamptz NOT NULL DEFAULT now()
);
"""


#: 이 서비스의 마이그레이션 자물쇠 하나. 값은 아무거나 되지만 **고정이어야 한다** —
#: 바뀌면 옛 프로세스와 새 프로세스가 «다른» 자물쇠를 잡고 서로를 못 본다.
_LOCK_KEY = 8110_0001


def _number_of(path: Path) -> int:
    """001_foo.sql -> 1.  **문자열 정렬을 쓰지 않는다** — 010 이 002 앞에 온다."""
    try:
        return int(path.name.split("_", 1)[0])
    except ValueError as exc:
        # 「invalid literal for int()」만 나오면 어느 파일이 문제인지 모른다.
        raise ValueError(f"마이그레이션 파일명이 번호로 시작하지 않는다: {path.name}") from exc


def pending(applied: set[str]) -> list[Path]:
    files = [p for p in MIGRATIONS_DIR.glob("*.sql") if p.name not in applied]
    return sorted(files, key=_number_of)


async def apply_all(pool: asyncpg.Pool) -> list[str]:
    """아직 안 돌린 것만 번호 순서대로. **파일 하나가 한 트랜잭션이다.**

    돌린 파일 이름을 돌려준다 — 두 번째 호출은 빈 목록이다(멱등).

    ── 왜 자물쇠가 필요한가 ─────────────────────────────────────────
    파일마다의 트랜잭션은 원자적이라 «부분 손상»은 없다. 그런데 두 프로세스가
    동시에 돌면 둘 다 같은 파일을 「아직 안 돌렸다」로 보고, 진 쪽이
    `relation already exists` 로 **설명 없이 죽는다.** 그리고 그것이 드러나는
    자리가 하필 배포 자동화(Job parallelism)라 가장 디버깅하기 어렵다.

    **세션 락이지 트랜잭션 락이 아니다** — 우리는 여러 트랜잭션에 «걸쳐» 잡고
    있어야 하므로 `pg_advisory_xact_lock` 은 안 된다 (그것은 트랜잭션이 끝날 때 풀린다).
    """
    async with pool.acquire() as lock_conn:
        await lock_conn.execute("SELECT pg_advisory_lock($1)", _LOCK_KEY)
        try:
            return await _apply_locked(pool)
        finally:
            # **반드시 놓는다.** 안 놓으면 다음 배포가 영원히 기다린다.
            # 잡은 «그» 연결에서 놓아야 한다 — advisory lock 은 세션 단위라
            # 다른 연결에서 부르면 조용히 아무 일도 안 일어난다.
            await lock_conn.execute("SELECT pg_advisory_unlock($1)", _LOCK_KEY)


async def _apply_locked(pool: asyncpg.Pool) -> list[str]:
    """자물쇠를 잡은 «안»에서 도는 부분. 파일 하나가 한 트랜잭션이다."""
    async with pool.acquire() as conn:
        await conn.execute(_BOOTSTRAP)
        rows = await conn.fetch("SELECT filename FROM connector.schema_migrations")
        applied = {row["filename"] for row in rows}

    done: list[str] = []
    for path in pending(applied):
        sql = path.read_text(encoding="utf-8")
        async with pool.acquire() as conn, conn.transaction():
            await conn.execute(sql)
            await conn.execute(
                "INSERT INTO connector.schema_migrations (filename) VALUES ($1)",
                path.name,
            )
        done.append(path.name)
    return done
```

- [ ] **Step 7: `__main__.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/__main__.py`:

```python
"""손으로 불러 볼 자리.

    python -m connector migrate    스키마를 적용하고 끝
    python -m connector serve      서비스를 띄운다
"""

from __future__ import annotations

import asyncio
import sys

from connector.config import get_settings
from connector.db import create_pool
from connector.migrate import apply_all


async def _migrate() -> int:
    settings = get_settings()
    pool = await create_pool(settings)
    try:
        applied = await apply_all(pool)
    finally:
        await pool.close()

    if not applied:
        print("  이미 최신이다 — 적용할 마이그레이션이 없다")
    for name in applied:
        print(f"  적용  {name}")
    return 0


def _serve() -> int:
    import uvicorn

    settings = get_settings()
    uvicorn.run(
        "connector.api.app:create_app",
        factory=True,
        host="0.0.0.0",  # noqa: S104 — 컨테이너 안이다
        port=settings.port,
        log_level=settings.log_level.lower(),
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    # Windows 콘솔은 기본이 cp949 라 한국어 출력이 깨진다.
    # 컨테이너(UTF-8)에서는 아무 일도 일어나지 않는다.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    args = sys.argv[1:] if argv is None else argv
    command = args[0] if args else ""

    if command == "migrate":
        return asyncio.run(_migrate())
    if command == "serve":
        return _serve()

    print("사용법: python -m connector {migrate|serve}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 8: 마이그레이션 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_migrate.py -v`
Expected: PASS — 4 passed

- [ ] **Step 9: 실제 DB 에 손으로 돌려 본다**

Run — **Docker 가 있으면**:
```bash
cd backend/ardp-connector-v2
docker compose up -d postgres
cp .env.example .env
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# 출력값을 .env 의 CONNECTOR_SECRET_KEY 에 넣는다
uv run python -m connector migrate
```

**Docker 가 없으면** — 이미 떠 있는 Postgres 를 쓴다. `.env` 의
`CONNECTOR_PG_DSN` 을 그 DB 로 맞추고 `migrate` 만 돌린다. `docker compose` 줄만
빠지고 나머지는 같다. **전용 DB 여야 한다** — `migrate` 는 안전하지만 테스트가
`DROP SCHEMA` 를 돌린다.
Expected:
```
  적용  001_create_schema.sql
  적용  002_create_connections.sql
  적용  003_create_scans.sql
```

한 번 더 돌린다 → `이미 최신이다 — 적용할 마이그레이션이 없다`

- [ ] **Step 10: Task 1.5 의 `xfail` 을 지운다**

`tests/architecture/test_rules.py` 의 `test_migration_numbers_are_unique_and_gapless`
위에 붙은 `@pytest.mark.xfail(...)` 를 **지운다.** 마이그레이션이 생겼으므로
이제 그냥 통과해야 한다.

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/architecture -v`
Expected: PASS — 10 passed, **xfailed 0**

> 지우지 않으면 `strict=True` 라 「예상 밖 통과」로 빨개진다.
> **그 데코레이터를 지우는 것이 이 태스크의 마지막 한 줄이다.**

- [ ] **Step 11: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 마이그레이션 — 번호 매긴 .sql 과 migrate 명령"
```

---

## Task 3: 드라이버 계약 · 레지스트리 · FTP 드라이버의 «선언» 부분

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/errors.py`
- Create: `backend/ardp-connector-v2/src/connector/drivers/__init__.py`
- Create: `backend/ardp-connector-v2/src/connector/drivers/base.py`
- Create: `backend/ardp-connector-v2/src/connector/drivers/registry.py`
- Create: `backend/ardp-connector-v2/src/connector/drivers/ftp.py`
- Test: `backend/ardp-connector-v2/tests/unit/test_drivers.py`

**Interfaces:**
- Consumes: 없음 (순수 계약)
- Produces:
  - `connector.errors.ConnectorError(detail: str)` — `.code: str` · `.status: int` · `.detail: str`
  - `connector.errors.UnknownConnectionType`(422) · `InvalidConfig`(422) · `DuplicateName`(409) · `NotFound`(404) · `ScanAlreadyRunning`(409)
  - `connector.drivers.base.Column(field, label, type)` — NamedTuple. `type` ∈ `text|bytes|datetime|number`
  - `connector.drivers.base.ConnectionInfo(primary, secondary)` — NamedTuple
  - `connector.drivers.base.ProbeResult(reachable, detail, path_checked=False)` — frozen dataclass
  - `connector.drivers.base.ScannedItem(source_path, name, item_type, size_bytes, modified_at, is_archive=False)` — frozen dataclass
  - `connector.drivers.base.Driver` — Protocol
  - `connector.drivers.registry.REGISTRY: dict[str, Driver]` · `get_driver(connection_type) -> Driver`
  - `connector.drivers.ftp.FtpConfig` · `FtpDriver` · `ARCHIVE_SUFFIXES`

- [ ] **Step 1: 실패하는 드라이버 테스트를 쓴다**

`backend/ardp-connector-v2/tests/unit/test_drivers.py`:

```python
"""드라이버가 «선언»하는 것 — 폼 스키마와 목록 컬럼 (spec 9장).

화면은 둘 다 서버 선언에서 그린다. 프론트에 폼 9벌 + 표 9벌을 손으로 박으면
그것이 곧 두 벌 관리이고, 한쪽만 고쳐지는 사고가 난다.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from pydantic import BaseModel

from connector.drivers.base import ConnectionInfo, Driver
from connector.drivers.ftp import FtpConfig, FtpDriver
from connector.drivers.registry import REGISTRY, get_driver
from connector.errors import UnknownConnectionType

#: scan_items 가 실제로 갖는 컬럼. 컬럼 선언이 이 밖을 가리키면 화면이 빈 칸을 그린다.
ITEM_FIELDS = {"source_path", "name", "item_type", "size_bytes", "modified_at", "is_archive"}


def test_registry_is_not_empty():
    """빈 집합 위에서 통과하는 검사를 만들지 않는다."""
    assert len(REGISTRY) >= 1


def test_get_driver_finds_ftp():
    driver = get_driver("ftp")

    assert driver.connection_type == "ftp"
    assert driver.label == "FTP"


def test_get_driver_refuses_an_unknown_type():
    """모르는 유형은 «조용히» 넘어가지 않는다."""
    with pytest.raises(UnknownConnectionType):
        get_driver("carrier-pigeon")


def test_ftp_config_requires_host_and_credentials():
    with pytest.raises(ValidationError):
        FtpConfig(port=21)


def test_ftp_config_defaults_to_port_21_and_passive():
    """목업의 FTP 폼이 그렇게 생겼다 — Port 21, Passive Mode 켜짐."""
    config = FtpConfig(host="ftp.company.internal", base_path="/incoming", username="data_user")

    assert config.port == 21
    assert config.is_passive is True


def test_ftp_summarize_makes_the_two_lines_the_list_shows():
    """목록의 두 줄을 «서버가» 만든다 — 유형을 아는 곳이 서버뿐이다."""
    config = FtpConfig(
        host="ftp.product.local", port=22, base_path="/daily/products", username="data_user"
    )

    assert FtpDriver().summarize(config) == ConnectionInfo(
        primary="ftp.product.local:22",
        secondary="Path: /daily/products",
    )


def test_ftp_list_columns_name_the_file_vocabulary():
    """FTP 는 「파일명·경로·형식·크기·수정일」로 부른다 (spec 7장)."""
    columns = FtpDriver().list_columns()

    assert [c.field for c in columns] == [
        "name", "source_path", "item_type", "size_bytes", "modified_at",
    ]
    assert [c.label for c in columns] == ["파일명", "경로", "형식", "크기", "수정일"]
    assert [c.type for c in columns] == ["text", "text", "text", "bytes", "datetime"]


def test_every_declared_column_points_at_a_real_field():
    """컬럼 선언이 scan_items 에 «없는» 필드를 가리키면 화면이 빈 칸을 그린다."""
    for driver in REGISTRY.values():
        for column in driver.list_columns():
            assert column.field in ITEM_FIELDS, f"{driver.connection_type}: {column.field}"


def test_config_model_refuses_a_credential_field():
    """**자격증명은 이 모델에 «들어올 수조차» 없다** (spec 8장).

    조용히 무시하면 「안 넘겼다」와 「넘겼는데 사라졌다」를 구분할 수 없다.
    """
    with pytest.raises(ValidationError):
        FtpConfig(host="h", base_path="/p", username="u", password="hunter2")


def test_config_model_refuses_a_typo():
    """`hostname` 은 `host` 의 오타다. 삼키면 「왜 안 붙지」를 헤매게 된다.

    **필수 필드를 전부 채운 뒤** 오타를 얹는다 — 하나라도 빠뜨리면
    「필수 필드 없음」으로 실패해서 `extra="forbid"` 를 지워도 통과한다.
    그러면 이 검사는 아무것도 증명하지 않는다.
    """
    with pytest.raises(ValidationError):
        FtpConfig(host="h", base_path="/p", username="u", hostname="h")


def test_a_valid_config_dumps_without_any_secret_slot():
    """정상 경로는 그대로 돈다 — dump 에 자격증명 «자리»가 없다."""
    dumped = FtpConfig(host="h", base_path="/p", username="u").model_dump()

    assert set(dumped) == {"host", "port", "base_path", "username", "is_passive"}


def test_every_registered_driver_satisfies_the_contract():
    """**새 유형을 더할 때 이 검사가 공짜로 돈다.**

    `runtime_checkable` 은 이름이 «있는지»만 본다 — 메서드든 데이터 속성이든.
    시그니처와 타입은 mypy 가 본다.
    """
    assert REGISTRY, "레지스트리가 비어 있다"

    for connection_type, driver in REGISTRY.items():
        assert isinstance(driver, Driver), connection_type
        assert driver.connection_type == connection_type, "레지스트리 키와 드라이버가 어긋난다"
        assert issubclass(driver.config_model, BaseModel), connection_type
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_drivers.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.errors'`

- [ ] **Step 3: `errors.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/errors.py`:

```python
"""도메인 예외. HTTP 를 모른다 — 상태 코드로 옮기는 것은 api/problem.py 의 일이다.

code 는 화면이 분기하는 «안정적인 키»다. 사람이 읽을 문장(detail)을 파싱해
분기하면 문구를 고치는 순간 깨진다.
"""

from __future__ import annotations


class ConnectorError(Exception):
    """이 서비스가 «의도해서» 내는 실패. 4xx 로 나간다."""

    code = "connector_error"
    status = 400

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class UnknownConnectionType(ConnectorError):
    code = "unknown_type"
    status = 422


class InvalidConfig(ConnectorError):
    code = "invalid_config"
    status = 422


class DuplicateName(ConnectorError):
    code = "duplicate_name"
    status = 409


class NotFound(ConnectorError):
    code = "not_found"
    status = 404


class InvalidQuery(ConnectorError):
    """쿼리 파라미터가 범위를 벗어났다 (예: `size` 가 상한 초과).

    **`RequestValidationError` 를 쓰지 않는다** — 그것은 FastAPI 기본 핸들러로 가서
    `{"detail": [...]}` 를 내고, 이 API 가 약속한 problem+json 과 «모양이 다르다».
    에러 모양이 두 벌이면 화면이 분기를 두 벌 갖는다.
    """

    code = "invalid_query"
    status = 422


class ScanAlreadyRunning(ConnectorError):
    code = "scan_already_running"
    status = 409
```

- [ ] **Step 4: `drivers/base.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/drivers/base.py`:

```python
"""드라이버가 바깥과 맺는 계약.

**유형별 분기는 드라이버 «안»에서 끝난다.** 서비스 층에 if connection_type == ...
가 생기면 레지스트리를 둔 값이 사라진다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from datetime import datetime
from typing import NamedTuple, Protocol, runtime_checkable

from pydantic import BaseModel


class Column(NamedTuple):
    """스캔 목록의 열 하나. field 는 scan_items 의 컬럼 이름이다.

    type 은 화면이 포맷을 정하는 근거다 — bytes 면 248 MB, datetime 이면
    2026-07-20 10:15. 포맷 규칙이 프론트에 유형별로 박히지 않는다.
    """

    field: str
    label: str
    type: str  # text | bytes | datetime | number


class ConnectionInfo(NamedTuple):
    """커넥션 목록의 CONNECTION INFO 두 줄."""

    primary: str
    secondary: str


@dataclass(frozen=True)
class ProbeResult:
    """붙었는가. **못 붙은 것은 «에러»가 아니라 결과다** (spec 10장)."""

    reachable: bool
    detail: str
    path_checked: bool = False


@dataclass(frozen=True)
class ScannedItem:
    """원천에서 «본» 것 하나. 파일일 수도 테이블일 수도 있다.

    size_bytes 와 modified_at 은 **모르면 None** 이다. 0 이나 오늘로 채우면
    「0 바이트」와 「모른다」가 같아지고 합계가 조용히 틀려진다.
    """

    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool = False


@runtime_checkable
class Driver(Protocol):
    """유형 하나 = 파일 하나. 새 유형은 이 프로토콜을 구현하고 레지스트리에 한 줄.

    **`runtime_checkable` 은 이름이 «있는지»만 본다** — 메서드든 데이터 속성이든.
    그래서 `list_columns` 를 `list_column` 으로 오타 내는 것도, `label` 을
    빠뜨리는 것도 잡힌다. **시그니처와 타입은 안 본다** — 그건 mypy 의 몫이다.
    """

    connection_type: str
    label: str
    config_model: type[BaseModel]

    def list_columns(self) -> list[Column]:
        """스캔 목록을 어떤 표로 그릴 것인가."""
        ...

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        """커넥션 목록의 두 줄."""
        ...

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int,
    ) -> ProbeResult:
        """붙는가. path 가 있으면 그 경로까지 확인한다.

        **`timeout_seconds` 를 «받는다».** 드라이버가 자기 상수를 갖지 않는 이유는
        그것이 `.env` 의 `CONNECTOR_SOURCE_TIMEOUT_SECONDS` 를 «거짓말»로 만들기
        때문이다 — 선언돼 있는데 바꿔도 아무 일이 안 일어나는 설정.
        """
        ...

    def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """거기 무엇이 있는가. **목록만** 만든다 — 바이트를 읽지 않는다.

        `probe` 와 같은 이유로 타임아웃을 «받는다» — 드라이버가 자기 상수를 가지면
        `.env` 가 거짓말이 된다.
        """
        ...
```

- [ ] **Step 5: `drivers/ftp.py` 의 선언 부분을 쓴다**

`backend/ardp-connector-v2/src/connector/drivers/ftp.py`:

```python
"""FTP 드라이버.

sftp 는 **별개 유형**이다 — 목업의 TYPE 뱃지에 FTP 와 SFTP 가 따로 있다.
여기에 섞지 않는다.

probe 는 Task 8, walk 는 Task 12 에서 채운다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from pydantic import BaseModel, ConfigDict, Field

from connector.drivers.base import Column, ConnectionInfo, ProbeResult, ScannedItem

#: 압축은 「한 파일」이 아니라 「담긴 것들」이 대상이다. 스캔은 다 담고 표시만 해 둔다.
ARCHIVE_SUFFIXES = frozenset({"zip", "7z", "rar", "tar", "gz", "tgz", "bz2", "xz", "jar"})


class FtpConfig(BaseModel):
    """목업의 FTP 폼 그대로 (spec 16장).

    비밀번호는 **여기 없다** — encrypted_secret 컬럼에 따로 산다.
    이 모델을 그대로 응답에 실어도 자격증명이 안 샌다.
    """

    #: 모르는 필드를 **거절한다.** 기본값(ignore)이면 자격증명을 실수로 넘겨도
    #: 조용히 사라져서 「안 넘겼다」와 「넘겼는데 무시됐다」를 구분할 수 없다.
    #: 오타(`hostname`)도 같은 방식으로 삼켜진다.
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: ftp.company.internal")
    port: int = Field(default=21, ge=1, le=65535)
    base_path: str = Field(min_length=1, description="예: /incoming/data")
    username: str = Field(min_length=1, description="예: data_user")
    is_passive: bool = Field(default=True, description="방화벽 환경에서 서버가 전달한 포트를 쓴다")


class FtpDriver:
    connection_type = "ftp"
    label = "FTP"
    config_model = FtpConfig

    def list_columns(self) -> list[Column]:
        return [
            Column("name", "파일명", "text"),
            Column("source_path", "경로", "text"),
            Column("item_type", "형식", "text"),
            Column("size_bytes", "크기", "bytes"),
            Column("modified_at", "수정일", "datetime"),
        ]

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        assert isinstance(config, FtpConfig)
        return ConnectionInfo(
            primary=f"{config.host}:{config.port}",
            secondary=f"Path: {config.base_path}",
        )

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int,
    ) -> ProbeResult:
        raise NotImplementedError("Task 8 에서 채운다")

    def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        raise NotImplementedError("Task 12 에서 채운다")
```

- [ ] **Step 6: `drivers/registry.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/drivers/registry.py`:

```python
"""유형 -> 드라이버. **새 유형을 더할 때 고치는 곳은 여기 한 줄뿐이다.**"""

from __future__ import annotations

from connector.drivers.base import Driver
from connector.drivers.ftp import FtpDriver
from connector.errors import UnknownConnectionType

REGISTRY: dict[str, Driver] = {driver.connection_type: driver for driver in (FtpDriver(),)}


def get_driver(connection_type: str) -> Driver:
    """모르는 유형은 조용히 넘기지 않는다 — 422 로 나간다."""
    try:
        return REGISTRY[connection_type]
    except KeyError:
        known = ", ".join(sorted(REGISTRY))
        raise UnknownConnectionType(
            f"모르는 커넥션 유형이다: {connection_type} (아는 것: {known})"
        ) from None
```

`drivers/__init__.py` 는 **빈 파일**로 만든다.

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit -v`
Expected: PASS — 12 passed

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 드라이버 계약과 레지스트리 — FTP 의 선언 부분"
```

---

## Task 4: 값 조각 — 암호화 · ID · 열거형 · 도메인

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/crypto.py`
- Create: `backend/ardp-connector-v2/src/connector/ids.py`
- Create: `backend/ardp-connector-v2/src/connector/enums.py`
- Create: `backend/ardp-connector-v2/src/connector/domain.py`
- Test: `backend/ardp-connector-v2/tests/unit/test_crypto.py`
- Test: `backend/ardp-connector-v2/tests/unit/test_domain.py`

**Interfaces:**
- Consumes: `connector.config.Settings` (Task 1)
- Produces:
  - `connector.crypto.SecretBox(key: str)` — `.seal(plain: str | None) -> bytes | None` · `.open(sealed: bytes | None) -> str | None`
  - `connector.ids.new_id() -> uuid.UUID` — UUID v7
  - `connector.enums.ConnectionStatus` — `UNVERIFIED` · `OK` · `WARNING` · `ERROR` (StrEnum, 값은 소문자)
  - `connector.enums.ScanStatus` — `QUEUED` · `RUNNING` · `DONE` · `FAILED` · `CANCELLED` · `INTERRUPTED`
  - `connector.enums.status_from_probe(reachable: bool, latency_ms: int, warn_latency_ms: int) -> ConnectionStatus`
  - `connector.domain.Connection` — frozen dataclass: `id: UUID` · `name: str` · `connection_type: str` · `config: dict` · `description: str` · `status: ConnectionStatus` · `last_tested_at: datetime | None` · `last_latency_ms: int | None` · `last_error: str | None` · `created_at: datetime` · `updated_at: datetime`
  - `connector.domain.Scan` — frozen dataclass: `id: UUID` · `connection_id: UUID` · `source_path: str` · `status: ScanStatus` · `item_count: int` · `total_bytes: int` · `error: str | None` · `started_at` · `finished_at` · `created_at`
  - `connector.domain.ScanItem` — frozen dataclass: `id: UUID` · `scan_id: UUID` · `source_path: str` · `name: str` · `item_type: str` · `size_bytes: int | None` · `modified_at: datetime | None` · `is_archive: bool` · `is_selected: bool`
  - `connector.domain.Page` — generic frozen dataclass: `items: list` · `page: int` · `size: int` · `total: int`, property `total_pages: int`

**참고 — `Connection` 에 `secret` 필드가 «없다».** 도메인이 자격증명을 들고 다니지 않으면 실수로 응답에 실을 수가 없다. 복호화한 비밀번호는 드라이버를 부르는 그 순간에만 존재한다.

- [ ] **Step 1: 실패하는 암호화 테스트를 쓴다**

`backend/ardp-connector-v2/tests/unit/test_crypto.py`:

```python
"""자격증명은 config 밖에 «분리해서» 암호화 저장한다 (spec 8장)."""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from connector.crypto import SecretBox


@pytest.fixture()
def box() -> SecretBox:
    return SecretBox(Fernet.generate_key().decode())


def test_sealed_secret_comes_back(box: SecretBox):
    sealed = box.seal("hunter2")

    assert box.open(sealed) == "hunter2"


def test_sealed_bytes_do_not_contain_the_plain_text(box: SecretBox):
    """평문이 그대로 들어 있으면 암호화가 아니다."""
    sealed = box.seal("hunter2")

    assert sealed is not None
    assert b"hunter2" not in sealed


def test_none_stays_none_in_both_directions(box: SecretBox):
    """비밀번호가 없는 커넥션도 있다 — 없음을 빈 문자열로 바꾸지 않는다."""
    assert box.seal(None) is None
    assert box.open(None) is None


def test_another_key_cannot_open_it():
    """키가 바뀌면 못 연다 — 조용히 빈 값으로 떨어지지 않는다."""
    sealed = SecretBox(Fernet.generate_key().decode()).seal("hunter2")
    other = SecretBox(Fernet.generate_key().decode())

    with pytest.raises(ValueError):
        other.open(sealed)
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_crypto.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.crypto'`

- [ ] **Step 3: `crypto.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/crypto.py`:

```python
"""자격증명 암·복호화.

저장은 하되 응답에는 «필드 자체가 없다». 마스킹(****)이 아니라 부재다 —
마스킹은 「값이 있다」를 알려주고, 그 다음 사람이 그 자리에 진짜 값을 채워
로그에 흘린다.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken


class SecretBox:
    """대칭 암호화 한 겹. 키는 .env 의 CONNECTOR_SECRET_KEY 다."""

    def __init__(self, key: str) -> None:
        self._fernet = Fernet(key.encode())

    def seal(self, plain: str | None) -> bytes | None:
        """None 은 None 으로 남는다 — 「없음」을 빈 문자열로 바꾸지 않는다."""
        if plain is None:
            return None
        return self._fernet.encrypt(plain.encode())

    def open(self, sealed: bytes | None) -> str | None:
        if sealed is None:
            return None
        try:
            return self._fernet.decrypt(sealed).decode()
        except InvalidToken as exc:
            # 조용히 빈 값으로 떨어지면 「비밀번호가 없는 커넥션」으로 보인다.
            raise ValueError("자격증명을 복호화하지 못했다 — 키가 바뀌었나") from exc
```

- [ ] **Step 4: 실패하는 도메인 테스트를 쓴다**

`backend/ardp-connector-v2/tests/unit/test_domain.py`:

```python
"""상태 네 값을 «마지막 테스트 결과 하나»에서 만든다 (spec 6장)."""

from __future__ import annotations

from connector.domain import Page
from connector.enums import ConnectionStatus, ScanStatus, status_from_probe


def test_reaching_fast_is_ok():
    assert status_from_probe(True, latency_ms=96, warn_latency_ms=1000) == ConnectionStatus.OK


def test_reaching_slowly_needs_a_look():
    """목업의 「응답 지연 1.8s」가 「확인 필요」로 보이는 근거다."""
    assert status_from_probe(True, latency_ms=1800, warn_latency_ms=1000) == (
        ConnectionStatus.WARNING
    )


def test_not_reaching_is_an_error():
    assert status_from_probe(False, latency_ms=12, warn_latency_ms=1000) == ConnectionStatus.ERROR


def test_status_values_are_lowercase():
    """DB 에 소문자로 저장한다 — 필터가 'OK' 인지 'ok' 인지 매번 확인하지 않게."""
    assert ConnectionStatus.OK == "ok"
    assert ScanStatus.INTERRUPTED == "interrupted"


def test_total_pages_rounds_up():
    """화면이 「1 2 3 4 5」를 그리려면 마지막 조각도 한 페이지다."""
    assert Page(items=[], page=1, size=10, total=42).total_pages == 5


def test_total_pages_of_an_empty_list_is_one():
    """0 페이지짜리 화면은 없다 — 빈 목록도 1페이지를 보여준다."""
    assert Page(items=[], page=1, size=10, total=0).total_pages == 1
```

- [ ] **Step 5: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_domain.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.domain'`

- [ ] **Step 6: `ids.py` · `enums.py` · `domain.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/ids.py`:

```python
"""UUID v7 — 시간순이라 인덱스가 쪼개지지 않는다.

표준 라이브러리의 uuid 는 v7 을 아직 안 준다.
"""

from __future__ import annotations

import uuid

import uuid_utils


def new_id() -> uuid.UUID:
    # uuid_utils 의 UUID 는 stdlib 의 것과 별개 타입이라 asyncpg 가 못 받는다.
    return uuid.UUID(str(uuid_utils.uuid7()))
```

`backend/ardp-connector-v2/src/connector/enums.py`:

```python
"""값은 «소문자»로 고정한다 — 필터가 'TABLE' 인지 'table' 인지 매번 확인하지 않게."""

from __future__ import annotations

from enum import StrEnum


class ConnectionStatus(StrEnum):
    """화면의 「미확인 · 정상 · 확인 필요 · 오류」 넷 (spec 6장)."""

    UNVERIFIED = "unverified"  # 연결 테스트 전
    OK = "ok"
    WARNING = "warning"  # 붙긴 하는데 느리다
    ERROR = "error"


class ScanStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"  # 원천이 문제 — 접속 정보를 고쳐야 한다
    CANCELLED = "cancelled"
    INTERRUPTED = "interrupted"  # 우리가 재시작했다 — 다시 누르면 된다


def status_from_probe(
    reachable: bool, latency_ms: int, warn_latency_ms: int
) -> ConnectionStatus:
    """서버가 아는 것은 «마지막 테스트 결과 하나»뿐이다. 거기서 넷을 만든다.

    목업의 「Credential 만료 예정」은 만들지 않는다 — 만료일을 어디서도 받지
    않으므로 서버가 알 방법이 없다. 모르는 것을 화면에 채우면 그 초록은 거짓이다.
    """
    if not reachable:
        return ConnectionStatus.ERROR
    if latency_ms > warn_latency_ms:
        return ConnectionStatus.WARNING
    return ConnectionStatus.OK
```

`backend/ardp-connector-v2/src/connector/domain.py`:

```python
"""값의 모양. FastAPI 도 asyncpg 도 드라이버도 모른다.

**Connection 에 secret 필드가 «없다».** 도메인이 자격증명을 들고 다니지 않으면
실수로 응답에 실을 수가 없다 — 복호화한 값은 드라이버를 부르는 그 순간에만 산다.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from uuid import UUID

from connector.enums import ConnectionStatus, ScanStatus


@dataclass(frozen=True)
class Connection:
    id: UUID
    name: str
    connection_type: str
    config: dict[str, Any]
    description: str
    status: ConnectionStatus
    last_tested_at: datetime | None
    last_latency_ms: int | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class Scan:
    id: UUID
    connection_id: UUID
    source_path: str
    status: ScanStatus
    item_count: int
    total_bytes: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


@dataclass(frozen=True)
class ScanItem:
    id: UUID
    scan_id: UUID
    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool
    is_selected: bool


@dataclass(frozen=True)
class Page:
    """오프셋 페이지네이션. 화면이 「1 2 3 4 5」와 「총 42개」를 그리려면
    총 개수와 페이지 점프가 필요하고, 커서는 둘 다 못 준다 (spec 10장).
    """

    items: list[Any] = field(default_factory=list)
    page: int = 1
    size: int = 10
    total: int = 0

    @property
    def total_pages(self) -> int:
        """0 페이지짜리 화면은 없다 — 빈 목록도 1페이지다."""
        return max(1, math.ceil(self.total / self.size))
```

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit -v`
Expected: PASS — 22 passed

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 값 조각 — 자격증명 암호화 · UUID v7 · 상태 · 도메인

Connection 도메인에 secret 필드가 없다. 도메인이 자격증명을 들고 다니지
않으면 실수로 응답에 실을 수가 없고, 복호화한 값은 드라이버를 부르는 그
순간에만 산다.

복호화 실패를 조용히 None 으로 떨어뜨리지 않는다 — 그러면 「비밀번호가
없는 커넥션」으로 보인다.

상태 네 값을 마지막 테스트 결과 하나에서 만든다. 목업의 「Credential 만료
예정」은 안 만든다 — 만료일을 받는 곳이 없어 서버가 알 방법이 없다."
```

---

## Task 5: 커넥션 저장소와 등록 — `POST /connections`

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/repositories/__init__.py`
- Create: `backend/ardp-connector-v2/src/connector/repositories/connections.py`
- Create: `backend/ardp-connector-v2/src/connector/services/__init__.py`
- Create: `backend/ardp-connector-v2/src/connector/services/connections.py`
- Create: `backend/ardp-connector-v2/src/connector/schemas.py`
- Create: `backend/ardp-connector-v2/src/connector/api/problem.py`
- Create: `backend/ardp-connector-v2/src/connector/api/deps.py`
- Create: `backend/ardp-connector-v2/src/connector/api/connections.py`
- Modify: `backend/ardp-connector-v2/src/connector/api/app.py` (lifespan · 라우터 · 예외 핸들러)
- Test: `backend/ardp-connector-v2/tests/integration/test_create_connection.py`

**Interfaces:**
- Consumes: `Settings` · `create_pool` · `SecretBox` · `new_id` · `ConnectionStatus` · `Connection` · `get_driver` · `errors.*`
- Produces:
  - `connector.repositories.connections.ConnectionRepository(pool, secret_box)` — `.insert(...) -> Connection` · `.get(connection_id) -> Connection | None` · `.get_secret(connection_id) -> str | None`
  - `connector.services.connections.ConnectionService(repository)` — `.create(name, connection_type, config, secret, description) -> Connection`
  - `connector.schemas.ConnectionCreate` · `ConnectionOut` · `ProblemDetail`
  - `connector.api.problem.install(app: FastAPI) -> None`
  - `connector.api.deps.get_connection_service(request: Request) -> ConnectionService`
  - `connector.api.app.create_app()` 가 `app.state.pool` 을 갖는다
  - `connector.api.health.ready(request)` — **`GET /ready`**. 풀이 여기서 생기므로 여기서 만든다

- [ ] **Step 1: 실패하는 등록 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_create_connection.py`:

```python
"""POST /connections — 등록 (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 은 스키마를 미리 만들어 둔다 — 앱은 **자기 풀**을 새로 연다.

    **`TestClient` 에 풀을 주입하지 않는다.** 그것은 앱을 «별도 스레드·이벤트루프»에서
    돌리는데(anyio blocking portal) asyncpg 커넥션은 만들어진 루프에 묶여 있다.
    주입하면 `RuntimeError`/`InterfaceError` 가 난다. 같은 DSN 을 보므로
    스키마와 데이터는 공유된다.

    비동기 테스트(Task 13~16)는 다르다 — 거기서는 `app.router.lifespan_context(app)` 로
    «같은 루프» 안에서 돌리므로 주입이 된다. `ASGITransport` 만 쓰면 lifespan 이
    아예 안 돌아가니 반드시 `lifespan_context` 를 같이 쓴다.
    """
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def body(**over) -> dict:
    payload = {
        "name": "고객상담 NAS",
        "connection_type": "ftp",
        "config": {
            "host": "ftp.company.internal",
            "port": 21,
            "base_path": "/incoming/data",
            "username": "data_user",
        },
        "secret": "hunter2",
    }
    payload.update(over)
    return payload


def test_creating_returns_201_with_location(client: TestClient):
    response = client.post("/connections", json=body())

    assert response.status_code == 201
    created = response.json()
    assert created["name"] == "고객상담 NAS"
    assert created["connection_type"] == "ftp"
    assert created["status"] == "unverified"
    assert response.headers["location"] == f"/connections/{created['id']}"


def test_the_secret_never_comes_back(client: TestClient):
    """마스킹이 아니라 «부재»다 — 응답 어디에도 필드가 없다."""
    response = client.post("/connections", json=body())

    assert "hunter2" not in response.text
    assert "secret" not in response.json()


def test_a_duplicate_name_is_a_409(client: TestClient):
    """DB 유니크 위반을 잡는다. 미리 SELECT 하면 경쟁 상태가 남는다."""
    client.post("/connections", json=body())

    again = client.post("/connections", json=body())

    assert again.status_code == 409
    assert again.headers["content-type"].startswith("application/problem+json")
    assert again.json()["code"] == "duplicate_name"


def test_an_unknown_type_is_a_422(client: TestClient):
    response = client.post("/connections", json=body(connection_type="carrier-pigeon"))

    assert response.status_code == 422
    assert response.json()["code"] == "unknown_type"


def test_a_broken_config_names_the_field(client: TestClient):
    """어느 필드가 틀렸는지 같이 준다 — 「틀렸다」만으로는 고칠 수가 없다."""
    response = client.post("/connections", json=body(config={"port": 21}))

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"
    assert "host" in response.json()["detail"]


@pytest.mark.asyncio
async def test_a_failed_registration_leaves_nothing_behind(
    client: TestClient, pool: asyncpg.Pool
):
    """거절된 등록은 **저장되지 않는다.** 남으면 화면에는 등록된 것으로 보인다.

    목록 경로가 아니라 **DB 를 직접 센다** — 이 테스트가 말하려는 것은
    「저장되지 않았다」이지 「목록이 비어 있다」가 아니다.
    """
    client.post("/connections", json=body(connection_type="carrier-pigeon"))

    stored = await pool.fetchval("SELECT count(*) FROM connector.connections")

    assert stored == 0
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_create_connection.py -v`
Expected: FAIL — `TypeError: create_app() takes 0 positional arguments but 1 was given`

- [ ] **Step 3: `schemas.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/schemas.py`:

```python
"""요청/응답 모델. **필드 이름은 DB 컬럼 이름과 같다** — 다르면 매핑 표가 하나 더 생긴다."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from connector.domain import Connection
from connector.drivers.base import ConnectionInfo


class ConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    connection_type: str
    #: 유형별 접속정보. 모양은 드라이버의 config_model 이 정한다.
    config: dict[str, Any] = Field(default_factory=dict)
    #: 비밀번호. **응답 모델에는 이 필드가 없다.**
    secret: str | None = None
    description: str = ""


class ConnectionOut(BaseModel):
    """**secret 필드가 없다.** 마스킹이 아니라 부재다 (spec 8장)."""

    id: UUID
    name: str
    connection_type: str
    config: dict[str, Any]
    description: str
    status: str
    #: 목록의 CONNECTION INFO 두 줄. 유형을 아는 곳이 서버뿐이라 서버가 만든다.
    info_primary: str
    info_secondary: str
    last_tested_at: datetime | None
    last_latency_ms: int | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime

    @classmethod
    def of(cls, connection: Connection, info: ConnectionInfo) -> ConnectionOut:
        return cls(
            id=connection.id,
            name=connection.name,
            connection_type=connection.connection_type,
            config=connection.config,
            description=connection.description,
            status=str(connection.status),
            info_primary=info.primary,
            info_secondary=info.secondary,
            last_tested_at=connection.last_tested_at,
            last_latency_ms=connection.last_latency_ms,
            last_error=connection.last_error,
            created_at=connection.created_at,
            updated_at=connection.updated_at,
        )


class ProblemDetail(BaseModel):
    """RFC 9457. code 는 화면이 분기하는 «안정적인 키»다."""

    type: str
    title: str
    status: int
    detail: str
    code: str
```

- [ ] **Step 4: `repositories/connections.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/repositories/connections.py`:

```python
"""SQL 은 여기 «상수»로 모은다 — 흩어지면 어떤 쿼리가 도는지 코드를 다 읽어야 안다.

값은 언제나 $1 파라미터다. 문자열 조립으로 SQL 을 만들지 않는다.
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from uuid import UUID

import asyncpg

from connector.crypto import SecretBox
from connector.domain import Connection
from connector.enums import ConnectionStatus
from connector.errors import DuplicateName
from connector.ids import new_id

_INSERT = """
INSERT INTO connector.connections
    (id, name, connection_type, config, encrypted_secret, description, status)
VALUES ($1, $2, $3, $4::jsonb, $5, $6, $7)
RETURNING *
"""

_GET = "SELECT * FROM connector.connections WHERE id = $1"

_GET_SECRET = "SELECT encrypted_secret FROM connector.connections WHERE id = $1"


def _connection_of(row: asyncpg.Record) -> Connection:
    """행 -> 도메인. ORM 이 해주던 일을 손으로 쓴다 — 컬럼을 더하면 여기도 고친다."""
    return Connection(
        id=row["id"],
        name=row["name"],
        connection_type=row["connection_type"],
        config=json.loads(row["config"]) if isinstance(row["config"], str) else row["config"],
        description=row["description"],
        status=ConnectionStatus(row["status"]),
        last_tested_at=row["last_tested_at"],
        last_latency_ms=row["last_latency_ms"],
        last_error=row["last_error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


class ConnectionRepository:
    def __init__(self, pool: asyncpg.Pool, secret_box: SecretBox) -> None:
        self._pool = pool
        self._secrets = secret_box

    async def insert(
        self,
        *,
        name: str,
        connection_type: str,
        config: dict[str, Any],
        secret: str | None,
        description: str,
    ) -> Connection:
        """이름 중복은 **DB 유니크 위반을 잡는다.**

        미리 SELECT 해서 확인하면 그 사이에 다른 요청이 같은 이름을 넣는
        경쟁 상태가 남는다.
        """
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    _INSERT,
                    new_id(),
                    name,
                    connection_type,
                    json.dumps(config),
                    self._secrets.seal(secret),
                    description,
                    str(ConnectionStatus.UNVERIFIED),
                )
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateName(f"이미 같은 이름의 커넥션이 있다: {name}") from exc

        assert row is not None
        return _connection_of(row)

    async def get(self, connection_id: UUID) -> Connection | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, connection_id)
        return _connection_of(row) if row else None

    async def get_secret(self, connection_id: UUID) -> str | None:
        """복호화한 값은 **드라이버를 부르는 그 순간에만** 산다."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET_SECRET, connection_id)
        if row is None:
            return None
        return self._secrets.open(row["encrypted_secret"])
```

- [ ] **Step 5: `services/connections.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/services/connections.py`:

```python
"""유즈케이스. HTTP 도 SQL 문자열도 모른다.

**유형별 분기가 여기 생기면 안 된다** — 레지스트리에 묻고 드라이버가 처리한다.
"""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from connector.domain import Connection
from connector.drivers.base import ConnectionInfo, Driver
from connector.drivers.registry import get_driver
from connector.errors import InvalidConfig
from connector.repositories.connections import ConnectionRepository


class ConnectionService:
    def __init__(self, repository: ConnectionRepository) -> None:
        self._repository = repository

    async def create(
        self,
        *,
        name: str,
        connection_type: str,
        config: dict[str, Any],
        secret: str | None,
        description: str,
    ) -> Connection:
        # 모르는 유형이면 UnknownConnectionType 이 여기서 난다 (422).
        driver = get_driver(connection_type)
        validated = self._validate(driver, config)

        return await self._repository.insert(
            name=name,
            connection_type=connection_type,
            config=validated.model_dump(mode="json"),
            secret=secret,
            description=description,
        )

    def info_of(self, connection: Connection) -> ConnectionInfo:
        """목록의 두 줄. 화면이 조립하면 유형별 분기가 프론트에 생긴다."""
        driver = get_driver(connection.connection_type)
        return driver.summarize(driver.config_model.model_validate(connection.config))

    @staticmethod
    def _validate(driver: Driver, config: dict[str, Any]):
        """접속정보의 모양은 **드라이버가** 정한다."""
        try:
            return driver.config_model.model_validate(config)
        except ValidationError as exc:
            fields = ", ".join(str(error["loc"][0]) for error in exc.errors() if error["loc"])
            raise InvalidConfig(f"접속 정보가 올바르지 않다: {fields}") from exc
```

`repositories/__init__.py` 와 `services/__init__.py` 는 **빈 파일**로 만든다.

- [ ] **Step 6: `api/problem.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/api/problem.py`:

```python
"""RFC 9457 — application/problem+json.

code 를 따로 두는 이유: 화면이 사람 읽을 문장을 파싱해 분기하면 문구를 고치는
순간 깨진다.
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from connector.errors import ConnectorError

_TITLES = {
    "duplicate_name": "Connection name already exists",
    "unknown_type": "Unknown connection type",
    "invalid_config": "Invalid connection config",
    "invalid_query": "Invalid query parameter",
    "not_found": "Not found",
    "scan_already_running": "Scan already running",
}


def install(app: FastAPI) -> None:
    @app.exception_handler(ConnectorError)
    async def _handle(_request: Request, exc: Exception) -> JSONResponse:
        assert isinstance(exc, ConnectorError)
        return JSONResponse(
            status_code=exc.status,
            media_type="application/problem+json",
            content={
                "type": f"/errors/{exc.code.replace('_', '-')}",
                "title": _TITLES.get(exc.code, "Connector error"),
                "status": exc.status,
                "detail": exc.detail,
                "code": exc.code,
            },
        )
```

- [ ] **Step 7: `api/deps.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/api/deps.py`:

```python
"""요청에서 서비스를 꺼낸다. 조립은 app.py 가 하고 여기는 «꺼내기»만 한다."""

from __future__ import annotations

from fastapi import Request

from connector.crypto import SecretBox
from connector.repositories.connections import ConnectionRepository
from connector.services.connections import ConnectionService


def get_connection_service(request: Request) -> ConnectionService:
    pool = request.app.state.pool
    secret_box: SecretBox = request.app.state.secret_box
    return ConnectionService(ConnectionRepository(pool, secret_box))
```

- [ ] **Step 8: `api/connections.py` 의 등록 경로를 쓴다**

`backend/ardp-connector-v2/src/connector/api/connections.py`:

```python
"""커넥션 API. HTTP 를 서비스 호출로 옮기는 일만 한다 — 규칙은 여기 없다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from connector.api.deps import get_connection_service
from connector.schemas import ConnectionCreate, ConnectionOut
from connector.services.connections import ConnectionService

router = APIRouter(prefix="/connections", tags=["connections"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ConnectionOut)
async def create_connection(
    payload: ConnectionCreate,
    response: Response,
    service: ConnectionService = Depends(get_connection_service),
) -> ConnectionOut:
    connection = await service.create(
        name=payload.name,
        connection_type=payload.connection_type,
        config=payload.config,
        secret=payload.secret,
        description=payload.description,
    )
    response.headers["Location"] = f"/connections/{connection.id}"
    return ConnectionOut.of(connection, service.info_of(connection))
```

- [ ] **Step 9: `api/app.py` 를 lifespan 과 라우터로 고친다**

`backend/ardp-connector-v2/src/connector/api/app.py` 를 통째로 바꾼다:

```python
"""FastAPI 조립. **여기서만 조립한다** — 서비스는 포트만 알고 어댑터는 자기 일만 안다."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from connector.api import connections, health, problem
from connector.config import Settings, get_settings
from connector.crypto import SecretBox
from connector.db import create_pool


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # 테스트는 풀을 미리 꽂아 준다 — 그때는 여기서 새로 만들지 않는다.
        owns_pool = not hasattr(app.state, "pool")
        if owns_pool:
            app.state.pool = await create_pool(resolved)
        try:
            yield
        finally:
            if owns_pool:
                await app.state.pool.close()

    app = FastAPI(
        title="ARDP Connector",
        version="0.1.0",
        description="원천에 붙어 무엇이 있는지 목록을 만들어 준다.",
        lifespan=lifespan,
    )
    app.state.settings = resolved
    app.state.secret_box = SecretBox(resolved.secret_key)

    problem.install(app)
    app.include_router(health.router)
    app.include_router(connections.router)
    return app
```

- [ ] **Step 10: `/ready` 를 더한다 — 풀이 «여기서» 생기기 때문이다**

`api/health.py` 에 더한다:

> **`SELECT 1` 을 여기 인라인으로 쓰지 않는다.** 아키텍처 규칙이 SQL 을
> `repositories/` 안으로만 허용한다. `repositories/health.py` 에 `ping(pool)` 을
>만들고 여기서는 그것을 부른다 — **커넥션과 무관한 질의를 `connections.py` 에
>얹지 않는다.** 얹으면 다음 시스템 질의도 「이미 거기 있으니까」로 따라 들어온다.

```python
# repositories/health.py
_PING = "SELECT 1"


async def ping(pool: asyncpg.Pool) -> None:
    """저장소에 «닿는가». 값은 안 본다 — 닿았다는 사실만이 답이다."""
    async with pool.acquire() as conn:
        await conn.execute(_PING)
```

```python
# api/health.py
@router.get("/ready")
async def ready(request: Request) -> dict[str, str]:
    """readiness — **받을 수 있는가.** `/health` 와 «다른» 질문이다 (spec 10장).

    둘을 합치면 DB 가 잠깐 끊길 때 오케스트레이터가 멀쩡한 파드를 죽인다.
    """
    try:
        await request.app.state.pool.fetchval("SELECT 1")
    except Exception as exc:  # noqa: BLE001 — 무엇이든 「아직 못 받는다」로 답한다
        raise HTTPException(
            status_code=503, detail=f"저장소에 닿지 못한다: {type(exc).__name__}"
        ) from exc
    return {"status": "ready"}
```

import 를 더한다: `from fastapi import APIRouter, HTTPException, Request`

`tests/integration/test_health.py` 에 테스트를 더한다:

```python
def test_ready_needs_the_database(settings: Settings, pool: asyncpg.Pool):
    """readiness 는 **의존물을 본다** — liveness 와 다른 질문이다."""
    app = create_app(settings)
    app.state.pool = pool
    with TestClient(app) as client:
        assert client.get("/ready").json() == {"status": "ready"}


async def test_ready_says_503_when_the_database_is_gone(
    settings: Settings, pool: asyncpg.Pool
):
    """닫힌 풀은 **「아직 못 받는다」(503)**이지 「깨졌다」(5xx)가 아니다.

    **이 테스트가 풀을 닫는다.** `pool` 픽스처는 테스트마다 새로 만들어지고
    정리 단계가 이미 닫힌 풀을 견디므로(Step 11) 다른 테스트에 영향이 없다.
    """
    app = create_app(settings)
    app.state.pool = pool
    await pool.close()

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        assert (await client.get("/ready")).status_code == 503
```

파일 위쪽 import 를 더한다:

```python
import asyncpg
from httpx import ASGITransport, AsyncClient

from connector.config import Settings
```

- [ ] **Step 11: `pool` 픽스처가 «이미 닫힌 풀»을 견디게 한다**

`tests/conftest.py` 의 `pool` 픽스처 정리 부분을 바꾼다:

```python
    try:
        yield created
    finally:
        # 테스트가 스스로 닫았을 수 있다 (/ready 의 503 경로).
        # 두 번 닫는 것을 «오류»로 만들면 픽스처가 테스트를 제약한다.
        if not created.is_closing():
            await created.close()
```

- [ ] **Step 12: Task 1.5 의 `xfail` 둘을 지운다**

`repositories/` 와 `schemas.py` 가 «지금» 생겼다. `tests/architecture/test_rules.py` 의
두 검사에 붙은 `@pytest.mark.xfail(strict=True)` 를 **지운다**:

- `test_no_sql_is_built_by_string_formatting_of_values`
- `test_no_response_model_declares_a_secret`

Run: `uv run pytest tests/architecture -v`
Expected: PASS — **xfailed 0**

> `strict=True` 라 안 지우면 「예상 밖 통과」로 빨개진다. **그것이 이 장치의 의도다** —
> 검사할 대상이 생겼는데 검사가 잠들어 있는 상태를 CI 가 소리 내어 알려 준다.
> **그 데코레이터를 지우는 것이 이 태스크의 마지막 한 줄이다.**
>
> 그리고 두 검사가 이제 «진짜로» 뭔가를 본다 — `repositories/` 의 SQL 이 값을
> f-string 으로 넣지 않는지, `*Out` 모델에 자격증명 필드가 없는지.
> 지우고 나서 **빨개지면 그건 이 태스크의 코드가 규칙을 어긴 것**이다.

- [ ] **Step 13: 등록 테스트가 «전부» 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_create_connection.py -v`
Expected: PASS — 6 passed

> 목록 경로(`GET /connections`)는 여기서 만들지 않는다 — Task 6 의 것이다.
> 마지막 테스트가 DB 를 직접 세는 이유가 그것이다.

- [ ] **Step 14: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 커넥션 등록 — POST /connections + /ready

이름 중복은 DB 유니크 위반을 잡아 409 로 낸다. 미리 SELECT 하면 그 사이에
다른 요청이 같은 이름을 넣는 경쟁 상태가 남는다.

접속정보의 모양은 드라이버가 정한다. 서비스 층에 유형별 분기가 없다 —
레지스트리에 묻고 드라이버의 config_model 이 검증한다. 어느 필드가 틀렸는지
같이 주는 이유는 「틀렸다」만으로는 고칠 수가 없어서다.

응답 모델에 secret 필드가 없다. 마스킹이 아니라 부재다.

에러는 RFC 9457 problem+json 이고 code 를 따로 싣는다 — 화면이 사람 읽을
문장을 파싱해 분기하면 문구를 고치는 순간 깨진다."
```

---

## Task 6: 커넥션 목록과 단건 — `GET /connections` · `GET /connections/{id}`

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/repositories/connections.py` (`.list_page()` 추가)
- Modify: `backend/ardp-connector-v2/src/connector/services/connections.py` (`.list_page()` · `.get()` 추가)
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`ConnectionPage` 추가)
- Modify: `backend/ardp-connector-v2/src/connector/api/connections.py` (경로 둘 추가)
- Test: `backend/ardp-connector-v2/tests/integration/test_list_connections.py`

**Interfaces:**
- Consumes: Task 5 의 `ConnectionRepository` · `ConnectionService` · `ConnectionOut`
- Produces:
  - `ConnectionRepository.list_page(*, q, connection_type, status, page, size) -> tuple[list[Connection], int]`
  - `ConnectionService.list_page(...) -> Page` · `ConnectionService.get(connection_id) -> Connection` (없으면 `NotFound`)
  - `connector.schemas.ConnectionPage` — `items: list[ConnectionOut]` · `page` · `size` · `total` · `total_pages`

- [ ] **Step 1: 실패하는 목록 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_list_connections.py`:

```python
"""GET /connections — 오프셋 페이지네이션 · 검색 · 필터 (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def make(client: TestClient, name: str, host: str = "ftp.company.internal") -> dict:
    response = client.post(
        "/connections",
        json={
            "name": name,
            "connection_type": "ftp",
            "config": {
                "host": host,
                "port": 21,
                "base_path": "/incoming/data",
                "username": "data_user",
            },
            "secret": "hunter2",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_an_empty_list_is_200_not_404(client: TestClient):
    """**빈 목록과 「없다」는 다른 사건이다.** 화면이 둘을 다르게 보여준다."""
    response = client.get("/connections")

    assert response.status_code == 200
    assert response.json() == {"items": [], "page": 1, "size": 10, "total": 0, "total_pages": 1}


def test_the_envelope_carries_the_page_numbers_the_screen_draws(client: TestClient):
    """화면의 「1 2 3 4 5」와 「총 42개」가 이 값들이다."""
    for index in range(12):
        make(client, f"NAS {index:02d}")

    response = client.get("/connections", params={"page": 2, "size": 10})
    body = response.json()

    assert body["total"] == 12
    assert body["total_pages"] == 2
    assert body["page"] == 2
    assert len(body["items"]) == 2


def test_the_list_carries_the_two_summary_lines(client: TestClient):
    """CONNECTION INFO 를 «서버가» 만든다 — 유형을 아는 곳이 서버뿐이다."""
    make(client, "상품정보 FTP", host="ftp.product.local")

    item = client.get("/connections").json()["items"][0]

    assert item["info_primary"] == "ftp.product.local:21"
    assert item["info_secondary"] == "Path: /incoming/data"


def test_search_looks_at_the_name(client: TestClient):
    make(client, "고객상담 NAS")
    make(client, "백업 NAS")

    body = client.get("/connections", params={"q": "고객상담"}).json()

    assert [item["name"] for item in body["items"]] == ["고객상담 NAS"]


def test_search_also_looks_at_the_connection_info(client: TestClient):
    """목업이 「Connection 이름 또는 접속 정보 검색」이라고 적었다."""
    make(client, "가", host="ftp.product.local")
    make(client, "나", host="nas01.internal")

    body = client.get("/connections", params={"q": "product"}).json()

    assert [item["name"] for item in body["items"]] == ["가"]


def test_search_never_touches_the_secret(client: TestClient):
    """자격증명이 config 밖에 있으므로 검색이 비밀번호를 훑지 않는다 (spec 8장)."""
    make(client, "가")

    body = client.get("/connections", params={"q": "hunter2"}).json()

    assert body["items"] == []


def test_filtering_by_status_uses_the_stored_column(client: TestClient):
    make(client, "가")

    assert client.get("/connections", params={"status": "unverified"}).json()["total"] == 1
    assert client.get("/connections", params={"status": "ok"}).json()["total"] == 0


def test_size_over_the_cap_is_a_422(client: TestClient):
    """상한이 없으면 목록 하나가 메모리를 정한다.

    **모양까지 본다** — 상태 코드만 보면 이 경로만 다른 에러 형식을 내도 조용하다.
    """
    response = client.get("/connections", params={"size": 100_000})

    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    assert response.json()["code"] == "invalid_query"


def test_one_connection_has_the_same_shape_as_a_list_row(client: TestClient):
    """단건이 목록 한 줄과 다르면 화면이 타입을 두 벌 갖는다."""
    created = make(client, "고객상담 NAS")

    one = client.get(f"/connections/{created['id']}")

    assert one.status_code == 200
    assert one.json() == client.get("/connections").json()["items"][0]


def test_a_missing_connection_is_a_404(client: TestClient):
    response = client.get("/connections/0192f0a0-0000-7000-8000-000000000000")

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_list_connections.py -v`
Expected: FAIL — 목록 경로가 없어 404

- [ ] **Step 3: 저장소에 `list_page` 를 더한다**

`backend/ardp-connector-v2/src/connector/repositories/connections.py` 끝에 상수와 메서드를 더한다:

```python
#: 동적 조건은 «있는 것만» 덧붙인다. WHERE ($1 = '' OR ...) 로 뭉치면 인덱스를 못 탄다.
_LIST_BASE = "SELECT * FROM connector.connections"
_COUNT_BASE = "SELECT count(*) AS total FROM connector.connections"


def _filters(
    q: str, connection_type: str, status: str
) -> tuple[list[str], list[Any]]:
    """(조건 조각, 파라미터). 값은 언제나 $n 이다 — 문자열 조립을 하지 않는다."""
    clauses: list[str] = []
    params: list[Any] = []

    if q:
        params.append(f"%{q}%")
        # config 만 본다. 자격증명은 그 밖에 있으므로 검색이 비밀번호를 안 훑는다.
        clauses.append(f"(name ILIKE ${len(params)} OR config::text ILIKE ${len(params)})")
    if connection_type:
        params.append(connection_type)
        clauses.append(f"connection_type = ${len(params)}")
    if status:
        params.append(status)
        clauses.append(f"status = ${len(params)}")

    return clauses, params
```

그리고 `ConnectionRepository` 안에:

```python
    async def list_page(
        self,
        *,
        q: str = "",
        connection_type: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[Connection], int]:
        clauses, params = _filters(q, connection_type, status)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""

        rows_sql = (
            # `id` 를 덧붙여 «전순서»로 만든다. created_at 만으로는 동률일 때
            # 페이지 경계에서 같은 행이 두 번 나오거나 하나가 사라진다.
            f"{_LIST_BASE}{where} ORDER BY created_at DESC, id DESC "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            total = await conn.fetchval(f"{_COUNT_BASE}{where}", *params)
            rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_connection_of(row) for row in rows], int(total)
```

- [ ] **Step 4: 서비스에 `list_page` 와 `get` 을 더한다**

`services/connections.py` 의 `ConnectionService` 안에:

```python
    async def list_page(
        self,
        *,
        q: str = "",
        connection_type: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> Page:
        items, total = await self._repository.list_page(
            q=q, connection_type=connection_type, status=status, page=page, size=size
        )
        return Page(items=items, page=page, size=size, total=total)

    async def get(self, connection_id: UUID) -> Connection:
        connection = await self._repository.get(connection_id)
        if connection is None:
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")
        return connection
```

import 를 더한다: `from uuid import UUID` · `from connector.domain import Connection, Page` · `from connector.errors import InvalidConfig, NotFound`

- [ ] **Step 5: `schemas.py` 에 `ConnectionPage` 를 더한다**

```python
class ConnectionPage(BaseModel):
    items: list[ConnectionOut]
    page: int
    size: int
    total: int
    total_pages: int
```

- [ ] **Step 6: 경로 둘을 더한다**

`api/connections.py` 에:

```python
@router.get("", response_model=ConnectionPage)
async def list_connections(
    q: str = "",
    connection_type: str = "",
    status_filter: str = Query(default="", alias="status"),
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ConnectionService = Depends(get_connection_service),
    settings: Settings = Depends(get_settings_dep),
) -> ConnectionPage:
    resolved_size = size or settings.page_size_default
    if resolved_size > settings.page_size_max:
        # 상한이 없으면 목록 하나가 메모리를 정한다.
        # RFC 9457 로 나가야 한다 — 이 경로만 다른 모양이면 화면이 분기를 두 벌 갖는다.
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved_size}")

    found = await service.list_page(
        q=q, connection_type=connection_type, status=status_filter,
        page=page, size=resolved_size,
    )
    return ConnectionPage(
        items=[ConnectionOut.of(c, service.info_of(c)) for c in found.items],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
    )


@router.get("/{connection_id}", response_model=ConnectionOut)
async def get_connection(
    connection_id: UUID,
    service: ConnectionService = Depends(get_connection_service),
) -> ConnectionOut:
    connection = await service.get(connection_id)
    return ConnectionOut.of(connection, service.info_of(connection))
```

import 를 더한다:

```python
from uuid import UUID

from fastapi import Query

from connector.errors import InvalidQuery

from connector.config import Settings
from connector.schemas import ConnectionPage
```

그리고 `api/deps.py` 에:

```python
def get_settings_dep(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings
```

(`from connector.config import Settings` 를 같이 더한다)

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration -v`
Expected: PASS — 전부 초록 (Task 5 의 6개 + 목록 10개)

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 커넥션 목록과 단건 조회

오프셋 페이지네이션이다. 화면이 「1 2 3 4 5」와 「총 42개」를 그리려면 총
개수와 페이지 점프가 필요하고 커서는 둘 다 못 준다. 커넥션은 사람이 손으로
등록하는 것이라 수만 건이 될 일이 없어 오프셋의 성능 문제가 안 생긴다.

동적 조건은 있는 것만 덧붙인다. WHERE (\$1 = '' OR ...) 로 뭉치면 인덱스를
못 탄다.

검색이 name 과 config 만 본다 — 자격증명은 config 밖에 있으므로 비밀번호를
훑지 않는다. 8장에서 분리한 것이 여기서 값을 한다.

단건은 목록 한 줄과 «같은 모양»이다. 다르면 화면이 타입을 두 벌 갖는다."
```

---

## Task 7: 수정과 삭제 — `PATCH` · `DELETE /connections/{id}`

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/repositories/connections.py` (`.update()` · `.delete()`)
- Modify: `backend/ardp-connector-v2/src/connector/services/connections.py` (`.update()` · `.delete()`)
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`ConnectionUpdate`)
- Modify: `backend/ardp-connector-v2/src/connector/api/connections.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_update_connection.py`

**Interfaces:**
- Produces:
  - `ConnectionRepository.update(connection_id, *, name, config, secret, description, keep_secret: bool) -> Connection`
  - `ConnectionRepository.delete(connection_id) -> bool`
  - `connector.schemas.ConnectionUpdate` — 모든 필드 optional (`name` · `config` · `secret` · `description`)

- [ ] **Step 1: 실패하는 수정·삭제 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_update_connection.py`:

```python
"""PATCH · DELETE /connections/{id} (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings
from connector.crypto import SecretBox


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def make(client: TestClient, name: str = "고객상담 NAS") -> dict:
    response = client.post(
        "/connections",
        json={
            "name": name,
            "connection_type": "ftp",
            "config": {
                "host": "ftp.company.internal",
                "port": 21,
                "base_path": "/incoming/data",
                "username": "data_user",
            },
            "secret": "hunter2",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def stored_secret(pool: asyncpg.Pool, settings: Settings, connection_id: str) -> str | None:
    row = await pool.fetchrow(
        "SELECT encrypted_secret FROM connector.connections WHERE id = $1::uuid", connection_id
    )
    return SecretBox(settings.secret_key).open(row["encrypted_secret"])


def test_renaming_keeps_everything_else(client: TestClient):
    created = make(client)

    updated = client.patch(f"/connections/{created['id']}", json={"name": "새 이름"})

    assert updated.status_code == 200
    assert updated.json()["name"] == "새 이름"
    assert updated.json()["config"] == created["config"]


@pytest.mark.asyncio
async def test_updating_without_a_secret_keeps_the_old_one(
    client: TestClient, pool: asyncpg.Pool, settings: Settings
):
    """**이름만 고치려다 자격증명이 날아가면 안 된다** (spec 8장)."""
    created = make(client)

    client.patch(f"/connections/{created['id']}", json={"name": "새 이름"})

    assert await stored_secret(pool, settings, created["id"]) == "hunter2"


@pytest.mark.asyncio
async def test_sending_a_new_secret_replaces_it(
    client: TestClient, pool: asyncpg.Pool, settings: Settings
):
    created = make(client)

    client.patch(f"/connections/{created['id']}", json={"secret": "새비밀번호"})

    assert await stored_secret(pool, settings, created["id"]) == "새비밀번호"


@pytest.mark.asyncio
async def test_sending_null_clears_the_secret(
    client: TestClient, pool: asyncpg.Pool, settings: Settings
):
    """**`null` 은 「안 보냄」과 다르다** — 사용자가 «명시적으로» 지우는 것이다.

    이 테스트가 지키는 것은 동작이 아니라 «설계»다. 누가 나중에 UPDATE 두 벌을
    `COALESCE` 하나로 「단순화」하면 「안 보냄」과 「null」이 같아지고, 그 회귀를
    잡는 것은 이 테스트뿐이다 — 나머지 아홉은 전부 통과한다.
    """
    created = make(client)

    client.patch(f"/connections/{created['id']}", json={"secret": None})

    assert await stored_secret(pool, settings, created["id"]) is None


def test_updating_validates_the_config_against_the_driver(client: TestClient):
    created = make(client)

    response = client.patch(f"/connections/{created['id']}", json={"config": {"port": 21}})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_config"


def test_renaming_to_a_taken_name_is_a_409(client: TestClient):
    make(client, "가")
    second = make(client, "나")

    response = client.patch(f"/connections/{second['id']}", json={"name": "가"})

    assert response.status_code == 409
    assert response.json()["code"] == "duplicate_name"


def test_updating_a_missing_connection_is_a_404(client: TestClient):
    response = client.patch(
        "/connections/0192f0a0-0000-7000-8000-000000000000", json={"name": "x"}
    )

    assert response.status_code == 404


def test_deleting_returns_204_and_the_row_is_gone(client: TestClient):
    created = make(client)

    assert client.delete(f"/connections/{created['id']}").status_code == 204
    assert client.get(f"/connections/{created['id']}").status_code == 404


def test_the_name_is_free_again_after_deleting(client: TestClient):
    """**soft delete 가 아닌 이유가 이것이다** — 지웠는데 같은 이름으로 못 만들면 안 된다."""
    created = make(client, "고객상담 NAS")
    client.delete(f"/connections/{created['id']}")

    again = client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": {
                "host": "h", "port": 21, "base_path": "/p", "username": "u",
            },
        },
    )

    assert again.status_code == 201


def test_deleting_a_missing_connection_is_a_404(client: TestClient):
    assert client.delete("/connections/0192f0a0-0000-7000-8000-000000000000").status_code == 404
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_update_connection.py -v`
Expected: FAIL — 405 Method Not Allowed

- [ ] **Step 3: 저장소에 `update` 와 `delete` 를 더한다**

`repositories/connections.py` 에 상수를 더한다:

```python
#: keep_secret 이 true 면 encrypted_secret 을 «건드리지 않는다».
#: COALESCE 를 쓰지 않는 이유 — 비밀번호를 «지우는» 것과 «안 보낸» 것을 구분해야 한다.
_UPDATE_KEEPING_SECRET = """
UPDATE connector.connections
SET name = $2, config = $3::jsonb, description = $4, updated_at = now()
WHERE id = $1
RETURNING *
"""

_UPDATE_WITH_SECRET = """
UPDATE connector.connections
SET name = $2, config = $3::jsonb, description = $4,
    encrypted_secret = $5, updated_at = now()
WHERE id = $1
RETURNING *
"""

_DELETE = "DELETE FROM connector.connections WHERE id = $1"
```

`ConnectionRepository` 안에:

```python
    async def update(
        self,
        connection_id: UUID,
        *,
        name: str,
        config: dict[str, Any],
        secret: str | None,
        description: str,
        keep_secret: bool,
    ) -> Connection | None:
        sql = _UPDATE_KEEPING_SECRET if keep_secret else _UPDATE_WITH_SECRET
        args: list[Any] = [connection_id, name, json.dumps(config), description]
        if not keep_secret:
            args.append(self._secrets.seal(secret))

        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(sql, *args)
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateName(f"이미 같은 이름의 커넥션이 있다: {name}") from exc

        return _connection_of(row) if row else None

    async def delete(self, connection_id: UUID) -> bool:
        """**진짜로 지운다.** soft delete 면 이름 유니크를 계속 잡고 있어서
        「지웠는데 같은 이름으로 다시 못 만든다」가 된다.

        스캔과 항목은 ON DELETE CASCADE 로 같이 간다.
        """
        async with self._pool.acquire() as conn:
            result = await conn.execute(_DELETE, connection_id)
        return result != "DELETE 0"
```

- [ ] **Step 4: 서비스에 `update` 와 `delete` 를 더한다**

`services/connections.py` 의 `ConnectionService` 안에:

```python
    async def update(
        self,
        connection_id: UUID,
        *,
        name: str | None,
        config: dict[str, Any] | None,
        secret: str | None,
        description: str | None,
        secret_given: bool,
    ) -> Connection:
        current = await self.get(connection_id)
        driver = get_driver(current.connection_type)

        merged = config if config is not None else current.config
        validated = self._validate(driver, merged)

        updated = await self._repository.update(
            connection_id,
            name=name if name is not None else current.name,
            config=validated.model_dump(mode="json"),
            secret=secret,
            description=description if description is not None else current.description,
            # 비밀번호가 «안 오면» 기존 것을 유지한다. 안 그러면 이름만 고치려다 날아간다.
            keep_secret=not secret_given,
        )
        if updated is None:
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")
        return updated

    async def delete(self, connection_id: UUID) -> None:
        if not await self._repository.delete(connection_id):
            raise NotFound(f"커넥션을 찾지 못했다: {connection_id}")
```

- [ ] **Step 5: `ConnectionUpdate` 스키마를 더한다**

`schemas.py` 에:

```python
class ConnectionUpdate(BaseModel):
    """모두 optional 이다. **안 보낸 것과 «빈 값으로» 보낸 것을 구분한다** —
    `model_fields_set` 이 그 구분을 들고 있다.
    """

    name: str | None = Field(default=None, min_length=1, max_length=100)
    config: dict[str, Any] | None = None
    secret: str | None = None
    description: str | None = None
```

- [ ] **Step 6: 경로 둘을 더한다**

`api/connections.py` 에:

```python
@router.patch("/{connection_id}", response_model=ConnectionOut)
async def update_connection(
    connection_id: UUID,
    payload: ConnectionUpdate,
    service: ConnectionService = Depends(get_connection_service),
) -> ConnectionOut:
    connection = await service.update(
        connection_id,
        name=payload.name,
        config=payload.config,
        secret=payload.secret,
        description=payload.description,
        # 「안 보냄」과 「null 로 보냄」은 다른 사건이다.
        secret_given="secret" in payload.model_fields_set,
    )
    return ConnectionOut.of(connection, service.info_of(connection))


@router.delete("/{connection_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_connection(
    connection_id: UUID,
    service: ConnectionService = Depends(get_connection_service),
) -> None:
    await service.delete(connection_id)
```

import 에 `ConnectionUpdate` 를 더한다.

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration -v`
Expected: PASS — 전부 초록

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 커넥션 수정과 삭제

비밀번호가 «안 오면» 기존 것을 유지한다. 안 그러면 이름만 고치려다 자격증명이
날아간다. 「안 보냄」과 「null 로 보냄」을 model_fields_set 으로 구분하고,
COALESCE 를 쓰지 않는 이유가 그것이다 — 지우는 것과 안 보낸 것은 다른 사건이다.

삭제는 진짜로 지운다. soft delete 면 이름 유니크 제약을 계속 잡고 있어서
「지웠는데 같은 이름으로 다시 못 만든다」를 고객이 만난다. 스캔과 항목은
ON DELETE CASCADE 로 같이 간다."
```

---

## Task 8: FTP `probe` 와 연결 테스트 — `POST /connections:test` · `POST /connections/{id}:test`

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/drivers/ftp.py` (`probe` 구현)
- Modify: `backend/ardp-connector-v2/src/connector/repositories/connections.py` (`.record_probe()`)
- Modify: `backend/ardp-connector-v2/src/connector/services/connections.py` (`.probe_config()` · `.probe_saved()`)
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`ProbeRequest` · `ProbeOut`)
- Modify: `backend/ardp-connector-v2/src/connector/api/connections.py`
- Create: `backend/ardp-connector-v2/tests/integration/conftest.py` (pyftpdlib 서버)
- Test: `backend/ardp-connector-v2/tests/integration/test_probe.py`

**Interfaces:**
- Produces:
  - `FtpDriver.probe(config, secret, *, path=None) -> ProbeResult` — 실제 접속
  - `ConnectionRepository.record_probe(connection_id, *, status, latency_ms, error) -> Connection | None`
  - `ConnectionService.probe_config(connection_type, config, secret, path) -> tuple[ProbeResult, int]` — 결과와 latency_ms
  - `ConnectionService.probe_saved(connection_id, path) -> tuple[ProbeResult, int]` — **상태를 저장한다**
  - `connector.schemas.ProbeRequest(connection_type, config, secret, path)` · `ProbeOut(reachable, latency_ms, checked_at, detail, path_checked)`
  - 테스트 픽스처 `ftp_server` — `(host, port, user, password, root: Path)`

- [ ] **Step 1: FTP 테스트 서버 픽스처를 쓴다**

`backend/ardp-connector-v2/tests/integration/conftest.py`:

```python
"""진짜 FTP 서버를 «테스트 안에서» 띄운다.

대역을 쓰지 않는 이유 — 대역 위의 초록은 「대역이 그렇게 행동한다」밖에 뜻하지
않는다. pyftpdlib 는 순수 파이썬이라 컨테이너보다 가볍다.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from pyftpdlib.authorizers import DummyAuthorizer
from pyftpdlib.handlers import FTPHandler
from pyftpdlib.servers import FTPServer

FTP_USER = "data_user"
FTP_PASSWORD = "hunter2"


@dataclass(frozen=True)
class FtpFixture:
    host: str
    port: int
    user: str
    password: str
    root: Path


@pytest.fixture()
def ftp_server(tmp_path: Path) -> Iterator[FtpFixture]:
    root = tmp_path / "ftp"
    root.mkdir()

    authorizer = DummyAuthorizer()
    authorizer.add_user(FTP_USER, FTP_PASSWORD, str(root), perm="elradfmw")

    handler = FTPHandler
    handler.authorizer = authorizer

    server = FTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield FtpFixture(
            host="127.0.0.1",
            port=server.address[1],
            user=FTP_USER,
            password=FTP_PASSWORD,
            root=root,
        )
    finally:
        server.close_all()
        thread.join(timeout=5)
```

- [ ] **Step 2: 실패하는 probe 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_probe.py`:

```python
"""연결 테스트 — 못 닿아도 200 이다 (spec 10장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


def config_of(ftp: FtpFixture, base_path: str = "/") -> dict:
    return {"host": ftp.host, "port": ftp.port, "base_path": base_path, "username": ftp.user}


def test_testing_a_reachable_source_does_not_save_anything(
    client: TestClient, ftp_server: FtpFixture
):
    """등록 «전»에 눌러 보는 버튼이다 — 저장하지 않는다."""
    response = client.post(
        "/connections:test",
        json={
            "connection_type": "ftp",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    )

    assert response.status_code == 200
    assert response.json()["reachable"] is True
    assert response.json()["latency_ms"] >= 0
    assert client.get("/connections").json()["items"] == []


def test_being_unreachable_is_a_200_not_a_5xx(client: TestClient, ftp_server: FtpFixture):
    """**「테스트해 봤더니 안 되더라」는 정상 응답이다.**

    5xx 로 만들면 화면이 「우리가 깨졌다」로 보여준다 — 고객의 설정 문제인데.
    """
    broken = config_of(ftp_server) | {"port": 1}

    response = client.post(
        "/connections:test",
        json={"connection_type": "ftp", "config": broken, "secret": "x"},
    )

    assert response.status_code == 200
    assert response.json()["reachable"] is False
    assert response.json()["detail"]


def test_a_wrong_password_is_also_a_200(client: TestClient, ftp_server: FtpFixture):
    response = client.post(
        "/connections:test",
        json={
            "connection_type": "ftp",
            "config": config_of(ftp_server),
            "secret": "틀린비밀번호",
        },
    )

    assert response.status_code == 200
    assert response.json()["reachable"] is False


def test_probing_a_path_that_is_not_there_fails_even_though_login_works(
    client: TestClient, ftp_server: FtpFixture
):
    """연결 테스트는 **두 층**이다 — 붙는가, 그리고 이 경로가 되는가 (spec 9장)."""
    response = client.post(
        "/connections:test",
        json={
            "connection_type": "ftp",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
            "path": "/없는폴더",
        },
    )

    assert response.status_code == 200
    assert response.json()["reachable"] is False
    assert response.json()["path_checked"] is True


def test_testing_a_saved_connection_records_the_status(
    client: TestClient, ftp_server: FtpFixture
):
    """등록된 것을 시험하면 목록의 상태가 바뀐다 — 목업의 「응답 96ms」가 이것이다."""
    created = client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": config_of(ftp_server),
            "secret": ftp_server.password,
        },
    ).json()
    assert created["status"] == "unverified"

    client.post(f"/connections/{created['id']}:test")

    after = client.get(f"/connections/{created['id']}").json()
    assert after["status"] == "ok"
    assert after["last_tested_at"] is not None
    assert after["last_latency_ms"] >= 0


def test_a_failed_test_records_the_error_the_screen_shows(
    client: TestClient, ftp_server: FtpFixture
):
    """목업의 「401 Unauthorized」 자리에 들어갈 값이다."""
    created = client.post(
        "/connections",
        json={
            "name": "가",
            "connection_type": "ftp",
            "config": config_of(ftp_server) | {"port": 1},
            "secret": "x",
        },
    ).json()

    client.post(f"/connections/{created['id']}:test")

    after = client.get(f"/connections/{created['id']}").json()
    assert after["status"] == "error"
    assert after["last_error"]


def test_a_slow_source_becomes_warning_not_ok(
    client: TestClient, ftp_server: FtpFixture, settings: Settings
):
    """목업의 「응답 지연 1.8s → 확인 필요」 (spec 6장)."""
    settings_with_tight_budget = settings.model_copy(update={"probe_warn_latency_ms": 0})
    app = create_app(settings_with_tight_budget)
    app.state.pool = client.app.state.pool
    with TestClient(app) as tight:
        created = tight.post(
            "/connections",
            json={
                "name": "느린 NAS",
                "connection_type": "ftp",
                "config": config_of(ftp_server),
                "secret": ftp_server.password,
            },
        ).json()

        tight.post(f"/connections/{created['id']}:test")

        assert tight.get(f"/connections/{created['id']}").json()["status"] == "warning"
```

- [ ] **Step 3: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_probe.py -v`
Expected: FAIL — 404 (경로 없음)

- [ ] **Step 4: `FtpDriver.probe` 를 구현한다**

`drivers/ftp.py` 의 `probe` 를 바꾼다:

```python
    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int,
    ) -> ProbeResult:
        """ftplib 는 **blocking 이다** — to_thread 로 감싸지 않으면 FTP 하나가
        안 붙는 동안 이벤트 루프 전체가 멈춘다.
        """
        assert isinstance(config, FtpConfig)
        target = path or config.base_path
        return await asyncio.to_thread(
            self._probe_blocking, config, secret, target, path is not None, timeout_seconds
        )

    @staticmethod
    def _probe_blocking(
        config: FtpConfig,
        secret: str | None,
        target: str,
        path_given: bool,
        timeout_seconds: int,
    ) -> ProbeResult:
        try:
            with ftplib.FTP() as ftp:  # noqa: S321 — 고객이 지정한 원천이다
                ftp.connect(config.host, config.port, timeout=timeout_seconds)
                ftp.login(config.username, secret or "")
                ftp.set_pasv(config.is_passive)
                # 「붙는가」와 「이 경로가 되는가」는 다른 질문이다.
                ftp.cwd(target)
                names = ftp.nlst()
        except (ftplib.all_errors, OSError) as exc:  # type: ignore[misc]
            return ProbeResult(
                reachable=False, detail=f"{type(exc).__name__}: {exc}", path_checked=path_given
            )

        return ProbeResult(
            reachable=True,
            detail=f"{target} 아래 {len(names)}개 항목을 읽었다",
            path_checked=path_given,
        )
```

파일 위쪽에 import 와 상수를 더한다:

```python
import asyncio
import ftplib
```

> **타임아웃 상수를 드라이버에 두지 않는다.** `probe(..., timeout_seconds=…)` 로 받는다 —
> 자기 상수를 가지면 `.env` 의 `CONNECTOR_SOURCE_TIMEOUT_SECONDS` 가 «거짓말»이 된다
> (선언돼 있는데 바꿔도 아무 일이 안 일어나는 설정).

- [ ] **Step 5: 저장소에 `record_probe` 를 더한다**

`repositories/connections.py` 에:

```python
_RECORD_PROBE = """
UPDATE connector.connections
SET status = $2, last_tested_at = now(), last_latency_ms = $3,
    last_error = $4, updated_at = now()
WHERE id = $1
RETURNING *
"""
```

그리고 메서드:

```python
    async def record_probe(
        self, connection_id: UUID, *, status: str, latency_ms: int, error: str | None
    ) -> Connection | None:
        """status 를 쓰는 경로는 **여기 하나뿐이다** — 그래서 두 진실이 안 생긴다."""
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_RECORD_PROBE, connection_id, status, latency_ms, error)
        return _connection_of(row) if row else None
```

- [ ] **Step 6: 서비스에 `probe_config` 와 `probe_saved` 를 더한다**

`services/connections.py` 의 `ConnectionService` 안에:

```python
    async def probe_config(
        self,
        *,
        connection_type: str,
        config: dict[str, Any],
        secret: str | None,
        path: str | None,
    ) -> tuple[ProbeResult, int]:
        """등록 «전»의 시험. **아무것도 저장하지 않는다.**"""
        driver = get_driver(connection_type)
        validated = self._validate(driver, config)
        return await self._timed(driver, validated, secret, path)

    async def probe_saved(
        self, connection_id: UUID, *, path: str | None
    ) -> tuple[ProbeResult, int, Connection]:
        """등록된 것의 시험. **결과를 상태로 기록한다** — 목록의 배지가 이것이다."""
        connection = await self.get(connection_id)
        driver = get_driver(connection.connection_type)
        validated = driver.config_model.model_validate(connection.config)
        secret = await self._repository.get_secret(connection_id)

        result, latency_ms = await self._timed(driver, validated, secret, path)

        updated = await self._repository.record_probe(
            connection_id,
            status=str(
                status_from_probe(result.reachable, latency_ms, self._warn_latency_ms)
            ),
            latency_ms=latency_ms,
            error=None if result.reachable else result.detail,
        )
        assert updated is not None
        return result, latency_ms, updated

    async def _timed(
        self, driver: Driver, config: BaseModel, secret: str | None, path: str | None
    ) -> tuple[ProbeResult, int]:
        """**원천에 붙는 시간만** 잰다 — 검증·DB 는 밖에 둔다.

        안 그러면 임계값이 「원천이 느리다」가 아니라 「우리가 느리다」를 뜻하게 된다.
        """
        started = time.perf_counter()
        result = await driver.probe(
            config, secret, path=path, timeout_seconds=self._source_timeout_seconds
        )
        return result, int((time.perf_counter() - started) * 1000)
```

생성자를 바꾼다 — 임계값이 필요하다:

```python
    def __init__(
        self,
        repository: ConnectionRepository,
        *,
        warn_latency_ms: int = 1000,
        source_timeout_seconds: int = 10,
    ) -> None:
        self._repository = repository
        self._warn_latency_ms = warn_latency_ms
        self._source_timeout_seconds = source_timeout_seconds
```

import 를 더한다: `import time` · `from pydantic import BaseModel, ValidationError` · `from connector.drivers.base import ConnectionInfo, Driver, ProbeResult` · `from connector.enums import status_from_probe`

`api/deps.py` 의 `get_connection_service` 도 임계값을 넘기게 고친다:

```python
def get_connection_service(request: Request) -> ConnectionService:
    settings: Settings = request.app.state.settings
    return ConnectionService(
        ConnectionRepository(request.app.state.pool, request.app.state.secret_box),
        warn_latency_ms=settings.probe_warn_latency_ms,
        source_timeout_seconds=settings.source_timeout_seconds,
    )
```

- [ ] **Step 7: 스키마와 경로를 더한다**

`schemas.py` 에:

```python
class ProbeRequest(BaseModel):
    connection_type: str
    config: dict[str, Any] = Field(default_factory=dict)
    secret: str | None = None
    #: 없으면 접속만, 있으면 그 경로까지 확인한다 (spec 9장).
    path: str | None = None


class SavedProbeRequest(BaseModel):
    path: str | None = None


class ProbeOut(BaseModel):
    reachable: bool
    latency_ms: int
    checked_at: datetime
    detail: str
    path_checked: bool
```

`api/connections.py` 에:

```python
@router.post(":test", response_model=ProbeOut)
async def test_connection_config(
    payload: ProbeRequest,
    service: ConnectionService = Depends(get_connection_service),
) -> ProbeOut:
    """**못 닿아도 200 이다.** 「테스트해 봤더니 안 되더라」는 정상 응답이다."""
    result, latency_ms = await service.probe_config(
        connection_type=payload.connection_type,
        config=payload.config,
        secret=payload.secret,
        path=payload.path,
    )
    return ProbeOut(
        reachable=result.reachable,
        latency_ms=latency_ms,
        checked_at=datetime.now(UTC),
        detail=result.detail,
        path_checked=result.path_checked,
    )


@router.post("/{connection_id}:test", response_model=ProbeOut)
async def test_saved_connection(
    connection_id: UUID,
    payload: SavedProbeRequest | None = None,
    service: ConnectionService = Depends(get_connection_service),
) -> ProbeOut:
    result, latency_ms, _ = await service.probe_saved(
        connection_id, path=payload.path if payload else None
    )
    return ProbeOut(
        reachable=result.reachable,
        latency_ms=latency_ms,
        checked_at=datetime.now(UTC),
        detail=result.detail,
        path_checked=result.path_checked,
    )
```

import 를 더한다: `from datetime import UTC, datetime` · `from connector.schemas import ProbeOut, ProbeRequest, SavedProbeRequest`

- [ ] **Step 7b: 이벤트 루프가 «안 막히는지»를 테스트로 못 박는다**

`to_thread` 를 빼도 **모든 테스트가 통과한다.** 단일 요청에서는 막힌 루프가
증상을 안 내기 때문이다. 그것을 잡는 테스트를 둔다 — 네트워크 없이, 빠르게:

```python
# tests/unit/test_probe_does_not_block.py
"""`probe` 가 이벤트 루프를 «막지 않는다»를 못 박는다.

`to_thread` 를 빼도 다른 테스트는 전부 통과한다 — 단일 요청에서는 막힌 루프가
증상을 안 낸다. 그것이 드러나는 자리는 운영에서 요청이 겹칠 때다.
"""

from __future__ import annotations

import asyncio
import time

import pytest

from connector.drivers.base import ProbeResult
from connector.drivers.ftp import FtpConfig, FtpDriver


@pytest.mark.asyncio
async def test_probe_keeps_the_event_loop_responsive(monkeypatch):
    """블로킹 구간을 «가짜로» 만들어 놓고, 그동안 루프가 계속 도는지 본다.

    네트워크를 안 쓴다 — 확인하려는 것은 FTP 가 아니라 «어디서 도는가»다.
    """

    def slow(*_args, **_kwargs) -> ProbeResult:
        time.sleep(0.4)  # noqa: ASYNC251 — 막히는지 보려고 «일부러» 막는다
        return ProbeResult(reachable=False, detail="느린 원천")

    monkeypatch.setattr(FtpDriver, "_probe_blocking", staticmethod(slow))

    ticks = 0

    async def heartbeat() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.01)
            ticks += 1

    beat = asyncio.create_task(heartbeat())
    try:
        await FtpDriver().probe(
            FtpConfig(host="h", base_path="/p", username="u"), None, timeout_seconds=5
        )
    finally:
        beat.cancel()

    # 0.4초 동안 10ms 하트비트면 수십 번 돈다. 루프가 막혔다면 «0» 이다.
    assert ticks > 5, f"이벤트 루프가 막혔다 — 틱 {ticks}회. to_thread 가 빠졌나"
```

**확인** — `drivers/ftp.py` 의 `await asyncio.to_thread(...)` 를 잠시
`self._probe_blocking(...)` 직접 호출로 바꾸면 이 테스트가 **빨개져야** 한다.
나머지는 전부 초록일 것이다. 그것이 이 테스트를 두는 이유다. 확인했으면 되돌린다.

- [ ] **Step 8: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_probe.py tests/unit/test_probe_does_not_block.py -v`
Expected: PASS — 7 passed

- [ ] **Step 9: 전체 검사를 돌린다**

Run: `cd backend/ardp-connector-v2 && uv run pytest -v && uv run ruff check . && uv run mypy src`
Expected: 전부 초록

- [ ] **Step 10: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: FTP probe 와 연결 테스트

못 닿아도 200 이다. 「테스트해 봤더니 안 되더라」는 정상 응답이고, 5xx 로
만들면 화면이 「우리가 깨졌다」로 보여준다 — 고객의 설정 문제인데.

연결 테스트는 두 층이다. path 가 없으면 접속·인증까지, 있으면 그 경로가
되는지까지 본다. 읽기 전용 계정이 로그인은 되는데 그 폴더는 못 읽는 경우가
등록 화면에서 초록이면 배포 당일에 죽는다.

ftplib 은 blocking 이라 asyncio.to_thread 로 감싼다. 안 감싸면 FTP 하나가
안 붙는 동안 이벤트 루프 전체가 멈춘다.

status 를 쓰는 경로가 record_probe 하나뿐이라 두 진실이 안 생긴다.

테스트는 pyftpdlib 로 «진짜» FTP 서버를 띄운다. 대역 위의 초록은 「대역이
그렇게 행동한다」밖에 뜻하지 않는다."
```

---

## Task 9: `GET /connection-types` — 화면이 폼과 표를 서버 선언에서 그린다

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/api/connection_types.py`
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`ColumnOut` · `ConnectionTypeOut` · `ConnectionTypeList`)
- Modify: `backend/ardp-connector-v2/src/connector/api/app.py` (라우터 등록)
- Test: `backend/ardp-connector-v2/tests/integration/test_connection_types.py`

**Interfaces:**
- Consumes: `connector.drivers.registry.REGISTRY` (Task 3)
- Produces:
  - `connector.schemas.ColumnOut(field, label, type)`
  - `connector.schemas.ConnectionTypeOut(connection_type, label, config_schema: dict, list_columns: list[ColumnOut])`
  - `connector.schemas.ConnectionTypeList(types: list[ConnectionTypeOut])`
  - `connector.api.connection_types.router`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_connection_types.py`:

```python
"""화면은 폼과 목록 표를 «서버 선언»에서 그린다 (spec 9장 a).

유형이 9종이면 폼 9벌 + 표 9벌을 프론트에 손으로 박는 것이 곧 두 벌 관리이고,
필드 하나 늘 때마다 양쪽을 고치게 된다 — 그리고 한쪽만 고쳐지는 사고가 난다.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings


@pytest.fixture()
def client(settings: Settings) -> Iterator[TestClient]:
    app = create_app(settings)
    app.state.pool = None  # 이 경로는 DB 를 안 본다
    with TestClient(app) as started:
        yield started


def test_the_list_is_not_empty(client: TestClient):
    """빈 집합 위에서 통과하는 검사를 만들지 않는다."""
    types = client.get("/connection-types").json()["types"]

    assert len(types) >= 1


def test_every_type_carries_both_a_form_schema_and_list_columns(client: TestClient):
    for entry in client.get("/connection-types").json()["types"]:
        assert entry["config_schema"]["properties"], entry["connection_type"]
        assert entry["list_columns"], entry["connection_type"]


def test_the_ftp_form_schema_matches_the_mockup(client: TestClient):
    """목업의 FTP 폼 — Host · Port · 기본 경로 · 사용자 ID · Passive Mode."""
    types = {entry["connection_type"]: entry for entry in client.get("/connection-types").json()["types"]}

    properties = types["ftp"]["config_schema"]["properties"]
    assert set(properties) == {"host", "port", "base_path", "username", "is_passive"}
    assert properties["port"]["default"] == 21
    assert properties["is_passive"]["default"] is True


def test_the_form_schema_never_contains_the_secret(client: TestClient):
    """비밀번호는 config 밖에 산다 — 폼 스키마에도 없다."""
    for entry in client.get("/connection-types").json()["types"]:
        assert "secret" not in entry["config_schema"]["properties"]
        assert "password" not in entry["config_schema"]["properties"]


def test_a_column_type_is_one_the_screen_knows_how_to_format(client: TestClient):
    """화면이 type 을 보고 포맷을 정한다 — 모르는 값이 오면 못 그린다."""
    known = {"text", "bytes", "datetime", "number"}

    for entry in client.get("/connection-types").json()["types"]:
        for column in entry["list_columns"]:
            assert column["type"] in known, f"{entry['connection_type']}: {column}"
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_connection_types.py -v`
Expected: FAIL — 404

- [ ] **Step 3: 스키마를 더한다**

`schemas.py` 에:

```python
class ColumnOut(BaseModel):
    field: str
    label: str
    #: text | bytes | datetime | number — 화면이 포맷을 정하는 근거
    type: str


class ConnectionTypeOut(BaseModel):
    connection_type: str
    label: str
    #: 등록 폼을 그린다 (JSON Schema)
    config_schema: dict[str, Any]
    #: 스캔 목록 표를 그린다
    list_columns: list[ColumnOut]


class ConnectionTypeList(BaseModel):
    types: list[ConnectionTypeOut]
```

- [ ] **Step 4: 라우터를 쓴다**

`backend/ardp-connector-v2/src/connector/api/connection_types.py`:

```python
"""유형 목록 + 폼 스키마 + 목록 컬럼.

**`list_columns` 가 여기 «같이» 있는 이유** — 화면은 커넥션의 유형을 이미 알고
있고, 스캔 목록을 열기 «전»에 표의 머리를 그려야 한다. 목록 응답마다 컬럼을
실어 보내면 같은 것이 237번 왕복한다.
"""

from __future__ import annotations

from fastapi import APIRouter

from connector.drivers.registry import REGISTRY
from connector.schemas import ColumnOut, ConnectionTypeList, ConnectionTypeOut

router = APIRouter(tags=["connection-types"])


@router.get("/connection-types", response_model=ConnectionTypeList)
def list_connection_types() -> ConnectionTypeList:
    return ConnectionTypeList(
        types=[
            ConnectionTypeOut(
                connection_type=driver.connection_type,
                label=driver.label,
                config_schema=driver.config_model.model_json_schema(),
                list_columns=[
                    ColumnOut(field=column.field, label=column.label, type=column.type)
                    for column in driver.list_columns()
                ],
            )
            for driver in sorted(REGISTRY.values(), key=lambda d: d.label)
        ]
    )
```

- [ ] **Step 5: `app.py` 에 라우터를 등록한다**

`api/app.py` 의 import 와 등록에 한 줄씩 더한다:

```python
from connector.api import connection_types, connections, health, problem
...
    app.include_router(connection_types.router)
```

- [ ] **Step 6: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_connection_types.py -v`
Expected: PASS — 5 passed

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: GET /connection-types — 폼과 목록 컬럼을 둘 다 내보낸다

화면이 등록 폼과 스캔 목록 표를 서버 선언에서 그린다. 유형이 9종이면 폼 9벌 +
표 9벌을 프론트에 손으로 박는 것이 곧 두 벌 관리이고, 필드 하나 늘 때마다
양쪽을 고치게 된다.

list_columns 를 목록 응답이 아니라 여기 싣는 이유 — 화면은 유형을 이미 알고
있고 목록을 열기 전에 표의 머리를 그려야 한다. 응답마다 실으면 같은 것이
237번 왕복한다."
```

---

## Task 10: PostgreSQL 드라이버 — 선언과 `probe`

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/drivers/postgres.py`
- Modify: `backend/ardp-connector-v2/src/connector/drivers/registry.py` (한 줄 등록)
- Test: `backend/ardp-connector-v2/tests/unit/test_postgres_driver.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_postgres_probe.py`

**Interfaces:**
- Produces:
  - `connector.drivers.postgres.PostgresConfig` — `host` · `port`(5432) · `database` · `username` · `db_schema`(기본 `public`) · `is_ssl`(기본 True)
  - `connector.drivers.postgres.PostgresDriver` — `connection_type="postgres"` · `label="PostgreSQL"`
  - `REGISTRY` 에 `postgres` 가 들어간다

**참고 — 컬럼 이름이 `schema` 가 아니라 `db_schema` 인 이유.** pydantic `BaseModel` 이 `schema` 를 예약해 두었다. 값이 아니라 «이름»만 피하는 것이라 화면 라벨은 그대로 「스키마」다.

- [ ] **Step 1: 실패하는 단위 테스트를 쓴다**

`backend/ardp-connector-v2/tests/unit/test_postgres_driver.py`:

```python
"""PostgreSQL 유형은 「파일」이 아니라 «테이블»을 부른다 (spec 7장)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from connector.drivers.base import ConnectionInfo
from connector.drivers.postgres import PostgresConfig, PostgresDriver
from connector.drivers.registry import get_driver


def test_registry_knows_postgres():
    assert get_driver("postgres").label == "PostgreSQL"


def test_config_defaults_match_the_mockup():
    """목업의 PostgreSQL 폼 — Port 5432, SSL 사용 켜짐."""
    config = PostgresConfig(host="db.company.internal", database="customer_db", username="readonly_user")

    assert config.port == 5432
    assert config.db_schema == "public"
    assert config.is_ssl is True


def test_config_requires_the_database():
    with pytest.raises(ValidationError):
        PostgresConfig(host="h", username="u")


def test_summarize_shows_host_and_database():
    """목업의 「10.20.14.21:5432 / Database: telecom_prod」."""
    config = PostgresConfig(
        host="10.20.14.21", port=5432, database="telecom_prod", username="readonly_user"
    )

    assert PostgresDriver().summarize(config) == ConnectionInfo(
        primary="10.20.14.21:5432",
        secondary="Database: telecom_prod",
    )


def test_list_columns_use_the_table_vocabulary_and_drop_modified_at():
    """**언제나 빈 칸인 「수정일」을 아예 안 보여준다** (spec 7장).

    DB 에는 테이블의 마지막 변경 시각이 없다. 그 열을 남기면 화면에
    영원히 빈 칸이 하나 선다.
    """
    columns = PostgresDriver().list_columns()

    assert [c.field for c in columns] == ["name", "source_path", "item_type", "size_bytes"]
    assert [c.label for c in columns] == ["테이블명", "스키마.테이블", "종류", "크기"]
    assert "modified_at" not in [c.field for c in columns]
```

- [ ] **Step 2: 실패하는 통합 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_postgres_probe.py`:

```python
"""PostgreSQL probe — 붙는가, 그리고 그 스키마가 되는가."""

from __future__ import annotations

from urllib.parse import urlparse

import pytest

from connector.drivers.postgres import PostgresConfig, PostgresDriver


@pytest.fixture()
def pg_config(postgres_dsn: str) -> tuple[PostgresConfig, str]:
    parsed = urlparse(postgres_dsn)
    assert parsed.hostname and parsed.port and parsed.username and parsed.password
    config = PostgresConfig(
        host=parsed.hostname,
        port=parsed.port,
        database=parsed.path.lstrip("/"),
        username=parsed.username,
        # 테스트 컨테이너는 SSL 을 안 쓴다
        is_ssl=False,
    )
    return config, parsed.password


async def test_probe_reaches_a_live_database(pg_config):
    config, password = pg_config

    result = await PostgresDriver().probe(config, password)

    assert result.reachable is True


async def test_a_wrong_password_is_not_reachable(pg_config):
    config, _ = pg_config

    result = await PostgresDriver().probe(config, "틀린비밀번호")

    assert result.reachable is False
    assert result.detail


async def test_probing_a_missing_schema_fails_even_though_login_works(pg_config):
    """연결 테스트는 두 층이다 — 붙는가, 그리고 «이 스키마»가 되는가."""
    config, password = pg_config

    result = await PostgresDriver().probe(config, password, path="없는스키마")

    assert result.reachable is False
    assert result.path_checked is True
```

- [ ] **Step 3: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_postgres_driver.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.drivers.postgres'`

- [ ] **Step 4: `drivers/postgres.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/drivers/postgres.py`:

```python
"""PostgreSQL 드라이버.

**「파일」이 없다.** 화면의 File 선택 표에 대응하는 것이 테이블이고,
그래서 목록 컬럼이 「테이블명 · 스키마.테이블 · 종류 · 크기」다 —
**「수정일」은 아예 안 보여준다.** DB 에는 테이블의 마지막 변경 시각이 없고,
그 열을 남기면 화면에 영원히 빈 칸이 하나 선다.

walk 는 Task 12 에서 채운다.
"""

from __future__ import annotations

from collections.abc import AsyncIterator

import asyncpg
from pydantic import BaseModel, ConfigDict, Field

from connector.drivers.base import Column, ConnectionInfo, ProbeResult, ScannedItem


class PostgresConfig(BaseModel):
    """목업의 PostgreSQL 폼 그대로.

    `db_schema` 인 이유 — pydantic BaseModel 이 `schema` 를 예약해 두었다.
    이름만 피하는 것이라 화면 라벨은 그대로 「스키마」다.
    """

    #: FtpConfig 와 같은 이유로 모르는 필드를 거절한다 (Task 3 리뷰 H-1).
    model_config = ConfigDict(extra="forbid")

    host: str = Field(min_length=1, description="예: db.company.internal")
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, description="예: customer_db")
    username: str = Field(min_length=1, description="예: readonly_user")
    db_schema: str = Field(default="public", description="스키마")
    is_ssl: bool = Field(default=True, description="암호화된 연결을 사용합니다")


class PostgresDriver:
    connection_type = "postgres"
    label = "PostgreSQL"
    config_model = PostgresConfig

    def list_columns(self) -> list[Column]:
        return [
            Column("name", "테이블명", "text"),
            Column("source_path", "스키마.테이블", "text"),
            Column("item_type", "종류", "text"),
            Column("size_bytes", "크기", "bytes"),
        ]

    def summarize(self, config: BaseModel) -> ConnectionInfo:
        assert isinstance(config, PostgresConfig)
        return ConnectionInfo(
            primary=f"{config.host}:{config.port}",
            secondary=f"Database: {config.database}",
        )

    async def probe(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str | None = None,
        timeout_seconds: int = 10,
    ) -> ProbeResult:
        """asyncpg 는 async 라 to_thread 가 필요 없다 — 이벤트 루프를 안 막는다.

        `timeout_seconds` 에 기본값을 두는 이유는 `base.py` 와 같다 — 드라이버를
        테스트에서 «직접» 부를 때 매번 적지 않아도 되게. 서비스는 항상 명시적으로 넘긴다.
        """
        assert isinstance(config, PostgresConfig)
        target = path or config.db_schema

        try:
            conn = await asyncpg.connect(
                host=config.host,
                port=config.port,
                database=config.database,
                user=config.username,
                password=secret,
                # `None` 이 아니라 `"disable"` 인 이유 — asyncpg 의 기본은 「되면 쓴다」라서
                # is_ssl=False 인데도 조용히 SSL 로 붙을 수 있다. 그러면 설정이 또 거짓말이 된다.
                ssl="require" if config.is_ssl else "disable",
                timeout=timeout_seconds,
            )
        except (OSError, asyncpg.PostgresError) as exc:
            return ProbeResult(
                reachable=False,
                detail=f"{type(exc).__name__}: {exc}",
                path_checked=path is not None,
            )

        try:
            # 「붙는가」와 「이 스키마가 되는가」는 다른 질문이다.
            count = await conn.fetchval(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = $1",
                target,
            )
            if count == 0:
                exists = await conn.fetchval(
                    "SELECT 1 FROM information_schema.schemata WHERE schema_name = $1", target
                )
                if not exists:
                    return ProbeResult(
                        reachable=False,
                        detail=f"스키마를 찾지 못했다: {target}",
                        path_checked=path is not None,
                    )
        finally:
            await conn.close()

        return ProbeResult(
            reachable=True,
            detail=f"{target} 아래 {count}개 테이블을 읽었다",
            path_checked=path is not None,
        )

    def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        raise NotImplementedError("Task 12 에서 채운다")
```

- [ ] **Step 5: 레지스트리에 한 줄 더한다**

`drivers/registry.py`:

```python
from connector.drivers.postgres import PostgresDriver

REGISTRY: dict[str, Driver] = {
    driver.connection_type: driver for driver in (FtpDriver(), PostgresDriver())
}
```

- [ ] **Step 5b: 「자격증명은 config 에 없다」를 «드라이버 작성자의 규율»에서 «기계»로 옮긴다**

Task 9 리뷰가 정확히 짚었다 — `GET /connection-types` 는 `config_model.model_json_schema()`
를 **그대로 전달할 뿐**이고, 자격증명이 폼 스키마에 안 나오는 보장은 코드가 아니라
「아무도 `config_model` 에 `password` 를 안 적는다」는 규율에 걸려 있었다.
**두 번째 드라이버가 생기는 지금이 그것을 못 박을 자리다.**

`tests/architecture/test_rules.py` 파일 끝에 더한다:

```python
# ── 규칙 6 (둘째 층): 자격증명은 config_model 에도 «필드 자체가 없다» ────
def test_no_driver_config_model_declares_a_credential():
    """`GET /connection-types` 는 `config_model.model_json_schema()` 를 «그대로» 내보낸다.

    그래서 config_model 에 자격증명 필드가 하나 생기는 순간 그것이 폼 스키마로,
    응답으로, 브라우저로 나간다. 막는 코드는 어디에도 없다 — 지금까지 그것을
    지켜 온 것은 「아무도 안 적는다」는 규율뿐이었다. 규율은 잊히고 이 검사는 안 잊는다.

    자격증명은 `encrypted_secret` 컬럼에 따로 산다 (spec 8장).
    """
    from connector.drivers.registry import REGISTRY

    assert REGISTRY, "드라이버가 하나도 없다"

    forbidden = {
        "secret", "password", "passwd", "pwd",
        "token", "api_key", "apikey", "private_key", "credential",
    }
    for connection_type, driver in REGISTRY.items():
        leaked = set(driver.config_model.model_fields) & forbidden
        assert not leaked, (
            f"{connection_type}: 자격증명은 config 가 아니라 encrypted_secret 에 산다. "
            f"이 필드는 폼 스키마로 그대로 나간다: {sorted(leaked)}"
        )
```

**vacuous 가 아님을 «보이고» 보고서에 적는다** — `PostgresConfig` 에
`password: str = ""` 를 잠시 더하고 **이 테스트가 빨개지는지** 확인한 뒤 되돌린다.
실제 출력을 붙인다.

- [ ] **Step 6: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/unit/test_postgres_driver.py tests/integration/test_postgres_probe.py tests/integration/test_connection_types.py tests/architecture -v`
Expected: PASS — 전부 초록. **`test_connection_types.py` 가 새 유형에 대해서도 그냥 통과한다** — 그것이 레지스트리를 둔 값이다.

그리고 **Task 9 의 테스트들이 이제 «두 번» 돈다.** 드라이버가 하나였을 때 그것들은
한 바퀴짜리 루프라 「목록을 만드는 로직」을 사실상 검사하지 못했다. 두 번째 유형이
들어오는 지금부터 그 테스트들이 실제로 무언가를 증명하기 시작한다.

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: PostgreSQL 드라이버 — 선언과 probe

DB 커넥션이면 파일 목록이 아니라 테이블 목록이 나와야 한다. 목록 컬럼이
「테이블명 · 스키마.테이블 · 종류 · 크기」이고 «수정일을 아예 안 보여준다» —
DB 에는 테이블의 마지막 변경 시각이 없고, 그 열을 남기면 화면에 영원히
빈 칸이 하나 선다.

새 유형을 더하는 데 고친 곳은 registry 의 한 줄뿐이다. 마이그레이션도
프론트 수정도 없고, connection-types 테스트가 새 유형에 대해서도 그냥
통과한다 — 그것이 레지스트리를 둔 값이다.

asyncpg 는 async 라 to_thread 가 필요 없다. ftplib 을 감싼 것과 대비된다.

같이: 자격증명이 config_model 에 없다를 아키텍처 검사로 옮긴다. connection-types
는 config_model 의 JSON Schema 를 그대로 내보내므로, 거기 필드가 하나 생기면
폼 스키마로 브라우저까지 나간다. 지금까지 그것을 막은 것은 규율뿐이었다."
```

---

## Task 11: 스캔 시작과 조회 — `POST /scans` · `GET /scans/{id}` (실행 «전»까지)

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/repositories/scans.py`
- Create: `backend/ardp-connector-v2/src/connector/services/scans.py`
- Create: `backend/ardp-connector-v2/src/connector/api/scans.py`
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`ScanCreate` · `ScanOut`)
- Modify: `backend/ardp-connector-v2/src/connector/api/deps.py` · `app.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_create_scan.py`

**Interfaces:**
- Produces:
  - `ScanRepository(pool)` — `.insert(connection_id, source_path) -> Scan` · `.get(scan_id) -> Scan | None` · `.set_status(scan_id, status, *, error=None, started=False, finished=False) -> Scan | None` · `.bump_progress(scan_id, *, items, byte_total) -> None`
  - `ScanService(scan_repository, connection_service)` — `.start(connection_id, source_path) -> Scan` · `.get(scan_id) -> Scan`
  - `Driver.default_path(config) -> str` — **프로토콜에 메서드가 하나 는다.** `drivers/base.py` · `ftp.py` · `postgres.py` 셋 다 고친다
  - `connector.schemas.ScanCreate(connection_id, source_path)` · `ScanOut(scan_id, connection_id, source_path, status, item_count, total_bytes, error, started_at, finished_at, created_at)`

**참고 — 이 태스크는 «접수»까지다.** 실제로 훑는 것은 Task 12 다. 그래서 `POST /scans` 로 만든 스캔은 `queued` 에서 멈춘다.

- [ ] **Step 0: Task 10 재리뷰가 남긴 한 줄을 먼저 닫는다**

`drivers/postgres.py` 의 `probe()` 끝 `finally` 를 이렇게 바꾼다:

```python
        finally:
            # **여기서는 넓게 삼킨다.** 이 시점에 ProbeResult 는 이미 정해졌고,
            # 닫기가 실패했다는 사실은 부르는 쪽이 할 수 있는 것이 없다.
            # 좁게 잡으면 «안 덮이는 것»이 남는다 — `InterfaceError` 는
            # `OSError` 도 `PostgresError` 도 아니고, asyncpg 자신의 close() 는
            # `except (Exception, asyncio.CancelledError)` 로 감싸 두었다.
            # `CancelledError` 는 BaseException 이라 여기서도 그대로 지나간다 —
            # 취소를 정상 결과로 바꾸면 안 된다.
            with contextlib.suppress(Exception):
                await conn.close()
```

**왜 이 태스크에서 하나** — Task 11 이 어차피 `drivers/` 셋을 연다 (Step 3b).
한 줄 때문에 라운드를 따로 돌리지 않는다.

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_create_scan.py`:

```python
"""POST /scans — 접수하고 즉시 돌려준다 (spec 11장)."""

from __future__ import annotations

from collections.abc import Iterator

import asyncpg
import pytest
from fastapi.testclient import TestClient

from connector.api.app import create_app
from connector.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def client(settings: Settings, pool: asyncpg.Pool) -> Iterator[TestClient]:
    """`pool` 이 스키마를 만들어 두고, 앱은 자기 풀을 연다 (Task 5 의 주석 참고)."""
    app = create_app(settings)
    with TestClient(app) as started:
        yield started


@pytest.fixture()
def connection_id(client: TestClient, ftp_server: FtpFixture) -> str:
    created = client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": {
                "host": ftp_server.host,
                "port": ftp_server.port,
                "base_path": "/",
                "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    assert created.status_code == 201, created.text
    return created.json()["id"]


def test_starting_a_scan_returns_202_immediately(client: TestClient, connection_id: str):
    """동기로 처리하면 파일이 많은 원천에서 프록시 타임아웃으로 끊기고,
    화면은 스캔이 «실패»한 것으로 읽는다 — 실제로는 돌고 있는데.
    """
    response = client.post(
        "/scans", json={"connection_id": connection_id, "source_path": "/"}
    )

    assert response.status_code == 202
    assert response.json()["status"] in {"queued", "running", "done"}
    assert response.json()["scan_id"]


def test_omitting_the_path_uses_the_connection_default(client: TestClient, connection_id: str):
    """커넥션의 「기본 경로」는 스캔이 경로를 안 줄 때 쓰는 값이다 (spec 2장)."""
    response = client.post("/scans", json={"connection_id": connection_id})

    assert response.status_code == 202
    assert response.json()["source_path"] == "/"


def test_scanning_an_unknown_connection_is_a_404(client: TestClient):
    response = client.post(
        "/scans", json={"connection_id": "0192f0a0-0000-7000-8000-000000000000"}
    )

    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_a_connection_in_error_is_still_scannable(
    client: TestClient, ftp_server: FtpFixture
):
    """**상태는 경고이지 차단이 아니다.**

    목업이 「연결 상태에 오류가 있습니다. 계속 선택하시겠습니까?」로 묻고
    「선택」을 열어 두었다.
    """
    broken = client.post(
        "/connections",
        json={
            "name": "백업 NAS",
            "connection_type": "ftp",
            "config": {
                "host": ftp_server.host, "port": 1, "base_path": "/", "username": "u",
            },
            "secret": "x",
        },
    ).json()
    client.post(f"/connections/{broken['id']}:test")
    assert client.get(f"/connections/{broken['id']}").json()["status"] == "error"

    response = client.post("/scans", json={"connection_id": broken["id"]})

    assert response.status_code == 202


def test_getting_a_scan_shows_the_progress_fields_the_screen_polls(
    client: TestClient, connection_id: str
):
    started = client.post("/scans", json={"connection_id": connection_id}).json()

    found = client.get(f"/scans/{started['scan_id']}")

    assert found.status_code == 200
    body = found.json()
    assert body["scan_id"] == started["scan_id"]
    assert body["item_count"] >= 0
    assert body["total_bytes"] >= 0
    assert "error" in body


def test_a_missing_scan_is_a_404(client: TestClient):
    assert client.get("/scans/0192f0a0-0000-7000-8000-000000000000").status_code == 404


def test_deleting_a_connection_takes_its_scans(
    client: TestClient, connection_id: str, pool: asyncpg.Pool
):
    """ON DELETE CASCADE — 안 그러면 「어느 원천의 것인지 모르는 목록」이 쌓인다."""
    started = client.post("/scans", json={"connection_id": connection_id}).json()

    client.delete(f"/connections/{connection_id}")

    assert client.get(f"/scans/{started['scan_id']}").status_code == 404
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_create_scan.py -v`
Expected: FAIL — 404

- [ ] **Step 3: `repositories/scans.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/repositories/scans.py`:

```python
"""스캔의 SQL. 값은 언제나 $n 이다."""

from __future__ import annotations

from uuid import UUID

import asyncpg

from connector.domain import Scan
from connector.enums import ScanStatus
from connector.ids import new_id

_INSERT = """
INSERT INTO connector.scans (id, connection_id, source_path, status)
VALUES ($1, $2, $3, $4)
RETURNING *
"""

_GET = "SELECT * FROM connector.scans WHERE id = $1"

_SET_STATUS = """
UPDATE connector.scans
SET status = $2,
    error = $3,
    started_at  = CASE WHEN $4 THEN now() ELSE started_at  END,
    finished_at = CASE WHEN $5 THEN now() ELSE finished_at END,
    updated_at = now()
WHERE id = $1
RETURNING *
"""

#: 배치마다 «더한다». 덮어쓰면 동시에 도는 다른 배치의 결과를 지운다.
_BUMP = """
UPDATE connector.scans
SET item_count = item_count + $2, total_bytes = total_bytes + $3, updated_at = now()
WHERE id = $1
"""


def _scan_of(row: asyncpg.Record) -> Scan:
    return Scan(
        id=row["id"],
        connection_id=row["connection_id"],
        source_path=row["source_path"],
        status=ScanStatus(row["status"]),
        item_count=row["item_count"],
        total_bytes=row["total_bytes"],
        error=row["error"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
        created_at=row["created_at"],
    )


class ScanRepository:
    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def insert(self, *, connection_id: UUID, source_path: str) -> Scan:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                _INSERT, new_id(), connection_id, source_path, str(ScanStatus.QUEUED)
            )
        assert row is not None
        return _scan_of(row)

    async def get(self, scan_id: UUID) -> Scan | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_GET, scan_id)
        return _scan_of(row) if row else None

    async def set_status(
        self,
        scan_id: UUID,
        status: ScanStatus,
        *,
        error: str | None = None,
        started: bool = False,
        finished: bool = False,
    ) -> Scan | None:
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                _SET_STATUS, scan_id, str(status), error, started, finished
            )
        return _scan_of(row) if row else None

    async def bump_progress(self, scan_id: UUID, *, items: int, byte_total: int) -> None:
        async with self._pool.acquire() as conn:
            await conn.execute(_BUMP, scan_id, items, byte_total)
```

- [ ] **Step 3b: 「기본 경로」를 «드라이버»가 선언하게 한다**

> **서비스가 드라이버의 필드 이름을 알면 그것은 유형별 분기다 — 모양만 다르다.**
> `getattr(config, "base_path") or getattr(config, "db_schema")` 같은 목록은
> `if connection_type == …` 과 «같은 결합»이고, 아키텍처 검사는 앞엣것만 잡는다.
> 유형이 아홉이 되면 그 목록이 아홉 줄이 되고, 새 유형을 더할 때 고칠 곳이
> **레지스트리 한 줄」이라는 약속이 그 순간 거짓이 된다.**

`drivers/base.py` 의 `Driver` 프로토콜에 — `summarize` 바로 아래에 넣는다:

```python
    def default_path(self, config: BaseModel) -> str:
        """경로를 «안 줬을 때» 어디부터 보나.

        커넥션은 경로를 소유하지 않는다 (spec 2장). 이것은 「기본값」이지
        「그 커넥션의 경로」가 아니다 — Job 의 Source 추가는 경로를 따로 고른다.

        **유형마다 이름이 다르므로 드라이버가 «말한다».** 서비스가
        `getattr(config, "base_path")` 를 아는 순간 유형별 분기가 거기 생긴다.
        """
        ...
```

`drivers/ftp.py` 의 `FtpDriver` 에 (`summarize` 아래):

```python
    def default_path(self, config: BaseModel) -> str:
        assert isinstance(config, FtpConfig)
        return config.base_path
```

`drivers/postgres.py` 의 `PostgresDriver` 에 (`summarize` 아래):

```python
    def default_path(self, config: BaseModel) -> str:
        assert isinstance(config, PostgresConfig)
        return config.db_schema
```

**확인** — `Driver` 는 `@runtime_checkable` 이고 레지스트리 적합성 테스트가 이름의
존재를 본다. 셋 중 하나라도 빠뜨리면 그 테스트가 빨개진다.

- [ ] **Step 4: `services/scans.py` 의 접수 부분을 쓴다**

`backend/ardp-connector-v2/src/connector/services/scans.py`:

```python
"""스캔 유즈케이스. 실제로 훑는 것은 Task 12 에서 더한다."""

from __future__ import annotations

from uuid import UUID

from connector.domain import Scan
from connector.drivers.registry import get_driver
from connector.errors import NotFound
from connector.repositories.scans import ScanRepository
from connector.services.connections import ConnectionService


class ScanService:
    def __init__(
        self, repository: ScanRepository, connections: ConnectionService
    ) -> None:
        self._repository = repository
        self._connections = connections

    async def start(self, *, connection_id: UUID, source_path: str | None) -> Scan:
        """접수만 한다. **커넥션 상태가 error 여도 거절하지 않는다** —
        상태는 경고이지 차단이 아니다 (spec 11장).
        """
        connection = await self._connections.get(connection_id)

        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)
        # **어디부터 보나는 드라이버가 말한다.** 서비스가 base_path 라는 «이름»을
        # 아는 순간 유형별 분기가 여기 생긴다 (Step 3b).
        resolved = source_path or driver.default_path(config)

        return await self._repository.insert(
            connection_id=connection_id, source_path=resolved
        )

    async def get(self, scan_id: UUID) -> Scan:
        scan = await self._repository.get(scan_id)
        if scan is None:
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")
        return scan
```

- [ ] **Step 5: 스키마와 라우터를 쓴다**

`schemas.py` 에:

```python
class ScanCreate(BaseModel):
    connection_id: UUID
    #: 안 주면 커넥션의 기본 경로를 쓴다
    source_path: str | None = None


class ScanOut(BaseModel):
    """**`scan_id` 는 이 파일 규칙(필드=컬럼)의 «의도된» 예외다.**

    컬럼 이름은 `id` 다. 그런데 스캔은 응답에서 늘 다른 id 와 «같이» 다닌다 —
    `connection_id`, 재실행이면 `previous_scan_id`. 거기서 맨 `id` 는 무엇의
    id 인지 안 말한다. 계약(설계 11장)이 `scan_id` 로 적혀 있고 화면이 그걸 읽는다.
    """

    scan_id: UUID
    connection_id: UUID
    source_path: str
    status: str
    item_count: int
    total_bytes: int
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime

    @classmethod
    def of(cls, scan: Scan) -> ScanOut:
        return cls(
            scan_id=scan.id,
            connection_id=scan.connection_id,
            source_path=scan.source_path,
            status=str(scan.status),
            item_count=scan.item_count,
            total_bytes=scan.total_bytes,
            error=scan.error,
            started_at=scan.started_at,
            finished_at=scan.finished_at,
            created_at=scan.created_at,
        )
```

(`from connector.domain import Connection, Scan` 로 import 를 넓힌다)

`backend/ardp-connector-v2/src/connector/api/scans.py`:

```python
"""스캔 API."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, status

from connector.api.deps import get_scan_service
from connector.schemas import ScanCreate, ScanOut
from connector.services.scans import ScanService

router = APIRouter(prefix="/scans", tags=["scans"])


@router.post("", status_code=status.HTTP_202_ACCEPTED, response_model=ScanOut)
async def start_scan(
    payload: ScanCreate,
    service: ScanService = Depends(get_scan_service),
) -> ScanOut:
    """**접수하고 즉시 돌려준다.** 훑기는 뒤에서 돈다 (Task 12)."""
    scan = await service.start(
        connection_id=payload.connection_id, source_path=payload.source_path
    )
    return ScanOut.of(scan)


@router.get("/{scan_id}", response_model=ScanOut)
async def get_scan(
    scan_id: UUID,
    service: ScanService = Depends(get_scan_service),
) -> ScanOut:
    """화면의 「파일을 스캔하고 있습니다」가 이것을 폴링한다."""
    return ScanOut.of(await service.get(scan_id))
```

`api/deps.py` 에:

```python
def get_scan_service(request: Request) -> ScanService:
    return ScanService(
        ScanRepository(request.app.state.pool),
        get_connection_service(request),
    )
```

(`from connector.repositories.scans import ScanRepository` · `from connector.services.scans import ScanService` 를 더한다)

`api/app.py` 에 라우터를 등록한다:

```python
from connector.api import connection_types, connections, health, problem, scans
...
    app.include_router(scans.router)
```

- [ ] **Step 6: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_create_scan.py -v`
Expected: PASS — 7 passed

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 스캔 접수와 조회 — POST /scans · GET /scans/{id}

접수하고 202 로 즉시 돌려준다. 동기로 처리하면 파일이 많은 원천에서 요청이
프록시 타임아웃으로 끊기고, 화면은 스캔이 실패한 것으로 읽는다 — 실제로는
돌고 있는데.

커넥션 상태가 error 여도 스캔을 거절하지 않는다. 목업이 「연결 상태에 오류가
있습니다. 계속 선택하시겠습니까?」로 묻고 「선택」을 열어 두었다 — 상태는
경고이지 차단이 아니다.

기본 경로를 찾을 때 서비스에 if connection_type == ... 을 두지 않는다.
드라이버의 config 에서 찾는다.

진행 수치는 배치마다 «더한다». 덮어쓰면 동시에 도는 다른 배치의 결과를 지운다."
```

---

## Task 12: `walk()` 구현 — FTP 와 PostgreSQL 이 «목록만» 만든다

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/drivers/ftp.py` (`walk` 구현)
- Modify: `backend/ardp-connector-v2/src/connector/drivers/postgres.py` (`walk` 구현)
- Test: `backend/ardp-connector-v2/tests/integration/test_walk.py`

**Interfaces:**
- Produces:
  - `FtpDriver.walk(config, secret, *, path, max_depth) -> AsyncIterator[ScannedItem]` — 재귀. `source_path` 는 **절대 경로**, `item_type` 은 소문자 확장자
  - `PostgresDriver.walk(config, secret, *, path, max_depth, timeout_seconds) -> AsyncIterator[ScannedItem]` — `source_path` 는 `schema.table`, `item_type` 은 `table`·`view`, `modified_at` 은 **항상 None**
  - `connector.errors.ScanTargetUnreadable` — 지목한 경로 자체를 못 읽었을 때
  - **설정 이름이 바뀐다**: `probe_timeout_seconds` → `source_timeout_seconds`

- [ ] **Step 0a: 설정 이름을 넓힌다 — `probe` 만의 것이 아니게 됐다**

`walk` 도 같은 타임아웃을 쓴다. 이름이 `probe_timeout_seconds` 로 남으면
**「walk 의 타임아웃은 어디서 오나」에 답할 때 probe 를 가리켜야 한다** —
그런 이름은 틀린 것보다 나쁘다. 읽는 사람이 「아, 다른 값이 있겠지」 하고 찾는다.

기계적 치환이다:

| 파일 | 무엇 |
|---|---|
| `src/connector/config.py` | 필드 이름 |
| `.env.example` | `CONNECTOR_PROBE_TIMEOUT_SECONDS` → `CONNECTOR_SOURCE_TIMEOUT_SECONDS` |
| `src/connector/api/deps.py` | `settings.…` 참조 |

`src/connector/services/connections.py` 의 **생성자 인자 이름은 그대로 둔다**
(`probe_timeout_seconds`) — 그 서비스가 하는 일이 probe 라서 거기서는 맞는 이름이다.
`deps.py` 가 `probe_timeout_seconds=settings.source_timeout_seconds` 로 넘긴다.

**`test_no_setting_is_declared_and_then_ignored` 가 이 작업의 검사다** —
한 곳이라도 안 고치면 「선언됐는데 아무도 안 읽는 설정」이 되어 빨개진다.

- [ ] **Step 0b: 「지목한 곳을 못 읽었다」를 위한 예외를 만든다**

`src/connector/errors.py` 에 더한다:

```python
class ScanTargetUnreadable(ConnectorError):
    """**고객이 지목한 경로 자체를 못 읽었다.**

    아래 하위 폴더 하나를 못 읽는 것과 다른 사건이다. 지목한 곳을 못 읽고
    빈 목록을 「0개였다」로 돌려주면, 경로 오타나 권한 누락이 화면에
    「그 폴더는 비었습니다」로 보인다 — 가장 나쁜 종류의 조용한 실패다.
    """

    code = "scan_target_unreadable"
    status = 422
```

`api/problem.py` 의 `_TITLES` 에 한 줄:

```python
    "scan_target_unreadable": "Scan target unreadable",
```

`drivers/ftp.py` 가 이것을 import 한다 — **드라이버가 `connector.errors` 를 쓰는 것은
막혀 있지 않다.** 막힌 것은 `connector.db` · `connector.repositories` 다
(그 검사의 요점은 「드라이버가 «우리 저장소»를 모른다」이지 「아무것도 모른다」가 아니다).

- [ ] **Step 1: 실패하는 walk 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_walk.py`:

```python
"""walk 는 «목록만» 만든다 — 바이트를 읽지 않는다 (spec 9장 d)."""

from __future__ import annotations

from urllib.parse import urlparse

import pytest

from connector.drivers.ftp import FtpConfig, FtpDriver
from connector.drivers.postgres import PostgresConfig, PostgresDriver
from connector.errors import ScanTargetUnreadable
from tests.integration.conftest import FtpFixture


async def collect(iterator):
    return [item async for item in iterator]


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    (root / "customer_2026_07.csv").write_bytes(b"a" * 100)
    (root / "archive_2025.zip").write_bytes(b"b" * 50)
    nested = root / "daily"
    nested.mkdir()
    (nested / "상담이력.json").write_bytes(b"c" * 10)
    return ftp_server


@pytest.fixture()
def ftp_config(tree: FtpFixture) -> tuple[FtpConfig, str]:
    return (
        FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user),
        tree.password,
    )


async def test_walk_finds_files_in_subdirectories(ftp_config):
    config, password = ftp_config

    items = await collect(FtpDriver().walk(config, password, path="/", max_depth=20))

    assert {item.name for item in items} == {
        "customer_2026_07.csv", "archive_2025.zip", "상담이력.json",
    }


async def test_source_path_is_absolute_and_unique(ftp_config):
    """source_path 가 스캔 안에서 유일해야 재스캔 때 선택을 살릴 수 있다."""
    config, password = ftp_config

    items = await collect(FtpDriver().walk(config, password, path="/", max_depth=20))
    paths = [item.source_path for item in items]

    assert len(paths) == len(set(paths))
    assert "/daily/상담이력.json" in paths


async def test_item_type_is_the_lowercase_extension(ftp_config):
    """소문자로 저장한다 — 필터가 'CSV' 인지 'csv' 인지 매번 확인하지 않게."""
    config, password = ftp_config

    items = {i.name: i for i in await collect(FtpDriver().walk(config, password, path="/", max_depth=20))}

    assert items["customer_2026_07.csv"].item_type == "csv"
    assert items["상담이력.json"].item_type == "json"


async def test_archives_are_marked_not_dropped(ftp_config):
    """**스캔은 압축 파일도 다 담고 표시만 해 둔다** (spec 7장).

    스캔 옵션으로 만들면 토글 한 번에 237개를 다시 훑어야 한다.
    """
    config, password = ftp_config

    items = {i.name: i for i in await collect(FtpDriver().walk(config, password, path="/", max_depth=20))}

    assert items["archive_2025.zip"].is_archive is True
    assert items["customer_2026_07.csv"].is_archive is False


async def test_sizes_are_real_not_guessed(ftp_config):
    config, password = ftp_config

    items = {i.name: i for i in await collect(FtpDriver().walk(config, password, path="/", max_depth=20))}

    assert items["customer_2026_07.csv"].size_bytes == 100


async def test_max_depth_stops_the_recursion(tree: FtpFixture):
    """고객이 「/」를 넣으면 스캔이 끝나지 않는다 — 상한이 그것을 막는다."""
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)

    items = await collect(FtpDriver().walk(config, tree.password, path="/", max_depth=1))

    assert "상담이력.json" not in {item.name for item in items}


async def test_an_unreadable_target_fails_instead_of_looking_empty(tree: FtpFixture):
    """**지목한 곳을 못 읽으면 실패다.**

    빈 목록을 「0개였다」로 돌려주면 경로 오타나 권한 누락이 화면에
    「그 폴더는 비었습니다」로 보인다 — 고객은 그것을 신고하지 않는다.
    """
    config = FtpConfig(host=tree.host, port=tree.port, base_path="/", username=tree.user)

    with pytest.raises(ScanTargetUnreadable):
        await collect(
            FtpDriver().walk(config, tree.password, path="/없는경로", max_depth=20)
        )


async def test_postgres_walk_lists_tables_not_files(postgres_dsn: str):
    parsed = urlparse(postgres_dsn)
    config = PostgresConfig(
        host=parsed.hostname or "",
        port=parsed.port or 5432,
        database=(parsed.path or "").lstrip("/"),
        username=parsed.username or "",
        is_ssl=False,
    )

    items = await collect(
        PostgresDriver().walk(config, parsed.password, path="connector", max_depth=1)
    )
    by_path = {item.source_path: item for item in items}

    assert "connector.connections" in by_path
    assert by_path["connector.connections"].name == "connections"
    assert by_path["connector.connections"].item_type == "table"


async def test_postgres_leaves_modified_at_empty(postgres_dsn: str):
    """**모르는 것을 오늘로 채우지 않는다.** DB 에는 테이블의 마지막 변경 시각이 없다."""
    parsed = urlparse(postgres_dsn)
    config = PostgresConfig(
        host=parsed.hostname or "",
        port=parsed.port or 5432,
        database=(parsed.path or "").lstrip("/"),
        username=parsed.username or "",
        is_ssl=False,
    )

    items = await collect(
        PostgresDriver().walk(config, parsed.password, path="connector", max_depth=1)
    )

    assert items
    assert all(item.modified_at is None for item in items)
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_walk.py -v`
Expected: FAIL — `NotImplementedError: Task 12 에서 채운다`

- [ ] **Step 3: `FtpDriver.walk` 를 구현한다**

`drivers/ftp.py` 의 `walk` 를 바꾼다:

```python
    async def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """제너레이터다 — 목록을 통째로 모으지 않는다.

        리스트로 돌려주면 20만 개짜리 원천에서 커넥터가 그 목록 때문에 죽는다.
        ftplib 이 blocking 이라 «디렉터리 한 개씩» to_thread 로 감싼다.
        """
        assert isinstance(config, FtpConfig)

        def connect() -> ftplib.FTP:
            ftp = ftplib.FTP()  # noqa: S321 — 고객이 지정한 원천이다
            ftp.connect(config.host, config.port, timeout=timeout_seconds)
            ftp.login(config.username, secret or "")
            ftp.set_pasv(config.is_passive)
            return ftp

        ftp = await asyncio.to_thread(connect)
        try:
            pending: list[tuple[str, int]] = [(path, 0)]
            while pending:
                current, depth = pending.pop()
                entries = await asyncio.to_thread(
                    _list_dir, ftp, current, is_root=(depth == 0)
                )

                for name, facts in entries:
                    child = f"{current.rstrip('/')}/{name}"
                    if facts.get("type") == "dir":
                        # 상한이 없으면 「/」 하나가 커넥터를 붙잡는다.
                        if depth + 1 <= max_depth:
                            pending.append((child, depth + 1))
                        continue
                    if facts.get("type") != "file":
                        # 심볼릭 링크를 «따라가지 않는다» — NAS 에는 상위를 가리키는
                        # 링크가 흔하고, 따라가면 중복되거나 순환에 빠진다.
                        continue
                    yield _item_of(child, name, facts)
        finally:
            await asyncio.to_thread(_close_quietly, ftp)
```

같은 파일 아래쪽에 헬퍼를 더한다:

```python
def _list_dir(
    ftp: ftplib.FTP, path: str, *, is_root: bool
) -> list[tuple[str, dict[str, str]]]:
    """MLSD 는 유형·크기·수정일을 «구조화해서» 준다. LIST 파싱은 서버마다 다르다.

    **뿌리와 그 아래는 다른 사건이다.**

    | | 왜 |
    |---|---|
    | 뿌리를 못 읽는다 | **실패다.** 고객이 「여기를 훑어라」고 지목한 곳이다. 빈 목록을 「0개였다」로 돌려주면 «가장 나쁜 종류의 조용한 실패»가 된다 — 경로 오타나 권한 누락이 「그 폴더는 비었습니다」로 보인다 |
    | 아래 한 칸을 못 읽는다 | 건너뛴다. NAS 에서 하위 폴더 권한 누락은 흔하고, 그것 하나로 20만 개짜리 스캔을 죽이는 것은 과하다 |

    **아래를 건너뛰는 것을 「완료」로 보고하는 문제는 아직 안 풀렸다** —
    설계 §18 의 미정 항목이다. 여기서 조용히 정하지 않는다.
    """
    try:
        return [(name, facts) for name, facts in ftp.mlsd(path) if name not in (".", "..")]
    except ftplib.all_errors as exc:  # type: ignore[misc]
        if is_root:
            raise ScanTargetUnreadable(f"{path} 를 읽지 못했다: {exc}") from exc
        return []


def _item_of(source_path: str, name: str, facts: dict[str, str]) -> ScannedItem:
    suffix = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    return ScannedItem(
        source_path=source_path,
        name=name,
        item_type=suffix,
        size_bytes=int(facts["size"]) if facts.get("size") else None,
        modified_at=_modified_at(facts.get("modify")),
        is_archive=suffix in ARCHIVE_SUFFIXES,
    )


def _modified_at(raw: str | None) -> datetime | None:
    """MLSD 의 modify 는 YYYYMMDDHHMMSS(UTC)다. 못 읽으면 **None 으로 둔다** —
    오늘로 채우면 「모른다」가 「방금 바뀌었다」가 된다.
    """
    if not raw:
        return None
    try:
        return datetime.strptime(raw[:14], "%Y%m%d%H%M%S").replace(tzinfo=UTC)
    except ValueError:
        return None


def _close_quietly(ftp: ftplib.FTP) -> None:
    try:
        ftp.quit()
    except ftplib.all_errors:  # type: ignore[misc]
        ftp.close()
```

파일 위쪽 import 에 `from datetime import UTC, datetime` 을 더한다.

- [ ] **Step 4: `PostgresDriver.walk` 를 구현한다**

`drivers/postgres.py` 의 `walk` 를 바꾼다:

```python
    async def walk(
        self,
        config: BaseModel,
        secret: str | None,
        *,
        path: str,
        max_depth: int,
        timeout_seconds: int = 10,
    ) -> AsyncIterator[ScannedItem]:
        """**「파일」이 아니라 테이블이다.**

        source_path 는 schema.table 이고 스캔 안에서 유일하다.
        modified_at 은 **언제나 None** 이다 — DB 에는 그런 것이 없다.
        max_depth 는 여기서 뜻이 없다 — 스키마 아래가 평평하다.
        """
        assert isinstance(config, PostgresConfig)
        target = path or config.db_schema

        conn = await asyncpg.connect(
            host=config.host,
            port=config.port,
            database=config.database,
            user=config.username,
            password=secret,
            # probe 와 같다 — `None` 은 「되면 쓴다」라서 is_ssl=False 인데도
            # 조용히 SSL 로 붙을 수 있다.
            ssl="require" if config.is_ssl else "disable",
            timeout=timeout_seconds,
        )
        try:
            rows = await conn.fetch(_LIST_TABLES, target)
        finally:
            await conn.close()

        for row in rows:
            yield ScannedItem(
                source_path=f"{row['table_schema']}.{row['table_name']}",
                name=row["table_name"],
                item_type="view" if row["table_type"] == "VIEW" else "table",
                size_bytes=row["size_bytes"],
                # 모르는 것을 오늘로 채우지 않는다.
                modified_at=None,
                is_archive=False,
            )
```

파일 위쪽에 SQL 상수를 더한다:

```python
#: 크기는 pg_total_relation_size 다. 뷰는 크기가 없어 NULL 이 온다 — 0 으로 안 채운다.
_LIST_TABLES = """
SELECT t.table_schema,
       t.table_name,
       t.table_type,
       CASE WHEN t.table_type = 'BASE TABLE'
            THEN pg_total_relation_size(format('%I.%I', t.table_schema, t.table_name)::regclass)
       END AS size_bytes
FROM information_schema.tables t
WHERE t.table_schema = $1
ORDER BY t.table_name
"""
```

- [ ] **Step 5: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_walk.py -v`
Expected: PASS — 8 passed

- [ ] **Step 6: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: walk 구현 — 목록만 만든다, 바이트를 읽지 않는다

제너레이터다. 리스트로 돌려주면 20만 개짜리 원천에서 커넥터가 그 목록 때문에
죽는다.

FTP 는 MLSD 를 쓴다 — 유형·크기·수정일을 구조화해서 주므로 LIST 파싱이
서버마다 다른 문제를 피한다. 심볼릭 링크를 따라가지 않는다: NAS 에는 상위를
가리키는 링크가 흔하고 따라가면 중복되거나 순환에 빠진다. 디렉터리 하나를
못 읽는다고 스캔 전체를 멈추지 않는다.

수정일을 못 읽으면 None 으로 둔다. 오늘로 채우면 「모른다」가 「방금 바뀌었다」가
된다. PostgreSQL 은 아예 언제나 None 이다 — DB 에 그런 것이 없다.

압축 파일은 «담고 표시만» 한다. 스캔 옵션으로 만들면 토글 한 번에 237개를
다시 훑어야 한다."
```

---

## Task 13: 스캔이 실제로 돈다 — 배치 적재 · 동시 실행 제한 · 상한

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/repositories/scans.py` (`.insert_items()` · `.selected_paths()`)
- Modify: `backend/ardp-connector-v2/src/connector/services/scans.py` (`ScanRunner`)
- Modify: `backend/ardp-connector-v2/src/connector/api/app.py` (`app.state.runner`)
- Modify: `backend/ardp-connector-v2/src/connector/api/deps.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_run_scan.py`

**Interfaces:**
- Produces:
  - `ScanRepository.insert_items(scan_id, items: list[ScannedItem], *, selected_paths: set[str]) -> tuple[int, int]` — (넣은 개수, 바이트 합)
  - `ScanRepository.selected_paths(scan_id) -> set[str]`
  - `connector.services.scans.ScanRunner(pool, settings)` — `.launch(scan, connection, secret) -> None` · `.wait_idle() -> None`(테스트용)
  - `ScanService.start()` 가 `runner.launch(...)` 를 부른다

> **이 태스크가 마지막 네 설정을 배선한다.** `max_concurrent_scans` ·
> `scan_batch_size` · `scan_flush_seconds` · `scan_max_items` — 넷 다 여기서 처음 읽힌다.
> 그러면 `tests/architecture/test_rules.py` 의 `PENDING_SETTINGS` 가 **비어야 한다**
> (`scan_max_depth` 는 Task 12 가 이미 지웠다). 그 검사는 `==` 로 비교하므로
> **목록을 안 비우면 빨개진다 — 그것이 이 검사를 그렇게 만든 이유다.**
> 마지막에 `PENDING_SETTINGS = {}` 로 만들고, 그 위 주석도 「이제 비어 있다」로 고친다.

- [ ] **Step 1: 실패하는 실행 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_run_scan.py`:

```python
"""스캔이 실제로 돌아 항목이 쌓인다 (spec 12장)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from connector.api.app import create_app
from connector.config import Settings
from tests.integration.conftest import FtpFixture

#: 백그라운드 태스크를 기다려야 하므로 **비동기 클라이언트**를 쓴다.
#: TestClient 는 자기 이벤트 루프를 따로 돌려서 runner 의 태스크를 못 기다린다.


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    (root / "customer_2026_07.csv").write_bytes(b"a" * 100)
    (root / "archive_2025.zip").write_bytes(b"b" * 50)
    return ftp_server


@pytest_asyncio.fixture()
async def app(settings: Settings, pool: asyncpg.Pool, tree: FtpFixture) -> AsyncIterator[FastAPI]:
    built = create_app(settings)
    built.state.pool = pool
    async with built.router.lifespan_context(built):
        yield built


@pytest_asyncio.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as opened:
        yield opened


async def make_connection(client: AsyncClient, tree: FtpFixture, **over) -> str:
    payload = {
        "name": "고객상담 NAS",
        "connection_type": "ftp",
        "config": {
            "host": tree.host, "port": tree.port, "base_path": "/", "username": tree.user,
        },
        "secret": tree.password,
    }
    payload.update(over)
    created = await client.post("/connections", json=payload)
    assert created.status_code == 201, created.text
    return created.json()["id"]


async def run_scan(client: AsyncClient, app: FastAPI, connection_id: str) -> dict:
    started = (await client.post("/scans", json={"connection_id": connection_id})).json()
    await app.state.runner.wait_idle()
    return (await client.get(f"/scans/{started['scan_id']}")).json()


async def test_a_scan_finishes_and_counts_what_it_saw(
    client: AsyncClient, app: FastAPI, tree: FtpFixture
):
    connection_id = await make_connection(client, tree)

    scan = await run_scan(client, app, connection_id)

    assert scan["status"] == "done"
    assert scan["item_count"] == 2
    assert scan["total_bytes"] == 150
    assert scan["finished_at"] is not None


async def test_a_broken_source_fails_and_says_why(
    client: AsyncClient, app: FastAPI, tree: FtpFixture
):
    """**failed 는 「원천이 문제」다** — 접속 정보를 고쳐야 한다 (spec 7장)."""
    connection_id = await make_connection(
        client,
        tree,
        name="백업 NAS",
        config={"host": tree.host, "port": 1, "base_path": "/", "username": "u"},
        secret="x",
    )

    scan = await run_scan(client, app, connection_id)

    assert scan["status"] == "failed"
    assert scan["error"]


async def test_progress_is_added_not_overwritten(
    client: AsyncClient, app: FastAPI, tree: FtpFixture
):
    """배치마다 «더한다». 덮어쓰면 동시에 도는 배치의 결과를 지운다."""
    connection_id = await make_connection(client, tree)

    first = await run_scan(client, app, connection_id)
    second = await run_scan(client, app, connection_id)

    assert first["item_count"] == second["item_count"] == 2


async def test_the_item_cap_stops_the_scan_loudly(
    settings: Settings, pool: asyncpg.Pool, tree: FtpFixture
):
    """**조용히 잘라서 「2개」라고 말하면 그것은 거짓말이다** (spec 5장)."""
    tight_app = create_app(settings.model_copy(update={"scan_max_items": 1}))
    tight_app.state.pool = pool

    async with tight_app.router.lifespan_context(tight_app):
        async with AsyncClient(
            transport=ASGITransport(app=tight_app), base_url="http://test"
        ) as client:
            connection_id = await make_connection(client, tree, name="가")

            scan = await run_scan(client, tight_app, connection_id)

            assert scan["status"] == "failed"
            assert "상한" in scan["error"]
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_run_scan.py -v`
Expected: FAIL — `AttributeError: 'State' object has no attribute 'runner'`

- [ ] **Step 3: 저장소에 항목 적재를 더한다**

> **Task 11 리뷰가 남긴 것을 여기서 닫는다.** `bump_progress` 는 자기 안에서
> `pool.acquire()` 를 해서 **바깥 트랜잭션에 합류할 수 없었다.** 설계 §12 는
> 「INSERT + `item_count`/`total_bytes` 갱신을 한 트랜잭션으로」를 요구한다.
> 갈라 놓으면 사이에서 죽었을 때 **화면은 237개인데 목록엔 200개**가 되고,
> 그 어긋남은 아무도 모른다.
>
> `insert_items` 가 «둘 다» 한 트랜잭션에서 한다. **그래서 `bump_progress` 는
> 부르는 사람이 없어진다 — 지운다.** 선언만 되고 아무도 안 쓰는 것을 남기지 않는다
> (죽은 설정을 지웠던 것과 같은 이유). `ScanRepository.bump_progress` 메서드와
> `_BUMP` 를 쓰던 자리를 정리하되 **`_BUMP` 상수 자체는 남긴다** —
> `insert_items` 가 그것을 쓴다.

`repositories/scans.py` 에 상수를 더한다:

```python
#: **`RETURNING` 이 「실제로 몇 개가 들어갔나」를 말한다.**
#: `ON CONFLICT DO NOTHING` 이 있으므로 넘긴 개수와 들어간 개수는 «다를 수 있다».
#: `len(items)` 로 세면 심링크 고리 같은 것이 같은 경로를 두 번 내보낼 때
#: `item_count` 가 실제 행 수보다 커진다 — 화면은 237개인데 목록엔 200개다.
#: `executemany` 는 행을 안 돌려주므로 `unnest` + `fetch` 로 쓴다.
_INSERT_ITEMS = """
INSERT INTO connector.scan_items
    (id, scan_id, source_path, name, item_type, size_bytes, modified_at,
     is_archive, is_selected)
SELECT * FROM unnest(
    $1::uuid[], $2::uuid[], $3::text[], $4::text[], $5::text[],
    $6::bigint[], $7::timestamptz[], $8::boolean[], $9::boolean[]
)
ON CONFLICT (scan_id, source_path) DO NOTHING
RETURNING size_bytes
"""

_SELECTED_PATHS = (
    "SELECT source_path FROM connector.scan_items WHERE scan_id = $1 AND is_selected"
)
```

메서드를 더한다:

```python
    async def insert_items(
        self,
        scan_id: UUID,
        items: Sequence[ScannedItem],
        *,
        selected_paths: set[str],
    ) -> tuple[int, int]:
        """한 배치를 한 트랜잭션으로. **선택은 source_path 로 이어받는다** —
        「스캔했더니 선택이 풀렸다」는 고객이 가장 먼저 신고하는 버그다.
        """
        if not items:
            return 0, 0

        async with self._pool.acquire() as conn, conn.transaction():
            inserted = await conn.fetch(
                _INSERT_ITEMS,
                [new_id() for _ in items],
                [scan_id] * len(items),
                [item.source_path for item in items],
                [item.name for item in items],
                [item.item_type for item in items],
                [item.size_bytes for item in items],
                [item.modified_at for item in items],
                [item.is_archive for item in items],
                [item.source_path in selected_paths for item in items],
            )
            added = len(inserted)
            byte_total = sum(row["size_bytes"] or 0 for row in inserted)
            # **같은 트랜잭션이어야 한다.** 여기서 갈라 놓고 사이에서 죽으면
            # item_count 가 실제 행 수와 어긋난 채로 남는다 — 그리고 그 어긋남은
            # 아무도 모른다. 「237개」라고 말하면 그것은 거짓말이다.
            await conn.execute(_BUMP, scan_id, added, byte_total)

        return added, byte_total

    async def selected_paths(self, scan_id: UUID) -> set[str]:
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(_SELECTED_PATHS, scan_id)
        return {row["source_path"] for row in rows}
```

import 를 더한다: `from collections.abc import Sequence` · `from connector.drivers.base import ScannedItem`

- [ ] **Step 4: `ScanRunner` 를 쓴다**

`services/scans.py` 에 더한다:

```python
class ScanRunner:
    """스캔을 «같은 프로세스»의 백그라운드 태스크로 돌린다.

    별도 워커도 큐도 두지 않는 이유 — 스캔은 바이트를 옮기지 않고 목록만
    만들므로 CPU 를 거의 안 쓰고, 대부분의 시간은 원천의 응답을 기다리는 I/O 다.
    """

    def __init__(self, pool: asyncpg.Pool, settings: Settings) -> None:
        self._pool = pool
        self._settings = settings
        # **`secret_box` 를 받지 않는다.** 복호화는 이미 `ScanService.start` 에서
        # 끝나고 러너는 «평문 비밀번호»를 인자로 받는다. 안 쓰는 것을 받아 두면
        # 읽는 사람이 「여기서 뭔가 복호화하나」를 찾게 된다.
        # Source 를 열 개 추가하면 열 개가 동시에 고객의 운영 FTP 를 두드린다.
        self._slots = asyncio.Semaphore(settings.max_concurrent_scans)
        self._tasks: set[asyncio.Task[None]] = set()

    def launch(self, scan: Scan, connection: Connection, secret: str | None) -> None:
        task = asyncio.create_task(self._run(scan, connection, secret))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def wait_idle(self) -> None:
        """테스트가 「다 돌 때까지」를 기다리는 자리. 운영 코드는 안 부른다."""
        while self._tasks:
            await asyncio.gather(*tuple(self._tasks), return_exceptions=True)

    async def _run(self, scan: Scan, connection: Connection, secret: str | None) -> None:
        repository = ScanRepository(self._pool)
        async with self._slots:
            await repository.set_status(scan.id, ScanStatus.RUNNING, started=True)
            try:
                await self._drain(repository, scan, connection, secret)
            except _ScanCancelled:
                return  # 상태는 취소한 쪽이 이미 써 두었다
            except Exception as exc:  # noqa: BLE001 — 무엇이든 「스캔 실패」로 기록한다
                await repository.set_status(
                    scan.id,
                    ScanStatus.FAILED,
                    error=f"{type(exc).__name__}: {exc}",
                    finished=True,
                )
                return
            await repository.set_status(scan.id, ScanStatus.DONE, finished=True)

    async def _drain(
        self,
        repository: ScanRepository,
        scan: Scan,
        connection: Connection,
        secret: str | None,
    ) -> None:
        """**500개가 차거나 5초가 지나거나, 먼저 오는 쪽**으로 비운다 (spec 12장).

        개수 하나로만 정하면 작은 원천에서 진행률이 끝까지 0 이고 취소도 안 듣는다.
        시간 하나로만 정하면 큰 원천에서 5초 동안 쌓인 것이 메모리를 채운다.
        """
        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)
        kept = await repository.selected_paths(scan.id)

        buffer: list[ScannedItem] = []
        seen = 0
        last_flush = time.monotonic()

        async def flush() -> None:
            nonlocal buffer, last_flush
            if not buffer:
                return
            # 적재와 진행도 갱신이 «한 트랜잭션»이다 — insert_items 안에서 끝난다.
            await repository.insert_items(scan.id, buffer, selected_paths=kept)
            buffer = []
            last_flush = time.monotonic()
            # **취소 확인이 배치 «경계»에 있다.** 항목이 흐르는 동안은 반응이
            # 최대 flush_seconds 다. 다만 원천이 «멈춰» 있으면 — 느린 디렉터리
            # 하나에 걸려 있으면 — 다음 항목이 올 때까지 여기 못 온다.
            # 그때의 취소는 이 경로가 아니라 태스크 취소가 맡는다 (Task 14).
            # 「최대 5초」라고 «단정»하지 않는 이유다.
            current = await repository.get(scan.id)
            if current is not None and current.status is ScanStatus.CANCELLED:
                raise _ScanCancelled

        async for item in driver.walk(
            config,
            secret,
            path=scan.source_path,
            max_depth=self._settings.scan_max_depth,
            timeout_seconds=self._settings.source_timeout_seconds,
        ):
            seen += 1
            if seen > self._settings.scan_max_items:
                # 조용히 자르지 않는다 — 「237개」라고 말하면 그것은 거짓말이다.
                raise RuntimeError(
                    f"항목 상한을 넘었다 ({self._settings.scan_max_items}) — "
                    f"경로를 좁히거나 CONNECTOR_SCAN_MAX_ITEMS 를 올린다"
                )

            buffer.append(item)
            too_many = len(buffer) >= self._settings.scan_batch_size
            too_long = time.monotonic() - last_flush >= self._settings.scan_flush_seconds
            if too_many or too_long:
                await flush()

        await flush()


class _ScanCancelled(Exception):
    """협조적 취소. 배치 경계에서 루프가 스스로 멈춘다."""
```

파일 위쪽 import 를 더한다:

```python
import asyncio
import time

import asyncpg

from connector.config import Settings
from connector.crypto import SecretBox
from connector.domain import Connection, Scan
from connector.drivers.base import ScannedItem
from connector.enums import ScanStatus
```

- [ ] **Step 5: `ScanService.start` 가 러너를 부르게 한다**

`ScanService` 의 생성자와 `start` 를 바꾼다:

```python
    def __init__(
        self,
        repository: ScanRepository,
        connections: ConnectionService,
        runner: ScanRunner | None = None,
    ) -> None:
        self._repository = repository
        self._connections = connections
        self._runner = runner

    async def start(self, *, connection_id: UUID, source_path: str | None) -> Scan:
        connection = await self._connections.get(connection_id)

        driver = get_driver(connection.connection_type)
        config = driver.config_model.model_validate(connection.config)
        resolved = source_path or self._default_path(config)

        scan = await self._repository.insert(
            connection_id=connection_id, source_path=resolved
        )
        if self._runner is not None:
            secret = await self._connections.secret_of(connection_id)
            self._runner.launch(scan, connection, secret)
        return scan
```

`ConnectionService` 에 한 줄을 더한다:

```python
    async def secret_of(self, connection_id: UUID) -> str | None:
        """복호화한 값은 **드라이버를 부르는 그 순간에만** 산다."""
        return await self._repository.get_secret(connection_id)
```

- [ ] **Step 6: 앱에 러너를 꽂는다**

`api/app.py` 의 lifespan 안, 풀을 만든 «뒤»에:

```python
        app.state.runner = ScanRunner(app.state.pool, resolved)
```

(`from connector.services.scans import ScanRunner` 를 더한다)

`api/deps.py`:

```python
def get_scan_service(request: Request) -> ScanService:
    return ScanService(
        ScanRepository(request.app.state.pool),
        get_connection_service(request),
        runner=getattr(request.app.state, "runner", None),
    )
```

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_run_scan.py -v`
Expected: PASS — 4 passed

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 스캔이 실제로 돈다 — 배치 적재와 상한

같은 프로세스의 백그라운드 태스크로 돌린다. 별도 워커도 큐도 안 두는 이유는
스캔이 바이트를 옮기지 않고 목록만 만들어서다 — CPU 를 거의 안 쓰고 대부분
원천의 응답을 기다린다.

500개가 차거나 5초가 지나거나 먼저 오는 쪽으로 비운다. 개수 하나로만 정하면
작은 원천에서 진행률이 끝까지 0 이고 취소도 안 듣는다. 시간 하나로만 정하면
큰 원천에서 5초 치가 메모리를 채운다.

취소 확인이 배치 경계에 있다. 그래서 반응이 최대 flush_seconds 이고, 그것이
그 설정값의 실제 의미다.

항목 상한을 넘으면 failed 로 «끊고 이유를 남긴다». 조용히 잘라서 「237개」라고
말하면 그것은 거짓말이다.

세마포어로 동시 스캔을 제한한다. Source 를 열 개 추가하면 열 개가 동시에
고객의 운영 FTP 를 두드린다."
```

---

## Task 14: 취소와 재시작 복구 — `POST /scans/{id}:cancel` · `interrupted`

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/repositories/scans.py` (`.mark_orphans_interrupted()`)
- Modify: `backend/ardp-connector-v2/src/connector/services/scans.py` (`.cancel()`)
- Modify: `backend/ardp-connector-v2/src/connector/api/scans.py` (`:cancel`)
- Modify: `backend/ardp-connector-v2/src/connector/api/app.py` (기동 시 복구)
- Test: `backend/ardp-connector-v2/tests/integration/test_cancel_scan.py`

**Interfaces:**
- Produces:
  - `ScanRepository.mark_orphans_interrupted() -> int` — `queued`·`running` 을 `interrupted` 로. 기동 시 한 번
  - `ScanRepository.cancel(scan_id) -> Scan | None` — **조건부 UPDATE**. 조건이 안 맞으면 `None`
  - `ScanService.cancel(scan_id) -> Scan` — 이미 끝난 것은 그대로 돌려준다
  - `POST /scans/{scan_id}:cancel` → `200 ScanOut`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_cancel_scan.py`:

```python
"""취소는 «협조적»이고, 끊긴 스캔은 interrupted 다 (spec 12장)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from connector.api.app import create_app
from connector.config import Settings
from connector.enums import ScanStatus
from tests.integration.conftest import FtpFixture


@pytest_asyncio.fixture()
async def app(settings: Settings, pool: asyncpg.Pool) -> AsyncIterator[FastAPI]:
    built = create_app(settings)
    built.state.pool = pool
    async with built.router.lifespan_context(built):
        yield built


@pytest_asyncio.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as opened:
        yield opened


async def make_scan(client: AsyncClient, app: FastAPI, ftp_server: FtpFixture) -> str:
    created = await client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": {
                "host": ftp_server.host, "port": ftp_server.port,
                "base_path": "/", "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    started = await client.post("/scans", json={"connection_id": created.json()["id"]})
    await app.state.runner.wait_idle()
    return started.json()["scan_id"]


async def test_cancelling_a_finished_scan_leaves_it_alone(
    client: AsyncClient, app: FastAPI, ftp_server: FtpFixture
):
    """이미 끝난 것을 취소하면 «끝난 채로» 둔다 — done 을 cancelled 로 덮지 않는다."""
    scan_id = await make_scan(client, app, ftp_server)

    response = await client.post(f"/scans/{scan_id}:cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "done"


async def test_cancelling_a_queued_scan_marks_it_cancelled(
    client: AsyncClient, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """상태를 «쓰기만» 한다. 태스크를 강제 종료하면 절반 쓰인 배치가 남는다."""
    created = await client.post(
        "/connections",
        json={
            "name": "가",
            "connection_type": "ftp",
            "config": {
                "host": ftp_server.host, "port": ftp_server.port,
                "base_path": "/", "username": ftp_server.user,
            },
            "secret": ftp_server.password,
        },
    )
    # 러너를 안 태운 스캔을 직접 넣어 queued 로 붙잡아 둔다
    scan_id = await pool.fetchval(
        "INSERT INTO connector.scans (id, connection_id, source_path, status) "
        "VALUES (gen_random_uuid(), $1::uuid, '/', 'queued') RETURNING id",
        created.json()["id"],
    )

    response = await client.post(f"/scans/{scan_id}:cancel")

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


async def test_cancelling_a_missing_scan_is_a_404(client: AsyncClient):
    response = await client.post("/scans/0192f0a0-0000-7000-8000-000000000000:cancel")

    assert response.status_code == 404


async def test_starting_up_marks_orphaned_scans_interrupted(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture
):
    """**끊긴 스캔을 running 인 채로 두지 않는다.**

    두면 화면이 영원히 「스캔 중」을 보여준다 — 조용한 실패다.
    화면은 interrupted 에 「Scan 재실행」을 보여준다.
    """
    first = create_app(settings)
    first.state.pool = pool
    async with first.router.lifespan_context(first):
        async with AsyncClient(
            transport=ASGITransport(app=first), base_url="http://test"
        ) as client:
            created = await client.post(
                "/connections",
                json={
                    "name": "가",
                    "connection_type": "ftp",
                    "config": {
                        "host": ftp_server.host, "port": ftp_server.port,
                        "base_path": "/", "username": ftp_server.user,
                    },
                    "secret": ftp_server.password,
                },
            )
            # 프로세스가 죽은 상황을 흉내낸다 — running 인 채로 남은 행
            scan_id = await pool.fetchval(
                "INSERT INTO connector.scans (id, connection_id, source_path, status) "
                "VALUES (gen_random_uuid(), $1::uuid, '/', 'running') RETURNING id",
                created.json()["id"],
            )

    # 다시 뜬다
    second = create_app(settings)
    second.state.pool = pool
    async with second.router.lifespan_context(second):
        async with AsyncClient(
            transport=ASGITransport(app=second), base_url="http://test"
        ) as client:
            found = await client.get(f"/scans/{scan_id}")

    assert found.json()["status"] == str(ScanStatus.INTERRUPTED)


async def test_startup_does_not_touch_finished_scans(
    settings: Settings, pool: asyncpg.Pool, ftp_server: FtpFixture, app: FastAPI
):
    """done 을 interrupted 로 만들면 멀쩡한 결과가 「끊긴 것」이 된다."""
    client_app = app
    async with AsyncClient(
        transport=ASGITransport(app=client_app), base_url="http://test"
    ) as client:
        scan_id = await make_scan(client, client_app, ftp_server)

    restarted = create_app(settings)
    restarted.state.pool = pool
    async with restarted.router.lifespan_context(restarted):
        async with AsyncClient(
            transport=ASGITransport(app=restarted), base_url="http://test"
        ) as client:
            assert (await client.get(f"/scans/{scan_id}")).json()["status"] == "done"
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_cancel_scan.py -v`
Expected: FAIL — 404 (`:cancel` 경로 없음)

- [ ] **Step 3: 저장소에 복구 쿼리를 더한다**

`repositories/scans.py` 에:

```python
#: 기동할 때 한 번. 끊긴 스캔을 running 인 채로 두면 화면이 영원히 「스캔 중」을 보여준다.
#: **조건부 UPDATE «하나»로 정한다.** 읽고 나서 쓰면 그 사이에 러너가 done 을
#: 써 넣을 수 있고, 그러면 «끝난» 스캔이 취소로 덮인다. 화면에는 「취소됨」인데
#: 항목은 다 들어와 있는 상태가 된다 — 아무도 그것을 신고하지 않는다.
#: 조건을 SQL 에 두면 «먼저 반영되는 쪽»만 이긴다.
_CANCEL = """
UPDATE connector.scans
SET status = $2,
    finished_at = COALESCE(finished_at, now()),
    updated_at = now()
WHERE id = $1 AND status IN ('queued', 'running')
RETURNING *
"""

_MARK_ORPHANS = """
UPDATE connector.scans
SET status = $1, error = $2, finished_at = now(), updated_at = now()
WHERE status IN ('queued', 'running')
"""
```

메서드:

```python
    async def cancel(self, scan_id: UUID) -> Scan | None:
        """취소되면 그 행을, 조건이 안 맞으면 `None` 을 돌려준다.

        `None` 은 「없다」와 「이미 끝났다」 둘 다다 — 그 둘을 가르는 것은
        서비스의 일이고, 여기서는 «조건부 UPDATE 가 이겼는가»만 답한다.
        """
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(_CANCEL, scan_id, str(ScanStatus.CANCELLED))
        return _scan_of(row) if row else None

    async def mark_orphans_interrupted(self) -> int:
        """기동할 때 «한 번». 끊긴 스캔을 `interrupted` 로 표시한다.

        **한 프로세스만 뜬다는 전제 위에 서 있다.** 여러 개가 뜨면 나중에 뜬 쪽이
        먼저 뜬 쪽의 «돌고 있는» 스캔을 끊긴 것으로 표시한다. 그 전제가 깨지는 날
        필요한 것은 임대(lease)와 심장박동이고, 그것은 지금 없다.

        **자동 재실행은 «하지 않는다».** 다시 도는 것과 다시 돌지 «않는» 것 중
        뒤엣것을 고른 이유 — 자동으로 이어 돌면 프로세스가 두 개 떠 있던 순간에
        같은 스캔이 두 번 돈다. 사용자가 보고 다시 누르는 편이 낫다.
        """
        """**자동으로 재개하지 않는다.**

        재개하면 파드가 여러 개일 때 같은 스캔을 둘이 돌린다. 그것을 막으려면
        선점이 필요하고, 그건 워커와 큐를 다시 부르는 길이다.
        사람이 「Scan 재실행」을 누르는 것이 지금 크기에 맞는 답이다.
        """
        async with self._pool.acquire() as conn:
            result = await conn.execute(
                _MARK_ORPHANS,
                str(ScanStatus.INTERRUPTED),
                "프로세스가 재시작되어 스캔이 끊겼다 — 다시 실행한다",
            )
        return int(result.rsplit(" ", 1)[-1])
```

- [ ] **Step 4: 서비스에 `cancel` 을 더한다**

`services/scans.py` 의 `ScanService` 에:

```python
    async def cancel(self, scan_id: UUID) -> Scan:
        """**협조적 취소.** status 를 «쓰기만» 하고 루프가 배치 경계에서 본다.

        태스크를 강제 종료하지 «않는» 이유 — `walk` 의 대부분은
        `asyncio.to_thread` 안에서 돈다. 태스크를 취소해도 **그 스레드는 안 멈춘다**
        (소켓 타임아웃이 끝낼 때까지 계속 돈다). 그러니 강제 종료는 반응을 빠르게
        만들지도 못하면서 「어디서 멈췄나」만 알 수 없게 만든다.
        배치 경계는 «정해진» 자리라 멈춘 뒤 개수와 행이 서로 맞는다.
        """
        cancelled = await self._repository.cancel(scan_id)
        if cancelled is not None:
            return cancelled
        # 조건이 안 맞았다 — 이미 끝났거나 없는 스캔이다.
        # 없으면 get 이 404 를 내고, 끝났으면 끝난 그대로 돌려준다.
        return await self.get(scan_id)
```

- [ ] **Step 5: 경로를 더한다**

`api/scans.py` 에:

```python
@router.post("/{scan_id}:cancel", response_model=ScanOut)
async def cancel_scan(
    scan_id: UUID,
    service: ScanService = Depends(get_scan_service),
) -> ScanOut:
    return ScanOut.of(await service.cancel(scan_id))
```

- [ ] **Step 6: 기동 시 복구를 건다**

`api/app.py` 의 lifespan 에서 러너를 만든 «뒤»에:

```python
        # 끊긴 스캔을 running 인 채로 두면 화면이 영원히 「스캔 중」을 보여준다.
        await ScanRepository(app.state.pool).mark_orphans_interrupted()
```

(`from connector.repositories.scans import ScanRepository` 를 더한다)

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_cancel_scan.py -v`
Expected: PASS — 5 passed

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 취소와 재시작 복구

취소는 협조적이다. status 를 쓰기만 하고 스캔 루프가 배치 경계에서 본다 —
태스크를 강제 종료하면 절반 쓰인 배치가 남는다. 이미 끝난 것은 끝난 채로
둔다: done 을 cancelled 로 덮으면 멀쩡한 결과가 취소된 것으로 보인다.

기동할 때 queued·running 인 행을 interrupted 로 바꾼다. 끊긴 스캔을 running
인 채로 두면 화면이 영원히 「스캔 중」을 보여준다 — 조용한 실패다.

자동으로 재개하지 않는다. 파드가 여러 개면 같은 스캔을 둘이 돌리고, 그것을
막으려면 선점이 필요해 워커와 큐를 다시 부르게 된다. 사람이 「Scan 재실행」을
누르는 것이 지금 크기에 맞는 답이다."
```

---

## Task 15: 항목 목록과 선택 — `GET` · `PATCH /scans/{id}/items`

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/repositories/scans.py` (`.list_items()` · `.set_selection()` · `.selected_count()`)
- Modify: `backend/ardp-connector-v2/src/connector/services/scans.py` (`.list_items()` · `.set_selection()`)
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`ScanItemOut` · `ScanItemPage` · `SelectionUpdate` · `SelectionResult`)
- Modify: `backend/ardp-connector-v2/src/connector/api/scans.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_scan_items.py`

**Interfaces:**
- Produces:
  - `ScanRepository.list_items(scan_id, *, q, include_archives, page, size) -> tuple[list[ScanItem], int]`
  - `ScanRepository.selected_count(scan_id) -> int`
  - `ScanRepository.set_selection(scan_id, *, is_selected, item_ids: list[UUID] | None, q: str, include_archives: bool) -> int`
  - `connector.schemas.ScanItemOut` · `ScanItemPage(items, page, size, total, total_pages, selected_count)` · `SelectionUpdate(is_selected, item_ids, all, q, include_archives)` · `SelectionResult(changed, selected_count)`
  - `ScanService.list_items(scan_id, *, q, include_archives, page, size) -> tuple[Page, int]` — (페이지, `selected_count`)
  - `ScanService.set_selection(scan_id, *, is_selected, item_ids, q, include_archives) -> tuple[int, int]` — (바뀐 수, `selected_count`)

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_scan_items.py`:

```python
"""항목 목록과 선택 (spec 11장)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from connector.api.app import create_app
from connector.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    for index in range(3):
        (root / f"customer_{index}.csv").write_bytes(b"a" * 100)
    (root / "archive_2025.zip").write_bytes(b"b" * 50)
    return ftp_server


@pytest_asyncio.fixture()
async def app(settings: Settings, pool: asyncpg.Pool, tree: FtpFixture) -> AsyncIterator[FastAPI]:
    built = create_app(settings)
    built.state.pool = pool
    async with built.router.lifespan_context(built):
        yield built


@pytest_asyncio.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as opened:
        yield opened


@pytest_asyncio.fixture()
async def scan_id(client: AsyncClient, app: FastAPI, tree: FtpFixture) -> str:
    created = await client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": {
                "host": tree.host, "port": tree.port, "base_path": "/", "username": tree.user,
            },
            "secret": tree.password,
        },
    )
    started = await client.post("/scans", json={"connection_id": created.json()["id"]})
    await app.state.runner.wait_idle()
    return started.json()["scan_id"]


async def test_archives_are_hidden_by_default(client: AsyncClient, scan_id: str):
    """「압축 파일 포함」이 **조회 필터**다 — 토글이 재스캔 없이 즉시 반영된다 (spec 7장)."""
    body = (await client.get(f"/scans/{scan_id}/items")).json()

    assert body["total"] == 3
    assert "archive_2025.zip" not in {item["name"] for item in body["items"]}


async def test_including_archives_shows_them_without_rescanning(
    client: AsyncClient, scan_id: str
):
    body = (
        await client.get(f"/scans/{scan_id}/items", params={"include_archives": True})
    ).json()

    assert body["total"] == 4
    assert "archive_2025.zip" in {item["name"] for item in body["items"]}


async def test_the_response_shape_is_the_same_for_every_type(
    client: AsyncClient, scan_id: str
):
    """컬럼이 여섯으로 공통이라 유형과 무관하게 같다 (spec 11장)."""
    item = (await client.get(f"/scans/{scan_id}/items")).json()["items"][0]

    assert set(item) == {
        "item_id", "source_path", "name", "item_type",
        "size_bytes", "modified_at", "is_archive", "is_selected",
    }


async def test_selecting_everything_that_matches_the_filter(
    client: AsyncClient, scan_id: str
):
    """**헤더의 전체 체크박스가 237개 id 를 본문에 싣지 않는다** (spec 11장)."""
    response = await client.patch(
        f"/scans/{scan_id}/items", json={"is_selected": True, "all": True}
    )

    assert response.json() == {"changed": 3, "selected_count": 3}


async def test_selected_count_comes_with_the_page(client: AsyncClient, scan_id: str):
    """목업의 「선택 236개」다 — 페이지 안에서는 셀 수 없다."""
    await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True, "all": True})

    body = (await client.get(f"/scans/{scan_id}/items", params={"size": 1})).json()

    assert len(body["items"]) == 1
    assert body["selected_count"] == 3


async def test_unselecting_one_by_id(client: AsyncClient, scan_id: str):
    await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True, "all": True})
    first = (await client.get(f"/scans/{scan_id}/items")).json()["items"][0]

    response = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": False, "item_ids": [first["item_id"]]},
    )

    assert response.json() == {"changed": 1, "selected_count": 2}


async def test_select_all_respects_the_search(client: AsyncClient, scan_id: str):
    """「지금 필터에 맞는 전부」다 — 화면이 보고 있는 것과 같아야 한다."""
    response = await client.patch(
        f"/scans/{scan_id}/items", json={"is_selected": True, "all": True, "q": "customer_0"}
    )

    assert response.json()["changed"] == 1


async def test_a_bare_body_does_not_select_everything(client: AsyncClient, scan_id: str):
    """**가장 큰 동작이 가장 «적게 쓴» 요청의 기본값이면 안 된다.**

    `{"is_selected": true}` 만 오면 「무엇을」이 없다. 그것을 「전부」로 읽으면
    본문이 잘려 도착한 요청 하나가 237개를 통째로 바꾼다.
    """
    response = await client.patch(f"/scans/{scan_id}/items", json={"is_selected": True})

    assert response.status_code == 422
    assert response.json()["code"] == "invalid_request"


async def test_giving_both_targets_is_also_refused(client: AsyncClient, scan_id: str):
    """무엇을 의도했는지 «우리가» 고를 일이 아니다."""
    page = (await client.get(f"/scans/{scan_id}/items")).json()

    response = await client.patch(
        f"/scans/{scan_id}/items",
        json={"is_selected": True, "all": True, "item_ids": [page["items"][0]["item_id"]]},
    )

    assert response.status_code == 422


async def test_a_wildcard_in_the_search_is_a_literal(client: AsyncClient, scan_id: str):
    """`%` 와 `_` 는 «사용자가 친 글자»다 — ILIKE 의 문법이 아니다.

    막지 않으면 `100%` 를 친 사람이 전부를 받는다. 파라미터 바인딩은 주입을
    막지 와일드카드를 막지 않는다 — 그것은 값이 아니라 패턴의 문법이기 때문이다.
    """
    everything = (await client.get(f"/scans/{scan_id}/items")).json()["total"]
    assert everything > 1, "빈 집합 위에서 통과하지 않게"

    matched = (await client.get(f"/scans/{scan_id}/items", params={"q": "%"})).json()

    assert matched["total"] < everything, "% 가 와일드카드로 살아 전부를 받았다"


async def test_searching_looks_at_the_path_too(client: AsyncClient, scan_id: str):
    body = (await client.get(f"/scans/{scan_id}/items", params={"q": "customer"})).json()

    assert body["total"] == 3


async def test_items_of_a_missing_scan_is_a_404(client: AsyncClient):
    response = await client.get("/scans/0192f0a0-0000-7000-8000-000000000000/items")

    assert response.status_code == 404
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_scan_items.py -v`
Expected: FAIL — 404

- [ ] **Step 3: 저장소에 목록·선택을 더한다**

`repositories/scans.py` 에:

```python
_ITEM_BASE = "SELECT * FROM connector.scan_items"
_ITEM_COUNT = "SELECT count(*) AS total FROM connector.scan_items"
_SELECTED_COUNT = (
    "SELECT count(*) AS total FROM connector.scan_items WHERE scan_id = $1 AND is_selected"
)


def _item_of(row: asyncpg.Record) -> ScanItem:
    return ScanItem(
        id=row["id"],
        scan_id=row["scan_id"],
        source_path=row["source_path"],
        name=row["name"],
        item_type=row["item_type"],
        size_bytes=row["size_bytes"],
        modified_at=row["modified_at"],
        is_archive=row["is_archive"],
        is_selected=row["is_selected"],
    )


def _like_safe(q: str) -> str:
    """`ILIKE` 안에서 `%` 와 `_` 는 «와일드카드»다 — 사용자가 친 글자가 아니다.

    `report_2026` 을 치면 `_` 가 「아무 글자 하나」가 되어 `report-2026` 도 걸리고,
    `100%` 를 치면 `%` 가 「무엇이든」이 되어 **전부** 걸린다.
    파라미터 바인딩은 주입을 막지 «와일드카드를» 막지 않는다 — 그것은 값이 아니라
    패턴의 문법이기 때문이다.

    역슬래시를 «먼저» 바꾼다. 나중에 바꾸면 앞에서 넣은 이스케이프를 또 이스케이프한다.
    """
    return q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _item_filters(
    scan_id: UUID, q: str, include_archives: bool
) -> tuple[str, list[object]]:
    """동적 조건은 «있는 것만» 덧붙인다."""
    clauses = ["scan_id = $1"]
    params: list[object] = [scan_id]

    if q:
        params.append(f"%{_like_safe(q)}%")
        clauses.append(f"(name ILIKE ${len(params)} OR source_path ILIKE ${len(params)})")
    if not include_archives:
        # 「압축 파일 포함」은 스캔 옵션이 아니라 조회 필터다 (spec 7장).
        clauses.append("NOT is_archive")

    return " AND ".join(clauses), params
```

메서드:

```python
    async def list_items(
        self,
        scan_id: UUID,
        *,
        q: str = "",
        include_archives: bool = False,
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[ScanItem], int]:
        where, params = _item_filters(scan_id, q, include_archives)
        rows_sql = (
            f"{_ITEM_BASE} WHERE {where} ORDER BY source_path "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            total = await conn.fetchval(f"{_ITEM_COUNT} WHERE {where}", *params)
            rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_item_of(row) for row in rows], int(total)

    async def selected_count(self, scan_id: UUID) -> int:
        async with self._pool.acquire() as conn:
            return int(await conn.fetchval(_SELECTED_COUNT, scan_id))

    async def set_selection(
        self,
        scan_id: UUID,
        *,
        is_selected: bool,
        item_ids: list[UUID] | None,
        q: str = "",
        include_archives: bool = False,
    ) -> int:
        """`item_ids` 가 None 이면 **「지금 필터에 맞는 전부」**다.

        헤더의 전체 체크박스가 237개 id 를 요청 본문에 싣지 않게 하는 자리다.
        """
        where, params = _item_filters(scan_id, q, include_archives)
        if item_ids is not None:
            params.append(item_ids)
            where = f"{where} AND id = ANY(${len(params)})"

        params.append(is_selected)
        sql = f"UPDATE connector.scan_items SET is_selected = ${len(params)} WHERE {where}"

        async with self._pool.acquire() as conn:
            result = await conn.execute(sql, *params)
        return int(result.rsplit(" ", 1)[-1])
```

import 에 `from connector.domain import Scan, ScanItem` 을 더한다.

- [ ] **Step 4: 서비스에 목록·선택을 더한다**

`services/scans.py` 의 `ScanService` 에:

```python
    async def list_items(
        self,
        scan_id: UUID,
        *,
        q: str = "",
        include_archives: bool = False,
        page: int = 1,
        size: int = 10,
    ) -> tuple[Page, int]:
        await self.get(scan_id)  # 없으면 404
        items, total = await self._repository.list_items(
            scan_id, q=q, include_archives=include_archives, page=page, size=size
        )
        selected = await self._repository.selected_count(scan_id)
        return Page(items=items, page=page, size=size, total=total), selected

    async def set_selection(
        self,
        scan_id: UUID,
        *,
        is_selected: bool,
        item_ids: list[UUID] | None,
        q: str,
        include_archives: bool,
    ) -> tuple[int, int]:
        await self.get(scan_id)
        changed = await self._repository.set_selection(
            scan_id,
            is_selected=is_selected,
            item_ids=item_ids,
            q=q,
            include_archives=include_archives,
        )
        return changed, await self._repository.selected_count(scan_id)
```

(`from connector.domain import Page, Scan` 로 import 를 넓힌다)

- [ ] **Step 5: 스키마를 더한다**

`schemas.py` 에:

```python
class ScanItemOut(BaseModel):
    """**응답 모양이 유형과 무관하게 같다** — 컬럼이 여섯으로 공통이기 때문이다.

    다른 것은 「어느 컬럼을 어떤 이름으로 보여줄지」뿐이고, 그것은
    GET /connection-types 의 컬럼 선언이 정한다.
    """

    item_id: UUID
    source_path: str
    name: str
    item_type: str
    size_bytes: int | None
    modified_at: datetime | None
    is_archive: bool
    is_selected: bool

    @classmethod
    def of(cls, item: ScanItem) -> ScanItemOut:
        return cls(
            item_id=item.id,
            source_path=item.source_path,
            name=item.name,
            item_type=item.item_type,
            size_bytes=item.size_bytes,
            modified_at=item.modified_at,
            is_archive=item.is_archive,
            is_selected=item.is_selected,
        )


class ScanItemPage(BaseModel):
    items: list[ScanItemOut]
    page: int
    size: int
    total: int
    total_pages: int
    #: 목업의 「선택 236개」. 페이지 안에서는 셀 수 없다.
    selected_count: int


class SelectionUpdate(BaseModel):
    is_selected: bool
    #: 지정한 것만. all 이 true 면 무시한다.
    item_ids: list[UUID] | None = None
    #: 「지금 필터에 맞는 전부」 — 237개 id 를 본문에 싣지 않게 하는 자리
    all: bool = False
    q: str = ""
    include_archives: bool = False

    @model_validator(mode="after")
    def _needs_exactly_one_target(self) -> SelectionUpdate:
        """**「전부」와 「이것들」 중 «하나»는 반드시 있어야 한다.**

        없으면 `item_ids=None` 이 저장소에서 「필터에 맞는 전부」로 읽힌다.
        즉 `{"is_selected": true}` 한 줄이 **237개를 통째로 바꾼다** —
        본문이 잘려서 도착했거나 클라이언트가 필드 이름을 틀렸을 때 그렇게 된다.
        **가장 큰 동작이 가장 «적게 쓴» 요청의 기본값이면 안 된다.**

        둘 다 준 것도 거절한다 — 무엇을 의도했는지 우리가 고를 일이 아니다.
        """
        if self.all == bool(self.item_ids):
            raise ValueError(
                "all 이 true 이거나 item_ids 가 비어 있지 않아야 한다 — 둘 중 하나만"
            )
        return self


class SelectionResult(BaseModel):
    changed: int
    selected_count: int
```

(`from connector.domain import Connection, Scan, ScanItem` 로 넓힌다)

- [ ] **Step 6: 경로 둘을 더한다**

`api/scans.py` 에:

```python
@router.get("/{scan_id}/items", response_model=ScanItemPage)
async def list_scan_items(
    scan_id: UUID,
    q: str = "",
    include_archives: bool = False,
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ScanService = Depends(get_scan_service),
    settings: Settings = Depends(get_settings_dep),
) -> ScanItemPage:
    resolved_size = size or settings.page_size_default
    if resolved_size > settings.page_size_max:
        # RFC 9457 로 나가야 한다 — 이 경로만 다른 모양이면 화면이 분기를 두 벌 갖는다.
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved_size}")

    found, selected = await service.list_items(
        scan_id, q=q, include_archives=include_archives, page=page, size=resolved_size
    )
    return ScanItemPage(
        items=[ScanItemOut.of(item) for item in found.items],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
        selected_count=selected,
    )


@router.patch("/{scan_id}/items", response_model=SelectionResult)
async def update_selection(
    scan_id: UUID,
    payload: SelectionUpdate,
    service: ScanService = Depends(get_scan_service),
) -> SelectionResult:
    changed, selected = await service.set_selection(
        scan_id,
        is_selected=payload.is_selected,
        item_ids=None if payload.all else payload.item_ids,
        q=payload.q,
        include_archives=payload.include_archives,
    )
    return SelectionResult(changed=changed, selected_count=selected)
```

import 를 더한다: `from fastapi import Query` · `from connector.errors import InvalidQuery` · `from connector.config import Settings` · `from connector.api.deps import get_settings_dep` · 스키마들.

- [ ] **Step 7: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_scan_items.py -v`
Expected: PASS — 9 passed

- [ ] **Step 8: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 항목 목록과 선택

「압축 파일 포함」이 스캔 옵션이 아니라 조회 필터다. 스캔 옵션으로 만들면
토글 한 번에 237개를 다시 훑어야 한다 — 이제 토글이 재스캔 없이 즉시 반영된다.

선택은 벌크다. all: true 면 「지금 필터에 맞는 전부」를 UPDATE 한 번으로
처리한다 — 헤더의 전체 체크박스가 237개 id 를 요청 본문에 싣지 않는다.

selected_count 를 페이지와 «같이» 준다. 목업의 「선택 236개」는 페이지
안에서는 셀 수 없다.

응답 모양이 유형과 무관하게 같다. 컬럼이 여섯으로 공통이고, 다른 것은
어느 컬럼을 어떤 이름으로 보여줄지뿐이라 connection-types 가 정한다."
```

---

## Task 16: 재실행 · 이어 쓰기 · 스캔 삭제

**Files:**
- Modify: `backend/ardp-connector-v2/src/connector/repositories/scans.py` (`.list_scans()` · `.delete()` · `.copy_selection()`)
- Modify: `backend/ardp-connector-v2/src/connector/services/scans.py` (`.rerun()` · `.list_scans()` · `.delete()`)
- Modify: `backend/ardp-connector-v2/src/connector/schemas.py` (`RerunOut` · `ScanPage`)
- Modify: `backend/ardp-connector-v2/src/connector/api/scans.py`
- Test: `backend/ardp-connector-v2/tests/integration/test_rerun_scan.py`

**Interfaces:**
- Produces:
  - `ScanRepository.list_scans(*, connection_id, source_path, status, page, size) -> tuple[list[Scan], int]`
  - `ScanRepository.delete(scan_id) -> bool`
  - `ScanRepository.copy_selection(from_scan_id, to_scan_id) -> int` — `source_path` 로 맞춰 옮긴다
  - `ScanService.rerun(scan_id) -> tuple[Scan, UUID]` — (**새 스캔**, 이전 `scan_id`)
  - `ScanService.list_scans(...) -> Page` · `.delete(scan_id) -> None`
  - `connector.schemas.RerunOut(scan_id, previous_scan_id, status, ...)` · `ScanPage`

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_rerun_scan.py`:

```python
"""재실행은 «새 행»을 만들고, 같은 경로의 최근 스캔은 이어 쓴다 (spec 7장)."""

from __future__ import annotations

from collections.abc import AsyncIterator

import asyncpg
import pytest
import pytest_asyncio
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from connector.api.app import create_app
from connector.config import Settings
from tests.integration.conftest import FtpFixture


@pytest.fixture()
def tree(ftp_server: FtpFixture) -> FtpFixture:
    root = ftp_server.root
    (root / "customer_0.csv").write_bytes(b"a" * 100)
    (root / "customer_1.csv").write_bytes(b"b" * 100)
    return ftp_server


@pytest_asyncio.fixture()
async def app(settings: Settings, pool: asyncpg.Pool, tree: FtpFixture) -> AsyncIterator[FastAPI]:
    built = create_app(settings)
    built.state.pool = pool
    async with built.router.lifespan_context(built):
        yield built


@pytest_asyncio.fixture()
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as opened:
        yield opened


@pytest_asyncio.fixture()
async def connection_id(client: AsyncClient, tree: FtpFixture) -> str:
    created = await client.post(
        "/connections",
        json={
            "name": "고객상담 NAS",
            "connection_type": "ftp",
            "config": {
                "host": tree.host, "port": tree.port, "base_path": "/", "username": tree.user,
            },
            "secret": tree.password,
        },
    )
    return created.json()["id"]


async def scan_once(client: AsyncClient, app: FastAPI, connection_id: str) -> str:
    started = await client.post("/scans", json={"connection_id": connection_id})
    await app.state.runner.wait_idle()
    return started.json()["scan_id"]


async def test_rerun_makes_a_new_scan_and_keeps_the_old_one(
    client: AsyncClient, app: FastAPI, connection_id: str
):
    """**옛 행을 갈아엎으면 그것을 쓴 Job 의 작업내역이 사라진다** (spec 7장)."""
    first = await scan_once(client, app, connection_id)

    response = await client.post(f"/scans/{first}:rerun")
    await app.state.runner.wait_idle()

    assert response.status_code == 202
    body = response.json()
    assert body["scan_id"] != first
    assert body["previous_scan_id"] == first
    # 옛 스캔이 그대로 남는다
    assert (await client.get(f"/scans/{first}")).status_code == 200


async def test_rerun_carries_the_selection_over(
    client: AsyncClient, app: FastAPI, connection_id: str
):
    """「스캔했더니 선택이 풀렸다」는 고객이 가장 먼저 신고하는 버그다."""
    first = await scan_once(client, app, connection_id)
    await client.patch(f"/scans/{first}/items", json={"is_selected": True, "all": True})

    rerun = (await client.post(f"/scans/{first}:rerun")).json()
    await app.state.runner.wait_idle()

    items = (await client.get(f"/scans/{rerun['scan_id']}/items")).json()
    assert items["selected_count"] == 2


async def test_rerunning_a_running_scan_is_a_409(
    client: AsyncClient, pool: asyncpg.Pool, connection_id: str
):
    scan_id = await pool.fetchval(
        "INSERT INTO connector.scans (id, connection_id, source_path, status) "
        "VALUES (gen_random_uuid(), $1::uuid, '/', 'running') RETURNING id",
        connection_id,
    )

    response = await client.post(f"/scans/{scan_id}:rerun")

    assert response.status_code == 409
    assert response.json()["code"] == "scan_already_running"


async def test_listing_scans_of_the_same_path_finds_the_recent_one(
    client: AsyncClient, app: FastAPI, connection_id: str
):
    """**「이어 쓰기」가 이것을 탄다** (spec 7장).

    커넥션과 경로가 이미 특정하므로 「어느 게 내 것인가」 문제가 없다.
    """
    scan_id = await scan_once(client, app, connection_id)

    body = (
        await client.get(
            "/scans",
            params={"connection_id": connection_id, "source_path": "/", "status": "done"},
        )
    ).json()

    assert body["total"] >= 1
    assert body["items"][0]["scan_id"] == scan_id
    # 「2시간 전」을 화면이 그리는 근거
    assert body["items"][0]["created_at"]


async def test_the_newest_scan_comes_first(
    client: AsyncClient, app: FastAPI, connection_id: str
):
    await scan_once(client, app, connection_id)
    newest = await scan_once(client, app, connection_id)

    body = (await client.get("/scans", params={"connection_id": connection_id})).json()

    assert body["items"][0]["scan_id"] == newest


async def test_deleting_a_scan_takes_its_items(
    client: AsyncClient, app: FastAPI, connection_id: str
):
    """Source 설정 표에서 한 줄을 빼는 동작이다."""
    scan_id = await scan_once(client, app, connection_id)

    assert (await client.delete(f"/scans/{scan_id}")).status_code == 204
    assert (await client.get(f"/scans/{scan_id}")).status_code == 404
    assert (await client.get(f"/scans/{scan_id}/items")).status_code == 404


async def test_deleting_a_missing_scan_is_a_404(client: AsyncClient):
    assert (
        await client.delete("/scans/0192f0a0-0000-7000-8000-000000000000")
    ).status_code == 404
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_rerun_scan.py -v`
Expected: FAIL — 404 (`:rerun` · `GET /scans` 없음)

- [ ] **Step 3: 저장소에 목록·삭제·선택 복사를 더한다**

`repositories/scans.py` 에:

```python
_SCAN_BASE = "SELECT * FROM connector.scans"
_SCAN_COUNT = "SELECT count(*) AS total FROM connector.scans"
_DELETE_SCAN = "DELETE FROM connector.scans WHERE id = $1"

#: 재실행 때 선택을 이어받는다. **source_path 로 맞춘다** — 유형이 무엇이든
#: 「같은 것을 다시 봤다」를 판정할 기준이 그것이다 (spec 7장).
_COPY_SELECTION = """
UPDATE connector.scan_items AS target
SET is_selected = true
FROM connector.scan_items AS source
WHERE target.scan_id = $2
  AND source.scan_id = $1
  AND source.is_selected
  AND source.source_path = target.source_path
"""


def _scan_filters(
    connection_id: UUID | None, source_path: str, status: str
) -> tuple[str, list[object]]:
    clauses: list[str] = []
    params: list[object] = []

    if connection_id is not None:
        params.append(connection_id)
        clauses.append(f"connection_id = ${len(params)}")
    if source_path:
        params.append(source_path)
        clauses.append(f"source_path = ${len(params)}")
    if status:
        params.append(status)
        clauses.append(f"status = ${len(params)}")

    where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
    return where, params
```

메서드:

```python
    async def list_scans(
        self,
        *,
        connection_id: UUID | None = None,
        source_path: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> tuple[list[Scan], int]:
        where, params = _scan_filters(connection_id, source_path, status)
        rows_sql = (
            f"{_SCAN_BASE}{where} ORDER BY created_at DESC, id DESC "
            f"OFFSET ${len(params) + 1} LIMIT ${len(params) + 2}"
        )
        async with self._pool.acquire() as conn:
            total = await conn.fetchval(f"{_SCAN_COUNT}{where}", *params)
            rows = await conn.fetch(rows_sql, *params, (page - 1) * size, size)

        return [_scan_of(row) for row in rows], int(total)

    async def delete(self, scan_id: UUID) -> bool:
        async with self._pool.acquire() as conn:
            result = await conn.execute(_DELETE_SCAN, scan_id)
        return result != "DELETE 0"

    async def copy_selection(self, from_scan_id: UUID, to_scan_id: UUID) -> int:
        async with self._pool.acquire() as conn:
            result = await conn.execute(_COPY_SELECTION, from_scan_id, to_scan_id)
        return int(result.rsplit(" ", 1)[-1])
```

- [ ] **Step 4: 서비스에 재실행·목록·삭제를 더한다**

`services/scans.py` 의 `ScanService` 에:

```python
    async def rerun(self, scan_id: UUID) -> tuple[Scan, UUID]:
        """**새 스캔을 만든다.** 이전 관찰은 그대로 남는다 (spec 7장).

        같은 행을 갈아엎으면 그것을 쓴 Job 의 작업내역이 사라진다 —
        「그 Job 이 그때 무엇으로 돌았나」에 아무도 답할 수 없게 된다.
        """
        previous = await self.get(scan_id)
        if previous.status is ScanStatus.RUNNING:
            raise ScanAlreadyRunning(f"이미 도는 스캔이다: {scan_id}")

        connection = await self._connections.get(previous.connection_id)
        fresh = await self._repository.insert(
            connection_id=previous.connection_id, source_path=previous.source_path
        )
        if self._runner is not None:
            secret = await self._connections.secret_of(previous.connection_id)
            self._runner.launch(
                fresh, connection, secret, carry_selection_from=previous.id
            )
        return fresh, previous.id

    async def list_scans(
        self,
        *,
        connection_id: UUID | None = None,
        source_path: str = "",
        status: str = "",
        page: int = 1,
        size: int = 10,
    ) -> Page:
        items, total = await self._repository.list_scans(
            connection_id=connection_id,
            source_path=source_path,
            status=status,
            page=page,
            size=size,
        )
        return Page(items=items, page=page, size=size, total=total)

    async def delete(self, scan_id: UUID) -> None:
        if not await self._repository.delete(scan_id):
            raise NotFound(f"스캔을 찾지 못했다: {scan_id}")
```

(`from connector.errors import NotFound, ScanAlreadyRunning` 로 넓힌다)

`ScanRunner` 의 `launch` 와 `_run` 이 이전 스캔을 받게 고친다:

```python
    def launch(
        self,
        scan: Scan,
        connection: Connection,
        secret: str | None,
        *,
        carry_selection_from: UUID | None = None,
    ) -> None:
        task = asyncio.create_task(
            self._run(scan, connection, secret, carry_selection_from)
        )
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _run(
        self,
        scan: Scan,
        connection: Connection,
        secret: str | None,
        carry_selection_from: UUID | None = None,
    ) -> None:
        repository = ScanRepository(self._pool)
        async with self._slots:
            # 슬롯을 기다리는 «동안» 취소됐을 수 있다 (Task 14 수정 라운드).
            # 0행이면 이미 끝난 상태다 — 그때 그냥 쓰면 사용자의 취소를 덮는다.
            if await repository.set_status(scan.id, ScanStatus.RUNNING, started=True) is None:
                return
            try:
                await self._drain(repository, scan, connection, secret)
            except _ScanCancelled:
                return
            except Exception as exc:  # noqa: BLE001
                await repository.set_status(
                    scan.id,
                    ScanStatus.FAILED,
                    error=f"{type(exc).__name__}: {exc}",
                    finished=True,
                )
                return

            if carry_selection_from is not None:
                # 사용자에게는 「같은 것을 다시 훑었다」로 보여야 한다.
                await repository.copy_selection(carry_selection_from, scan.id)
            await repository.set_status(scan.id, ScanStatus.DONE, finished=True)
```

(`from uuid import UUID` 를 더한다)

- [ ] **Step 5: 스키마와 경로를 더한다**

`schemas.py` 에:

```python
class RerunOut(ScanOut):
    """재실행은 **새 scan_id** 를 준다. 화면은 그 값으로 Source 행을 갱신한다."""

    previous_scan_id: UUID


class ScanPage(BaseModel):
    items: list[ScanOut]
    page: int
    size: int
    total: int
    total_pages: int
```

`api/scans.py` 에:

```python
@router.post("/{scan_id}:rerun", status_code=status.HTTP_202_ACCEPTED, response_model=RerunOut)
async def rerun_scan(
    scan_id: UUID,
    service: ScanService = Depends(get_scan_service),
) -> RerunOut:
    """**새 스캔을 만든다.** 이전 관찰은 그대로 남는다 (spec 7장)."""
    fresh, previous_id = await service.rerun(scan_id)
    return RerunOut(**ScanOut.of(fresh).model_dump(), previous_scan_id=previous_id)


@router.get("", response_model=ScanPage)
async def list_scans(
    connection_id: UUID | None = None,
    source_path: str = "",
    status_filter: str = Query(default="", alias="status"),
    page: int = Query(default=1, ge=1),
    size: int | None = Query(default=None, ge=1),
    service: ScanService = Depends(get_scan_service),
    settings: Settings = Depends(get_settings_dep),
) -> ScanPage:
    """「Source 설정」 표와 **「같은 경로의 최근 스캔 이어 쓰기」**가 이것을 쓴다."""
    resolved_size = size or settings.page_size_default
    if resolved_size > settings.page_size_max:
        # RFC 9457 로 나가야 한다 — 이 경로만 다른 모양이면 화면이 분기를 두 벌 갖는다.
        raise InvalidQuery(f"size 는 최대 {settings.page_size_max} 다: {resolved_size}")

    found = await service.list_scans(
        connection_id=connection_id,
        source_path=source_path,
        status=status_filter,
        page=page,
        size=resolved_size,
    )
    return ScanPage(
        items=[ScanOut.of(scan) for scan in found.items],
        page=found.page,
        size=found.size,
        total=found.total,
        total_pages=found.total_pages,
    )


@router.delete("/{scan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_scan(
    scan_id: UUID,
    service: ScanService = Depends(get_scan_service),
) -> None:
    await service.delete(scan_id)
```

import 에 `RerunOut` · `ScanPage` 를 더한다.

- [ ] **Step 6: 테스트가 통과하는지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_rerun_scan.py -v`
Expected: PASS — 7 passed

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 재실행 · 이어 쓰기 · 스캔 삭제

재실행이 «새 행»을 만든다. 같은 행을 갈아엎으면 그것을 쓴 Job 의 작업내역이
사라진다 — 「그 Job 이 그때 무엇으로 돌았나」에 아무도 답할 수 없게 된다.
스캔은 그 시점에 무엇이 있었는가의 기록이고, 기록은 덮어쓰는 것이 아니다.

선택은 source_path 로 맞춰 새 행에 옮겨 담는다. 사용자에게는 「같은 것을
다시 훑었다」로 보인다 — 「스캔했더니 선택이 풀렸다」는 고객이 가장 먼저
신고하는 버그다.

GET /scans 가 connection_id · source_path · status 로 걸러진다. 이것이
「같은 경로의 최근 스캔 이어 쓰기」가 타는 자리다 — 커넥션과 경로가 이미
특정하므로 「어느 게 내 것인가」 문제가 없고, 스캔 중에 브라우저를 닫아도
결과를 다시 찾는다."
```

---

## Task 18: 로깅 — 설계에 있는데 «아무도 안 만든» 것

> **왜 새 태스크인가** — 설계 §「폴더 구조」가 `logging.py — 구조화 로그 · request-id` 를
> 적어 두었는데 1~17 어디에도 그것을 만드는 단계가 없다. 계획을 쓸 때 흘렸다.
>
> **지금 이 서비스는 우리 코드가 찍는 줄이 한 줄도 없다.** `log_level` 설정은 있지만
> uvicorn 에 넘기는 데만 쓰인다. 스캔이 왜 실패했는지, 어느 폴더를 건너뛰었는지,
> 어느 요청이 그것을 일으켰는지 지금은 **DB 를 뒤지는 것 말고 알 방법이 없다.**
>
> Task 12 가 남긴 §18 미정(「하위 폴더를 건너뛴 스캔을 완료로 보고해도 되는가」)도
> 여기에 걸려 있었다 — 「경고를 남긴다」라는 흔한 답을 **쓸 수가 없었다.**
> 이 태스크가 그것을 «가능하게» 만든다. 정하는 것은 여전히 사람이 한다.
>
> **Task 17 에 넣지 않는 이유** — 17 은 이미 Makefile · Dockerfile · README ·
> OpenAPI 산출 · 계약 스냅샷 · mypy 를 들고 있다. 한 리뷰가 볼 수 있는 크기를 넘긴다.

**Files:**
- Create: `backend/ardp-connector-v2/src/connector/logging.py`
- Modify: `backend/ardp-connector-v2/src/connector/api/app.py` (설정 · 미들웨어)
- Modify: `backend/ardp-connector-v2/src/connector/services/scans.py` (스캔의 삶을 남긴다)
- Modify: `backend/ardp-connector-v2/src/connector/drivers/ftp.py` (건너뛴 폴더를 남긴다)
- Test: `backend/ardp-connector-v2/tests/integration/test_logging.py`

**Interfaces:**
- Produces:
  - `connector.logging.configure(level: str) -> None` — **한 번만** 부른다 (lifespan)
  - `connector.logging.request_id_middleware` — `X-Request-Id` 를 받거나 만들고 응답에 실어 보낸다
  - `connector.logging.current_request_id() -> str | None`
  - `connector.logging.REQUEST_ID_HEADER`

- [ ] **Step 0: 「정본」이라고 적힌 문서가 «거짓말»을 하고 있다**

Task 17 리뷰가 찾았다. `docs/contract/api.md` 는 자기를 「정본」이라 부르는데:

- `/health` 와 `/ready` 가 **아예 없다**
- 「에러 코드」 표에 **9개 중 6개만** 있다 —
  `scan_target_unreadable` · `scan_source_lost` · `invalid_request` 가 빠졌다

**손으로 채우고 끝내지 않는다.** 손으로 맞춘 표는 맞춘 그 순간부터 낡기 시작하고,
낡았다는 사실은 아무도 모른다. 이 리포는 같은 문제를 이미 두 번 기계로 옮겼다
(죽은 설정 검사 · 자격증명 검사).

**(a)** `docs/contract/api.md` 의 빠진 것을 채운다 — 두 경로와 세 코드.
경로가 «무엇을» 하는지는 코드를 보고 쓴다.

**(b)** 그것이 다시 어긋나지 않게 검사를 둔다.
`tests/contract/test_openapi_snapshot.py` 에 더한다:

```python
def test_the_contract_document_names_every_error_code():
    """**「정본」이라고 «적어 둔» 문서는 그 말을 지켜야 한다.**

    손으로 맞춘 표는 맞춘 그 순간부터 낡는다. 코드가 하나 늘 때 문서를 같이
    안 고치면, 화면 개발자는 「그런 코드는 없다」고 믿고 분기를 안 만든다.
    그때 사용자가 보는 것은 처리되지 않은 오류 화면이다.
    """
    from connector.api.problem import _TITLES

    document = (
        Path(__file__).resolve().parents[2] / "docs" / "contract" / "api.md"
    ).read_text(encoding="utf-8")

    missing = sorted(code for code in _TITLES if code not in document)

    assert missing == [], (
        f"api.md 가 정본이라면서 이 코드들을 안 적었다: {missing} — "
        f"코드를 더했으면 문서도 같이 더한다"
    )


def test_the_contract_document_names_every_path():
    """빠진 경로는 「없는 경로」로 읽힌다 — 그래서 아무도 안 부른다."""
    document = (
        Path(__file__).resolve().parents[2] / "docs" / "contract" / "api.md"
    ).read_text(encoding="utf-8")

    missing = sorted(path for path in current_spec()["paths"] if path not in document)

    assert missing == [], f"api.md 에 없는 경로가 있다: {missing}"
```

`Path` 와 `current_spec` 이 그 파일에 이미 있는지 확인하고 없으면 맞춘다.

**vacuous 가 아님을 보인다** — `api.md` 에서 코드 하나를 잠시 지우고 첫 테스트가,
경로 하나를 잠시 지우고 둘째 테스트가 빨개지는지 확인한 뒤 되돌린다.

**`{scan_id}` 같은 자리표가 문서에 다른 이름으로 적혀 있으면** 둘째 검사가 계속 빨갛다.
그때는 «문서를» 경로 그대로 적는 쪽으로 맞춘다 — 검사를 느슨하게 만들지 않는다.

- [ ] **Step 1: 실패하는 테스트를 쓴다**

`backend/ardp-connector-v2/tests/integration/test_logging.py` 의 «시작점»:

```python
"""**남기지 않으면 물어볼 수 없다.**

이 서비스는 원천에 붙는다 — 실패의 절반은 남의 서버 사정이고,
그때 우리가 가진 것이 로그 한 줄뿐인 날이 온다.
"""

from __future__ import annotations

import json
import logging

from connector.logging import configure, current_request_id


def test_a_record_comes_out_as_one_json_line():
    """**형식이 갈리면 모아 놓고 못 읽는다.**

    사람이 읽기 좋은 여러 줄짜리 예외 덤프는 수집기에서 «여러 사건»이 된다.
    """
    configure("INFO")
    formatter = logging.getLogger("connector").handlers[0].formatter
    assert formatter is not None

    record = logging.LogRecord(
        name="connector.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="스캔을 시작한다",
        args=(),
        exc_info=None,
    )
    rendered = formatter.format(record)

    assert len(rendered.splitlines()) == 1
    parsed = json.loads(rendered)
    assert parsed["message"] == "스캔을 시작한다"
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "connector.test"


def test_there_is_no_request_id_outside_a_request():
    """맥락이 없으면 «없다»고 말한다 — 지어내지 않는다."""
    assert current_request_id() is None
```

**나머지 테스트는 당신이 쓴다.** 아래 셋을 «HTTP 를 지나서» 확인한다.
기존 통합 테스트의 `client` 픽스처 방식을 그대로 쓴다:

1. 응답에 `X-Request-Id` 헤더가 **언제나** 있다.
2. 요청이 `X-Request-Id` 를 주면 **그것을 그대로** 돌려준다 — 게이트웨이가 붙인 id 를
   우리가 갈아치우면 두 로그를 못 잇는다.
3. 그 요청을 처리하는 «동안» 찍힌 레코드에 **같은 id** 가 실린다.
   형식이 아니라 «값»을 본다 — `caplog.records` 에서 확인한다.

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/integration/test_logging.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'connector.logging'`

- [ ] **Step 3: `logging.py` 를 쓴다**

`backend/ardp-connector-v2/src/connector/logging.py`:

```python
"""로그의 «형식»과 «맥락»을 한 곳에서 정한다.

형식이 갈리면 모아 놓고 못 읽는다. 그래서 한 줄 = 한 JSON 객체다 —
사람이 보기엔 답답하지만, 이 로그를 읽는 것은 대개 사람이 아니라 수집기다.

**request id 를 인자로 들고 다니지 않는다.** 함수 서명마다 그것을 끼우면
언젠가 한 곳에서 빠뜨리고, 빠뜨린 그 줄이 하필 우리가 찾는 줄이다.
contextvar 는 「같은 요청을 처리하는 동안」을 따라다닌다.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from uuid import uuid4

from starlette.requests import Request
from starlette.responses import Response

#: 게이트웨이가 붙였으면 그것을 쓴다 — 우리가 갈아치우면 두 로그를 못 잇는다.
REQUEST_ID_HEADER = "X-Request-Id"

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

#: 이 이름 «아래»에만 붙인다. 남의 라이브러리 로거를 우리 형식으로 바꾸지 않는다 —
#: 그것은 그쪽의 형식이고 우리가 정할 자리가 아니다.
_ROOT = "connector"


def current_request_id() -> str | None:
    return _request_id.get()


class _JsonLines(logging.Formatter):
    """한 줄 = 한 사건. 예외도 그 안에 «문자열로» 넣는다.

    여러 줄로 뱉으면 수집기가 그것을 여러 사건으로 읽고,
    스택트레이스의 가운데 줄만 검색에 걸리는 일이 생긴다.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id is not None:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure(level: str) -> None:
    """**한 번만** 부른다 (lifespan). 두 번 부르면 핸들러가 겹쳐 두 줄씩 찍힌다."""
    logger = logging.getLogger(_ROOT)
    logger.setLevel(level.upper())
    logger.handlers.clear()

    handler = logging.StreamHandler()
    handler.setFormatter(_JsonLines())
    logger.addHandler(handler)
    # 루트로 다시 올려보내지 않는다 — uvicorn 의 핸들러가 같은 줄을 한 번 더 찍는다.
    logger.propagate = False


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """받은 것을 쓰고, 없으면 만들고, **언제나 돌려준다.**

    안 돌려주면 화면이 「이 요청이 어느 줄이었나」를 물어볼 수 없다.
    """
    request_id = request.headers.get(REQUEST_ID_HEADER) or uuid4().hex
    token = _request_id.set(request_id)
    try:
        response = await call_next(request)
    finally:
        _request_id.reset(token)
    response.headers[REQUEST_ID_HEADER] = request_id
    return response
```

- [ ] **Step 4: 조립한다**

`api/app.py` 의 lifespan 에서 **가장 먼저** 부른다 — 그래야 그 뒤의 기동이 남는다:

```python
        resolved = settings or get_settings()
        configure(resolved.log_level)
```

미들웨어는 `create_app` 안, `problem.install(app)` **위**에 단다:

```python
    app.middleware("http")(request_id_middleware)
```

- [ ] **Step 5: 「없으면 못 물어보는 것」만 남긴다**

**로그 덤프를 만들지 않는다.** 지금 «DB 를 뒤져야만» 알 수 있는 것들만 남긴다.

`services/scans.py` 에 모듈 최상단 로거를 둔다 (`_log = logging.getLogger("connector.scan")`).
함수 «안»에서 만들면 호출마다 조회가 돈다.

| 자리 | 수준 | 남기는 것 | 왜 |
|---|---|---|---|
| 슬롯을 잡고 시작할 때 | `info` | scan_id · connection_id · source_path | 「지금 무엇이 도나」 |
| 취소로 끝날 때 | `info` | scan_id | 「왜 안 끝났나」의 답 |
| 실패로 끝날 때 | `exception` | scan_id | **스택이 없으면 원천 문제와 우리 버그를 못 가른다** |
| 정상으로 끝날 때 | `info` | scan_id · item_count | 「느려졌다」를 나중에 비교할 근거 |

`drivers/ftp.py` 의 `_list_dir` 이 **하위 폴더를 건너뛸 때** (`connector.driver.ftp`):

```python
        if not _still_connected(ftp):
            raise ScanSourceLost(f"{path} 를 읽던 중 연결이 끊겼다: {exc}") from exc
        # **건너뛴 것을 남긴다.** 이것이 없으면 「이 스캔에 왜 그 폴더가 없나」에
        # 아무도 답할 수 없다 — 설계 §18 의 미정 항목이 여기 걸려 있었다.
        _log.warning("건너뛴다: %s (%s)", path, exc)
        return []
```

- [ ] **Step 6: 전부 초록인지 본다**

Run: `cd backend/ardp-connector-v2 && uv run pytest -q`

두 가지를 미리 알아 둔다:

- `filterwarnings = ["error"]` 가 켜져 있다 — 로깅이 경고를 내면 **실패**한다.
- `propagate = False` 라서 `caplog` 가 기본 설정으로는 못 잡을 수 있다.
  그때는 **`caplog.set_level(logging.INFO, logger="connector")`** 로 그 로거를 지정한다.
  **`propagate` 를 되돌리지 않는다** — 그것은 같은 줄이 두 번 찍히는 것을 막는 장치다.

- [ ] **Step 7: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 로깅 — 남기지 않으면 물어볼 수 없다

설계의 폴더 구조에 logging.py 가 적혀 있는데 1~17 어디에도 그것을 만드는
단계가 없었다. 계획을 쓸 때 흘렸다. 지금 이 서비스는 우리 코드가 찍는 줄이
한 줄도 없다 — 스캔이 왜 실패했는지, 어느 폴더를 건너뛰었는지 DB 를 뒤지는
것 말고 알 방법이 없다.

한 줄 = 한 JSON 객체다. 형식이 갈리면 모아 놓고 못 읽고, 여러 줄짜리 예외
덤프는 수집기에서 여러 사건이 된다.

request id 를 인자로 들고 다니지 않는다. 함수 서명마다 끼우면 언젠가 한 곳에서
빠뜨리고, 빠뜨린 그 줄이 하필 우리가 찾는 줄이다. contextvar 가 따라다닌다.
게이트웨이가 붙인 id 가 있으면 그것을 쓴다 — 갈아치우면 두 로그를 못 잇는다.

남기는 것은 「DB 를 뒤져야만 알 수 있던 것」뿐이다. 로그 덤프를 만들지 않는다.
건너뛴 폴더를 남기는 것으로 설계 §18 의 미정 하나가 논의 가능해진다 —
정하는 것은 여전히 사람이 한다."
```

---

## Task 17: 마무리 — OpenAPI 산출 · Makefile · Dockerfile · 문서

**Files:**
- Create: `backend/ardp-connector-v2/Makefile`
- Create: `backend/ardp-connector-v2/Dockerfile`
- Create: `backend/ardp-connector-v2/.dockerignore`
- Create: `backend/ardp-connector-v2/README.md`
- Create: `backend/ardp-connector-v2/CLAUDE.md`
- Create: `backend/ardp-connector-v2/scripts/export_openapi.py`
- Create: `backend/ardp-connector-v2/docs/contract/api.md`
- Test: `backend/ardp-connector-v2/tests/contract/__init__.py`
- Test: `backend/ardp-connector-v2/tests/contract/test_openapi_snapshot.py`

**Interfaces:**
- Produces:
  - `make run` · `make test` · `make lint` · `make typecheck` · `make migrate` · `make openapi` · `make check`
  - `backend/ardp-connector-v2/docs/contract/openapi.json` — 생성물
  - `scripts/export_openapi.py` — `create_app().openapi()` 를 파일로

- [ ] **Step 1: 실패하는 계약 스냅샷 테스트를 쓴다**

`backend/ardp-connector-v2/tests/contract/test_openapi_snapshot.py`:

```python
"""계약이 «조용히» 바뀌면 깨진다.

openapi.json 은 코드에서 나오는 생성물이라 「지금 이렇게 돈다」이지
「이렇게 약속했다」가 아니다. 이 테스트는 둘이 갈라졌을 때 소리를 낸다.
"""

from __future__ import annotations

import json
from pathlib import Path

from connector.api.app import create_app
from connector.config import Settings

SNAPSHOT = Path(__file__).resolve().parents[2] / "docs" / "contract" / "openapi.json"

#: 스펙만 뽑는 데 쓰는 «형식이 유효한» Fernet 키. 32바이트가 아니면 앱 조립이 죽는다.
FERNET_KEY = "YXJkcC1jb25uZWN0b3ItdjItdGVzdC1rZXktMzJieXQ="

#: 계약이 «약속한» 경로. 지워지면 프론트가 조용히 깨진다.
PROMISED_PATHS = {
    "/health",
    "/connection-types",
    "/connections",
    "/connections:test",
    "/connections/{connection_id}",
    "/connections/{connection_id}:test",
    "/scans",
    "/scans/{scan_id}",
    "/scans/{scan_id}:cancel",
    "/scans/{scan_id}:rerun",
    "/scans/{scan_id}/items",
}


def current_spec() -> dict:
    settings = Settings(pg_dsn="postgresql://u:p@localhost:5432/db", secret_key=FERNET_KEY)
    return create_app(settings).openapi()


def test_every_promised_path_is_still_there():
    """빈 집합 위에서 통과하는 검사를 만들지 않는다 — 목록이 비어 있지 않다."""
    assert PROMISED_PATHS
    assert PROMISED_PATHS <= set(current_spec()["paths"])


def test_no_path_carries_a_version_prefix():
    """경로에 버전을 붙이지 않는다 (spec 10장)."""
    assert not [path for path in current_spec()["paths"] if path.startswith("/v")]


def test_the_snapshot_on_disk_matches_the_code():
    """어긋나면 `make openapi` 를 안 돌린 것이다."""
    assert SNAPSHOT.exists(), "make openapi 를 돌린다"
    assert json.loads(SNAPSHOT.read_text(encoding="utf-8")) == current_spec()


def test_no_response_model_leaks_a_secret():
    """자격증명은 응답에 «필드 자체가 없다» (spec 8장)."""
    schemas = current_spec()["components"]["schemas"]

    for name, schema in schemas.items():
        if name.endswith("Out") or name.endswith("Page"):
            assert "secret" not in schema.get("properties", {}), name
```

- [ ] **Step 2: 실패를 확인한다**

Run: `cd backend/ardp-connector-v2 && uv run pytest tests/contract -v`
Expected: FAIL — `AssertionError: make openapi 를 돌린다`

- [ ] **Step 3: 산출 스크립트를 쓴다**

`backend/ardp-connector-v2/scripts/export_openapi.py`:

```python
"""OpenAPI 를 파일로 낸다. **손으로 유지하지 않는다** — 코드에서 나온다."""

from __future__ import annotations

import json
from pathlib import Path

from connector.api.app import create_app
from connector.config import Settings

OUT = Path(__file__).resolve().parents[1] / "docs" / "contract" / "openapi.json"

#: 형식이 유효한 Fernet 키(32바이트). 테스트를 import 하지 않으므로 같은 값을 여기 둔다.
FERNET_KEY = "YXJkcC1jb25uZWN0b3ItdjItdGVzdC1rZXktMzJieXQ="


def main() -> int:
    # DB 에 안 붙는다 — 스펙만 뽑는다.
    settings = Settings(pg_dsn="postgresql://u:p@localhost:5432/db", secret_key=FERNET_KEY)
    spec = create_app(settings).openapi()

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"  {OUT.relative_to(Path.cwd())}  경로 {len(spec['paths'])}개")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 4: `mypy` 가 서게 만든다 — `asyncpg` 에 타입 스텁이 없다**

`pyproject.toml` 이 `strict = true` 인데 `asyncpg` 는 스텁을 안 준다. 그대로 두면
`make typecheck` 가 **우리 코드의 문제가 아닌 것으로** 깨진다.

`pyproject.toml` 의 `[tool.mypy]` 아래에 더한다:

```toml
# asyncpg 는 타입 스텁을 배포하지 않는다. 우리 코드의 타입은 계속 엄격하게 보되,
# 남의 라이브러리가 스텁이 없다는 이유로 검사가 서지 못하게 두지 않는다.
[[tool.mypy.overrides]]
module = ["asyncpg.*", "pyftpdlib.*", "testcontainers.*"]
ignore_missing_imports = true
```

Run: `cd backend/ardp-connector-v2 && uv run mypy src`

**이것만으로는 «통과하지 않는다».** 지금 16건인데 overrides 가 지우는 것은
`import-untyped` 7건뿐이다. 남는 9건은 **우리 코드의 진짜 문제**이고, 아래가 그 전부다.
컨트롤러가 미리 돌려 확인했다.

| 자리 | 무엇 | 어떻게 |
|---|---|---|
| `drivers/registry.py:11` | `FtpDriver \| PostgresDriver` 가 `Driver` 가 아니라고 한다 | 프로토콜의 «변수» 멤버는 **불변(invariant)** 이다. `config_model = FtpConfig` 는 `type[FtpConfig]` 로 추론되어 `type[BaseModel]` 과 안 맞는다. **두 드라이버에 명시 주석을 단다** — `config_model: type[BaseModel] = FtpConfig` (postgres 도 같이). `connection_type: str` · `label: str` 도 같이 명시하면 의도가 드러난다 |
| `drivers/ftp.py:182·197·233` | 안 쓰는 `# type: ignore` 셋 | **지운다.** 안 쓰는 무시 주석은 「여기 문제가 있(었)다」는 거짓 표시다 |
| `repositories/scans.py:376` · `connections.py:206` | `bool` 을 선언했는데 `Any` 를 돌려준다 | 그 줄이 «무엇을» 돌려주는지 보고 `bool(...)` 로 감싸거나 중간 변수에 타입을 준다. 억지로 `ignore` 하지 않는다 |
| `services/connections.py:160` | 반환 타입 주석이 없다 | 그 함수가 실제로 돌려주는 것을 보고 적는다 (`_validate` 다 — 드라이버의 `config_model` 이 만든 것이므로 `BaseModel`) |
| `config.py:52` | `Settings()` 에 `pg_dsn`·`secret_key` 가 없다고 한다 | **이것만 좁은 `ignore` 가 맞다.** mypy 는 pydantic-settings 가 `.env` 에서 채운다는 것을 모른다. `# type: ignore[call-arg]  # pydantic-settings 가 .env 에서 채운다` |

**전부 고친 뒤 `uv run mypy src` 가 「Success」여야 한다.** 안 되면 남은 것을
그대로 보고한다 — 숫자를 맞추려고 `ignore` 를 뿌리지 않는다.

- [ ] **Step 5: `Makefile` 을 쓴다**

`backend/ardp-connector-v2/Makefile`:

```makefile
# 이 서비스의 명령. 루트 Makefile 을 «안» 부른다 — 떼어내면 그대로 리포다.
.PHONY: help install run test lint typecheck migrate openapi check up down

help:  ## 명령 목록
	@grep -E '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) | awk -F':.*?## ' '{printf "  %-12s %s\n", $$1, $$2}'

install:  ## 의존성 설치
	uv sync --extra dev

up:  ## 로컬 의존물(Postgres) 기동
	docker compose up -d postgres

down:  ## 로컬 의존물 정지
	docker compose down

migrate:  ## 스키마 적용 — 배포 전에 이 이미지로 돌린다
	uv run python -m connector migrate

run:  ## 서비스 기동
	uv run python -m connector serve

test:  ## 전체 검사 — 컨테이너를 스스로 띄운다
	uv run pytest -v

lint:  ## ruff
	uv run ruff check .
	uv run ruff format --check .

typecheck:  ## mypy
	uv run mypy src

openapi:  ## 계약 산출물 갱신
	uv run python scripts/export_openapi.py

check: lint typecheck test  ## 커밋 전에 이것 하나
```

- [ ] **Step 6: `make openapi` 를 돌리고 계약 테스트를 통과시킨다**

Run:
```bash
cd backend/ardp-connector-v2
uv run python scripts/export_openapi.py
uv run pytest tests/contract -v
```
Expected: PASS — 4 passed

- [ ] **Step 7: `Dockerfile` 과 `.dockerignore` 를 쓴다**

`backend/ardp-connector-v2/Dockerfile`:

```dockerfile
# 멀티스테이지 — 빌드 도구가 최종 이미지에 안 실린다.
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN uv sync --frozen --no-dev

FROM python:3.12-slim

WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY src ./src
# **마이그레이션이 이미지에 «같이» 실린다** — 배포 전에 이 이미지로 돌린다.
COPY migrations ./migrations

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1

# 루트로 돌지 않는다.
RUN useradd --create-home --uid 10001 connector
USER connector

EXPOSE 8110
CMD ["python", "-m", "connector", "serve"]
```

`backend/ardp-connector-v2/.dockerignore`:

```
.venv
.env
__pycache__
.pytest_cache
.mypy_cache
.ruff_cache
tests
docs
```

- [ ] **Step 8: `README.md` 와 `CLAUDE.md` 를 쓴다**

`backend/ardp-connector-v2/README.md`:

```markdown
# ardp-connector-v2

**원천(FTP · PostgreSQL)에 붙어서, 거기에 무엇이 있는지 목록을 만들어 주는 서비스.**

> ⚠️ **이 폴더는 루트 uv 워크스페이스의 멤버가 «아니다».**
> `backend/` 안에 있지만 루트 `pyproject.toml` 의 `[tool.uv.workspace] exclude` 에
> 적혀 있고, 루트 `Makefile` 의 `MODULES` 에도 없다. 자기 `pyproject.toml` ·
> `uv.lock` · `.env` · `tests` · `Dockerfile` 을 갖는다 — **떼어내면 그대로 리포다.**
> 루트 `.env` 를 안 읽고 `ardp-core` 를 import 하지 않는다.

## 띄우는 법

```bash
make install                      # 의존성
make up                           # 로컬 Postgres (5433) — Docker 가 있을 때
cp .env.example .env
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
#   출력값을 .env 의 CONNECTOR_SECRET_KEY 에 넣는다
make migrate                      # 스키마
make run                          # http://localhost:8110/docs
```

**Docker 가 없어도 된다.** 이미 떠 있는 Postgres 가 있으면 `make up` 을 건너뛰고
`.env` 의 `CONNECTOR_PG_DSN` 을 그쪽으로 맞추면 그만이다.

테스트도 같다 — `CONNECTOR_TEST_PG_DSN` 을 주면 그 DB 를 쓰고, 없으면
testcontainers 가 컨테이너를 띄운다:

```bash
CONNECTOR_TEST_PG_DSN=postgresql://connector:connector@localhost:5432/connector_test make test
```

⚠️ **전용 DB 를 가리켜야 한다.** 테스트가 매번 `DROP SCHEMA connector CASCADE` 를 돌린다.

## 검사

```bash
make check     # lint + typecheck + test
```

통합 테스트는 **진짜 Postgres(testcontainers)와 진짜 FTP(pyftpdlib)** 위에서 돈다.
대역 위의 초록은 「대역이 그렇게 행동한다」밖에 뜻하지 않는다.

## 실패 모드

| 무엇이 | 어떻게 실패하나 | 그때 무엇이 보이나 |
|---|---|---|
| `CONNECTOR_PG_DSN` · `CONNECTOR_SECRET_KEY` 가 없다 | **기동 실패** | `ValidationError`. 조용히 뜨는 쪽이 더 나쁘다 |
| 원천에 못 붙는다 | **연결 테스트는 `200`** | `reachable: false` + `detail`. 5xx 가 아니다 |
| 스캔 중 원천이 끊긴다 | 그 스캔만 `failed` | `error` 에 이유 |
| 프로세스가 재시작된다 | 진행 중이던 스캔이 `interrupted` | 화면의 「Scan 재실행」 |
| 항목이 상한을 넘는다 | `failed` + 이유 | **조용히 자르지 않는다** |

## 문서

| 어디 | 무엇 |
|---|---|
| [`docs/design/`](docs/design/) | 설계문서 + 화면 캡처 — **왜 그렇게 정했나** |
| [`docs/plan/`](docs/plan/) | 구현 계획 |
| [`docs/contract/api.md`](docs/contract/api.md) | API 계약 명세 (정본) |
| [`docs/contract/openapi.json`](docs/contract/openapi.json) | 생성물 (`make openapi`) |
```

`backend/ardp-connector-v2/CLAUDE.md`:

```markdown
# ardp-connector-v2 — 여기를 만지기 전에

**이 서비스는 루트 리포의 규칙을 «따르지 않는다».** 완전 독립이라 자기 규칙을
자기가 갖는다. 루트 `CLAUDE.md` 를 참조하지 않는다 — 참조하면 그 순간 독립이 아니다.

## 절대 규칙

| # | 규칙 | 어겼는지 어떻게 아나 |
|---|---|---|
| 1 | **루트 워크스페이스 멤버가 아니다** | 루트 `members` 나 `MODULES` 에 이 폴더가 있다 |
| 2 | **설정은 이 폴더의 `.env` 하나.** `os.getenv` 금지 | `grep -r os.getenv src/` 가 뭔가 찾는다 |
| 3 | **DDL 은 `migrations/NNN_*.sql`.** 파이썬 문자열 금지 | `CREATE TABLE` 이 `.py` 에 있다 |
| 4 | **ORM 을 두지 않는다.** SQL 은 `repositories/` 안 상수로 | `services/` 나 `api/` 에 SQL 이 있다 |
| 5 | **유형별 분기는 `drivers/` 안에서 끝난다** | `if connection_type ==` 이 그 밖에 있다 |
| 6 | **자격증명은 응답에 필드 자체가 없다** | `*Out` 모델에 `secret` 이 있다 |
| 7 | **모르는 값을 0 이나 오늘로 안 채운다** | `size_bytes or 0` 같은 것이 매핑에 있다 |
| 8 | **경로에 버전을 안 붙인다** | `/v1/...` 이 있다 |
| 9 | **이미 적용한 마이그레이션을 고치지 않는다** | `git log` 에 기존 `.sql` 수정이 있다 |
| 10 | **조용히 자르지 않는다** | 상한을 넘겼는데 `done` 으로 끝난다 |

## 어디를 읽나

| 알고 싶은 것 | 어디 |
|---|---|
| **왜 그렇게 정했나** | [`docs/design/0001-connection-management.md`](docs/design/0001-connection-management.md) |
| 아직 안 정한 것 | 같은 문서 §18 「미정」 |
| 무엇을 어떤 순서로 만드나 | [`docs/plan/`](docs/plan/) |
| 남이 나를 부르는 법 | [`docs/contract/api.md`](docs/contract/api.md) |
| 띄우는 법 · 실패 모드 | [`README.md`](README.md) |

**설계와 코드가 어긋나면 설계문서에 적고 회의로 올린다.** 어긋남 자체는 잘못이
아니다 — 만들면서 알게 되는 것이 있다. 잘못은 어긋난 채로 두는 것이다.
```

- [ ] **Step 9: `docs/contract/api.md` 를 쓴다**

`backend/ardp-connector-v2/docs/contract/api.md`:

```markdown
# API 계약 — `ardp-connector-v2`

> **이 문서가 정본이다.** [`openapi.json`](openapi.json) 은 코드에서 나오는
> 생성물이라 「지금 이렇게 돈다」이지 「이렇게 약속했다」가 아니다. 둘이 어긋나면
> **이 문서가 옳고**, `tests/contract/` 가 그 어긋남에 소리를 낸다.
>
> 설계의 «이유»는 [`../design/0001-connection-management.md`](../design/0001-connection-management.md) 에 있다.

## 공통

| | |
|---|---|
| 경로에 **버전을 안 붙인다** | 게이트웨이가 앞에 무엇을 붙이든 그것은 게이트웨이의 일이다 |
| 에러는 **RFC 9457** `application/problem+json` | `code` 가 화면이 분기하는 안정적인 키다 |
| 페이지네이션은 **오프셋** | `{items, page, size, total, total_pages}` |
| **자격증명은 응답에 필드 자체가 없다** | 마스킹이 아니라 부재 |

### 에러 코드

| `code` | 상태 | 언제 |
|---|---|---|
| `duplicate_name` | 409 | 커넥션 이름 중복 |
| `unknown_type` | 422 | 레지스트리에 없는 유형 |
| `invalid_config` | 422 | 접속정보 필드 오류 (`detail` 에 필드 이름) |
| `invalid_query` | 422 | 쿼리 파라미터가 범위 밖 — 예: `size` 가 상한 초과 |
| `not_found` | 404 | 커넥션·스캔이 없다 |
| `scan_already_running` | 409 | 도는 스캔을 재실행 |

## 커넥션

| 메서드 · 경로 | 무엇 |
|---|---|
| `GET /connection-types` | 유형 목록 + **폼 스키마 + 목록 컬럼** |
| `POST /connections:test` | 연결 테스트 — 저장 안 함. **못 닿아도 200** |
| `POST /connections` | 등록 → `201` + `Location` |
| `GET /connections` | 목록 — `q` · `connection_type` · `status` · `page` · `size` |
| `GET /connections/{id}` | 단건 — 목록 한 줄과 **같은 모양** |
| `PATCH /connections/{id}` | 수정 — **`secret` 을 안 보내면 기존 것 유지** |
| `DELETE /connections/{id}` | 삭제 → `204`. **진짜로 지운다** (스캔은 CASCADE) |
| `POST /connections/{id}:test` | 재테스트 — **상태를 기록한다** |

**상태 네 값** — `unverified`(테스트 전) · `ok` · `warning`(응답이 임계 초과) · `error`.

## 스캔

| 메서드 · 경로 | 무엇 |
|---|---|
| `POST /scans` | 시작 → `202`. `source_path` 를 안 주면 커넥션 기본 경로 |
| `GET /scans/{id}` | 진행 — `item_count` 는 **지금까지** 쌓인 수 |
| `POST /scans/{id}:cancel` | 취소 — **협조적**. 반응은 최대 `SCAN_FLUSH_SECONDS` |
| `POST /scans/{id}:rerun` | 재실행 → `202` + **새 `scan_id`**. 이전 것은 남는다 |
| `GET /scans` | 목록 — `connection_id` · `source_path` · `status`. **「이어 쓰기」가 쓴다** |
| `DELETE /scans/{id}` | 삭제 → `204` |
| `GET /scans/{id}/items` | 항목 — `q` · `include_archives` · `page` · `size` + `selected_count` |
| `PATCH /scans/{id}/items` | 선택 (벌크) — `{is_selected, item_ids}` 또는 `{is_selected, all, q}` |

**스캔 상태** — `queued` · `running` · `done` · `failed`(원천이 문제) ·
`cancelled` · `interrupted`(우리가 재시작했다).

**항목의 컬럼은 유형과 무관하게 여섯으로 같다** — `source_path` · `name` ·
`item_type` · `size_bytes` · `modified_at` · `is_archive`. 어느 것을 어떤 이름으로
보여줄지는 `GET /connection-types` 의 `list_columns` 가 정한다.
```

- [ ] **Step 10: 전체 검사를 돌린다**

Run: `cd backend/ardp-connector-v2 && make check`
Expected: lint · typecheck · 전체 테스트가 초록

- [ ] **Step 11: 컨테이너로도 서는지 확인한다**

Run:
```bash
cd backend/ardp-connector-v2
docker build -t ardp-connector-v2 .
docker run --rm --env-file .env --network host ardp-connector-v2 python -m connector migrate
```
Expected: `이미 최신이다 — 적용할 마이그레이션이 없다`

**이것이 「배포 전에 이 이미지로 마이그레이션을 돌린다」가 실제로 되는지의 확인이다.**

- [ ] **Step 12: 커밋**

```bash
git add backend/ardp-connector-v2
git commit -m "feat: 마무리 — OpenAPI 산출 · Makefile · Dockerfile · 문서

계약 스냅샷 테스트가 「약속한 경로가 지워졌다」와 「make openapi 를 안 돌렸다」에
소리를 낸다. openapi.json 은 코드에서 나오는 생성물이라 정본이 아니고,
docs/contract/api.md 가 정본이다.

Dockerfile 에 migrations 를 «같이» 싣는다. 배포 전에 그 이미지로 마이그레이션을
돌릴 수 있어야 「인프라 담당자가 먼저 뭘 해줘야 서는 서비스」가 안 된다.

CLAUDE.md 가 루트 규칙을 참조하지 않는다. 완전 독립이라 자기 규칙을 자기가
갖고, 참조하면 그 순간 독립이 아니다.

README 첫 문단이 「워크스페이스 멤버가 아니다」를 말한다 — backend/ 안에
있다는 이유로 멤버로 읽히지 않게."
```

---

## 자체 검토 — 계획이 설계를 덮었나

| 설계 절 | 어느 태스크가 | |
|---|---|---|
| §4 독립성 | Task 1 (workspace exclude · 자기 `.env`) · Task 17 (README · CLAUDE.md) | ✅ |
| §5 폴더·스택·설정 16키 | Task 1 (`config.py` · `.env.example`) | ✅ |
| §6 커넥션 모델 · 상태 네 값 | Task 4 (`status_from_probe`) · Task 8 (기록) | ✅ |
| §7 스캔 모델 · 불변 · 이어 쓰기 · 항목 여섯 컬럼 | Task 11 · 13 · 16 | ✅ |
| §8 DDL · 이름 규칙 · 마이그레이션 · 비밀번호 | Task 2 · Task 4 | ✅ |
| §9 드라이버 레지스트리 (a·b·c·d) | Task 3 · 8 · 9 · 10 · 12 | ✅ |
| §10 커넥션 API 여덟 | Task 5 · 6 · 7 · 8 · 9 | ✅ |
| §11 스캔 API 여덟 | Task 11 · 14 · 15 · 16 | ✅ |
| §12 배치·취소·복구·동시제한 | Task 13 · 14 | ✅ |
| §13 RFC 9457 에러 | Task 5 (`problem.py`) | ✅ |
| §14 unit / integration / contract | 전 태스크 · Task 17 (스냅샷) | ✅ |
| §15 문서 구조 | Task 17 | ✅ |
| §17 안 하는 것 | 계획에 없다 — 그것이 맞다 | ✅ |

**설계에 있는데 계획에 없는 것: 없다.**

**계획에 있는데 설계에 없는 것 하나** — `scripts/export_openapi.py` 와 계약 스냅샷
테스트. 설계 §15 가 「`openapi.json` 은 생성물」이라고만 적고 만드는 방법을 안 적었다.
구현하면서 설계문서 §15 에 한 줄을 더한다.
