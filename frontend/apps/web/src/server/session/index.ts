// 세션은 BFF 의 것이다. 화면은 «누가 로그인했는지»를 자기 서버 절반에게 묻는다.
// 스캐폴드 단계에서는 단일 사용자로 둔다 — 인증 도입 시 여기만 바뀐다.
export type Session = { owner: string };

export function currentSession(): Session {
  return { owner: "local" };
}
