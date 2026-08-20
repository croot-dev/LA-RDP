# 개발 «전» 가이드

**만들기 전에 정한 것.** 컴포넌트 하나에 문서 하나이고, `docs/components/` 의
같은 이름과 **짝**을 이룬다.

```
docs/guide/ardp-core.md          만들기 «전»에 정한 것        ← 설계
      │
      ▼  구현
docs/components/ardp-core/       만들고 «나서»의 사실         ← 실제
      └─ drift.md                그 «차이»                    → 회의 안건 → ADR 수정
```

**짝이 없으면 `drift.md` 가 성립하지 않는다.** 비교 대상이 없는 차이는 차이가 아니다.
컴포넌트를 새로 만들 때 이 폴더의 문서가 **먼저** 생긴다.

## 가이드가 담는 것 — 여섯

`CLAUDE.md` 와 `docs/adr/` 를 **이 컴포넌트의 말로 풀어 놓는 자리**다.
횡단 규칙을 여기 베껴 적지 않는다 — 「규칙 2」가 이 컴포넌트에서 «무엇을 하라는
말인가»를 적는다.

| # | 무엇 | 왜 |
|---|---|---|
| 1 | **맡는 것** — 한 문장 + 경계 | 무엇을 만들지가 흐리면 나머지가 다 흐려진다 |
| 2 | **규칙이 여기서 뜻하는 것** — `CLAUDE.md` 규칙 중 걸리는 것만, 풀어서 | 「규칙 2 를 지켜라」는 지침이 아니라 구호다 |
| 3 | **ADR 이 요구하는 것** — 조항별로 | 「왜」를 찾으러 ADR 을 뒤지지 않게 |
| 4 | **만들 때 순서** — 체크리스트 | 순서가 틀리면 검증이 «없는» 구간이 생긴다 |
| 5 | **하면 안 되는 것** | 금지는 허용보다 짧고, 짧은 것이 지켜진다 |
| 6 | **완료 판정** — 무엇이 초록이면 「됐다」인가 | 이것이 없으면 「거의 다 됐다」가 영원히 계속된다 |

## 쓰는 법

- **명령형으로 적는다.** 「~해야 한다」이지 「~하고 있다」가 아니다.
  현재 상태는 `docs/components/` 의 몫이다.
- **아직 못 정한 것은 「미정」으로 적는다.** 빈 칸으로 두면 다음 사람이
  「합의된 것」으로 읽는다.
- **횡단 규칙은 베끼지 않고 링크한다.** 두 곳에 적으면 한쪽만 고쳐진다.

## 목록

| 컴포넌트 | 가이드 (전) | 사실 (후) |
|---|---|---|
| `ardp-core` | [ardp-core.md](ardp-core.md) | [../components/ardp-core/](../components/ardp-core/) |
| `ardp-app-api` (:8000) | [ardp-app-api.md](ardp-app-api.md) | [../components/ardp-app-api/](../components/ardp-app-api/) |
| `ardp-app-orchestrator` (:3070) | [ardp-app-orchestrator.md](ardp-app-orchestrator.md) | [../components/ardp-app-orchestrator/](../components/ardp-app-orchestrator/) |
| `ardp-connector` (:8100) | [ardp-connector.md](ardp-connector.md) | [../components/ardp-connector/](../components/ardp-connector/) |
| `ardp-extractor` (:8101) · 외주 | [ardp-extractor.md](ardp-extractor.md) | [../components/ardp-extractor/](../components/ardp-extractor/) |
| `ardp-domainAgent` (:8102) · 외주 | [ardp-domainAgent.md](ardp-domainAgent.md) | [../components/ardp-domainAgent/](../components/ardp-domainAgent/) |
| `ardp-governance` (:8103) | [ardp-governance.md](ardp-governance.md) | [../components/ardp-governance/](../components/ardp-governance/) |
| `ardp-packager` (:8104) | [ardp-packager.md](ardp-packager.md) | [../components/ardp-packager/](../components/ardp-packager/) |
| **`portal`** (:3000) · 프론트 | [ardp-portal.md](ardp-portal.md) | [../components/ardp-portal/](../components/ardp-portal/) |

**횡단 규칙과 실행법은 [`../../CLAUDE.md`](../../CLAUDE.md) 가 갖는다.**
옛 문서(`architecture.md` · `development.md` · `rules.md` · `outsourced-component.md`)는
낡아서 지웠고, 되살리지 않는다.

**계약 명세는 [`../../contracts/interface.md`](../../contracts/interface.md)** —
단 그것은 **초안**이고 외주와 합의되기 전까지 확정본이 아니다.
