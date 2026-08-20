# ARDP 인터페이스 명세

- 버전: 0.2 (ADR 0012·0013·0014 반영)
- 작성일: 2026-08-19
- 상태: **초안 — 확정본이 아니다.** 외주와 합의되기 전까지 언제든 바뀐다.
  구현이 여기 어긋나 있어도 「구현이 틀렸다」로 단정하지 않는다. 각 컴포넌트의
  `docs/components/<이름>/drift.md` 에 적고 회의에서 정한다.
- 정본이 «되려는» 문서다. 합의가 끝나면 `ardp.core` 의 dataclass 와
  `contracts/openapi.json` 이 이것을 따른다.
- 배포본: `contracts/interface.docx` (이 파일에서 생성. 손으로 고치지 않는다)

---

## 0. 이 문서를 누가 읽는가

| 읽는 사람 | 무엇을 위해 |
|---|---|
| 외주 컴포넌트 개발사 | 우리가 부를 API 를 만들기 위해. **그들은 우리 파이썬 패키지를 import 할 수 없다 — 이 문서가 유일한 계약이다** |
| 프론트엔드 | `ardp-app-api` 가 여는 경로와 응답 모양 |
| 우리 백엔드 | `ardp.core` 에 무엇을 넣을지, `ardp-app-api` 가 무엇을 중계할지 |

---

## 1. 전제

**컴포넌트는 각자 독립적으로 가동되고 서로는 오직 HTTP 로만 만난다.**
컴포넌트를 교체한다는 것은 `.env` 의 주소 한 줄을 바꾸는 것이다.

```
브라우저 ──▶ `ardp-app-api`(:8000) ──▶ 각 컴포넌트
오케스트레이터 ──────────▶ 각 컴포넌트   (`ardp-app-api` 를 지나지 않는다)
```

| 컴포넌트 | 주소 설정 키 | 기본 포트 | 소유 |
|---|---|---|---|
| `ardp-connector` | `ARDP_CONNECTOR_URL` | 8100 | 우리 |
| `ardp-extractor` | `ARDP_EXTRACTOR_URL` | 8101 | 외주 |
| `ardp-domainAgent` | `ARDP_DOMAIN_AGENT_URL` | 8102 | 외주 |
| `ardp-governance` | `ARDP_GOVERNANCE_URL` | 8103 | 우리 |
| `ardp-packager` | `ARDP_PACKAGER_URL` | 8104 | 우리 |
| `ardp-app-orchestrator` | — | 3070 | 우리 |
| `ardp-app-api` | `ARDP_API_BASE_URL` | 8000 | 우리 |

**실행 단위는 `job_id × file_id` 다.** `job_id` 는 「무엇을 배포하는가」, `file_id` 는
「어느 파일인가」. 모든 산출물 경로와 상태가 이 두 축 위에 놓인다.

---

## 2. 모든 컴포넌트가 공통으로 여는 것

컴포넌트라면 예외 없이 이 셋을 연다. 하나라도 없으면 컴포넌트가 아니다.

### 2.1 `GET /health`

**자기 자신만 말한다.** 뒤쪽 컴포넌트를 모아 보고하지 않는다 — 그러면 이 컴포넌트의
건강이 남의 건강에 묶인다.

```
200 OK
{ "status": "ok", "component": "ardp-extractor", "version": "1.4.2" }
```

| 코드 | 뜻 |
|---|---|
| 200 | 요청을 받을 수 있다 |
| 503 | 떠는 있으나 의존하는 것(DB·스토리지)에 못 닿는다 |

### 2.2 `POST /jobs` — 작업 제출

**이 요청은 작업번호만 받고 끝난다.** 실제 처리가 끝날 때까지 기다리지 않는다.
처리 시간이 1분~1시간이고 예측 불가라, 붙잡고 있으면 부르는 쪽의 실행 슬롯이 그만큼 묶인다.

요청:

