// Python API 로 가는 «유일한» 통로. 화면은 이 파일의 존재를 모른다.
//
// 주소는 서버 환경변수로만 온다. 브라우저 번들에 들어가면 경계가 새는 것이므로
// NEXT_PUBLIC_ 접두사를 쓰지 않는다.
//
// 실행 상태도 여기를 지난다. 워크플로우 엔진의 GraphQL 을 직접 부르지 않는 이유는
// 엔진을 바꿔도 프론트가 그대로여야 하기 때문이다 (test_05 가 검사한다).

const BASE = process.env.ARDP_API_BASE_URL ?? "http://localhost:8000";

export async function platformFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}/api/v1${path}`, {
    ...init,
    headers: { "content-type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) throw new Error(`platform ${res.status}: ${await res.text()}`);
  return res.json() as Promise<T>;
}
