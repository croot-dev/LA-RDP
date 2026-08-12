// **BFF 가 화면에 돌려주는 «화면용 모양»은 OpenAPI 계약이 아니다.**
// 그건 BFF 가 소유하며 이 zod 스키마가 진실이다. 두 계약을 섞지 않는다 —
// 섞으면 백엔드 응답 모델을 바꿀 때마다 화면이 같이 깨진다.
import { z } from "zod";

export const navItem = z.object({ id: z.string(), label: z.string(), path: z.string() });

export const theme = z
  .object({ brand: z.string().optional(), primary: z.string().optional(), accent: z.string().optional() })
  .partial();

export const productView = z.object({
  name: z.string(),
  version: z.string(),
  customer: z.string(),
  ui: z
    .object({
      config: z
        .object({ theme: theme.optional(), navigation: z.array(navItem).optional() })
        .partial()
        .optional(),
    })
    .partial()
    .default({}),
  terms: z.record(z.string()).default({}),
  features: z.record(z.boolean()).default({}),
});

export type ProductScreen = z.infer<typeof productView>;

export const FALLBACK: ProductScreen = {
  name: "ARDP",
  version: "0",
  customer: "_default",
  ui: { config: { navigation: [] } },
  terms: {},
  features: {},
};
