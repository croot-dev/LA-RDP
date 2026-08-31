# 개발 «전» 가이드

**만들기 전에 정한 것.** 컴포넌트 하나에 문서 하나이고, `docs/components/` 의
같은 이름과 **짝**을 이룬다.

```
docs/guide/ardp-core.md          만들기 «전»에 정한 것        ← 설계
      │
      ▼  구현
docs/components/ardp-core/       만들고 «나서»의 사실         ← 실제
      ├─ plan.md                 어떻게 할 것인가             (코드 «전»)
      └─ result.md               실제로 어떻게 됐나 + 그 «차이» → 회의 안건 → ADR 수정
```

**짝이 없으면 `result.md` 의 「어긋남」 절이 성립하지 않는다.** 비교 대상이 없는 차이는 차이가 아니다.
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

## 컴포넌트를 «가로지르는» 가이드

컴포넌트 하나에 매이지 않는 것. 아래 목록보다 **먼저** 읽는다.

| 무엇 | 누가 읽나 |
|---|---|
| [component-integration.md](component-integration.md) — **오케스트레이터가 당신을 부르는 법** | 백엔드 컴포넌트를 만드는 사람 «전부». 외주 포함. `/health` · `/{module}/execute` · 콜백 셋이 어떻게 도는지와 **왜 그런지** |
| [ardp-app-orchestrator-sdd.md](ardp-app-orchestrator-sdd.md) | 오케스트레이터를 고칠 사람 |

---

## 목록

| 컴포넌트 | 가이드 (전) | 사실 (후) |
|---|---|---|
| `ardp-core` | 아직 없다 | 아직 없다 |
| `ardp-app-api` (:8000) | [ardp-app-api.md](ardp-app-api.md) | [../components/ardp-app-api/](../components/ardp-app-api/) |
| `ardp-app-orchestrator` (:3070) | 아직 없다 | 아직 없다 |
| `ardp-connector` (:8100) | [ardp-connector.md](ardp-connector.md) | [../components/ardp-connector/](../components/ardp-connector/) |
| `ardp-extractor` (:8101) · 외주 | 아직 없다 | 아직 없다 |
| `ardp-domain-agent` (:8102) · 외주 | 아직 없다 | 아직 없다 |
| `ardp-governance` (:8103) | 아직 없다 | 아직 없다 |
| `ardp-packager` (:8104) | 아직 없다 | 아직 없다 |
| **`portal`** (:3000) · 프론트 | [ardp-portal.md](ardp-portal.md) | [../components/ardp-portal/](../components/ardp-portal/) |

**「아직 없다」와 빈 칸은 다르다.** 빈 칸은 「누가 안 썼나」이고 「아직 없다」는 「그런 게 없다」이다.
지금 짝이 선 것은 **`ardp-app-api` · `ardp-connector` · `portal`** 셋이고,
그 셋이 화면 ID `ARDP-CN-001-001`(Connection 등록) 하나를 끝까지 통과시키는 조합이다.

**횡단 규칙과 실행법은 [`../../CLAUDE.md`](../../CLAUDE.md) 가 갖는다.**
옛 문서(`docs/guide/architecture.md` · `development.md` · `rules.md` · `outsourced-component.md`)는
낡아서 지웠고, 되살리지 않는다. **전체 그림은 [`../architecture.md`](../architecture.md) 가 갖는다** —
그것은 지운 문서가 아니라 현행 정본이다.

**계약 명세는 [`../../contracts/interface.md`](../../contracts/interface.md) 이고 «정본»이다.**
어긋나면 문서가 옳다 (ADR 0009 §3 개정). 아직 못 정한 절은 **「미정」으로 명시**되어 있고,
빈 칸으로 두지 않는다 — 빈 칸은 다음 사람이 「합의된 것」으로 읽는다.
