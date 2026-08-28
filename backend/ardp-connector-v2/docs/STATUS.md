# 현재 상태와 이어받기

새 세션이 이 서비스를 이어서 작업할 때 먼저 읽는 문서입니다.
**결정된 것과 아직 안 정한 것을 나누어 적습니다.** 왜 그렇게 정했는지는
[`design/0001-connection-management.md`](design/0001-connection-management.md)에 있습니다.

마지막 갱신: 2026-08-26

---

## 한 줄 요약

원천(FTP · PostgreSQL)에 접속해 **파일이나 테이블 목록을 만들어 주는** 서비스입니다.
바이트를 옮기지 않고 목록만 만듭니다. 첫 마일스톤(커넥션 관리 + 스캔)은 기능이 다 붙었고,
테스트 235개가 통과합니다.

| | |
|---|---|
| 상태 | **`main` 에 머지됨** (PR #15, 2026-08-26). 커밋 3개로 합쳐 올렸습니다 |
| 검사 | `uv run --extra dev pytest -q` 235 passed · 경고 0 · `ruff` clean · `mypy src` clean |
| 기존 코드에 닿는 곳 | 루트 `pyproject.toml` 한 줄(워크스페이스 제외)뿐 |
| 다음 | **마일스톤 2 — 수집.** 아래 「다음에 할 것」 참고 |

---

## 띄우는 법

**[`../README.md`](../README.md) 에 처음부터 끝까지 적어 두었습니다.** 여기서는 요점만 적습니다.

```bash
cd backend/ardp-connector-v2
uv sync --extra dev
cp .env.example .env                   # Windows: Copy-Item .env.example .env
uv run python -m connector migrate
uv run python -m connector serve       # http://localhost:8110/docs
```

`.env` 는 커밋되지 않습니다. **채워야 하는 것은 `CONNECTOR_PG_DSN` 한 줄뿐**이고
나머지 14개는 기본값으로 돕니다.

```ini
# .env — 개발서버를 볼 때
CONNECTOR_PG_DSN=postgresql://ardp:비밀번호@10.240.1.10:5500/ardp
```

테스트는 **환경변수를 export 할 필요가 없습니다.** 커밋된 `.env.test` 를 읽습니다.

```bash
docker compose up -d postgres    # 55433 포트
uv run pytest -q
```

포트가 55433인 이유는 이 PC에 ARDP 개발 스택이 함께 떠 있어서입니다.
5432는 흔히 쓰이고, 5433은 `ardp-postgres-dagster-1`이, 15432는 `ardp-postgres-1`이 씁니다.

### 개발서버 DB

```
10.240.1.10:5500 / ardp

ardp      우리 테이블 4개 (connections · scans · scan_items · schema_migrations)
ardp_bak  팀의 기존 테이블 7개 (job · source_connection · source_scan · …)
```

`ardp_bak`은 **어떤 경우에도 건드리지 않습니다.** 팀이 함께 보는 데이터입니다.

---

## 조심할 것

**테스트는 매번 스키마를 `DROP SCHEMA ardp CASCADE` 합니다.**
개발서버나 공용 DB를 가리키면 그 데이터가 사라집니다. 안전장치가 로컬이 아닌 호스트를
거부하지만, 그 장치가 있는 이유를 알고 있어야 합니다.

**파이썬 패키지는 `connector`, DB 스키마는 `ardp`입니다.**
`connector.` 를 일괄 치환하면 import가 전부 깨집니다.

```python
from connector.repositories.scans import ...   ← 패키지
"SELECT * FROM ardp.scans WHERE ..."           ← 스키마
```

**`.env`에 `CONNECTOR_TEST_PG_DSN`을 적어도 테스트는 읽지 않습니다.**
테스트는 `.env.test`를 봅니다. 이름이 비슷해서 헷갈리기 쉽습니다.

---

## 이번 마일스톤에서 정해진 것

여기 적힌 것은 **사용자가 정한 결정**입니다. 바꾸려면 다시 물어야 합니다.

| | 결정 | 메모 |
|---|---|---|
| 기본키 | `bigint GENERATED ALWAYS AS IDENTITY` | UUID v7에서 전환. 20만 행 실측에서 인덱스 성능 차이가 없었고, `created_at`이 이미 있어 시간 정보도 불필요했습니다 |
| FK 제약 | **없음** | 삭제는 애플리케이션이 자식부터 한 트랜잭션으로 합니다 |
| UNIQUE | 테이블 제약이 아니라 인덱스로 | `ON CONFLICT`가 인덱스만 있으면 되어서입니다. 지우면 스캔 적재가 매번 실패합니다 |
| 비밀번호 | **평문 저장** | MVP 범위. 되돌릴 때 필요한 것은 §18에 적혀 있습니다 |
| 스키마 이름 | `ardp` | |
| **커넥션에 DB 스키마를 두지 않습니다** | 스캔 요청의 `source_path` 로 받습니다 | 「이 DB 에 이 계정으로 붙는다」와 「그 안의 어느 스키마를 볼 것인가」는 다른 질문입니다. 커넥션에 두면 스키마 하나당 커넥션이 하나씩 생기고, 비밀번호가 바뀔 때 몇 개를 고쳐야 하는지 모르게 됩니다 |
| 스캔이 `source_path` 를 생략하면 | PostgreSQL 은 `public`, FTP 는 커넥션의 `base_path` | |
| 스키마 없이 하는 연결 테스트 | **스키마를 보지 않습니다** | 대신 `public` 을 확인하면 public 이 없는 DB 가 「못 닿는다」로 보고되고, 화면은 그것을 접속 정보 오류로 읽습니다 |
| 연결 테스트 결과 필드 | `reachable` 이 아니라 `connected` | `reachable` 은 네트워크 도달성만 뜻합니다. 비밀번호가 틀리거나 경로가 없으면 서버에는 닿았는데 `false` 가 되어, 화면이 「네트워크 문제」라고 잘못 안내하게 됩니다 |
| 연결 테스트 실패 사유 | `ProbeCode` 7개 | `ok` · `auth_failed` · `path_not_found` · `database_not_found` · `unreachable` · `timeout` · `unknown`. 나누는 기준은 「사용자가 무엇을 고쳐야 하나」입니다 |
| `problem.py` 의 `code` 와 | **합치지 않습니다** | 그쪽은 4xx·5xx 의 것이고 이것은 200 응답 안의 값입니다. 합치면 화면이 「오류인가 결과인가」를 HTTP 상태로 다시 판단해야 합니다 |
| FTP 연결 테스트 | 목록을 읽지 않습니다 | `NLST` 를 지웠습니다. 항목이 수백만 개인 원천에서 버튼 한 번이 전부를 전송받습니다 |
| 경로에 콜론 | 안 씁니다 | `/scans/{id}/cancel` 형태 |
| 입력 방식 | 쓰기는 JSON 본문, 조회는 쿼리 파라미터 | 전부 POST+JSON으로 바꾸는 안은 검토 후 취소했습니다 |
| `scan_id` 조회 | 콤마 구분 (`?scan_id=12,13`) | 반복 파라미터는 200개에서 URL이 3,044자가 되어 안전선을 넘습니다 |
| 항목 기본 선택 | `true`. 단 **압축 파일은 `false`** | 목록에서 기본으로 숨기는 것을 선택해 두면, 사용자가 본 적 없는 항목이 다음 단계로 넘어갑니다. 필터를 켜고 직접 고를 수는 있습니다 |
| 재실행 | 이전 선택을 **이어받지 않습니다** | 전부 선택된 상태로 시작합니다 |
| 취소 | 항목을 지우고 개수를 0으로 | 요청 자리와 러너 자리 두 곳에서 지웁니다 |
| 삭제 응답 | 204 No Content | |
| 문서 문체 | 국내 개발 문서 방식 | [`../CLAUDE.md`](../CLAUDE.md)에 규칙이 있고 기계 검사가 있습니다 |

---

## 다음에 할 것 — 마일스톤 2: 수집

**이어받는 세션은 여기부터 읽으면 됩니다.**

지금 이 서비스는 **목록만 만듭니다.** 바이트를 옮기지 않습니다. 다음은 실제 수집입니다.

설계서 §17 이 「실제 수집(바이트 옮기기)은 **다음 마일스톤의 별도 모듈이다**」라고
적어 두었습니다. 다만 근거가 한 줄뿐이라, 같은 서비스에 넣을지 새로 만들지는
설계 단계에서 다시 봐야 합니다.

### 시작하는 법

1. 이 문서와 설계서 [§17](design/0001-connection-management.md) · §18 을 읽습니다.
2. **`superpowers:brainstorming` 의 architectural 경로로** 갑니다. 새 서브시스템이라
   채팅 설계가 아니라 문서를 씁니다 — `docs/design/0002-collection.md`.
3. 승인되면 `superpowers:writing-plans` 가 `docs/plan/0002-collection.md` 를 만듭니다.
4. Task 하나씩 TDD 로 구현합니다. 커밋 규칙은 [`../CLAUDE.md`](../CLAUDE.md) 에 있습니다.

### 설계에서 정해야 하는 것

| 질문 | 왜 갈리나 |
|---|---|
| **별도 서비스인가, 이 서비스 안인가** | §17 은 별도 모듈이라 적었습니다. 다만 수집은 `scan_items` 를 읽어야 해서 같은 DB 를 봅니다 |
| **어디로 옮기나** | SeaweedFS 가 이미 떠 있습니다. 산출물 위치(`output_uri`)는 **부르는 쪽이 정해 넘기는 것**이 이 리포의 규칙입니다. 중복 제출이 나도 같은 자리에 같은 결과가 쓰입니다 |
| **제출과 폴링을 나눌 것인가** | 스캔과 같은 문제이고 수집이 더 오래 걸립니다 |
| **압축 파일을 풀 것인가** | 스캔은 담기만 하고 `is_archive` 로 표시해 뒀습니다. 기본 선택은 `false` 입니다 |
| **PostgreSQL 테이블을 무엇으로 내보내나** | §18 — CSV 로 가면 크기가 DB 안 크기와 달라집니다. `row_estimate` 컬럼이 필요해질 수 있습니다 |
| **큰 테이블을 쪼갤 것인가** | §18 — 스캔은 「테이블 하나 = 항목 하나」로 읽었습니다 |
| **중단되면 어디서부터 다시 하나** | 20만 개 중 15만 개에서 죽었을 때 |

### 같이 알고 있어야 할 것

**수집을 만들어도 지금은 아무도 못 부릅니다.** 리포의 나머지가 이 서비스를 모릅니다.

| 있어야 할 것 | 현재 |
|---|---|
| `contracts/interface.md` 에 커넥터 항목 | 없음 |
| `ardp-app-api` 중계표 | `ARDP_CONNECTOR_URL=…:8100` — 옛 커넥터를 가리킵니다. v2 는 8110 |
| `docs/components/ardp-connector-v2/` | 없음 (옛 `ardp-connector` 폴더만 있습니다) |
| 오케스트레이터 담당표 | 없음 |

**연결을 먼저 할지 수집을 먼저 할지 물었고, 수집을 먼저 하기로 정했습니다 (2026-08-26).**
연결 작업은 설계서 §18 의 「`ardp-app-api` 중계」·「두 커넥터가 같이 떠 있는 기간이
있나」와 얽혀 있어 회의 결정이 필요합니다.

---

## 아직 안 정한 것

[`design/0001-connection-management.md`](design/0001-connection-management.md) §18에 전부 있습니다.
그중 이번 세션에서 새로 올린 것들입니다.

- **스캔에 소유가 없습니다.** `scan_id`를 아는 쪽이 조회·취소·삭제를 다 할 수 있고,
  id가 순차 정수라 추측도 됩니다. 정상 동선(화면이 자기 `scan_id`를 들고 조회)은
  성립하지만 접근 제한은 없습니다.
- **스캔 실패 사유에 안정적인 코드가 없습니다.** 백그라운드에서 실패하므로 HTTP 응답이
  아니라 `scans.error` 문자열로만 남습니다.
- **하위 폴더를 건너뛴 스캔을 「완료」로 보고해도 되는지** 안 정했습니다.
- **동시에 온 두 재실행**이 둘 다 통과할 수 있습니다.
- **자격증명 암호화**를 언제 되돌릴지, 키를 어디서 받을지.

---

## 알려진 것 중 안 고친 것

전체 리뷰가 찾았고 사용자가 우선순위를 정해 주요한 것은 고쳤습니다. 남은 것들입니다.

- **FTP 의 passive 모드가 막힌 경우를 연결 테스트가 못 잡습니다.** `NLST` 를 지우면서
  데이터 커넥션을 아예 안 열게 됐는데, passive 포트가 방화벽에 막히는 것은 그 커넥션을
  실제로 열어 봐야 드러납니다. 그런 원천은 **연결 테스트가 통과한 뒤 스캔에서 처음
  실패합니다.** `is_ssl` 처럼 `is_passive` 설정이 맞는지 검증하는 자리가 지금 없습니다.
  되돌리려면 전송을 앞부분에서 끊는 방식(`transfercmd` 로 소켓을 열어 몇 KB만 읽고 닫기)이
  있는데, 그러면 `detail` 이 항목 개수를 못 말합니다.
- **연결 테스트의 `code` 를 커넥션 행에 저장하지 않습니다.** 목록에서 `status=error` 인
  커넥션이 왜 error 인지는 `last_error` 문자열로만 남습니다. 화면이 배지로 보여주려면
  `connections.last_error_code` 컬럼이 필요합니다.
- **스캔 실패 사유에 안정적인 코드가 없습니다.** 「우리가 건 상한을 넘었다」와
  「원천이 깨졌다」가 같은 `failed` 로 나가고, 구분하려면 `error` 문자열을 파싱해야
  합니다. 연결 테스트에는 `ProbeCode` 를 붙였지만 스캔에는 아직 없습니다 —
  §18 의 「회의」 항목이라 조각으로 고치지 않았습니다.
- **마지막 페이지를 넘긴 `page` 를 안 막습니다.** 빈 목록에 `page=5` ·
  `total_pages=1` 이 같이 나갑니다. 흔한 REST 동작이고 422 로 바꾸면 오히려
  클라이언트가 깨집니다. 그대로 둡니다.

진행 기록의 Minor 는 **8건이었고 12건이 아니었습니다**(이 숫자가 틀려 있었습니다).
그중 2건은 이미 「그대로 둔다」로 결론난 것이고(`pg_*` 이름 · `MIGRATIONS_DIR`),
4건은 고쳤으며, 위 2건이 남았습니다.

---

## 문서 지도

| 알고 싶은 것 | 어디 |
|---|---|
| 왜 그렇게 정했나 | [`design/0001-connection-management.md`](design/0001-connection-management.md) |
| 남이 나를 부르는 법 | [`contract/api.md`](contract/api.md) · [`contract/openapi.json`](contract/openapi.json) |
| 무엇을 어떤 순서로 만들었나 | [`plan/0001-connection-and-scan.md`](plan/0001-connection-and-scan.md) — 고쳐 쓰지 않고 쌓는 기록입니다 |
| 규칙과 문체 | [`../CLAUDE.md`](../CLAUDE.md) |
| 띄우는 법 · 실패 모드 | [`../README.md`](../README.md) |

작업 과정의 판단 근거는 `.superpowers/sdd/0001-connection-and-scan/progress.md`에 있습니다.
git에 올라가지 않는 기록이라 이 PC에만 있습니다.
