import { createApiClient, type UnknownJsonPaths } from "@ardp/api-client";

const MOCK_PREFIX = "/api/mock/" as const;

type UncontractedPaths = UnknownJsonPaths<`${typeof MOCK_PREFIX}${string}`>;

const BASE = `http://${process.env.NEXT_PUBLIC_API_HOST}:${process.env.NEXT_PUBLIC_API_PORT}`;

async function routedFetch(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const isMocking = url.pathname.startsWith(MOCK_PREFIX);
  if (isMocking) {
    const SELF = globalThis.window.location.origin;
    return fetch(new Request(`${SELF}${url.pathname}${url.search}`, request));
  }

  return fetch(request);
}

export const apiClient = createApiClient<UncontractedPaths>({
  baseUrl: BASE,
  headers: { "content-type": "application/json" },
  cache: "no-store",
  fetch: routedFetch,
});
