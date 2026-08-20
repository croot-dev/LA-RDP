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
> 예외는 `ardp.core` 하나뿐이고, **그 예외는 203줄이다** (1장 참고) —
> 전원이 공유하는 것은 `doctor`/`demo` 뼈대(`ardp.core.cli`)와
> 로깅 형식(`ardp.core.log`) 둘뿐이다.

교체 단위는 파이썬 모듈이 아니라 **컨테이너**다 (ADR 0004). 「컴포넌트를 교체한다」는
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
   ├─▶ ardp-domainAgent      :8102   의미·관계 분석    (외주 컨테이너)
   ├─▶ ardp-governance       :8103   판정            (우리 컴포넌트)
   ├─▶ ardp-packager         :8104   팩 봉인         (우리 컴포넌트)
   └─▶ ardp-app-orchestrator :3070   실행 상태 조회    (우리 컴포넌트)

ardp-app-orchestrator ──StepDispatcher(httpx)──▶ 담당 컴포넌트
```

**거버넌스의 방향** (위 그림은 `ardp-app-api` 의 중계 대상 목록이지 컴포넌트 간 관계가 아니다):

```
connector · extractor · domainAgent · packager  ──판정 요청──▶  governance
                                    domainAgent  ──신규 후보 규칙 생성(사용자 승인은 UI에서)──▶  governance
