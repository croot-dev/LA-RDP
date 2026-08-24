# ADR 0013 — 거버넌스는 «부르는 것»이지 «가져가는 것»이 아니다

- 상태: 채택 (Accepted)
- 날짜: 2026-08-19
- 전제: ADR 0011 (`ardp-core` 는 무중단 교체가 불가능한 자리) · ADR 0012 (실행 단위)
- **개정 (2026-08-21)** — §1 의 「계약은 core 로」는 `ardp-core` 가 `cli`·`log` 둘만 남는
  203줄로 축소되면서 성립하지 않는다 (CLAUDE.md 1장). 계약의 정본은
  [`contracts/interface.md`](../../contracts/interface.md) 이고, 코드 상의 모델은
  **각 컴포넌트가 자기 것으로 갖는다.** §4 는 사용자 승인 경로를 반영해 다시 썼다.

## 맥락

거버넌스는 **횡단 관심사**다. `ardp-connector` · `ardp-extractor` · `ardp-domainAgent` ·
`ardp-packager` 넷이 전부 판정을 필요로 한다.

「모든 모듈이 쓴다」에서 **「그러니 `ardp-core` 에 두자」**로 가는 것이 자연스러운 다음 문장이고,
실제로 그 제안이 나왔다. 이 ADR 은 그 한 걸음을 **갈라서** 정한다 —
모든 모듈이 쓰는 것은 맞지만, 그중 무엇이 core 로 가는가가 다르다.

## 결정

### 1. 계약은 문서로, 판정은 서비스로

| 무엇 | 어디 |
|---|---|
| 판정을 **묻는 법** — `GovernanceRequest` · `Decision` · `policy_version` | [`contracts/interface.md`](../../contracts/interface.md) — **문서가 정본**, 모델은 컴포넌트마다 |
| 판정을 **내리는 것** — 정책 번들 · 규칙 엔진 | `ardp-governance` |

넷이 같은 모양으로 묻고 받는다. 그 «모양»은 계약이고 **정본은 문서 한 장**이다
(개정 전에는 `ardp.core.contract` 였다 — 위 개정 줄 참고).
그러나 **「무엇이 통과인가」는 계약이 아니라 값**이고, 값은 하나여야 한다.

### 2. 판정 엔진이 core 에 있으면 안 되는 이유

**① 라이브러리는 복제된다 — 거버넌스는 하나여야 한다.**

core 는 여섯 컴포넌트에 각각 «설치»된다. 롤링 배포 중에는 connector 가 정책 v3 로,
packager 가 v4 로 판정한다. 같은 데이터에 **두 개의 판정**이 나오고,
「왜 이렇게 판정됐나」에 답할 수 없다. **그 답이 이 제품이 파는 것이다.**

**② 정책을 고칠 때마다 여섯 개가 재배포된다.**

ADR 0011 이 정한 대로 core 는 **무중단 교체가 «불가능»한 유일한 자리**다.
정책은 자주 바뀌는 것인데, 가장 안 바뀌어야 할 자리에 두는 셈이다.

**③ domainAgent 가 규칙을 갱신한다는 결정과 충돌한다.**

규칙이 core 안에 있으면 「갱신」이 곧 코드 배포다. 실행 중에 규칙을 바꿀 방법이 없다.

**④ 규칙 1 위반.** 정책 번들을 어디서 읽는가. DB 든 파일이든 인프라이고,
core 는 인프라를 모른다.

> **판단 기준 한 줄** — core 에 두어도 되는 것은 «모두가 같은 모양으로 쓰는 것»이지
> «모두가 같은 답을 받아야 하는 것»이 아니다. 앞엣것은 복제해도 같고,
> 뒤엣것은 복제하는 순간 갈린다.

### 3. 거버넌스는 «단계»가 아니라 «각 단계의 조건»이다

컨베이어(ADR 0012 §3)에 `GOVERNED` 상태를 **끼우지 않는다.**

```
컨베이어 — 그대로 (파일 관점 7상태, ADR 0012 §3)
  DISCOVERED → INGESTED → EXTRACT_SUBMITTED → … → DELIVERED

각 컴포넌트가 자기 일을 하기 «전»에:
  connector · extractor · domainAgent · packager ──POST /governance/decide──▶ governance
                                       domainAgent ──POST /governance/bundle/candidate──▶ governance
```

단계로 만들면 **「판정만 통과하고 아무 일도 안 한」 파일이 생긴다.** 판정은 일이 아니라
일의 조건이다.

판정 결과는 `policy_version` 과 함께 `pipeline_file_event` 에 기록된다.
그것이 「어떤 기준으로 판정됐나」의 답이고, 팩의 governance 구획을 채운다.

### 4. 규칙을 바꾸는 것은 `domainAgent` 하나뿐