```json
{
  "job_id": "job-0f3a…",
  "file_id": 128374,
  "input_uri": "s3://ardp/job/job-0f3a…/raw/128374/계약서.pdf",
  "output_uri": "s3://ardp/job/job-0f3a…/extract/128374/계약서.pdf",
  "parameters": {}
}
```

| 필드 | 필수 | 뜻 |
|---|---|---|
| `job_id` | ✅ | 배포 지시서 |
| `file_id` | ✅ | 처리 단위. `job_id` 와 함께 산출물 위치를 결정한다 |
| `input_uri` | ✅ | **읽을 것. 여기 적힌 것만 읽는다** |
| `output_uri` | ✅ | **쓸 곳. 부르는 쪽이 정해서 준다** |
| `parameters` | | 단계별 옵션. 없으면 `{}` |

응답:

```json
{ "job_id": "ext-99182" }
```

> `job_id` 필드 이름이 요청과 응답에서 겹치는 것은 의도가 아니다 — 응답의 것은
> **컴포넌트가 발급한 작업번호**다. 구현에서는 `job_ref` 도 받는다.

| 코드 | 뜻 | 부르는 쪽의 처리 |
|---|---|---|
| 200 / 201 | 접수됨 | 작업번호를 저장하고 `*_SUBMITTED` 로 전이 |
| 400 | 요청이 틀렸다 | 그대로 실패. 재시도해도 같다 |
| **429** | **지금은 못 받는다 (백프레셔)** | **실패가 아니다.** 재시도 횟수를 올리지 않고 다음 주기에 다시 낸다. `Retry-After` 를 주면 존중한다 |
| 5xx | 컴포넌트가 깨졌다 | 재시도 |

**`output_uri` 를 부르는 쪽이 정하는 이유** — 중복 제출이 생겨도 같은 자리에 같은
결과가 쓰인다. 그래서 컴포넌트에 멱등키를 요구하지 않아도 스토리지에 쓰레기가 남지 않는다.

### 2.3 `POST /jobs/status` — 상태 조회 (벌크)

**한 번에 최대 500건.** 건당 조회는 규모를 못 버틴다 — 10만 건을 2분 주기로 물으면
초당 800 요청이다.

요청:

```json
{ "job_ids": ["ext-99182", "ext-99183", "…"] }
```

응답:

```json
{
  "jobs": [
    {
      "job_id": "ext-99182",
      "state": "succeeded",
      "output_uri": "s3://ardp/job/job-0f3a…/extract/128374/계약서.pdf",
      "component_version": "1.4.2",
      "error": null
    },
    { "job_id": "ext-99183", "state": "running" }
  ]
}
```

| `state` | 뜻 | 부르는 쪽의 처리 |
|---|---|---|
| `running` | 아직 처리 중 | 전이 없음. 백오프 후 다시 묻는다 |
| `succeeded` | 끝났고 산출물이 `output_uri` 에 있다 | 다음 상태로 전이 |
| `failed` | 실패. `error` 에 사유 | `FAILED` 로 격리 (재시도 한계 안에서 재시도) |

**모르는 작업번호는 응답에서 빼고 돌려준다.** 없는 것을 `failed` 로 만들면
「없다」와 「실패했다」가 섞인다.

---

## 3. 컴포넌트가 지킬 의무

### 3.1 계보 필드를 응답에 실어라 — **협상 조건**

`component_version` 이 없으면 「어떤 코드가 이 결과를 만들었나」에 답할 수 없고,
그 답이 이 제품이 파는 것이다. 모델을 쓰는 컴포넌트는 `model_version` ·
`prompt_version` 도 같이 싣는다.

### 3.2 데이터를 응답에 싣지 않는다

산출물은 `output_uri` 에 쓰고 주소만 돌려준다. 응답에 실으면 대용량이 부르는 쪽의
메모리를 지나간다.

### 3.3 부분 성공을 성공으로 보고하지 않는다

