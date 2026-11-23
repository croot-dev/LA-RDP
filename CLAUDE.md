# ARDP — 개발 지침

> 이 파일은 세션마다 자동으로 읽힌다. **규칙의 «이유»는 [`docs/adr/`](docs/adr/) 에 있고,
> 규칙을 «집행하는 것»은 `tests/architecture/` 다.** 여기는 그 둘을 잇는 요약이다.
> 여기 적힌 것과 테스트가 어긋나면 **테스트가 옳다.**

---

## 0. 대전제 — 컴포넌트 아키텍처 (MSA)

**백엔드도 프론트엔드도 «컴포넌트»로 구성된다. 컴포넌트는 각자 독립적으로 가동되고,
서로는 오직 API 로만 만난다.**

이 문장에서 세 가지가 따라 나온다. 어떤 코드를 쓰든 이 셋을 먼저 통과시킨다.

| | 뜻 | 위반의 모양 |
|---|---|---|
| **독립 가동** | 형제 컴포넌트가 하나도 안 떠 있어도 자기 혼자 뜬다 | 기동 시 형제에 연결을 시도하고 실패하면 죽는다 |
| **독립 빌드** | 자기 `pyproject.toml` 에 적은 것만으로 설치된다 | 형제가 깔아 둔 패키지로 조용히 돈다 |
| **API 로만 결합** | 경계를 넘는 호출은 전부 HTTP | 형제 모듈을 `import` 한다 |

> **`import` 가 보이면 그것은 컴포넌트 경계가 아니다.** 형제가 필요하면 그것은
> import 대상이 아니라 **HTTP 로 부를 주소**이고, 그 주소는 `.env` 한 줄이다.

> 공유하던 것은 `doctor`/`demo` 뼈대 40줄뿐이었고, 지금은 컴포넌트마다
> `console.py` 로 한 벌씩 갖는다. 같은 코드가 넷이 되는 대가로 「형제가 하나도
> 없어도 자기 혼자 빌드되고 뜬다」를 산다. **공유 계층은 바뀌면 전원이 재배포된다**
> — 그쪽 대가가 더 크다 (규칙 8).
>
> 로그 «형식»을 맞추는 장치는 지금 없다. 갈리면 컨테이너 로그를 모아 놓고 못
> 읽는다 — 형식을 어디에 둘지는 **미정**이다.

교체 단위는 파이썬 모듈이 아니라 **컨테이너**다. 「컴포넌트를 교체한다」는
`.env` 의 URL 한 줄을 바꾸는 것이고, 그래서 우리 코드는 상대가 누구인지 모른다.

---

## 1. 컴포넌트 지도

```
브라우저(frontend/apps/portal :3000)
   │  fetch — 아는 주소는 `ardp-app-api` 하나뿐
   ▼
ardp-app-api  `ardp-app-api` :8000 ── FastAPI 리버스 프록시, gateway. 프론트는 apiclient 로 여기만 부른다
   │ httpx
   ├─▶ ardp-connector        :8100   수집            (우리 컴포넌트)
   ├─▶ ardp-extractor        :8101   파싱·청크·임베딩  (외주 컨테이너)
   ├─▶ ardp-domain-context   :8102   의미 분석·관계 분석 (외주 컨테이너)
   ├─▶ ardp-governance       :8103   판정            (우리 컴포넌트)
   ├─▶ ardp-packager         :8104   팩 봉인         (우리 컴포넌트)
   ├─▶ ardp-governance-builder :8105 governance 용어·지식 생성 (외주 컨테이너, 파이프라인 밖)
   └─▶ ardp-handler :3070   실행 상태 조회    (우리 컴포넌트)

ardp-handler ──POST /execute (httpx)──▶ 담당 컴포넌트
                      ◀── POST /callback/{run_id}?t={token} ── 담당 컴포넌트 (:3071 로 받는다)
```

**거버넌스의 방향** (위 그림은 `ardp-app-api` 의 중계 대상 목록이지 컴포넌트 간 관계가 아니다):

