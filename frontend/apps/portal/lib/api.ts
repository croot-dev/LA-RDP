const BASE =
  process.env.NEXT_PUBLIC_ARDP_API_BASE_URL ??
  process.env.ARDP_API_BASE_URL ??
  "http://localhost:8000";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly path: string,
    body: string,
  ) {
    super(`API ${status} ${path}: ${body}`);
    this.name = "ApiError";
  }
}

/** API gateway의 `/api/v1` 아래를 호출한다. path는 `/`로 시작하는 상대 경로다. */
async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api/v1${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) throw new ApiError(res.status, path, await res.text());
  return (await res.json()) as T;
}

/**
 * API가 아직 준비되지 않아도 화면은 fallback 값으로 렌더링된다.
 * 첫 화면이 스택트레이스면 아무도 그다음을 보지 않는다.
 */
export async function apiClientWithFallback<T>(
  path: string,
  fallback: T,
  init?: RequestInit,
): Promise<T> {
  try {
    return await apiRequest<T>(path, init);
  } catch {
    return fallback;
  }
}

/** @deprecated Use `apiRequest`. */
// export const door = apiRequest
export const apiClient = apiRequest;