```

넷 모두 거버넌스 판정을 **입력으로 받는다.** 거버넌스의 규칙·기준을 **바꾸는 것은
domainAgent 하나뿐**이다. 다른 컴포넌트가 거버넌스에 쓰기 시작하면 판정 기준의
출처가 여럿이 되고, 「왜 이렇게 판정됐나」에 답할 수 없게 된다.

| 컴포넌트 | 패키지 | 성격 | 진입점 |
|---|---|---|---|
| `ardp-core` | `ardp.core` | **공용 뼈대** — 실제로 여섯이 공유하는 것만. `doctor`/`demo` 뼈대와 로깅 형식 **둘뿐이고 203줄이다**. 계약은 여기 없다 | `python -m ardp.core` |
| `ardp-app-api` | `ardp.app.api` | 서비스 — 유일한 문. 중계만 | `uvicorn ardp.app.api.main:app` |
| `ardp-app-orchestrator` | `ardp.app.orchestrator` | 서비스 — Dagster 배선. `@op`·`@asset`·`@job`·`@sensor` 로 **순서와 트리거만** 정하고, 일은 각 컴포넌트 API 를 불러 시킨다. 상태 기계(`state.py`)와 호출 계약(`adapters/protocol.py`)을 **자기가** 갖는다 | `dagster dev -m …definitions` |
| `ardp-connector` | `ardp.connector` | 서비스 — 수집 | `ardp-connector` / `python -m ardp.connector serve` |
| `ardp-governance` | `ardp.governance` | 서비스(:8103) — 판정. **라이브러리에서 전환해야 한다** | `ardp-governance` / `python -m ardp.governance serve` |
| `ardp-packager` | `ardp.packager` | 서비스(:8104) — 팩 봉인. **라이브러리에서 전환해야 한다** | `ardp-packager` / `python -m ardp.packager serve` |

> **아직 코드에 없는 것** — governance · packager 의 FastAPI 표면(`/health` · `/jobs` ·
> `/jobs/status`)과 `[project.scripts]`. 지금은 라이브러리라 프로세스로 뜨지 못한다.
> **대전제(독립 가동 · API 로만 결합)를 이 둘이 아직 안 지킨다** — 전환이 끝나야 지도가 참이 된다.

### `ardp-core` 의 역할 — **작을수록 좋다**

**core 에 두어도 되는 것은 «둘 이상이 실제로 같은 파이썬 객체를 쓰는 것»뿐이다.**

이 기준을 실측에 대 본 결과가 이 절의 근거다 (2026-08-20). 「오가는 값의 계약」이라며
넣어 둔 것이 전부 **한 모듈만** import 하고 있었다 — `Status`·`PipelineFile`·
`JobSubmission` 은 오케스트레이터만, `Decision` 은 governance 만, `Connection`·`Job`·
`Direction` 은 **0곳**(connector 는 자기 것을 쓴다). 그래서 전부 소유자에게 옮겼다.

> **「오가는 값」과 「공유하는 객체」는 다른 말이다.**
> 컴포넌트끼리는 **HTTP + JSON** 으로 만난다 (ADR 0012). 받는 쪽이 외주 컨테이너면
> 애초에 우리 파이썬을 import 할 수 없다. 그러면 그 dataclass 는 **보내는 쪽 혼자의
> 편의**이지 공유 계약이 아니다. 계약의 정본은 `contracts/interface.md` 다.

| core 에 남는다 | core 에 두지 않는다 |
|---|---|
| `doctor`/`demo` 뼈대 (`ardp.core.cli`) — **여섯이 실제로 쓴다** | 한 컴포넌트만 쓰는 타입 — 그 모듈 안에 둔다 |
| 로깅 형식 (`ardp.core.log`) — **형식이 갈리면 모아 놓고 못 읽는다** | HTTP 로 주고받는 값의 dataclass — 보내는 쪽이 갖는다 |
| 「만들지 «않은» 것의 근거」 (`non_ports.yaml`) | 관측 SDK · exporter — 조립하는 곳의 일 (규칙 9) |
| | 인프라 라이브러리 (`boto3` · `psycopg` · `fastapi`) — 규칙 1 |
| | 단계를 «실행하는» 코드 — 담당 컴포넌트의 일 |
| | 포트 번호 · 주소 — 설정이고 자리는 `.env` (규칙 2) |

**애매하면 컴포넌트 안에 두고 시작한다.** core 는 바뀌면 여섯을 전부 재배포해야 하고
(ADR 0011 §2), 그 경로가 곧 커밋 충돌 지점이 된다. **잘못 올린 것의 비용이 잘못
내린 것보다 크다.** 다섯 줄짜리 헬퍼는 공유하지 말고 복사한다 — 실제로
`parse_or_none` 이 그렇게 복사되어 있다.

> **옛 실행 모델은 2026-08-20 에 전부 사라졌다** — `contract/` · `pipeline/` ·
> `context.py` · `domain/` · `ports/` · `observability.py`. `StepRequest → StepManifest`
> 동기 호출 모델의 것이었고 ADR 0012 로 대체됐다. core 는 **1,614줄에서 203줄**이 됐다.
> 무엇이 어디로 갔는지는 [`docs/components/ardp-core/drift.md`](docs/components/ardp-core/drift.md)
> 의 닫힌 항목 여덟 개에 있다.
>
> **로깅이 그 자리에 새로 들어왔다** — `ardp.core.log`. 여섯이 같은 형식으로 찍고,
> **레벨은 컴포넌트가 `.env` 에서 읽어 넘긴다** (core 는 설정을 읽지 않는다, 규칙 2).
> 분산 추적을 얹지 않은 이유는 `non_ports.yaml` 의 `TelemetryPort` 항목에 있다.

> **`contracts/interface.md` 와의 관계** — 그쪽이 계약의 정본이고, 각 컴포넌트가
> 자기 표현을 «따로» 갖는다. 외주 컨테이너는 우리 파이썬을 import 할 수 없으므로
> 그들에게는 그 문서가 유일한 계약이다.
> **`interface.md` 는 아직 «초안»이다** — 외주와 합의되기 전까지 확정본이 아니다.
> 그래서 구현이 거기 어긋나 있어도 「구현이 틀렸다」로 단정하지 않는다.
> 차이는 그 컴포넌트의 `drift.md` 에 적고 회의에서 정한다.

**모든 컴포넌트는 `__main__.py` 에 `doctor` · `demo` 를 갖는다** (ADR 0010).

| | 무엇에 답하나 | 규칙 |
|---|---|---|
| `__main__.py` | 「손으로 불러 볼 자리」. 없으면 사람들이 공유되지 않는 임시 스크립트를 만든다 | 라이브러리도 예외 없이 전부 갖는다 |
| `doctor` | **「내가 설 수 있는가」** — 의존하는 것(설정 · DB · 스토리지 · 형제 컴포넌트 주소)에 하나씩 닿아 본다 | 항목을 **개별로** 표시한다. 「연결 실패」 한 줄로 끝내면 셋 중 무엇이 문제인지 몰라 설정을 세 번 고친다. 실행된 venv 가 `[자기 환경]`인지 `[공유 환경]`인지 스스로 말한다 |
| `demo` | **「대표 동작을 한 번」** — 눈으로 보고 「맞다/틀리다」를 말할 수 있게 | 로그 덤프가 되면 아무도 안 본다. 그 컴포넌트가 실제로 일하는 것을 보여주는 최소 한 건 |

이름을 둘로 고정하는 이유 — 컴포넌트마다 명령이 다르면 여섯 개를 각각 외워야 한다.

`[project.scripts]` 는 **실제로 프로세스로 뜨는 것에만** 준다 — 라이브러리에 달면
언젠가 누군가 운영에서 그것을 돌린다. 라이브러리는 `python -m` 으로만 닿는다.

---

## 2. 절대 규칙 — 어기면 `make check` 가 깨진다

| # | 규칙 | 집행 |
|---|---|---|
| 1 | `ardp-core` 는 인프라를 모른다 (boto3·psycopg·fastapi 금지) | `test_01_boundary` |
| 2 | 설정은 루트 `.env` 하나. `os.environ`/`os.getenv` 금지 | `test_02_config` |
| 3 | 오케스트레이터를 지워도 파이프라인이 선다 | `test_03_orchestrator_free` |
| 4 | 모듈은 형제를 import 하지 않는다 (`ardp.core` 만 예외) | `test_06_module_independence` |
| 5 | 프론트는 `ardp-app-api` 외의 주소를 모른다 | `test_05_frontend_boundary` |
| 6 | 네이티브 아티팩트에서 깨질 코드를 미리 잡는다 | `test_08_native_artifact` |
| 7 | 오케스트레이터는 얇다 — op ≤ 12줄, 자산 ≤ 20줄 | `test_09_orchestrator_thinness` |
| 9 | 관측 SDK 는 조립하는 곳에만. core 는 API 만 안다 | `test_11_observability` |
| 10 | `ardp-app-api` 는 리버스 프록시다 — 분기·저장소 접근 금지 | `test_12_api_is_a_proxy` |
| 11 | 컴포넌트마다 `doctor` 진입점이 있다 | `test_13_component_entrypoints` |
| 12 | **교체하는 «동안»에도 제품이 서 있다** | 9개 중 1개만 존재 — [ADR 0011](docs/adr/0011-replaceable-without-downtime.md) |

### 규칙 12 — 교체해도 제품은 서 있다 ([ADR 0011](docs/adr/0011-replaceable-without-downtime.md))

**대전제가 「독립 가동」이라면 규칙 12 는 「교체하는 «동안»에도」다.** 교체가 가능한 것과
교체 중에 제품이 서 있는 것은 다른 문장이고, 후자가 설계되지 않으면 전자는 이론이다.

**「down 된다」는 두 가지이고 위험한 쪽은 조용한 쪽이다.**

| | 무엇이 안 되나 | 누가 아나 |
|---|---|---|
| 가용성 | 화면이 안 뜬다 · 502 | **즉시 안다** |
| **진행 중 작업의 보존** | 화면은 멀쩡한데 처리 중이던 파일이 `FAILED` 로 죽는다 | **아무도 모른다** |

컴포넌트 교체는 첫째를 거의 안 건드리고 **둘째를 정확히 파괴한다.**

#### 원칙 — 「나쁜 순간」을 실패가 아니라 «아직»으로 다룬다

| 신호 | 다루는 법 |
|---|---|
| 429 (백프레셔) · **연결 거부 · 타임아웃** | **실패가 아니다.** 재시도 횟수를 올리지 않고 다음 주기에 다시 낸다 |
| 5xx | 실패다 — 있는데 깨졌다 |
| 4xx | 실패다 — 요청이 틀렸다 |

**연결이 안 되는 것과 연결됐는데 500 을 받는 것은 다른 사건이다.** 앞엣것은 「지금 없다」,
뒤엣것은 「있는데 고장」. 무중단은 앞엣것에만 걸려 있다.

#### 층마다 지킬 것

| 층 | 규칙 |
|---|---|
| **컴포넌트** | 무상태 · 발급한 작업번호가 재시작을 견딘다 · SIGTERM 에 진행 중 응답은 끝낸다 · `/health` 가 「받을 수 있는가」에 답한다 · 같은 `output_uri` 에 두 번 써도 안전하다 |
| **`ardp-core`** | **여기만 무중단이 «불가능»하다** — 바뀌면 여섯이 전부 재배포된다. 그래서 **첫째 방어는 «작게 유지하는 것»**이다 (1장). 남는 것은 앞뒤 호환으로만 바꾼다: 필드 추가는 optional+기본값, 삭제·의미변경 금지, **모르는 enum 값을 만나도 죽지 않는다** |
| **오케스트레이터** | 진행 상태는 DB 에 · 선점은 만료로 회수 · **연결 거부는 `attempt_count` 를 올리지 않는다** · **성공하면 `attempt_count` 를 리셋한다** |
| **`ardp-app-api`** | 유일한 단일 장애점이다. 무상태 · `replicaCount ≥ 2` · 뒤가 죽어도 502 만 내고 자기는 안 죽는다 · 읽기 화면은 뒤가 없어도 빈 채로 뜬다(`apiOr`) |
| **배포** | `readiness` ≠ `liveness` · `maxUnavailable: 0` · PDB · `terminationGracePeriod` ≥ 최대 요청 시간 |

> **모르는 값을 만났을 때의 답은 「죽는다」가 아니라 「모른다고 말하고 넘긴다」다.**
> 롤링 중에는 옛 컴포넌트와 새 컴포넌트가 같이 떠 있다. 어떤 컴포넌트도 자기가 담당하지
> 않는 단계 이름 때문에 죽을 이유가 없다 — 담당이 아니면 그냥 자기 일이 아닌 것이다.

#### 지금 깨져 있는 곳

**이 규칙은 아직 집행되지 않는다** (테스트 9개 중 1개만 존재, ADR 0011 참고).
그리고 코드에 실제 결함이 있다:

| 어디 | 무엇 |
|---|---|
| `StepName.parse()` | 모르는 단계 이름에 `ValueError`. 새 단계를 추가하면 **옛 컴포넌트가 죽는다** |
| `deploy/chart/` | **존재하지 않는다.** `make deploy`·`make template` 이 부르는데 없다. 무중단 설정이 놓일 자리 자체가 없다 |
| `deploy/values/*.yaml` | ADR 0004 로 사라진 `profile` 이 남아 있고, connector·governance·packager 항목이 없다 |

### 자주 걸리는 것

- **`os.getenv` 를 썼다** → `pydantic-settings` 의 `BaseSettings` 를 쓴다. 새 키를 추가했으면
  **`.env.example` 에도 적는다.**
- **모듈 안에 `application.yaml`·`component.yaml` 을 만들었다** → `.env` 로 관리.
- **`ardp.core` 에 새 dataclass 를 넣었다** → 둘 이상이 «실제로» 그 객체를 쓰는지 세어 본다.
  아니면 그 컴포넌트 안이다 (1장). HTTP 로 오가는 값은 공유 객체가 아니다.
- **`stages/` 나 `adapters/` 에서 `dagster` 를 import 했다** → 엔진을 아는 곳은 `definitions.py` 뿐이다 (규칙 3).
- **`ardp-app-api` 에 `if provider == …` 가 생겼다** → 그 분기는 뒤쪽 컴포넌트의 일이다.
- **`ardp-app-api` 가 요청/응답을 pydantic 모델로 다시 선언했다** → 계약은 컴포넌트가 소유한다.
  `ardp-app-api` 가 본문을 열면 필드가 늘 때마다 `ardp-app-api` 도 고쳐야 하고, **안 고치면 조용히 떨어뜨린다.**

---

## 3. 컴포넌트 간 계약

### 파이프라인 단계 — 제출과 폴링은 나뉜다

오케스트레이터가 담당 컴포넌트에 **작업등록을 보내고 기다리지 않는다.** 실제 처리는
1분~1시간이고 예측 불가라서, 끝날 때까지 붙잡고 있으면 런이 실행 슬롯을 그만큼 점유한다.
정본 구현은 `backend/ardp-app-orchestrator/` 의 `stages/` · `adapters/` 다.

```
제출  POST /jobs         {input_uri, output_uri}        → {job_id}   ← 작업번호만 받는다
조회  POST /jobs/status  {job_ids: [... 최대 500]}      → {jobs: [{job_id, state, output_uri, component_version, error}]}
건강  GET  /health                                       → 200
```

| 규칙 | 왜 |
|---|---|
| **조회는 벌크, 제출은 건당** | 건당 조회는 규모를 못 버틴다 (10만 건 × 2분 주기 = 초당 800 요청) |
| **산출물 위치는 «우리가» 정해 넘긴다** (`output_uri`) | 중복 제출이 생겨도 같은 자리에 같은 결과가 쓰인다 → 외주에 멱등키를 요구하지 않아도 된다 |
| **429 는 실패가 아니다** | 정상적인 백프레셔다. `Overloaded` 로 구분해 재시도 횟수를 올리지 않는다 — 안 그러면 외주가 잠깐 바빴다는 이유로 3회 만에 FAILED 로 격리된다 |
| **제출량은 in-flight 예산으로 제한** | `*_SUBMITTED` 상태의 행 수가 곧 「외주가 물고 있는 작업 수」다. 외주에 물어볼 필요가 없다 |
| **`component_version` 을 응답에 실을 의무** | 없으면 계보가 「기록」이 아니라 「사후 추정」이 된다. 이것이 협상 조건이다 |
| **응답에 데이터를 싣지 않는다** | 산출물은 오브젝트 스토리지에 쓰고 주소만 돌려준다 |
| **부분 성공을 성공으로 보고하지 않는다** | 237건 중 200건만 처리하고 succeeded 를 주면 팩을 열어 봐야 안다 |

**전이는 DB status 로만 이어진다.** 단계가 다음 단계에 값을 넘기지 않는다 —
파일 한 행의 `status` 컬럼이 바뀌는 것이 곧 전이다.

```
DISCOVERED → INGESTED → EXTRACT_SUBMITTED → EXTRACTED
           → ANALYZE_SUBMITTED → ANALYZED → DELIVERED   (실패는 FAILED)
```

- 대상 선점은 **`FOR UPDATE SKIP LOCKED` + 즉시 커밋**. 잠금을 1초 안에 놓아야 다른 런이 굶지 않는다.
- 죽은 런이 물고 있던 작업은 `stale_claim_minutes` 만료로 **자동 회수**한다. 별도 청소 작업을 두지 않는다.
- 콜백과 폴링이 **둘 다** 전이할 수 있다. 갈라지지 않는 이유는 양쪽이 같은 조건부
  UPDATE(`WHERE status = 제출상태`)를 거치기 때문이다 — 먼저 반영되는 쪽만 이긴다.
  **별도 잠금을 만들지 말 것.**
- 콜백이 유실돼도 백오프가 지나면 폴링이 다시 집는다. **영구 정지는 없다.**

**규칙 3(오케스트레이터를 지워도 파이프라인이 선다)은 이 모델에서도 산다** — 단, 지키는
방법이 바뀐다. 전이 로직은 `stages/` 의 평범한 함수에 있고 `dagster/` 는 그것을 부르는
얇은 배선일 뿐이다. **`dagster` 를 import 하는 곳이 `dagster/` 폴더 하나로 보이는 것**이
그 규칙의 실체다. 배치는 [ADR 0012](docs/adr/0012-execution-unit-job-file.md) §6 을 따른다.

### `ardp-app-api` 중계

- `ardp-app-api` 는 컴포넌트 API 를 **중계**한다. 컴포넌트의 주소는 `ardp-app-api` 만 안다.
- **`ardp-app-api` 에도 로직은 있다 — 어떤 로직인지가 규칙이다.** 인증 · 라우팅 표 · 관측 트레이스의
  뿌리 · 레이트리밋 · 에러 응답 형식 · CORS 는 `ardp-app-api` 의 일이고, 한 곳에 모으는 것이 `ardp-app-api` 를
  둔 이유다. 금지되는 것은 **도메인 로직**이다 — 공급자별 분기(`if provider == …`),
  저장소 직접 조회, 응답 가공. 그것이 들어오면 `ardp-app-api` 는 프록시가 아니라 또 하나의 백엔드다.
- 중계 경로는 **표로 선언**한다 (`CONNECTOR_ROUTES` 형태). 손으로 열두 번 적지 않는다.
- **응답 스키마는 `ardp-app-api` 가 «선언»한다** ([ADR 0009 §3 개정](docs/adr/0009-api-as-gateway.md)).
  프론트에서 zod 를 없앴으므로 런타임에 응답 모양을 확인하는 곳이 `ardp-app-api` 밖에 없다.
  `ardp-app-api` 의 응답 모델이 `contracts/openapi.json` 으로 나가고 프론트는 거기서 타입을 생성한다.
  **`ardp-app-api` 는 「검열하는 문」이 아니라 「선언하고 감시하는 문」이다** — 지나가는 것을 줄이지
  않고, 약속과 다른 것이 지나가면 소리를 낸다:

  | | 규칙 |
  |---|---|
  | 선언하지 **않은** 필드 | `extra="allow"` 로 **그대로 통과.** 컴포넌트가 필드를 늘렸는데 `ardp-app-api` 를 안 고쳤다고 그 필드가 사라지면 안 된다 |
  | 선언한 필드가 없거나 타입이 틀림 | **502.** 「뒤가 계약을 어겼다」는 조용히 `null` 을 채울 일이 아니다 |
  | 요청 본문 | 그대로 넘긴다. 손대지 않는다 |

  계약이 컴포넌트와 `ardp-app-api` 두 곳에 생기는 대가는 남는다. 그것을 갚는 장치가
  [`contracts/interface.md`](contracts/interface.md) 를 **정본**으로 두는 것이다 —
  둘은 「복제」가 아니라 「같은 것의 두 표현」이고, 어긋나면 문서가 옳다.
- **오류가 계약이다** — 컴포넌트의 4xx 는 그대로 4xx, 컴포넌트가 안 뜨면 502.
  4xx 를 500 으로 바꾸면 「고객 입력이 틀렸다」가 「우리가 깨졌다」로 보인다.
- **작업 제출·폴링 경로는 `ardp-app-api` 에 열지 않는다.** 그것은 오케스트레이터가 보내는 자리다.
  `ardp-app-api` 가 여는 것은 화면이 부르는 것(연결 등록 · 스캔 · Job 생성 · 상태 조회)뿐이다.
- `/health` 는 `ardp-app-api` 자신만 말한다. 뒤쪽을 모아 보여주면 `ardp-app-api` 의 건강이 컴포넌트의 건강에 묶인다.
- 죽은 라우트는 **되살리지 않고 지운다.** 500 을 내는 라우트를 남기면 화면이 그것을 상태로 다룬다.

> **정해진 것 (2026-08-19)** — 위 제출/폴링 방식을 채택한다.
> **실행 단위는 `job_id × file_id`** 이고, 단계 호출은 **비동기 제출/폴링**이다.
> 따라서 현행 `run_id × partition` · `StepRequest → StepManifest` 동기 호출
> (`POST /<component>/step`)은 **대체 대상**이다. 새 코드는 위 계약으로 쓴다.
> 무엇이 어떻게 갈렸는지는 [ADR 0012](docs/adr/0012-execution-unit-job-file.md) ·
> [0013](docs/adr/0013-governance-is-a-service.md) · [0014](docs/adr/0014-connection-has-a-direction.md)
> 가 항목별로 적어 두었다. 아직 안 옮겨진 것은 각 컴포넌트의 `drift.md` 에 있다.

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
- 백엔드 타입은 **손으로 쓰지 않는다.** `@ardp/api-client` 가 `contracts/openapi.json` 에서
  생성된다.
- **zod 를 쓰지 않는다.** `ardp-app-api` 가 API 서버로서 응답 스키마를 관리하고 그것이
  `contracts/openapi.json` 으로 나오므로, 프론트가 스키마를 한 벌 더 적을 이유가 없다.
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
  `ARDP_DOMAIN_AGENT_URL` · `ARDP_GOVERNANCE_URL` · `ARDP_PACKAGER_URL`.
  **이 한 줄이 컴포넌트 교체 지점이다.**
  이름은 **컴포넌트 이름과 같다.** 단계 이름(`PARSER`·`CHUNKER`·`EMBEDDER`·`ANALYZER`)으로
  키를 만들면 컴포넌트 하나가 여러 단계를 맡을 때 주소가 여러 벌이 되고, 어느 것이 실제로
  쓰이는지 아무도 모르게 된다. 그 넷은 삭제했다.
- `ARDP_CONNECTOR_ALLOWED_ROOTS` 는 **보안 경계**다. 비어 있으면 «전부 허용»이 아니라 **전부 거절**.
- 모든 설정값은 `.env` 로 관리한다. **코드에 하드코딩된 주소가 있으면 안 된다** —
  「컴포넌트 교체 = `.env` 한 줄」이라는 말이 그 순간 거짓이 된다.
  예외는 딱 둘이다: `Makefile` 의 개발 기본값(`API_PORT ?= 8000`)과 `.env.example`.
  **테스트 픽스처도 예외가 아니다** — 거기 박힌 주소는 「어디까지 설정으로 바뀌는가」를 가린다.
- **사용하지 않는 설정값은 존재해선 안 된다.** `test_02` 는 지금 한 방향만 본다
  (코드가 읽는데 `.env.example` 에 없는 키). 반대 방향(`.env.example` 에 있는데 아무도 안 읽는 키)은
  아직 아무도 안 잡는다 — 키를 지울 때는 손으로 확인한다.

상태 있는 것(Postgres · SeaweedFS)은 **개발서버와 로컬에 이미 떠 있다.**
우리가 프로비저닝하지 않고 추상화 계층도 얹지 않는다. 아는 것은 `.env` 의 접속 정보뿐이다.

---

## 6. 환경과 명령

**환경은 두 벌이다** (ADR 0006). 둘 다 필요하다.

- 루트 `.venv` — **검사용.** 테스트·lint 가 모듈을 가로질러 보므로 전부 한곳에 있어야 한다.
- `backend/<모듈>/.venv` — **런타임용.** 「선언하지 않은 의존성」을 잡는 유일한 장치.
- 락파일은 **하나**(`uv.lock`)다. 모듈에 `uv.lock` 이 생기면 버전이 갈리기 시작한 신호다.
- 어느 환경에서 돌리든 설정의 출처는 **루트 `.env` 하나**다 (5장). 모듈 venv 로 들어간다고
  해서 그 모듈 폴더의 설정 파일을 읽지 않는다.

```bash
make install          # 검사용 루트 .venv
make install-modules  # 모듈별 런타임 .venv
make infra-up         # Postgres(둘) + SeaweedFS + otel-collector (로컬 흉내)
make doctor           # 여섯 컴포넌트가 «자기 환경에서» 서는가  ← 배포 전 확인의 실체
make check            # lint → architecture → unit → contract → e2e → codegen-check
make dev              # `ardp-app-api`(:8000) + 화면(:3000)
make ui               # Dagster UI (:3070)
make codegen          # 응답 모델 → contracts/openapi.json → api-client
```

- `doctor` 출력의 **`[자기 환경]`** 표시를 확인한다. `[공유 환경]` 에서 나온 초록은
  「배포 가능」이 **아니다.**
- 계약 검사는 인프라가 없으면 **실패가 아니라 skip** 이다. 실패로 바꾸지 않는다 —
  실패로 두면 인프라 없이 작업하는 사람이 그 파일을 지운다.
- Windows 는 Git Bash / MSYS2 에서 `make` 를 돈다. Python 3.11 · `uv` · Node 22 · `pnpm`.

---

## 7. 새 컴포넌트를 추가할 때
0. **계약이 먼저다.** 그 컴포넌트가 무엇을 맡는지, 남과 무엇을 주고받는지를
   [`contracts/interface.md`](contracts/interface.md) 에 먼저 적는다 — **거기가 정본이다.**
   파이썬 표현은 **그 컴포넌트 안에** 둔다. 「남도 쓸 것 같으니 core 에」는 하지 않는다 —
   둘 이상이 실제로 같은 객체를 쓰게 됐을 때 그때 올린다 (1장).
   포트 **번호**·주소는 코드에 두지 않는다. 자리는 `.env` 다 (규칙 2).
1. `backend/ardp-<이름>/` — `pyproject.toml` 에 **직접 쓰는 것만** 적는다. 버전은 루트가 고정한다.
2. 루트 `pyproject.toml` 의 `[tool.uv.workspace] members` · `[tool.uv.sources]` 에 등록.
3. `Makefile` 의 `MODULES` 에 추가.
4. `src/ardp/<이름>/__main__.py` 에 **`doctor` · `demo`** 를 만든다 (테이블이 있으면 `migrate` 도).
   서비스면 `[project.scripts]` 도.
5. 서비스면 **자기 `/health` · `/jobs` · `/jobs/status`** 를 연다 (`contracts/interface.md` §2).
6. **테이블이 있으면 `backend/ardp-<이름>/schema/` 에 DDL** — 아래 「스키마」 참고.
7. `.env.example` 에 `ARDP_<이름>_URL` (필요하면 `_PORT`) 추가.
8. 오케스트레이터의 담당표에 등록.
9. 화면이 부를 것이면 `ardp-app-api` 의 중계 표에 경로를 넣고 `make codegen`.
10. **`docs/components/ardp-<이름>.md`** 를 쓴다 — 아래 「문서」 참고.
11. `make install-modules && make doctor && make check`.

---

## 8. 컴포넌트마다 갖추는 것 — 스키마와 문서

컴포넌트가 «독립 배포 단위»라는 말은 **그것을 세우는 데 필요한 것이 전부 그 안에
있다**는 뜻이다. 코드만 그런 것이 아니다.

### 스키마 — 정본은 컴포넌트 안, 로컬 진입점은 `infra/`

```
backend/ardp-<이름>/schema/          ← 정본. 컨테이너 이미지에 «같이» 실린다
  001_<무엇>.sql
  002_<무엇>.sql

infra/compose/postgres/init/
  10-apply-component-schemas.sh      ← 로컬 콜드스타트에서 위를 «부른다»
```

| 규칙 | 왜 |
|---|---|
| **DDL 을 파이썬 문자열에 넣지 않는다** | 스키마를 보려고 코드를 읽게 된다. 리뷰에서 「무엇이 바뀌었나」가 diff 로 안 보인다 |
| **정본은 컴포넌트 안이다** | 컴포넌트를 교체하면 스키마 변경이 **같이** 와야 한다 (ADR 0011). 인프라 폴더에 두면 컴포넌트 버전과 스키마 버전이 갈린다 |
| **`infra/compose/postgres/init/` 에만 두지 않는다** | 거기는 **데이터 디렉터리가 비어 있을 때만** 도는 자리다. 운영에는 영원히 안 간다 — 로컬은 초록인데 배포하면 테이블이 없다 |
| **컴포넌트가 `migrate` 명령을 갖는다** | 배포 전에 그 이미지로 마이그레이션을 돌린다. 「인프라 담당자가 먼저 뭘 해줘야」 서는 컴포넌트는 독립 가동이 아니다 (ADR 0006) |
| **파일 이름이 소유를 말한다** | `job` 테이블이 오케스트레이터 폴더에 있으면 ADR 0012 §4 의 소유 결정이 코드 배치로 드러난다 |
| **앞으로만 더한다** | 컬럼 삭제·의미 변경은 파괴적이다. 새 컬럼을 더하고 한동안 둘 다 채운 뒤 지운다 (ADR 0011 §2) |

**소유표** (ADR 0012 §4 · 0014 §3):

| 테이블 | 소유 |
|---|---|
| `connection` · `scan` · `spec` · `spec_file` | `ardp-connector` |
| `job` · `job_file` · `pipeline_file` · `pipeline_file_event` | `ardp-app-orchestrator` |
| 정책 번들 | `ardp-governance` |

### 문서 — `docs/components/ardp-<이름>/`

```
docs/
├── adr/              왜 그렇게 정했는가        (결정)
├── guide/            어떻게 일하는가           (개발 «전» 가이드 · 횡단 규칙)
└── components/       이 컴포넌트가 무엇인가    (개발 «후» 사실)
        │
        └─ drift.md   그 둘의 «차이»           → 회의 안건 → ADR 수정
```

**가이드와 컴포넌트 문서의 차이를 기록하는 것이 이 구조의 핵심이다.** 안 적으면
둘 중 하나가 조용히 이긴다 — 가이드가 이기면 「문서엔 그렇게 적혀 있는데 실제로는
안 그런」 상태가 되고, 구현이 이기면 「왜 그렇게 정했는지」가 사라진다.
**어긋남 자체는 잘못이 아니다.** 만들면서 알게 되는 것이 있다. 잘못은 어긋난 채로
두는 것이다.

**폴더 안에 세 장.** 쪼개는 기준은 «수명»이다 — 아홉 절이 같은 속도로 변하지 않는다.

| 파일 | 무엇 | 언제 바뀌나 |
|---|---|---|
| `README.md` | ① 한 문장 ② **소유하는 것** ③ API 표면(링크) ④ 의존 ⑨ 관련 ADR | 거의 안 바뀐다 |
| `operating.md` | ⑤ `doctor` ⑥ `demo` ⑦ 실패 모드 ⑧ 교체할 때 | 코드 따라 바뀐다 |
| `drift.md` | 가이드와 달라진 것 (열린/닫힌 항목) | 사건마다 늘어난다 |

아홉 절이 각각 무엇에 답하는지는 [`docs/components/README.md`](docs/components/README.md).
**컴포넌트 문서는 «안쪽»을, `contracts/interface.md` 는 «바깥쪽»을 적는다** —
요청·응답 모양을 여기 다시 적지 않고 **링크한다.**

**외주 컴포넌트(`ardp-extractor` · `ardp-domainAgent`)도 이 폴더를 갖는다.**
우리가 만들지 않아도 **우리가 요구하는 것**은 우리가 적는다.

### 컴포넌트 안의 `CLAUDE.md` 는 **포인터 전용**이다

`backend/ardp-<이름>/CLAUDE.md` 는 그 폴더에서 작업할 때 자동으로 읽힌다.
그래서 **어디를 읽어야 하는지**를 놓는 자리로 쓴다.

| 둔다 | 두지 않는다 |
|---|---|
| `docs/components/<이름>/` · `contracts/interface.md` · 해당 ADR · `docs/guide/` 로 가는 링크 | **사실** — 소유표 · 규칙 · 포트 번호 · 스키마 |

사실을 적으면 `docs/` 와 같은 것이 두 곳에 생긴다. 설정을 `.env` 하나로 모은 것과
같은 이유다 — **정본이 둘이면 어느 쪽이 이겼는지 실행해 봐야 안다.**
사실이 없으면 어긋날 수가 없고, 그것이 이 제약의 값이다.
**10줄을 넘기 시작하면 사실이 새어 들어온 것이다.**

> 문서와 코드가 어긋나면 **코드가 옳다.** 단 ②(소유)만 예외다 — 소유는 결정이지
> 관찰이므로, 어긋났다면 코드가 결정을 어긴 것이다.
> **가이드와 어긋난 것은 어느 쪽도 즉시 옳지 않다** — `drift.md` 에 적고 회의에서 정한다.

---

## 9. 작업 절차

- **규칙을 바꾸려면 테스트를 먼저 고치고 [ADR](docs/adr/) 을 남긴다.** ADR 없이 테스트만 고치면
  다음 사람이 「왜 이게 허용되지?」를 코드에서 알아낼 수 없다. ADR 은 넷을 갖춘다 —
  무엇을 결정했는가 · 무엇을 포기했는가 · **틀렸다면 무엇을 보고 아는가** · 어떤 테스트가 집행하는가.
- **빈 집합 위에서 통과하는 검사는 통과가 아니다.** 목록을 순회하는 테스트를 쓰면
  「목록이 비어 있지 않다」를 같이 검사한다. 이 리포에서 실제로 두 번 있었다.
- **조용한 실패를 만들지 않는다.** 담당이 없으면 멈추고, 부분 성공을 성공이라 하지 않고,
  포트가 막히면 다른 포트로 옮겨 뜨지 않는다.
- 커밋 전 **`make check`**. `ardp-app-api` 라우트를 바꿨으면 **`make codegen`** 도.
- 문서 · 주석 · 커밋 메시지는 **한국어**로 쓴다. 기존 문서의 어조(무엇을 · 왜 · 틀렸다면
  무엇을 보고 아는가)를 따른다.
- 계약을 바꾸면 **외주가 읽는 명세**
  ([`contracts/interface.md`](contracts/interface.md))도 같이 본다 — 그쪽이 정본이다.

---

## 10. 문서 지도

| 어디 | 무엇 |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | **전체 그림** — 컴포넌트 지도 · 상태 기계 · 제출/폴링 · 소유 · 교체 (mermaid) |
| [`docs/guide/`](docs/guide/) | **개발 «전» 가이드** — 컴포넌트별로 만들기 전에 정한 것. 옛 문서는 낡아서 지웠고 새로 채운다 |
| [`docs/components/`](docs/components/) | **컴포넌트마다 폴더 하나** — 소유 · 운영 · `drift.md`(가이드와의 차이). 프론트(`portal`)도 포함 |
| [`docs/adr/`](docs/adr/) | 0004 구조 축소 · 0005 단계 디스패치 · 0006 모듈별 환경 · 0009 `ardp-app-api`(§3 개정) · 0010 진입점 · **0011 무중단 교체** · **0012 실행 단위** · **0013 거버넌스** · **0014 connection** |
| [`contracts/openapi.json`](contracts/openapi.json) | 프론트/백엔드가 공유하는 유일한 것 (생성물) |
| [`contracts/interface.md`](contracts/interface.md) | **인터페이스 명세** — 컴포넌트별 API · 상태 전이 · 외주 의무. **초안이고 외주 합의 전이다** |

**우리 리포에 없는 것** — `store-*` · `llm` · `runner` · `starter` · `autoconfigure` · `app-cli`.
지웠다 (ADR 0004). 되살리기 전에 그 ADR 을 읽는다.
`incubator/ardp-app-pipeline` 도 없다 — **`ardp-app-orchestrator` 로 승격하고 지웠다** (2026-08-20).
제출/폴링 · 선점 · 배리어는 이제 `backend/ardp-app-orchestrator/{stages,adapters}` 에 있다.

**우리가 만들지 않는 것** — `ardp-extractor` · `ardp-domainAgent`. 파이썬 모듈로 있었으나
(`extractor` · `domain-agent`) ADR 0004 로 지웠고, 지금은 **외주가 만들어 도커 이미지로 준다.**
우리가 갖는 것은 그것을 부르는 계약뿐이다.
