// contracts/openapi.json에서 생성한 타입과 framework-agnostic typed client.

export { createApiClient } from "./client";
export type { ApiClient, UnknownJsonPaths } from "./client";

export type { paths, components } from "./schema";
import type { components } from "./schema";

export type Health = components["schemas"]["Health"];