237건 중 200건만 처리하고 `succeeded` 를 돌려주면, 그 사실은 팩을 열어 봐야 안다.
실패로 내거나 처리한 건수를 명시한다.

### 3.4 `input_uri` 에 적힌 것만 읽는다

저장소를 뒤져 「그럴듯한 이전 결과」를 찾지 않는다. 탐색이 들어오면 같은 파일을
두 번 처리했을 때 어느 산출물이 어느 실행의 것인지 말할 수 없고, 계보가 사후 추정이 된다.

### 3.5 같은 입력 → 같은 출력

파싱·청킹·임베딩은 결정적이어야 한다. 수집만 예외다 — 「그때 받았다」는 사실은
실행마다 달라지는 것이 정상이다.

### 3.6 실패는 HTTP 상태로 낸다

본문에 `{"detail": "…"}` 로 사유를 적는다. 부르는 쪽이 그 메시지를 **그대로** 올린다.

---

## 4. 컴포넌트별 명세

### 4.1 `ardp-connector` (:8100) — 수집 · 우리 컴포넌트

화면이 직접 쓰는 유일한 파이프라인 컴포넌트다. `ardp-app-api` 가 중계한다.

| 메서드 | 경로 | 무엇 |
|---|---|---|
| POST | `/data-connector/connections` | 원천 연결 등록 |
| GET | `/data-connector/connections` | 연결 목록 |
| GET | `/data-connector/connections/{id}` | 연결 하나 |
| POST | `/data-connector/connections/{id}/scan` | 원천 훑기 |
| GET | `/data-connector/scans/{id}/files` | 스캔 결과 파일 목록 (검색 · 페이지네이션) |
| POST | `/data-connector/specs` | 수집 대상 확정 |
| POST | `/jobs` · `/jobs/status` · `GET /health` | 2장 공통 |

**connection 은 방향을 갖는다** (ADR 0014). `direction: inbound` 는 원천,
`outbound` 는 목적지다. 같은 드라이버가 `read()` 와 `write()` 를 둘 다 가지므로
접속·인증 코드가 두 벌이 되지 않는다. **배포(번들 내보내기)도 여기서 한다.**

**보안 경계** — `ARDP_CONNECTOR_ALLOWED_ROOTS` 밖의 경로는 거절한다.
비어 있으면 「전부 허용」이 아니라 **전부 거절**이다. 고객이 경로를 정하는 구조라
화이트리스트가 없으면 임의 경로 열람과 같은 말이 된다.

### 4.2 `ardp-extractor` (:8101) — 외주

원본 → 구조 → 청크 → 벡터. **세 단계를 한 컴포넌트가 맡는다.**

| 입력 | 출력 |
|---|---|
| 원본 파일 (PDF · XLSX · HWP …) | 구조화 산출물 + 청크 + 임베딩 |

**임베딩 계약을 값으로 노출한다** — `GET /embedding-contract`:

```json
{ "model": "bge-m3", "dimension": 1024, "normalization": "l2" }
```

차원이 어긋난 채 색인되면 증상이 「검색 품질이 좀 나쁘다」로만 나타난다.
값으로 노출해야 선언과 실제를 대조할 수 있다.

### 산출물 레코드의 «모양» — JSONL 한 줄이 한 레코드

**`ardp.core.domain` 의 파이썬 dataclass 로 있던 것을 여기로 옮겼다 (2026-08-20).**
외주는 우리 파이썬을 import 할 수 없으므로 그것이 계약일 수 없었다 — 실제로
우리 코드에서도 쓰는 곳이 없었다.

