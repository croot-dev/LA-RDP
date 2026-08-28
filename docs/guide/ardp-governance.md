# `ardp-governance` (:8103) — 개발 가이드

> 만들기 «전»에 정한 것. 사실은 [`../components/ardp-governance/`](../components/ardp-governance/),
> 차이는 [`drift.md`](../components/ardp-governance/drift.md).

## 1. 맡는 것

**판정을 내린다.** 그리고 **판정은 하나여야 한다** — 그것이 이 컴포넌트가
라이브러리가 아니라 서비스인 이유의 전부다.

### 경계

| 여기가 한다 | 여기가 안 한다 |
|---|---|
| 정책 번들을 읽고 항목마다 **판정 + 근거** | 판정을 «묻는 법» (그 계약은 `ardp.core`) |
| `policy_version` 을 응답에 싣는다 | 파이프라인 단계 실행 |
| 규칙 갱신을 받는다 (**domain-agent 만**) | 데이터를 고치는 일 |

## 2. 규칙이 여기서 뜻하는 것

| 규칙 | 여기서는 |
|---|---|
| **2** — 설정은 `.env` 하나 | 정책 번들의 «위치»는 `.env`, 번들의 «내용»은 여기가 소유 |
| **4** — 형제 import 금지 | 넷이 HTTP 로 묻는다. 아무도 `import ardp.governance` 하지 않는다 |
| **11** — `doctor` 진입점 | 번들을 실제로 읽을 수 있는지 확인한다 |
| **12** — 교체해도 제품은 선다 | 무상태 · 번들은 외부 저장소에 |

## 3. ADR 이 요구하는 것

### ADR 0013 — 부르는 것이지 가져가는 것이 아니다

| 조항 | 요구 |
|---|---|
| §1 | 계약은 `ardp.core`, **판정 엔진은 여기.** 「무엇이 통과인가」는 계약이 아니라 **값**이고, 값은 하나여야 한다 |
| §2 | 라이브러리로 두면 여섯 곳에 복제되고 롤링 중에 컴포넌트마다 다른 판정이 나온다 |
| §3 | **컨베이어에 `GOVERNED` 상태를 끼우지 않는다.** 판정은 단계가 아니라 각 단계의 조건이다 |
| §4 | `PUT /governance/bundle` 은 **`ardp-domain-agent` 하나뿐**. 출처가 여럿이면 「왜 이렇게 판정됐나」가 답할 수 없는 질문이 된다 |
| §5 | 컴포넌트가 **번들(값)**을 캐시해도 된다. **판정 로직(코드)**은 아니다. 버전이 다르면 응답에서 즉시 드러난다 |

**판정만 돌려주면 안 된다.** 근거(`reason`)와 `policy_version` 이 같이 나와야
팩의 governance 구획을 채우고 「왜 이렇게 됐어?」에 답할 수 있다.

### ADR 0011 — 교체를 견딘다

무상태 · `/health` 는 「받을 수 있는가」에 답한다 · SIGTERM 처리 · `replicaCount ≥ 2`.

> **거버넌스가 안 뜨면 파이프라인이 멈춘다.** 이것은 대전제(독립 가동)에
> **의도적으로 양보하는 유일한 지점**이다. 그래서 가용성 요구가 다른 컴포넌트보다 세다.

## 4. 만들 때 순서

1. `pyproject.toml` 에 `fastapi` · `uvicorn` + `[project.scripts]`.
2. 계약은 **`governance/contract.py` 가 소유한다** — core 가 아니다.
   판정을 «내는» 것이 여기 하나이고, 묻는 네은 HTTP+JSON 으로 받는다 (drift C-8).
3. `POST /governance/decide` · `GET/PUT /governance/bundle` · `GET /health`.
4. **호출자 식별** — `PUT` 을 누가 부를 수 있는지. **아직 안 정해졌다 (§5 참고).**
5. `serve` 명령 + `.env.example` 에 `ARDP_GOVERNANCE_URL`/`_PORT`.
6. 부르는 쪽 넷이 `GovernanceUnavailable` 을 **멈춤**으로 다루는지 계약 테스트.
7. `make doctor && make check`.

## 5. 하면 안 되는 것

- **판정 로직을 `ardp-core` 에 넣는다** — 복제되는 순간 갈린다.
- **정책 번들을 코드에 하드코딩한다** — 갱신이 곧 배포가 된다.
- **`policy_version` 없이 판정을 돌려준다** — 기록이 아니라 의견이 된다.
- **근거 없이 판정만 돌려준다.**
- **컨베이어에 `GOVERNED` 상태를 만든다.**
- **domain-agent 아닌 컴포넌트의 `PUT` 을 받는다.**
- **안 떴을 때 조용히 통과시킨다** — 판정이 장식이 된다.

## 6. 완료 판정

| 무엇이 초록이면 | |
|---|---|
| `tests/architecture/test_13_component_entrypoints.py` | 서비스로 뜬다 |
| 계약 테스트 — 판정 응답에 `policy_version` 이 있다 | ADR 0013 |
| 계약 테스트 — `PUT /bundle` 은 domain-agent 만 | 〃 |
| 계약 테스트 — 안 뜨면 **멈춘다** (통과하지 않는다) | 〃 |
| 단위 테스트 — 컨베이어 상태 목록에 `GOVERNED` 가 **없다** | §3 |
| `python -m ardp.governance doctor` | 자기 환경에서 선다 |

> **미정 — §4 의 「호출자 식별」.** 헤더인지 토큰인지 정해져야 「하나뿐」이 말이 된다.
