# 개발 실행법

## 0. 필요한 것

| | 버전 | 확인 |
|---|---|---|
| Python | 3.11 | `uv` 가 알아서 받는다 |
| [uv](https://docs.astral.sh/uv/) | 0.12+ | `uv --version` |
| Node | 22 | `node --version` |
| pnpm | 9+ | `pnpm --version` |
| Docker | Compose v2 | `docker compose version` |
| GNU Make | — | Windows 는 Git Bash / MSYS2 |

## 1. 설정 — `.env` 하나

```bash
make env          # .env 가 없으면 .env.example 에서 만든다
```

**설정의 소스는 루트 `.env` 하나다** (ADR 0004). 모듈 안에 설정 파일을 두지 않는다.
키가 늘면 `.env.example` 도 같이 늘린다 — `test_02_config` 가 「코드가 읽는데 예시에 없는
키」를 잡는다.

로컬에서 인프라를 흉내낼 때 바꿀 것은 **호스트뿐**이다. 컴포즈가 개발서버와 같은
계정·같은 DB 이름으로 뜨기 때문이다.

```
ARDP_PG_DSN=postgresql://ardp:ardp@localhost:5432/ardp
ARDP_DAGSTER_PG_DSN=postgresql://dagster:dagster@localhost:5432/dagster
ARDP_S3_ENDPOINT=http://localhost:8333
ARDP_S3_ACCESS_KEY=ardp     ARDP_S3_SECRET_KEY=ardp-secret
ARDP_CONNECTOR_ALLOWED_ROOTS=D:/AIRDP/ardp-otel-seaweedfs/data
```

> `ARDP_CONNECTOR_ALLOWED_ROOTS` 는 **보안 경계**다. 비어 있으면 «전부 허용»이 아니라
> **전부 거절**이다. 고객이 `root_path` 를 정하는 구조라 화이트리스트가 없으면
> 임의 경로 열람과 같은 말이 된다.

## 2. 인프라

```bash
make infra-up        # Postgres(ardp·dagster 두 DB) + SeaweedFS + otel-collector
make infra-down
make infra-reset     # ⚠️ 볼륨까지 지운다. 계정·DB 이름을 바꾸면 필수
```

init 스크립트는 **데이터 디렉터리가 비어 있을 때만** 돈다. `dagster` DB 를 만들거나
계정을 바꾸려면 `infra-reset` 이 필요하다.

| 포트 | 무엇 |
|---|---|
| 5432 | Postgres |
| 8333 | S3 API — 앱이 쓰는 유일한 포트 |
| 8888 | SeaweedFS filer UI — 브라우저로 파일을 눈으로 본다 |
| 9333 | master UI |
| 4317/4318 | OTLP (로컬 전용) |

## 3. 설치

```bash
make install           # 검사용 루트 .venv (테스트·lint 가 여기서 돈다)
make install-modules   # 모듈별 런타임 .venv — 각자 «선언한 것만»
```

**둘 다 필요하다** (ADR 0006).

- 루트 `.venv` — 테스트가 모듈을 가로질러 보므로 전부가 한곳에 있어야 한다
- 모듈 `.venv` — 「선언하지 않은 의존성」을 잡는다. 형제가 깔아 둔 패키지로 도는 것을
  막는 유일한 장치다

락파일은 **하나**(`uv.lock`)다. 모듈에 `uv.lock` 이 생기면 그것은 버전이 갈리기 시작한 신호다.

## 4. 컴포넌트가 서는지 확인

```bash
make doctor     # 여섯 컴포넌트가 «자기 환경에서» 설 수 있는지
make demo       # 대표 동작을 한 번씩
```

`doctor` 출력 예:

```
[ardp-connector] doctor
  env  …\backend\ardp-connector\.venv  [자기 환경]
  ok 허용 루트                D:/AIRDP/ardp-otel-seaweedfs/data
  ok Postgres             스키마 준비됨
  ok 오브젝트 스토리지          s3://ardp/
  ─ 설 수 있다
```

**`[자기 환경]` 표시를 보라.** 루트에서 `uv run python -m ardp.core doctor` 로 돌리면
`[공유 환경 — 형제 패키지가 섞여 있다]` 로 나오고, 거기서 나온 초록은 「배포 가능」이 아니다.

개별로 부를 수도 있다:

```bash
UV_PROJECT_ENVIRONMENT=backend/ardp-connector/.venv \
  uv run --package ardp-connector python -m ardp.connector demo
```

## 5. 띄우기

```bash
# ① DataConnector 컴포넌트 API  (:8100)
uv run --package ardp-connector python -m ardp.connector serve

# ② door                        (:8000)
make dev-api

# ③ 화면                        (:3000)
make dev-web

# ②+③ 한 번에 (Ctrl+C 하면 둘 다 내려간다)
make dev
```

포트가 막혀 있으면 **멈추고 알려준다**. Next 가 3001 로 슬쩍 옮겨 뜨면 화면이
«정상처럼 보이는 채로» 비어 버린다.

```bash
make dev-ports   # 지금 누가 잡고 있는지
make dev-down    # 두 포트의 리스너 종료
```

Dagster UI 가 필요하면:

```bash
make ui          # http://localhost:3070
```

## 6. 화면에서 해 보기

1. `http://localhost:3000/connections` — 원천 등록. 허용 루트 안의 경로만 통과한다
2. `http://localhost:3000/jobs/new` — Job 생성 ① Source 설정
   - Connection 고르기 → **Scan** → 파일 목록(검색·페이지네이션) → 선택 → **선택 확정**
3. 확정하면 그 목록이 수집 대상이 된다. `sources/<spec_id>/…` 에 원본이 올라간 것을
   filer UI(`:8888`)에서 확인할 수 있다

## 7. 검사

```bash
make check     # lint → architecture → unit → contract → e2e → codegen-check
```

| 층 | 무엇을 보나 | 인프라 |
|---|---|---|
| `test-architecture` | **구조 규칙** — 경계 · 설정 단일 소스 · door · 진입점 | 불필요 |
| `test-unit` | 로직 — 스캐너 · 서비스 · 디스패처 · API 라우팅 | 불필요 |
| `test-contract` | **실제 인프라 상대** — S3 왕복 · Postgres · 봉투 · 모듈 환경 | 필요 (없으면 skip) |
| `test-e2e` | door 표면 · 수직 슬라이스 | 일부 필요 |

계약 검사는 인프라가 없으면 **실패가 아니라 skip** 이다. 실패로 두면 인프라 없이
작업하는 사람이 그 파일을 지우고, 그러면 계약이 사라진다.

개별로:

```bash
uv run pytest tests/architecture -q
uv run pytest tests/unit/test_data_connector_service.py -q
```

## 8. 계약 재생성

```bash
make codegen         # 응답 모델 → contracts/openapi.json → frontend api-client
make codegen-check   # 커밋된 계약이 코드와 일치하는지 (CI)
```

door 의 라우트를 바꾸면 이것을 돌린다. **인프라 없이 돌아야 한다** — 계약을 뽑는 데 DB 가
필요하면 CI 의 계약 검사가 «가끔 도는 것»이 된다.

## 9. 자주 겪는 것

**`make install` 이 「액세스가 거부되었습니다 (os error 5) at C:\WINDOWS\…」로 죽는다**
MSYS make 가 레시피 환경에서 `TMP`·`TEMP`·`USERPROFILE` 을 지운다. `uv` 가 임시 자리를
`C:\WINDOWS` 로 잡아 거기 쓰려다 죽는다. Makefile 이 `.ardp/tmp` 를 임시 자리로 정해
막아 두었다 — 그래도 나면 `.ardp/tmp` 가 만들어지는지 확인한다.

**`docker compose` 를 못 찾는다**
Git Bash 에서 플러그인 탐색이 실패할 수 있다. PowerShell 에서 같은 명령을 쓰면 된다.

**계약 검사가 전부 skip 된다**
`make infra-up` 을 안 했거나 `.env` 의 호스트가 `dev-server` 로 남아 있다.

**`ComponentMissing: 'extractor'`**
정상이다. 파싱·임베딩은 외주 컨테이너의 몫이고 아직 안 붙었다
([outsourced-component.md](outsourced-component.md)).

**모듈 환경 검사가 실패한다**
그 모듈이 `pyproject.toml` 에 안 적은 패키지를 import 하고 있다. 적거나 그 import 를 없앤다.
의존을 추가했으면 `make install-modules` 를 다시 돌린다.

## 10. 정리

```bash
make clean           # .ardp/ (로컬 산출물)
make clean-modules   # 모듈별 .venv — 루트는 건드리지 않는다
```