| 레코드 | 필수 | 선택 |
|---|---|---|
| **parsed** | `source_id` · `title` | `sections[]{heading,text}` · `text` · `language` |
| **chunk** | `chunk_id` · `source_id` · `ordinal` · `text` | `char_start` · `char_end` · `section` |
| **embedding** | `chunk_id` · `vector[]` · `dimension` · `normalization` · `model` | — |
| **entity** | `entity_id` · `kind` · `name` | `chunk_ids[]` · `confidence` · `attributes{}` |
| **relation** | `relation_id` · `kind` · `source_entity` · `target_entity` | `chunk_ids[]` · `confidence` |

**`ordinal` 이 필수인 이유** — 원문 안의 위치를 남긴다. 없으면 청크에서 원문으로
역추적할 수 없고, 「이 답이 어디서 나왔나」에 답하지 못한다.

**`dimension` · `normalization` 이 값과 «같이» 다니는 이유** — 차원이 어긋난 채
색인되면 증상이 「검색 품질이 좀 나쁘다」로만 나타난다. 값에 실려 있어야
선언과 실제를 대조할 수 있다.

### 4.3 `ardp-domainAgent` (:8102) — 외주

의미와 관계를 뽑는다. **거버넌스의 규칙을 갱신할 수 있는 유일한 컴포넌트다.**

| 입력 | 출력 |
|---|---|
| 청크 | 엔티티 · 관계 |

의미와 관계를 나눌 수 있게 두는 이유는 **재시도 단위**다. 관계 분석만 실패했을 때
의미 분석을 다시 돌리지 않는다.

### 4.4 `ardp-governance` (:8103) — 판정 · 우리 컴포넌트

**넷 모두(connector · extractor · domainAgent · packager)가 판정을 입력으로 받는다.
규칙을 바꾸는 것은 domainAgent 하나뿐이다.** 다른 컴포넌트가 규칙에 쓰기 시작하면
판정 기준의 출처가 여럿이 되고 「왜 이렇게 판정됐나」에 답할 수 없게 된다.

**거버넌스는 «단계»가 아니라 «각 단계의 조건»이다** (ADR 0013). 컨베이어에
`GOVERNED` 상태를 끼우지 않는다 — 단계로 만들면 「판정만 통과하고 아무 일도 안 한」
파일이 생긴다. 각 컴포넌트가 자기 일을 하기 «전»에 묻고, 결과는 `policy_version` 과
함께 기록된다.

**거버넌스가 안 뜨면 «멈춘다».** 판정 없이 통과한 데이터는 판정받은 적 없는 데이터다.

| 메서드 | 경로 | 무엇 |
|---|---|---|
| POST | `/governance/decide` | 항목마다 **판정 + 근거**. 판정만 돌려주면 팩의 governance 구획을 채울 수 없다 |
| GET | `/governance/bundle` | 현재 정책 번들 + `policy_version` |
| PUT | `/governance/bundle` | 규칙 갱신 — **domainAgent 만** |
| POST | `/jobs` · `/jobs/status` · `GET /health` | 2장 공통 |

### 4.5 `ardp-packager` (:8104) — 팩 봉인 · 우리 컴포넌트

| 메서드 | 경로 | 무엇 |
|---|---|---|
| POST | `/packager/pack` | AIReadyDataPack 봉인 → `s3://ardp/job/{job_id}/bundle.tar.gz` |
| POST | `/jobs` · `/jobs/status` · `GET /health` | 2장 공통 |

`pack` 은 데이터만이 아니라 provenance · lineage · execution · governance 를
**같이** 봉인한다. 나중에 붙이는 계보는 계보가 아니다.

`manifest.json` 은 **구획마다 digest 를 담는다.** 그래야 팩을 받은 쪽이 우리에게 묻지 않고
「이게 그 팩인가」를 확인할 수 있다 (ADR 0012 §5(b)).

**배포는 여기 없다.** 번들을 오브젝트 스토리지에 놓는 데서 packager 의 일이 끝나고,
목적지로 내보내는 것은 **`ardp-connector` 의 outbound connection** 이 한다 (ADR 0014 §2).

