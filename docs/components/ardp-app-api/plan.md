# `ardp-app-api` — 작업계획서

> **작업지시서** — [`docs/guide/ardp-app-api.md`](../../guide/ardp-app-api.md) §7
> **계약** — [`contracts/interface.md`](../../../contracts/interface.md) §3~§5
> **결과 · 어긋남** — [`result.md`](result.md)

**「어떻게 할 것인가」를 적는 자리다.** 지우지 않는다 — 계획이 바뀌면 새 작업 ID
(`…-01-r2`)로 **insert** 한다. 지시서를 여기 베껴 적지 않고 **참조**한다.

---

## `ARDP-CN-001-001` — Connection 등록

| | |
|---|---|
| 화면 ID | `ARDP-CN-001-001` (화면설계서 슬라이드 7) |
| 중계하는 IF-ID | `CN-IF-001` · `CN-IF-002` · `CN-IF-003` · `CN-IF-004` |
| 상태 | **계획 수립 (2026-08-24)** — 착수 전 |

**여기가 하는 일은 네 경로를 «지나가게» 하는 것뿐이다.** 커넥션이 무엇인지,
`filesystem` 과 `s3` 가 어떻게 다른지는 이 컴포넌트가 알 필요가 없고 알아서도 안 된다.

### API-01 · `ARDP-CN-001-001-API-01` · `CN-IF-001`·`CN-IF-002`·`CN-IF-003`·`CN-IF-004` — 중계 표에 네 줄

**여기서 시작하는 이유** — 지금 중계는 접두사 catch-all 이고 `openapi.json` 에 남은
경로는 `/api/v1/health` 하나다 ([A-7](result.md)). 경로가 문서에 안 남으면
API-03 이 만들 타입도 안 나오고, 프론트는 결국 손으로 타입을 적게 된다 —
`portal` 가이드가 금지한 바로 그것이다.

| 무엇 | 어떻게 |
|---|---|
| `CONNECTOR_ROUTES` 에 네 줄 | `GET /connections` · `GET /connections/{connection_id}` · `POST /connections` · `POST /connections/test` |
| 표의 내용 | `interface.md` §3 의 「`ardp-app-api` 중계 경로」 열을 **옮긴다.** 새로 짓지 않는다 — 두 곳에서 지으면 어느 쪽이 계약인지 실행해 봐야 안다 |
| 경로 파라미터 | `{connection_id}` 를 표에서 선언하고 **그대로** 뒤로 넘긴다. 문자열로 조립하지 않는다 |
| catch-all | **지우지 않는다.** 지우는 순간 표에 없는 경로가 전부 404 가 되고, 그것이 A-7 이 bypass 로 간 이유다 |
| 매칭 순서 | **선언한 네 경로가 catch-all 보다 «먼저» 잡혀야 한다** |
| 주소 설정 | `ARDP_CONNECTOR_URL` 은 `GatewaySettings` 에 이미 있다. 더할 것이 없다 |

**매칭 순서가 이 항목에서 가장 조용한 고장이다.** catch-all 이 먼저 잡으면 표를
늘려도 경로는 `openapi.json` 에만 남고 실제 요청은 bypass 가 처리한다 — 즉
**API-02 의 응답 모델이 «걸리지 않은 채» 통과한다.** 응답은 정상으로 보이므로
아무 검사도 소리를 내지 않는다. 네 경로 각각에 대해 **선언 라우트가 처리했는지**를
확인하는 e2e 를 같이 넣는다.

### API-02 · `ARDP-CN-001-001-API-02` · `CN-IF-001`·`CN-IF-002`·`CN-IF-003`·`CN-IF-004` — 응답 모델 선언

| 무엇 | 어떻게 |
|---|---|
| 모델 넷 | 목록(`CN-IF-001`) · 단건(`CN-IF-004`) · 등록(`CN-IF-003`) · 연결테스트(`CN-IF-002`) |
| `extra="allow"` | **클래스를 적기 전에 `model_config` 를 먼저 적는다.** 넷 중 하나만 빠져도 그 경로는 검열하는 문이 된다 |
| 선언할 필드 | 화면이 **실제로 읽는 것**만 — `connection_id` · `name` · `conn_type` · `direction` · `created_at`, 목록은 `items` · `next_cursor`, 테스트는 `reachable` · `checked_at` |
| `component_version` | 넷 모두에 **선언한다.** 계약(`interface.md` §2.2)의 협상 조건이고, 없으면 계보가 사후 추정이 된다 |
| `config.secret` | 응답 모델에 **필드를 두지 않는다.** 여기서 마스킹하지도 않는다 — 안 실어 보내는 것은 connector 의 계약이다 (지시서 §7) |
| 4xx | 모델을 **걸지 않는다.** 모델은 2xx 에만 건다 |

