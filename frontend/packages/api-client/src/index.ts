// contracts/openapi.json 에서 «생성»된 타입 위의 얇은 래퍼.
//
// 여기에 로직을 넣지 않는다. 이 패키지가 하는 일은 단 하나 —
// 백엔드가 약속한 모양을 프론트가 «타입으로» 알게 하는 것이다.
// 로직이 들어오면 계약이 바뀔 때 이 패키지도 같이 깨지고,
// 그때부터 `make codegen` 이 «그냥 실패하는 명령»이 된다.

export type { paths, components } from "./schema";
import type { components } from "./schema";

export type Health = components["schemas"]["Health"];
export type ProductView = components["schemas"]["ProductView"];
export type SourceView = components["schemas"]["SourceView"];
export type RunView = components["schemas"]["RunView"];
export type StepView = components["schemas"]["StepView"];
export type DataPackView = components["schemas"]["DataPackView"];
export type LineageView = components["schemas"]["LineageView"];
export type SearchResponse = components["schemas"]["SearchResponse"];

export const API_PREFIX = "/api/v1" as const;