```
connector · extractor · domain-context · packager  ──판정 요청──▶  governance
                         domain-context  ──신규 후보 규칙 생성(사용자 승인은 UI에서)──▶  governance
```

의미 분석이 남긴 후보(`candidates.json`)를 governance 에 넣는 것은 오케스트레이터다. 의미 분석이
전부 끝나면 관계 분석 «대신» 제안 가져오기 run 을 연다. 보내기 직전에 문서마다 `candidates.json` 을
그 run 폴더(`…/candidates/{document_id}.json`)로 **서버 쪽 복사**하고
`POST /v1/proposal_import/execute` 를 보낸다 — governance 는 자기 run 폴더만 읽는다. 새 후보가 있으면
관계 분석을 검수 대기(`STANDBY`)로 연다 — 사람이 후보를 검토하고 승인해야 관계 분석이 돈다
(`contracts/interface.md` `GV-IF-002`).

의미 분석과 관계 분석은 외주 이미지 하나(`ardp-domain-context`, compose `domain-context`)가
두 모듈로 연다. 오케스트레이터 카탈로그는 두 컴포넌트(`ardp-domain-context-semantic` ·
`ardp-domain-context-relation`) 그대로다 — `component_id` 가 산출물 경로와 계보에 남기 때문이다.
카탈로그 이름과 컨테이너 이름의 짝은 `stages/table.py` 의 `CONTAINER_OF` 한 곳에 있다.

**판(gov.json)은 Job 마다 하나다.** Job 이 시작되면 오케스트레이터가 governance 에
`POST /v1/policy_snapshot/execute` 를 보내고(다른 컴포넌트와 같은 execute · 콜백), governance 는
자기 run 폴더에 gov.json 을 쓴다. 의미 분석 run 을 보내기 직전에 오케스트레이터가 그 파일을
의미 분석 `output_uri` 밑으로 **서버 쪽 복사**한다. **오케스트레이터가 S3 에 쓰는 자리는 이 둘뿐이다**
(gov.json · candidates.json). 내용을 만들거나 고치지 않는다 (`contracts/interface.md` `GV-IF-001` · `GV-IF-002`).

| 컴포넌트 | 성격 | 진입점 |
|---|---|---|
| `ardp-app-api` | 서비스 — 유일한 문. 중계만 | `uvicorn src.main:app` |
| `ardp-handler` | 일은 각 컴포넌트 API 를 불러서 진행. 각 컴포넌트간 일(=작업, 모듈)의 연결(=파이프라인)을 관리. 특정 파이프라인의 실행에 있어서 재시도와 특정 스탭의 실행결과를 보존하기 위해 dagster를 도입하여 asset 파이프라인, 컴포넌트 결과의 에셋화를 담당함 | `dagster dev -m …definitions` |
| `ardp-connector` | 서비스(:8110) — 수집. **워크스페이스 밖**(자기 락·자기 테스트) | `connector` / `python -m src serve` |
| `ardp-governance` | 서비스(:8103) — 판정. **라이브러리에서 전환해야 한다** | `python -m src` |
| `ardp-packager` | 서비스(:8104) — 팩 봉인. **라이브러리에서 전환해야 한다** | `python -m src` |
| `ardp-extractor` | 외주 이미지(:8101) — 문서 추출. **저장소에 폴더 없음** | compose `extractor` |
| `ardp-domain-context` | 외주 이미지(:8102) — 의미 분석 · 관계 분석. **저장소에 폴더 없음** | compose `domain-context` |
| `ardp-governance-builder` | 외주 이미지(:8105) — 문서에서 governance 용어 · 지식을 뽑아 LanceDB 에 쓴다. domain-context 가 `GOVERNANCE_PATH` 로 읽는다. 콜백이 아니라 status 조회라 **파이프라인 밖** — 카탈로그에 행만 있고 모듈은 없다 (`ddl/024`). **저장소에 폴더 없음** | compose `governance-builder` |