### 4.6 `ardp-app-orchestrator` (:3070) — 지시서와 진행 상태 · 우리 컴포넌트

**`job` · `job_file` 을 소유한다** (ADR 0012 §4). Job 은 진행·완료·배포 상태를 갖고,
그것을 아는 컴포넌트가 소유자다. connector 는 「어떤 파일이 있나」까지이고,
「그중 무엇을 언제까지 보낼 것인가」는 여기다.

| 메서드 | 경로 | 무엇 |
|---|---|---|
| POST | `/jobs/definitions` | Job 생성 — `DRAFT` 로 만들어진다 |
| POST | `/jobs/definitions/{id}/start` | 시작 — `DRAFT` → `RUNNING`. **여기서부터 컨베이어가 집어간다** |
| GET | `/jobs/definitions/{id}` | 진행 상황 — 상태별 건수 |
| GET | `/jobs/definitions/{id}/files` | 파일별 상태 · 실패 사유 |
| GET | `/jobs/definitions/{id}/lineage` | 계보 — `pipeline_file_event` 가 정본 |

Job 이 `DRAFT` 로 먼저 생기는 이유는 **화면의 「저장」과 「시작」이 다른 행동**이기 때문이다.
저장만 하고 닫은 Job 이 밤사이 혼자 도는 일이 없어야 한다.

`/jobs/definitions` 로 이름을 나눈 이유 — 2장의 `/jobs` 는 **컴포넌트에 보내는 작업 제출**이고
이것은 **배포 지시서**다. 같은 단어의 다른 뜻이라 경로를 갈랐다.

**리니지는 이 컴포넌트가 답한다.** Dagster 의 asset 그래프는 컴포넌트 단위의 «창»이고
정본이 아니다 (ADR 0012 §6) — Dagster 를 지워도 이 API 는 답한다.

---

---

## 5. `ardp-app-api` (:8000) — 화면이 보는 유일한 주소

`ardp-app-api` 는 위 컴포넌트들을 `/api/v1/` 아래로 **중계**한다.

| 규칙 | |
|---|---|
| 컴포넌트의 주소는 `ardp-app-api` 만 안다 | 컴포넌트를 옮겨도 화면 코드가 안 바뀐다 |
| 중계 경로는 **표로 선언**한다 | 표 한 줄이 이 문서 한 줄 |
| 컴포넌트의 **4xx 는 그대로 4xx** | 500 으로 바꾸면 「고객 입력이 틀렸다」가 「우리가 깨졌다」로 보인다 |
| 컴포넌트가 안 뜨면 **502** | 「내가 잘못 눌렀나」와 구분되어야 한다 |
| `/jobs` · `/jobs/status` 는 **열지 않는다** | 브라우저가 파이프라인 단계를 띄울 이유가 없다. 그것은 오케스트레이터의 자리 |
| `/jobs/definitions/*` 는 **연다** | 배포 지시서는 화면이 만든다. 오케스트레이터로 중계한다 (§4.6) |
| `/health` 는 `ardp-app-api` 자신만 말한다 | 뒤쪽을 모으면 `ardp-app-api` 의 건강이 컴포넌트의 건강에 묶인다 |
| 죽은 라우트는 지운다 | 500 을 내는 라우트를 남기면 화면이 그것을 상태로 다룬다 |

**응답 스키마는 `ardp-app-api` 가 선언한다.** 프론트에서 zod 를 없앴으므로 런타임에 응답 모양을
확인하는 곳이 `ardp-app-api` 밖에 남지 않는다. `ardp-app-api` 의 응답 모델이 `contracts/openapi.json` 으로
나가고 프론트는 거기서 생성된 타입을 쓴다.

**대가** — 계약이 컴포넌트와 `ardp-app-api` 두 곳에 생긴다. 컴포넌트가 필드를 늘리면 `ardp-app-api` 도
고쳐야 하고, 안 고치면 `ardp-app-api` 가 그 필드를 조용히 떨어뜨린다. **이 문서를 정본으로 두는
것이 그 대가를 줄이는 유일한 장치다.**

