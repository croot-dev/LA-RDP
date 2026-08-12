# contracts/

**프론트와 백엔드가 공유하는 유일한 것.**

```
ardp-app-api 의 응답 모델  ──[make codegen]──►  contracts/openapi.json
                                                      │
                                frontend/packages/api-client/  (생성물)
```

- `openapi.json` 은 **생성물이다.** 손으로 고치면 `make codegen-check` 가 실패한다.
- 계약을 바꾸는 순서는 고정이다: 응답 모델 → `make codegen` → BFF → 화면.

BFF 가 화면에 돌려주는 «화면용 모양»은 이 계약이 아니다. 그건 BFF 가 소유하며
`features/<이름>/schema.ts` 의 zod 스키마가 진실이다. 두 계약을 섞지 않는다.
