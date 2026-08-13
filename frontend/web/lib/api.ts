// API door 로 가는 «유일한» 통로 (ADR 0004).
//
// 백엔드 주소가 코드에 나타나는 곳은 이 파일 하나다. 컴포넌트가 각자
// fetch("http://…") 를 하면 door 를 옮길 때 몇 군데를 고쳐야 하는지
// 아무도 모르게 된다. eslint 의 no-restricted-syntax 가 lib/ 밖의
// 절대 URL 리터럴을 막고, tests/architecture/test_05 가 같은 규칙을 검사한다.
//
// 브라우저에서도 서버 컴포넌트에서도 같은 door 를 부른다. BFF 가 없으므로
// «서버에서만 아는 주소»가 없다 — NEXT_PUBLIC_ 로 노출되는 것이 정상이다.

const BASE =
  process.env.NEXT_PUBLIC_ARDP_API_BASE_URL ??
  process.env.ARDP_API_BASE_URL ??
  "http://localhost:8000";

export class DoorError extends Error {
  constructor(
    readonly status: number,
    readonly path: string,
    body: string,
  ) {
    super(`door ${status} ${path}: ${body}`);
  }
}

/** door 의 `/api/v1` 아래를 부른다. path 는 앞에 `/` 를 붙인 상대 경로. */
export async function door<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api/v1${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) throw new DoorError(res.status, path, await res.text());
  return (await res.json()) as T;
}

/**
 * door 가 아직 안 떠 있어도 화면은 «비어 있는 채로» 뜬다.
 * 첫 화면이 스택트레이스면 아무도 그다음을 보지 않는다.
 */
export async function doorOr<T>(path: string, fallback: T, init?: RequestInit): Promise<T> {
  try {
    return await door<T>(path, init);
  } catch {
    return fallback;
  }
}