> **[`contracts/interface.md`](contracts/interface.md) 는 컴포넌트 간 인터페이스 규격의 «정본»이다.**
> 아직 못 정한 절은 「미정」으로 명시한다 — 빈 칸으로 두지 않는다.

### 컴포넌트 폴더 구조

```
backend/<컴포넌트>/
├── pyproject.toml          packages = ["src"]
├── docs/
├── scripts/
├── tests/
└── src/                    ← 코드가 «바로» 온다
    ├── __main__.py         doctor · demo
    ├── settings.py
    └── <하위 패키지>/       기능이 커지면 여기서 나눈다
```

- 컴포넌트 루트는 **`src` · `tests` · `docs` · `scripts`** 와 `pyproject.toml`.
- **`src/` 밑에 컴포넌트 이름으로 겹을 하나 더 두지 않는다.** 본보기는 `ardp-app-api`.
- 소스 루트 이름은 **네 곳이 같이 안다** — `pyproject.toml` 의 `packages` 와
  `[project.scripts]` · `Makefile` 의 `PKG_<컴포넌트>` · `files(__package__)` ·
  컴포넌트 안의 import.
- 컴포넌트 «안»의 import 는 **상대경로**다. `import src…` 는 금지 (`test_06`).
- 워크스페이스 밖(`ardp-connector`)은 적용 시점이 따로다.
- 검사가 형제 내부를 볼 때만 `tests/architecture/test_01_boundary.py` 의 `load()` 를 쓴다.
  **제품 코드는 쓰지 않는다.**

**모든 컴포넌트는 `__main__.py` 에 `doctor` · `demo` 를 갖는다**

| | 무엇에 답하나 | 규칙 |
|---|---|---|
| `__main__.py` | 「손으로 불러 볼 자리」. 없으면 사람들이 공유되지 않는 임시 스크립트를 만든다 | 라이브러리도 예외 없이 전부 갖는다 |
| `doctor` | **「내가 설 수 있는가」** — 의존하는 것(설정 · DB · 스토리지 · 형제 컴포넌트 주소)에 하나씩 닿아 본다 | 항목을 **개별로** 표시한다. 「연결 실패」 한 줄로 끝내면 셋 중 무엇이 문제인지 몰라 설정을 세 번 고친다. 실행된 venv 가 `[자기 환경]`인지 `[공유 환경]`인지 스스로 말한다 |
| `demo` | **「대표 동작을 한 번」** — 눈으로 보고 「맞다/틀리다」를 말할 수 있게 | 로그 덤프가 되면 아무도 안 본다. 그 컴포넌트가 실제로 일하는 것을 보여주는 최소 한 건 |

이름을 둘로 고정하는 이유 — 컴포넌트마다 명령이 다르면 여섯 개를 각각 외워야 한다.

> **예외 — 외주 이미지만 받는 컴포넌트는 `backend/` 에 폴더를 두지 않는다** (`ardp-extractor` ·
> `ardp-domain-context`). 이미지가 읽는 키로의 번역은 `docker-compose.yml` 의 `environment` 가 맡고,
> 「설 수 있는가」는 그 이미지의 `/health` 가 답한다.

`[project.scripts]` 는 **실제로 프로세스로 뜨는 것에만** 준다 — 라이브러리에 달면
언젠가 누군가 운영에서 그것을 돌린다. 라이브러리는 `python -m` 으로만 닿는다.

---

## 2. 개발 전제 — 어기면 `make check` 가 깨져야 함

| # | 규칙 |
|---|---|---|
| 1 | 설정은 루트 `.env` 하나. `os.environ`/`os.getenv` 금지 |
| 2 | 각 컴포넌트는 동등한 레벨의 컴포넌트를 import 하지 않는다. **예외 없다** |
| 3 | 프론트는 `ardp-app-api` 외의 주소를 모른다 |
| 4 | 네이티브 아티팩트에서 깨질 코드를 미리 잡는다 |
| 5 | 데그스타용 파이프라인은 얇다 — op지양, 에셋파이프라인, 컴포넌트의 에셋화 자산 ≤ 20줄 | 
| 6 | `ardp-app-api` 는 게이트웨이 & 외부(프론트가) 내부로 접근하는 리버스 프록시 역할을 담당한다 — 분기·저장소 접근 금지 |
| 7 | 컴포넌트마다 `doctor` 진입점이 있다 |
| 8 | **교체하는 «동안»에도 제품이 서 있다** | 
| 9 | 컴포넌트 루트는 `src`·`tests`·`docs`·`scripts`, **`src` 밑에는 코드가 바로 온다** (1장) |

