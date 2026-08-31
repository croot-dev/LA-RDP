# contracts/

**프론트와 백엔드가 공유하는 유일한 것.**

```
contracts/interface.md          ← 계약의 정본 (사람이 쓴다)
        │
        ▼
ardp-app-api 의 응답 모델  ──[make codegen]──► docs/components/ardp-app-api/contracts/openapi.json
                                                      │
                                frontend/packages/api-client/  (생성물)
```

- `interface.md` 는 **정본이다.** 화면설계서(`docs/ARDP_화면설계서_20260824.pptx`)를 근거로
  사람이 쓰고, 컴포넌트도 `ardp-app-api` 도 그것을 따른다 (ADR 0009 §3 개정).
- `openapi.json` 은 **생성물이다.** 손으로 고치면 `make codegen-check` 가 실패한다.
- 계약을 바꾸는 순서는 고정이다:
  **화면설계서 → `interface.md` → `ardp-app-api` 응답 모델 → `make codegen` → 화면.**

**BFF 도 zod 도 없다.** Route Handlers · Drizzle · `server/gateways` 는 제거했고,
프론트는 생성된 타입을 그대로 믿는다 (CLAUDE.md 4장 · ADR 0009 §3 개정).
「화면용 모양」을 따로 소유하는 계층이 없으므로, 계약은 이 폴더 하나다.
