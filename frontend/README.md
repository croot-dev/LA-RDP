# frontend/

Next.js 하나가 **화면과 BFF를 함께** 담는다. 백엔드와는 완전히 분리되어
따로 빌드되고 따로 배포된다(`ardp-web` 이미지, Node.js 런타임).

```
frontend/
├── apps/web/src/
│   ├── app/
│   │   ├── (ui)/          화면
│   │   └── api/           ← BFF. Route Handlers (REST)
│   ├── features/          기능 단위. 화면 · 훅 · zod 스키마가 한 폴더
│   ├── components/        shadcn/ui 생성물
│   └── server/            ← BFF 전용. 화면에서 import 금지
│       ├── gateways/      Python API (fetch) · 외부 GraphQL (graphql-request)
│       ├── db/            Drizzle — ardp_ui 스키마 «전용»
│       └── session/
└── packages/
    ├── api-client/        contracts/openapi.json 에서 «생성». 손으로 쓰지 않는다
    ├── ui/                디자인 토큰 + shadcn 래핑
    └── charts/            ECharts 래퍼 (테마 · SSR 회피)
```

| 겹 | 아는 것 | 금지 |
|---|---|---|
| `app/(ui)` · `features` | `/api/*` (자기 BFF) · 생성된 타입 | `server/` import · Python API 주소 · DB |
| `app/api` (BFF) | `server/gateways` · `server/db` · 세션 | 플랫폼 테이블 직접 조회 |
| `server/db` | **`ardp_ui` 스키마만** | ARDP 플랫폼 스키마 |

**Drizzle이 소유하는 것은 UI의 상태뿐이다** — 저장한 검색, 대시보드 배치, 사용자 설정.
문서·번들·거버넌스 판정은 Python API 가 진실이며 BFF는 그것을 «지나가게» 한다.
이 선을 넘으면 백엔드 스키마를 바꿀 때마다 프론트가 깨지고, 경계는 이름만 남는다.

## graphql-request 를 어디에 쓰는가

`server/gateways/` 안에서만. **워크플로우 엔진의 GraphQL 을 직접 부르지 않는다** —
실행 상태는 `/api/v1/runs` 를 통한다. 그래야 엔진을 바꿔도 프론트가 그대로다.