> **없어진 규칙 — 「계약에 있는 기능은 단위 테스트에도 있다」 (2026-09-01)**
>
> 루트 `tests/unit/` 을 지우면서 그것을 집행하던 `test_18_interface_unit_coverage`
> 도 같이 지웠다. 검사할 대상이 없는 검사를 남기면 **빈 집합 위에서 초록**이 되고,
> 그것은 규칙이 살아 있다고 믿게 만들어 없는 것보다 나쁘다.
>
> **잃은 것을 적어 둔다** — 「계약 하나가 통째로 잊혔다」를 잡는 그물이 지금 없다.
> `contracts/interface.md` 가 인터페이스를 선언해도 아무도 짝을 요구하지 않는다.
> 되살린다면 자리는 루트가 아니라 **컴포넌트 안**이다 (`backend/<이름>/tests/`) —
> `ardp-connector` 와 `ardp-handler` 는 이미 자기 tests/ 를 갖고 있고,
> 계약을 지는 코드 옆이 그 검사의 자리다. **미정.**


### 한번 더 체크 해야할 것
- **`os.getenv` 를 썼다** → `pydantic-settings` 의 `BaseSettings` 를 쓴다. 새 키를 추가했으면
  **`.env.example` 에도 적는다.**
- **`stages/` 나 `adapters/` 에서 `dagster` 를 import 했다** → 엔진을 아는 곳은 `definitions.py` 뿐이다.
- **`ardp-app-api` 에 `if provider == …` 가 생겼다** → 그 분기는 뒤쪽 컴포넌트의 일이다.
- **`src/` 밑에 컴포넌트 이름으로 겹을 만들었다** → 없앤다 (규칙 9).
  기능을 나누는 하위 패키지(`gateway/` 같은)는 괜찮다.
- **패키지 데이터를 `files("<컴포넌트 이름>")` 으로 읽는다** → `files(__package__)` 를 쓴다.
  `__file__` 로 거슬러 올라가는 경로 계산은 대안이 아니다 (`test_08`).
- **`ardp-app-api` 가 요청/응답을 pydantic 모델로 선언** 
---

## 3. 컴포넌트 간 계약

### 파이프라인 단계 — **컨테이너는 프로세서다** 

오케스트레이터가 담당 컴포넌트에 **작업을 보내고 기다리지 않는다.** 실제 처리는
1분~1시간이고 예측 불가라서, 끝날 때까지 붙잡고 있으면 런이 실행 슬롯을 그만큼 점유한다.
정본 구현은 `backend/ardp-handler/` 의 `stages/` · `adapters/` 다.


### 핵심 관리 ID 

| 항목 | 내용 |
|---|---|
| `job_id` | 사용자가 UI 의 등록한 job 구분 |
| `component_id` | 백엔드 컴포넌트 구분 |
| `module_id` | 한 컨테이너(=컴포넌트)에서 api로 수행되는 모듈| 
| `run_id` |  실행 구분 ID |
| `run_type` | 실행에 필요한 파일 구분 (1-file, n-file, api, block, section 등..)| 

`run_type = (1-file, n-file, api, block, section, chunk..) 등 다양한 값을 가질 수 있다.`
값을 **늘리는 방법은 `ardp.orc_run_type` 에 INSERT**

---

