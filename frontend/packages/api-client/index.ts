// contracts/openapi.json에서 생성한 타입과 framework-agnostic typed client.

export { createApiClient } from "./client";
export type { ApiClient, UnknownJsonPaths } from "./client";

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
