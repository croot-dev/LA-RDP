import { NextResponse } from "next/server";

import { queryConnections } from "./store";

// 개발용 목. 백엔드가 이 목록 API 를 열면 이 폴더를 지우고 `lib/api/connections.ts` 의
// 경로만 `/api/v1/` 로 바꾼다 — 화면 코드는 그대로다.

export const dynamic = "force-dynamic";

export function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const items = queryConnections({
    q: params.get("q") ?? "",
    type: params.get("type") ?? "",
  });

  return NextResponse.json({ items, total: items.length });
}