### 파이프라인과 다른 BO 계약 — 헬스 체크 & 작업 등록 및 콜백
```
오케스트레이터                                        백엔드 컨테이너
     │                                                      │
     │  ①  GET /health                                      │  "지금 일 받을 수 있나?"
     │ ────────────────────────────────────────────────────▶│
     │ ◀────────────────────────────────────────────────────│  200 "받을 수 있다"
     │                                                      │
     │  ②  POST /main/execute                               │  "작업수행 요청.
     │     { input_uri, output_uri, callback_url }          │   callback_url 안내"
     │ ────────────────────────────────────────────────────▶│
     │ ◀────────────────────────────────────────────────────│  202 "OK" 
     │                                                      │
     │        ▓▓▓  여기서 HTTP 연결이 끊긴다  ▓▓▓              │ 
     │                                                      │
     │        (오케스트레이터는 다음 건을 보낸다)            │  ▓▓▓ 모듈작업 수행 ▓▓▓
     │                                                      │
     │  ③  POST {callback_url}                              │  "작업했다. 결과 안내"
     │     { status, status_msg,                            |
     |        output_uri, component_version }                │
     │ ◀────────────────────────────────────────────────────│  ← **결과확인 해라**
     │ ────────────────────────────────────────────────────▶│  결과 "확인"
```

### `GET /health`
컴포넌트는 독립적으로 실행가능. 내부 health 만 체크.
| 코드 | 뜻 | 오케스트레이터가 하는 일 |
|---|---|---|
| **200** | 서비스가 떠잇다 + 작업 요청을 받을 수 있다 | orchestrator가 컴포넌트에 작업 보냄 |

응답 본문 (모든 컴포넌트 공통, status, component, component_version):

```json
{ "status": "ok", "component": "ardp-connector", "component_version": "0.4.1" }
```

### 작업 등록 및 콜백 
실행 경로는 **`/v1/{module_id}/execute` 와 `/{module_id}/execute` 두 형태를 허용**한다 (2026-10-06).
컴포넌트는 하나만 열고, 오케스트레이터가 `/v1` 을 먼저 부른 뒤 404 면 다른 형태로 부른다.
`/health` 는 어느 쪽이든 루트다. 정본은 [`contracts/interface.md`](contracts/interface.md) §2.2.
```
① 작업등록   POST [/v1]/module_id(전체작업(main), 개별작업1(main에 포함한 개별실행모듈), 개별작업2,...)/execute
           { "input_uri": "s3://ardp/job/{job_id}/{component_id}/{run_id}/2146252.pdf", 또는 "s3://ardp/job/{job_id}/{component_id}/{run_id}/"
             "output_uri": "s3://ardp/job/{job_id}/{component_id}/{run_id}/",
             "callback_url": "http://orchestrator:3071/callback/{run_id}?t={token}",
             "parameters": {run 실행시 필요한 옵션 조정} }
        →  202 Accepted   { "accepted": true, "component_version": "0.1.0" }
```
```
② 콜백   POST {callback_url}          ← 작업이 «끝났을 때» 컨테이너가 부른다
           { "status": (COMPLETED, FAILED),
             "status_msg": {LINEAGE_INFO, FAILED_MSG}
             "output_uri": "s3://ardp/job/{job_id}/{component_id}/{run_id}/result_2146252.pdf",
             "component_version": "0.1.0"
            }
        →  200   { "ok": true }                    
```

### `ardp-app-api` 중계

- `ardp-app-api` 는 컴포넌트 API 를 **중계**한다. 컴포넌트의 주소는 `ardp-app-api` 만 안다.
- **`ardp-app-api` 에도 로직은 있다 — 어떤 로직인지가 규칙이다.** 인증 · 라우팅 표 · 관측 트레이스의
  뿌리 · 레이트리밋 · 에러 응답 형식 · CORS 는 `ardp-app-api` 의 일이고, 한 곳에 모으는 것이 `ardp-app-api` 를
  둔 이유다. 금지되는 것은 **도메인 로직**이다 — 공급자별 분기(`if provider == …`),
  저장소 직접 조회, 응답 가공. 그것이 들어오면 `ardp-app-api` 는 프록시가 아니라 또 하나의 백엔드다.
