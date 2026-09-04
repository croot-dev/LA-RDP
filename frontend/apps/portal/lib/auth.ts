// 데모 인증. 서버가 확인하지 않고 «화면 흐름» 만 만든다 — 자격증명이 번들에 그대로
// 들어가고 세션도 사용자가 고칠 수 있는 곳에 있으므로, 이것으로 무엇을 «보호» 하지 않는다.
// door 에 로그인 API 가 생기면 이 파일만 갈아끼운다.

const STORAGE_KEY = "ardp.session";

// TODO : export 제거
export const DEMO_CREDENTIAL = { userId: "ardp", password: "ArdpAdmin1@" } as const;

const DEMO_ROLE = "Operator";

export type Session = {
  userId: string;
  role: string;
  signedInAt: string;
};

export function verifyCredential(userId: string, password: string) {
  return userId === DEMO_CREDENTIAL.userId && password === DEMO_CREDENTIAL.password;
}

function isSession(value: unknown): value is Session {
  return (
    typeof value === "object" &&
    value !== null &&
    typeof (value as { userId?: unknown }).userId === "string"
  );
}

/** 서버에서는 항상 null 이다 — localStorage 는 브라우저에만 있다. */
export function readSession(): Session | null {
  if (typeof window === "undefined") return null;

  const raw = window.localStorage.getItem(STORAGE_KEY);
  if (!raw) return null;

  try {
    const parsed: unknown = JSON.parse(raw);
    if (!isSession(parsed)) return null;
    // role 이 없던 시절에 저장된 세션도 로그아웃시키지 않는다.
    return { ...parsed, role: parsed.role || DEMO_ROLE };
  } catch {
    // 손으로 고쳐졌거나 옛 형식이다. 없는 것으로 본다.
    return null;
  }
}

export function writeSession(userId: string): Session {
  const session: Session = { userId, role: DEMO_ROLE, signedInAt: new Date().toISOString() };
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
  return session;
}

export function clearSession() {
  window.localStorage.removeItem(STORAGE_KEY);
}
