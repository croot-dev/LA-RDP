import { createApiClient, type UnknownJsonPaths } from "@ardp/api-client";

type UncontractedPaths = UnknownJsonPaths<`/api/v1/data-connector/${string}`>;

const BASE = `http://${process.env.NEXT_PUBLIC_API_HOST}:${process.env.NEXT_PUBLIC_API_PORT}`;

async function routedFetch(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const isMocking = url.pathname.startsWith("/api/mock/");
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
