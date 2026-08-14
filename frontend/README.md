# frontend/

Next.js 하나가 **화면만** 담는다. 백엔드와는 완전히 분리되어 따로 빌드되고
따로 배포된다(`ardp-web` 이미지, Node.js 런타임).

백엔드로 나가는 문은 **`ardp-app-api`(API door) 하나뿐**이다.
다른 백엔드 주소는 프론트 코드 어디에도 나타나지 않는다.

```
frontend/
├── apps/
│   └── portal/             ← 앱 하나 (src 중첩 없음)
│       ├── app/
│       │   └── (ui)/       화면
│       ├── features/       기능 단위. 화면 · 훅 · zod 스키마가 한 폴더
│       ├── components/
│       │   ├── ui/         shadcn 생성물 (docs/design/ardp-shadcn.md 참고)
│       │   └── ardp/       업무 의미가 있는 합성 컴포넌트 (셸 · 상태 배지 · 단계)
│       └── lib/
│           └── api.ts      ← door 클라이언트. 베이스 URL 은 여기 한 곳
└── packages/               앱 밖에서 오는 것 — 팀 공용 설정 · 백엔드 계약
    ├── coding-convention/  @ardp/coding-convention — 팀 ESLint 규약 · Prettier 설정 · tsconfig
    └── api-client/         @ardp/api-client — contracts/openapi.json 에서 «생성»
```

## BFF 를 없앴다

예전에는 `app/api`(Route Handlers) · `server/gateways` · `server/db`(Drizzle,
`ardp_ui` 스키마)가 있었다. **전부 제거했다** — API door 가 이미 그 일을 한다.

| 없앤 것 | 어디로 갔나 |
|---|---|
| `app/api` Route Handlers | `ardp-app-api` (FastAPI 리버스 프록시) |
| `server/gateways` (Python API fetch · GraphQL) | door 가 뒤쪽을 대신 부른다 |
| `server/db` Drizzle · `ardp_ui` 스키마 | 제거. UI 상태가 필요해지면 door 뒤의 API 로 |

BFF 를 남기면 인증 · 에러 형식 · 관측이 door 와 BFF 두 곳에 생긴다.
「어디까지 적용됐는지」를 사람이 기억해야 하고, 그건 언젠가 틀린다.

## 겹과 금지

| 겹 | 아는 것 | 금지 |
|---|---|---|
| `app/(ui)` · `features` | `lib/api.ts` · 생성된 타입 | 백엔드 주소 하드코딩 · DB · 서버 시크릿 |
| `lib/api.ts` | door 베이스 URL(공개 env) 하나 | 두 번째 백엔드 주소 |
| `@ardp/api-client` | `contracts/openapi.json` | 손으로 쓴 타입 |

**door 주소는 `lib/api.ts` 한 곳에서만 읽는다.** 컴포넌트가 각자 `fetch('http://…')`
를 하면 door 를 바꿀 때 몇 군데를 고쳐야 하는지 아무도 모르게 된다.
CI 검사가 `lib/` 밖의 절대 URL 호출을 금지한다.

## UI 전용 상태가 필요해지면

저장한 검색 · 대시보드 배치 · 사용자 설정 같은 것은 **door 뒤의 API 로 올린다.**
Next 서버에 DB 를 다시 붙이지 않는다. 그 순간 BFF 를 지운 이유가 사라진다.
