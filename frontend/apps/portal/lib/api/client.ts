import { createApiClient, type UnknownJsonPaths } from "@ardp/api-client";

/** 자기 오리진으로 보낼 접두사. 계약(`openapi.json`)에 아직 없는 경로다. */
const SELF_PREFIXES = ["/api/mock/"] as const;

type SelfPrefix = (typeof SELF_PREFIXES)[number];
type UncontractedPaths = UnknownJsonPaths<`${SelfPrefix}${string}`>;

/** 환경변수 값을 확인한다. 비어 있으면 예외를 던진다. */
function required(key: string, value: string | undefined) {
  if (!value) throw new Error(`${key} 가 설정되지 않았습니다.`);
  return value;
}

/**
 * `ardp-app-api` 의 기본 주소.
 *
 * @remarks
 * 첫 요청 때 읽는다. 모듈을 불러오는 시점에 검사하면 이 파일을 import 하는 것만으로
 * 예외가 나서, 설정과 무관한 테스트까지 함께 죽는다.
 */
function baseUrl() {
  const host = required("NEXT_PUBLIC_API_HOST", process.env.NEXT_PUBLIC_API_HOST);
  const port = required("NEXT_PUBLIC_API_PORT", process.env.NEXT_PUBLIC_API_PORT);
  return `http://${host}:${port}`;
}

/**
 * 요청을 만들 때만 쓰는 자리표시자.
 *
 * @remarks
 * `openapi-fetch` 는 `baseUrl` 을 문자열로만 받아 모듈 로드 시점에 값이 필요하다.
 * 실제 주소는 {@link routedFetch} 가 요청마다 채운다.
 */
const BASE_PLACEHOLDER = "http://ardp-app-api.invalid";

/** 개발 빌드 여부. */
export const IS_DEV = process.env.NODE_ENV !== "production";

/** API 호출 실패 시 `window` 에 발생하는 이벤트 이름. */
export const API_ERROR_EVENT = "ardp:api-error";

/** {@link API_ERROR_EVENT} 의 payload. */
export type ApiErrorEventDetail = { message: string };

/** 오류 이벤트를 발생시킨다. 서버에서는 아무것도 하지 않는다. */
function notifyApiError(message: string) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent<ApiErrorEventDetail>(API_ERROR_EVENT, { detail: { message } }),
  );
}

/** 실패 응답의 본문에서 메시지를 찾아 알린다. 없으면 HTTP 상태를 쓴다. */
async function notifyHttpError(response: Response) {
  let message = `${response.status} ${response.statusText}`.trim();
  try {
    const body: unknown = await response.clone().json();
    if (typeof body === "object" && body !== null) {
      const error = body as { detail?: unknown; message?: unknown; error?: unknown };
      const found = error.detail ?? error.message ?? error.error;
      if (typeof found === "string" && found) message = found;
    }
  } catch {
    // JSON 응답이 아니면 HTTP 상태 메시지를 사용한다.
  }
  notifyApiError(message || "API 요청에 실패했습니다.");
}

/** {@link SELF_PREFIXES} 경로를 자기 오리진으로 보낸다. 브라우저에서만 동작한다. */
async function fetchSelf(request: Request, url: URL): Promise<Response> {
  if (typeof window === "undefined") {
    throw new Error(`${url.pathname} 은 브라우저에서만 호출할 수 있습니다.`);
  }

  // `new Request(target, request)` 로 넘기면 body 가 스트림으로 실려 브라우저가 `duplex`
  // 를 요구하며 TypeError 를 던진다. 그래서 body 를 미리 읽어 바이트로 넘긴다.
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  return fetch(`${window.location.origin}${url.pathname}${url.search}`, {
    method: request.method,
    headers: request.headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    credentials: request.credentials,
    cache: request.cache,
  });
}

/** 자리표시자를 실제 `ardp-app-api` 주소로 바꾼다. */
async function fetchGateway(request: Request, url: URL): Promise<Response> {
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  return fetch(`${baseUrl()}${url.pathname}${url.search}`, {
    method: request.method,
    headers: request.headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    credentials: request.credentials,
    cache: request.cache,
  });
}

/** 접두사에 따라 목적지를 정하고, 실패하면 오류 이벤트를 발생시킨다. */
async function routedFetch(request: Request): Promise<Response> {
  const url = new URL(request.url);
  const isSelf = SELF_PREFIXES.some((prefix) => url.pathname.startsWith(prefix));

  try {
    const response = isSelf ? await fetchSelf(request, url) : await fetchGateway(request, url);
    if (!response.ok) void notifyHttpError(response);
    return response;
  } catch (cause) {
    notifyApiError(detailOf(cause));
    throw cause;
  }
}

/**
 * 응답 오류를 사람이 읽을 문구로.
 *
 * @remarks
 * FastAPI 의 `{"detail": …}` 뿐 아니라 게이트웨이·네트워크 단의 다른 모양도 온다.
 */
export function detailOf(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (typeof error === "string") return error;

  if (error && typeof error === "object") {
    if ("detail" in error) {
      const detail = (error as { detail: unknown }).detail;
      return typeof detail === "string" ? detail : JSON.stringify(detail);
    }
    if ("message" in error && typeof error.message === "string") return error.message;
    // 아는 필드가 없으면 통째로 적는다. `[object Object]` 는 아무것도 알려 주지 않는다.
    try {
      return JSON.stringify(error);
    } catch {
      return String(error);
    }
  }

  return String(error);
}

/** 화면에서 백엔드를 호출하는 클라이언트. */
export const apiClient = createApiClient<UncontractedPaths>({
  baseUrl: BASE_PLACEHOLDER,
  headers: { "content-type": "application/json" },
  cache: "no-store",
  fetch: routedFetch,
});
