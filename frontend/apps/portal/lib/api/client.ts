import { createApiClient, type UnknownJsonPaths } from "@ardp/api-client";

/** 동일 오리진으로 보낼 접두사. 계약(`openapi.json`)에 미포함인 경로. */
const SELF_PREFIXES = ["/api/mock/"] as const;

type SelfPrefix = (typeof SELF_PREFIXES)[number];
type UncontractedPaths = UnknownJsonPaths<`${SelfPrefix}${string}`>;

/** 환경변수 값. 비어 있으면 예외. */
function required(key: string, value: string | undefined) {
  if (!value) throw new Error(`${key} 가 설정되지 않았습니다.`);
  return value;
}

/**
 * `ardp-app-api` 의 기본 주소.
 *
 * @remarks
 * 첫 요청 시점에 읽는다. 모듈 로드 시점에 검사하면 이 파일의 import 만으로 예외가
 * 발생해 설정과 무관한 테스트까지 함께 실패하기 때문.
 */
function baseUrl() {
  const host = required("NEXT_PUBLIC_API_HOST", process.env.NEXT_PUBLIC_API_HOST);
  const port = required("NEXT_PUBLIC_API_PORT", process.env.NEXT_PUBLIC_API_PORT);
  return `http://${host}:${port}`;
}

/**
 * 요청 생성 시점에만 쓰는 placeholder.
 *
 * @remarks
 * `openapi-fetch` 가 `baseUrl` 을 문자열로만 받아 모듈 로드 시점에 값이 필요.
 * 실제 주소는 {@link routedFetch} 가 요청마다 채운다.
 */
const BASE_PLACEHOLDER = "http://ardp-app-api.invalid";

/** 개발 빌드 여부. */
export const IS_DEV = process.env.NODE_ENV !== "production";

/** API 호출 실패 시 `window` 에 발생하는 이벤트 이름. */
export const API_ERROR_EVENT = "ardp:api-error";

/** {@link API_ERROR_EVENT} 의 payload. */
export type ApiErrorEventDetail = { message: string };

/** 오류 이벤트 발생. 서버에서는 미동작. */
function notifyApiError(message: string) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(
    new CustomEvent<ApiErrorEventDetail>(API_ERROR_EVENT, { detail: { message } }),
  );
}

/** 실패 응답의 본문에서 찾은 메시지로 알림. 없으면 HTTP 상태를 사용. */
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

/**
 * 목적지 origin 을 채워 요청을 보낸다.
 *
 * @remarks
 * `new Request(target, request)` 로 넘기면 body 가 스트림으로 실려 브라우저가 `duplex`
 * 를 요구하며 TypeError 를 발생. 그래서 body 를 미리 읽어 바이트로 전달한다.
 */
async function forward(request: Request, url: URL, origin: string): Promise<Response> {
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  return fetch(`${origin}${url.pathname}${url.search}`, {
    method: request.method,
    headers: request.headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    credentials: request.credentials,
    cache: request.cache,
    signal: request.signal,
  });
}

/** {@link SELF_PREFIXES} 는 동일 오리진, 나머지는 `ardp-app-api`. 실패 시 오류 이벤트 발생. */
async function routedFetch(request: Request, notifyErrors = true): Promise<Response> {
  const url = new URL(request.url);
  const isSelf = SELF_PREFIXES.some((prefix) => url.pathname.startsWith(prefix));

  if (isSelf && typeof window === "undefined") {
    throw new Error(`${url.pathname} 은 브라우저에서만 호출할 수 있습니다.`);
  }

  try {
    const response = await forward(request, url, isSelf ? window.location.origin : baseUrl());
    if (!response.ok && notifyErrors) void notifyHttpError(response);
    return response;
  } catch (cause) {
    if (notifyErrors && !request.signal.aborted) notifyApiError(detailOf(cause));
    throw cause;
  }
}