- 중계 경로는 **표로 선언**한다 (`CONNECTOR_ROUTES` 형태). 손으로 열두 번 적지 않는다.
- **응답 스키마는 `ardp-app-api` 가 «선언»한다** 런타임에 응답 모양을 확인하는 곳이 `ardp-app-api` 밖에 없다.
  `ardp-app-api` 의 응답 모델이 `backend/{컴포넌트명}/docs/contract/openapi.json` 으로 나가고 프론트는 거기서 타입을 생성한다.

---
## 4. 프론트엔드
Next.js 하나(`frontend/apps/portal`)가 **화면만** 담는다. **BFF 는 없다** — Route Handlers ·
Drizzle · `server/gateways` 를 제거했고, 되살리지 않는다.

- 화면은 `app/(ui)/` 에, 백엔드 호출은 `lib/api/` 에 둔다. **`features/` 는 없앴다** —
  기능 폴더가 실제로는 API 호출의 집합이었고, 화면은 `app/` 라우팅이 이미 나누고 있어 겹이 두 벌이었다.
- **`ardp-app-api` 주소는 `lib/api/client.ts` 한 곳에서만 읽는다.** 화면이 각자 `fetch('http://…')` 하면
  `ardp-app-api` 를 옮길 때 몇 군데를 고쳐야 하는지 아무도 모르게 된다. CI 가 `lib/` 밖의 절대 URL 을 금지한다.
- 브라우저 번들에 들어가는 설정은 `NEXT_PUBLIC_ARDP_` 접두사를 쓰고 **`.env.example` 에 적는다** (규칙 2).
- **자격증명을 번들에 넣지 않는다.** 인증은 `ardp-app-api` 의 일이고, 화면은 세션을 표시하고
  라우팅할 뿐이다.
- 백엔드 타입은 **손으로 쓰지 않는다.** `@ardp/api-client` 가 `frontend/packages/api-client/openapi.json` 에서
  생성된다.
- **zod 를 쓰지 않는다.** `ardp-app-api` 가 API 서버로서 응답 스키마를 관리하고 그것이
  `frontend/packages/api-client/openapi.json` 으로 나오므로, 프론트가 스키마를 한 벌 더 적을 이유가 없다.
  스키마가 두 곳이면 `ardp-app-api` 가 필드를 늘릴 때마다 프론트도 고쳐야 하고, 안 고치면
  **프론트가 조용히 필드를 떨어뜨린다.**
  → 그 대신 **`ardp-app-api` 가 뒤쪽 응답을 검증할 책임을 진다** (3장 `ardp-app-api` 중계 참고).
  화면은 생성된 타입을 믿고 쓴다.
- UI 전용 상태(저장한 검색 · 대시보드 배치 · 사용자 설정)가 필요하면 **`ardp-app-api` 뒤의 API 로 올린다.**
  Next 서버에 DB 를 다시 붙이지 않는다.
- 독립 배포가 필요한 화면이 생기면 **`frontend/apps/<새 앱>`** 으로 만든다.
  그때도 아는 백엔드 주소는 `ardp-app-api` 하나다.
- ESLint · Prettier · tsconfig 는 `@ardp/coding-convention` 이 정본이다. 앱에서 다시 선언하지 않는다.

---
## 5. 설정 — `.env` 하나
```
.env  ─────►  각 컴포넌트가 pydantic-settings 로 «직접» 읽는다
```
- 소스는 **루트 `.env` 하나**다. 모듈 안에 설정 파일을 두지 않는다.
- 키를 추가하면 **`.env.example` 도 같이** 늘린다.
- 접두사는 `ARDP_`, 프론트 공개 값은 `NEXT_PUBLIC_ARDP_`.
- 컴포넌트 주소는 `ARDP_<이름>_URL` 이다 — `ARDP_CONNECTOR_URL` · `ARDP_EXTRACTOR_URL` ·
  `ARDP_DCE_URL`(domain-context — 두 모듈이 같은 주소) · `ARDP_GOVERNANCE_URL` · `ARDP_PACKAGER_URL` ·
  `ARDP_GD_URL`(governance-builder — 어간이 이름과 다르다, `meaning.toml` 의 `env_stem`).
  **이 한 줄이 컴포넌트 교체 지점이다.**
  이름은 **컴포넌트 이름과 같다.** 단계 이름(`PARSER`·`CHUNKER`·`EMBEDDER`·`ANALYZER`)으로
  키를 만들면 컴포넌트 하나가 여러 단계를 맡을 때 주소가 여러 벌이 되고, 어느 것이 실제로
  쓰이는지 아무도 모르게 된다. **그 넷은 삭제한다** — `.env.example` 에 아직 남아 있으면
  같이 지운다 ([docs/architecture.md](docs/architecture.md) §9).
