import { createApiClient, type UnknownJsonPaths } from "@ardp/api-client";

/** 자기 오리진으로 돌릴 접두사. 계약(`openapi.json`)에 아직 없는 경로들이다. */
const SELF_PREFIXES = ["/api/mock/"] as const;

type SelfPrefix = (typeof SELF_PREFIXES)[number];
type UncontractedPaths = UnknownJsonPaths<`${SelfPrefix}${string}`>;

const BASE = `http://${process.env.NEXT_PUBLIC_API_HOST}:${process.env.NEXT_PUBLIC_API_PORT}`;

export const IS_DEV = process.env.NODE_ENV !== "production";

/**
 * 접두사에 따라 목적지를 가른다.
 *
 * @remarks
 * `/api/mock/` 은 Next 의 Route Handler 라 같은 오리진에 있다. 나머지는 전부
 * `ardp-app-api` 로 간다 — 화면이 아는 백엔드 주소는 그것 하나다 (규칙 4).
 */
async function routedFetch(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const isSelf = SELF_PREFIXES.some((prefix) => url.pathname.startsWith(prefix));
  if (!isSelf) return fetch(request);

  const target = `${globalThis.window.location.origin}${url.pathname}${url.search}`;
  const hasBody = request.method !== "GET" && request.method !== "HEAD";

  // `new Request(target, request)` 로 넘기면 body 가 스트림으로 실려 브라우저가 `duplex`
  // 를 요구하며 TypeError 를 던진다. GET 은 body 가 없어 통과하고 POST 만 깨진다.
  // 그래서 body 를 미리 읽어 바이트로 넘긴다.
  return fetch(target, {
    method: request.method,
    headers: request.headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    credentials: request.credentials,
    cache: request.cache,
  });
}

export const apiClient = createApiClient<UncontractedPaths>({
  baseUrl: BASE,
  headers: { "content-type": "application/json" },
  cache: "no-store",
  fetch: routedFetch,
});