| 방향 | 누가 |
|---|---|
| `POST /governance/decide` — 판정을 **받는다** | connector · extractor · domainAgent · packager |
| `POST /governance/bundle/candidate` — **후보**를 낸다 | **domainAgent 만** |
| `PUT /governance/bundle` — 후보를 **승인**해 반영한다 | **사람** (화면 → `ardp-app-api` 중계) |

**규칙을 «제안»하는 것은 domainAgent 하나이고, «반영»하는 것은 사람이다.**
domainAgent 가 직접 바꾸면 아무도 안 본 규칙이 판정 기준이 된다.
`ardp-app-api` 가 이 경로에 들어오는 것은 **중계**이지 도메인 로직이 아니다 —
승인 여부를 `ardp-app-api` 가 «판단»하기 시작하면 그때는 규칙 8 위반이다.

다른 컴포넌트가 규칙에 쓰기 시작하면 판정 기준의 출처가 여럿이 되고,
「왜 이렇게 판정됐나」가 다시 답할 수 없는 질문이 된다.

### 5. 성능 — 번들을 캐시하되 판정 로직은 캐시하지 않는다

매 건마다 HTTP 는 비싸다. 완화책은 **정책 번들을 컴포넌트가 받아 캐시하고
`policy_version` 으로 검증**하는 것이다.

이것이 §2 ① 과 모순되지 않는 이유 — 컴포넌트가 갖는 것은 **번들(값)**이지
**판정 로직(코드)**이 아니다. 버전이 다르면 응답에서 즉시 드러나므로,
갈린 상태가 조용히 유지되지 않는다.

## 무엇을 포기했는가

| 채택하지 않은 대안 | 왜 |
|---|---|
| **판정 엔진을 `ardp-core` 에** | §2 의 넷 |
| **거버넌스를 컨베이어의 한 단계로** | 「판정만 통과하고 아무 일도 안 한」 파일이 생긴다. 재시도 단위도 흐려진다 |
| **각 컴포넌트가 자기 규칙을 갖는다** | 판정 기준의 출처가 넷이 된다. 「우리 데이터가 어떤 기준을 통과했나」에 답이 넷이면 답이 없는 것이다 |
| **`ardp-app-api` 가 판정을 대신 받아 붙인다** | `ardp-app-api` 가 도메인 로직을 갖게 된다 (규칙 8 — `ardp-app-api` 는 리버스 프록시다). 그리고 오케스트레이터 경로는 `ardp-app-api` 를 지나지 않는다. **단 §4 의 «승인 중계»는 예외다** — 판단하지 않고 지나 보내기만 한다 |

**잃는 것** — 컴포넌트가 거버넌스 없이는 완전히 독립적으로 못 돈다.
`/governance` 가 없으면 판정 없이 진행할지 멈출지를 각자 정해야 한다.
**기본은 「멈춘다」** — 판정 없이 통과한 데이터는 판정받은 적 없는 데이터다.

## 이 결정이 틀렸다면 무엇을 보고 아는가

- **`ardp-core` 에 정책 파일이나 규칙 표가 생긴다** — 값이 공용 뼈대로 올라온 것이다.
- **`policy_version` 이 응답에서 빠진다** — 어느 기준으로 판정됐는지 못 적게 된다.
- **컨베이어에 `GOVERNED` 상태가 생긴다** — 조건이 단계로 승격된 것이다.
- **domainAgent 아닌 컴포넌트가 `POST /governance/bundle/candidate` 를 부른다** — 출처가 갈라졌다.
- **`PUT /governance/bundle` 이 사람의 승인 없이 불린다** — 아무도 안 본 규칙이 기준이 됐다.
- **거버넌스가 안 떠도 파이프라인이 «그냥 통과»한다** — 판정이 장식이 됐다.

## 어떤 테스트가 이 결정을 집행하는가

| 규칙 | 테스트 | 상태 |
|---|---|---|
| `ardp-core` 에 정책 값·규칙 표가 없다 | `tests/architecture/test_01_boundary.py` 확장 | **없다** |
| 컨베이어 상태 목록에 `GOVERNED` 가 없다 | `tests/unit/test_state_machine.py` | **없다** |
| 판정 응답에 `policy_version` 이 있다 | `tests/contract/test_governance.py` | **없다** |
| `PUT /bundle` 은 domainAgent 만 부른다 | 〃 | **없다** |
| 거버넌스가 없으면 **멈춘다** (조용히 통과하지 않는다) | 〃 | **없다** |
| governance 가 `/health` · `/jobs` 를 연다 | `tests/architecture/test_13_component_entrypoints.py` | 부분 (서비스 전환 후) |

**전부 없다.** 승격 5단계(governance 서비스화)에서 같이 만든다.