/**
 * 응답 오류를 사람이 읽을 문구로 변환.
 *
 * @remarks
 * FastAPI 의 `{"detail": …}` 뿐 아니라 게이트웨이·네트워크 단의 다른 형태도 수신.
 */
export function detailOf(error: unknown): string {
  // 본문 없는 실패 응답. `"undefined"` 가 그대로 화면에 노출되므로 대체 문구 필요.
  if (error == null) return "응답 본문 없음";
  if (error instanceof Error) return error.message;
  if (typeof error === "string") return error;

  if (error && typeof error === "object") {
    if ("detail" in error) {
      const detail = (error as { detail: unknown }).detail;
      return typeof detail === "string" ? detail : JSON.stringify(detail);
    }
    if ("message" in error && typeof error.message === "string") return error.message;
    if ("error" in error && typeof error.error === "string") return error.error;
    // 아는 필드가 없으면 전체를 직렬화. `[object Object]` 는 정보 전달 불가.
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

/** OpenAPI 타입이 아직 갱신되지 않은 Job 조작 경로도 같은 라우팅·오류 처리로 보낸다. */
export function requestPendingContract(
  path: string,
  method: "GET" | "POST" | "DELETE",
  signal?: AbortSignal,
): Promise<Response> {
  return routedFetch(new Request(`${BASE_PLACEHOLDER}${path}`, { method, signal }));
}

/** Storage의 목록과 ZIP 응답도 공통 API 라우팅을 사용한다. */
export function requestStorage(path: string, signal?: AbortSignal): Promise<Response> {
  return routedFetch(
    new Request(`${BASE_PLACEHOLDER}/api/v1/storage/${path}`, {
      signal,
      headers: { Accept: path.startsWith("archive?") ? "application/zip" : "application/json" },
    }),
    false,
  );
}

/**
 * Governance 지식 화면에서 사용하는 컴포넌트 게이트웨이.
 *
 * @remarks
 * `notify: false` 는 실패를 화면이 직접 알리는 호출에 쓴다. 전역 오류 이벤트까지 나가면
 * 같은 실패가 토스트 두 개로 보인다.
 */
export function requestKnowledge(
  component: "governance" | "governance-builder",
  path: string,
  options: {
    method?: "GET" | "POST" | "DELETE";
    body?: unknown;
    signal?: AbortSignal;
    notify?: boolean;
  } = {},
): Promise<Response> {
  return routedFetch(
    new Request(`${BASE_PLACEHOLDER}/api/v1/${component}/${path}`, {
      method: options.method ?? "GET",
      headers:
        options.body === undefined
          ? undefined
          : {
              "Content-Type":
                options.body instanceof Blob ? "application/octet-stream" : "application/json",
            },
      body:
        options.body === undefined
          ? undefined
          : options.body instanceof Blob
            ? options.body
            : JSON.stringify(options.body),
      signal: options.signal,
    }),
    options.notify ?? true,
  );
}

/** 지식 생성에 사용할 임베딩 모델 이름을 서버 환경에서 읽는다. */
export function knowledgeEmbeddingModel(): string {
  return process.env.ARDP_DCE_LLM_EMBEDDING_MODEL?.trim() ?? "";
}

export function knowledgeOutputUri(): string {
  return process.env.ARDP_DCE_GOVERNANCE_PATH?.trim() ?? "";
}

/** 산출물 오류는 파일별 패널에서 표시한다. 선택 파일 누락을 전역 오류로 알리지 않는다. */
export const artifactApiClient = createApiClient({
  baseUrl: BASE_PLACEHOLDER,
  cache: "no-store",
  fetch: (request: Request) => routedFetch(request, false),
});

/** 서명된 외부 주소는 그대로 조회하며 API 인증 정보나 쿠키를 전달하지 않는다. */
export function fetchPresignedFile(url: string, signal?: AbortSignal): Promise<Response> {
  return fetch(url, { signal, credentials: "omit", cache: "no-store" });
}