- `ARDP_CONNECTOR_ALLOWED_ROOTS` 는 **보안 경계**다. 비어 있으면 «전부 허용»이 아니라 **전부 거절**.
- 모든 설정값은 `.env` 로 관리한다. **코드에 하드코딩된 주소가 있으면 안 된다** —
  「컴포넌트 교체 = `.env` 한 줄」이라는 말이 그 순간 거짓이 된다.
  예외는 딱 둘이다: `Makefile` 의 개발 기본값(`API_PORT ?= 8000`)과 `.env.example`.
  **테스트 픽스처도 예외가 아니다** — 거기 박힌 주소는 「어디까지 설정으로 바뀌는가」를 가린다.
- **사용하지 않는 설정값은 존재해선 안 된다.** `test_02` 는 지금 한 방향만 본다
  (코드가 읽는데 `.env.example` 에 없는 키). 반대 방향(`.env.example` 에 있는데 아무도 안 읽는 키)은
  아직 아무도 안 잡는다 — 키를 지울 때는 손으로 확인한다.

상태 있는 것(Postgres · SeaweedFS · FTP)은 **루트 `docker-compose.yml` 의 인프라 서비스**로 뜬다
(`make infra-up`, 로컬과 개발서버가 같다 — `infra/README.md`). 앱 코드는 «어느 인프라»인지 모른다 —
추상화 계층을 얹지 않고, 아는 것은 `.env` 의 접속 정보뿐이다.

---
## 6. 환경과 명령
**환경은 두 벌이다** 둘 다 필요하다.

- 루트 `.venv` — **검사용.** 테스트·lint 가 모듈을 가로질러 보므로 전부 한곳에 있어야 한다.
- `backend/<모듈>/.venv` — **런타임용.** 「선언하지 않은 의존성」을 잡는 유일한 장치.
- 락파일은 **하나**(`uv.lock`)다. 모듈에 `uv.lock` 이 생기면 버전이 갈리기 시작한 신호다.
- 어느 환경에서 돌리든 설정의 출처는 **루트 `.env` 하나**다 (5장). 모듈 venv 로 들어간다고
  해서 그 모듈 폴더의 설정 파일을 읽지 않는다.

```bash
make install          # 검사용 루트 .venv
make install-modules  # 모듈별 런타임 .venv
make infra-up         # Postgres(DB 둘) + SeaweedFS + FTP — 루트 docker-compose.yml 의 인프라 서비스만
make doctor           # 여섯 컴포넌트가 «자기 환경에서» 서는가  ← 배포 전 확인의 실체
make check            # lint → architecture → unit → contract → e2e
make dev              # `ardp-app-api`(:8000) + 화면(:3000)
make ui               # Dagster UI (:3070)
```

- `doctor` 출력의 **`[자기 환경]`** 표시를 확인한다. `[공유 환경]` 에서 나온 초록은
  「배포 가능」이 **아니다.**
- 계약 검사는 인프라가 없으면 **실패가 아니라 skip** 이다. 실패로 바꾸지 않는다 —
  실패로 두면 인프라 없이 작업하는 사람이 그 파일을 지운다.
- Windows 는 Git Bash / MSYS2 에서 `make` 를 돈다. Python 3.11 · `uv` · Node 22 · `pnpm`.

---