---

## 6. 상태와 전이

파이프라인의 진행은 **DB 의 `status` 컬럼 하나**로 표현된다. 단계가 다음 단계에
값을 넘기지 않는다.

```
DISCOVERED  등록됨 · 수집 대기
   ↓
INGESTED    원본 확보 · 추출 제출 대기
   ↓
EXTRACT_SUBMITTED   extractor 에 맡김 · 응답 대기
   ↓
EXTRACTED   정형 산출물 확보 · 분석 제출 대기
   ↓
ANALYZE_SUBMITTED   domainAgent 에 맡김 · 응답 대기
   ↓
ANALYZED    분석 산출물 확보 · Job 전체 완료 대기
   ↓
DELIVERED   Job 단위 번들에 실려 배포됨

FAILED      재시도 한계 초과 (어느 상태에서든)
```

| 장치 | 왜 |
|---|---|
| `FOR UPDATE SKIP LOCKED` 선점 + **즉시 커밋** | 잠금을 1초 안에 놓아야 다른 런이 굶지 않는다 |
| `stale_claim` 만료 자동 회수 | 죽은 런이 물고 있던 작업을 별도 청소 작업 없이 되찾는다 |
| 콜백·폴링 **둘 다** 전이 가능 | 양쪽이 같은 조건부 UPDATE(`WHERE status = 제출상태`)를 거치므로 먼저 반영되는 쪽만 이긴다. **별도 잠금을 만들지 않는다** |
| 콜백 유실 시 폴링이 다시 집는다 | **영구 정지는 없다** |
| in-flight 예산 | `*_SUBMITTED` 행 수가 곧 「컴포넌트가 물고 있는 작업 수」. 물어볼 필요가 없다 |

---

## 7. 스토리지 경로

버킷 하나(`ardp`) 아래 `job_id → file_id` 로 폴더링한다.

```
s3://ardp/job/{job_id}/raw/{file_id}/{원본파일명}
s3://ardp/job/{job_id}/extract/{file_id}/{원본파일명}
s3://ardp/job/{job_id}/analyze/{file_id}/{원본파일명}
s3://ardp/job/{job_id}/bundle.tar.gz
```

**위치는 완전한 URI 로 저장한다 — 설정으로 조립하지 않는다.** 버킷 이름이 바뀌면
옛 레코드가 가리키는 곳이 달라지기 때문이다.

`file_id` 로 폴더링하는 이유는 재시도 안전성이다. 재시도해도 같은 행이라 같은 키에
덮어쓴다.

**파일 내용의 해시는 계산하지 않는다** (ADR 0012 §5(a)). 100만 건을 해싱하는 비용을
읽는 곳 없이 내고 있었다. **잃는 것을 명시한다 — 파일 변조·손상을 감지할 수단이 없다.**
재시도 안전성은 위의 경로 규칙이 대신한다.

팩 자체의 봉인(`manifest.json` 의 구획 digest)은 **남는다** — 팩 하나당 한 번이라
비용이 없고, 그것이 제품이 파는 것이다.

---

## 8. 이 명세를 바꾸려면

1. 이 문서를 고친다.
2. `ardp.core` 의 dataclass 를 맞춘다.
3. `ardp-app-api` 의 응답 모델을 맞추고 `make codegen` 으로 `contracts/openapi.json` 을 다시 뽑는다.
4. 외주에 통지한다. **필드 추가는 선택적(optional)으로** 한다 — 옛 컴포넌트가
   새 `ardp-app-api` 와 계속 말할 수 있어야 운영 중 교체가 가능하다.
5. `make check`.

**필드를 지우거나 뜻을 바꾸는 것은 파괴적 변경이다.** 새 필드를 추가하고 옛 필드를
한동안 같이 채우는 방식으로 옮긴다.