**`interface.md` §4 의 필드를 전부 옮기지 않는다.** 옮기면 connector 가 선택 필드
하나를 늦게 채울 때 502 가 나고, 그 순간 「모르는 필드는 통과」의 반대편인
「선언한 필드는 강제」가 운영 중 교체를 막는다.

**4xx 에 모델을 걸면 connector 의 `409 {"error":"duplicate_name"}` 이 502 로 뒤집힌다.**
「고객이 이름을 겹쳐 썼다」가 「우리가 깨졌다」가 되는 자리다 (ADR 0009 §4).

**502 를 내는 이유가 둘이다** — ① 뒤가 안 뜸 ② 뒤가 계약을 어김. 코드는 같아도
**`detail` 을 다르게 적는다.** 같게 적으면 로그에서 둘을 못 가르고, 외주가 필드
이름을 바꾼 사건이 「연결 장애」로 분류된 채 지나간다.

### API-03 · `ARDP-CN-001-001-API-03` · IF 없음 — `make codegen`

| 무엇 | 어떻게 |
|---|---|
| 실행 | `make codegen` → `contracts/openapi.json` → `@ardp/api-client` |
| 순서 | **API-01·02 가 끝난 «뒤».** 먼저 돌리면 경로 하나짜리 표면이 생성물로 굳는다 |
| CI | `make codegen-check` — 생성물이 커밋과 어긋나면 초록이 아니다 |
| 확인 | `openapi.json` 안의 `/api/v1/data-connector/*` 경로가 **네 개**인가 |

**「codegen 이 통과했다」는 아직 아무 말도 아니다.** `codegen-check` 는 생성물이
커밋과 일치하는지만 본다 — 표면이 비어 있어도 통과한다 ([`result.md`](result.md) 참고).
그래서 확인은 **경로의 개수**로 한다.

이 항목이 끝나야 `portal` 의 `UI-01`~`UI-04` 가 시작될 수 있다
([`ardp-portal/plan.md`](../ardp-portal/plan.md)).

### 이 계획이 «안» 하는 것

| 안 한다 | 왜 |
|---|---|
| 프론트의 zod 제거 | **순서가 고정되어 있다** — 응답 모델(API-02)이 먼저 서고 그다음 지운다. 반대로 하면 어느 층도 런타임에 모양을 안 본다 ([`ardp-portal` F-2](../ardp-portal/result.md)) |
| catch-all 을 걷어내고 전 경로를 열거로 되돌린다 | [A-7](result.md) 은 **미정**이다. 여기서 하는 것은 네 경로를 열거해 문서에 남기는 것까지고, ADR 0009 재개정은 회의 안건이다 |
| governance · packager · orchestrator 라우트 | [A-2](result.md) — 부를 대상이 아직 서비스가 아니다. 미리 열면 500 을 내는 죽은 라우트다 (ADR 0009 §6) |
| `/jobs/definitions/*` (Job 지시서 중계) | [A-3](result.md) — 오케스트레이터에 그 API 가 없다 |
| `/jobs` · `/jobs/status` 를 연다 | 그것은 오케스트레이터가 «직접» 보내는 자리다 (`interface.md` §3 주석 · ADR 0009 §5) |
| 파이프라인 경로 검사의 이름 갱신 | [A-6](result.md) 은 옳지만 이 화면의 작업 ID 가 아니다. 별도 항목으로 insert 한다 |
| `replicaCount ≥ 2` · graceful shutdown | [A-4](result.md) · [A-5](result.md) — 승격 7단계에서 `deploy/chart` 와 같이 |
| 로그인 · 인증 | `ARDP-CN-001-001` 은 등록 화면 한 건이다. 자격증명은 [`ardp-portal` F-3](../ardp-portal/result.md) 이 따로 열려 있다 |

### 완료 판정

지시서 §7 의 완료 판정 넷 + `make check`.

**빈 표면 위에서 통과하는 검사를 만들지 않는다.** 세 가지를 개수와 실물로 확인한다.

| 확인 | 어떻게 |
|---|---|
| 네 경로가 있다 | `openapi.json` 의 `/api/v1/data-connector/*` **개수**를 센다 |
| 502 를 낸다 | connector 를 **실제로 끄고** 부른다. 목 응답으로는 아무것도 확인되지 않는다 |
| 4xx 가 그대로 온다 | connector 가 `409`·`403` 을 낼 때 화면이 받는 코드가 같은가 |
| 모르는 필드가 산다 | connector 응답에 없는 필드를 하나 얹어 보내고 **그대로 도착**하는가 |

---

## 다음 항목은 여기에 insert 한다

계획이 바뀌면 `ARDP-CN-001-001-API-01-r2` 처럼 새 ID 로 아래에 덧붙인다.
위 항목은 **고치지 않는다.**
