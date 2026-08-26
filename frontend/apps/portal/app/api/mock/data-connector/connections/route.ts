import { NextResponse } from "next/server";

import { parseConnectionPayload } from "./connection-payload";
import { addConnection, queryConnections } from "./store";

// 개발용 목. 백엔드가 이 목록 API 를 열면 이 폴더를 지우고 `lib/api/connections.ts` 의
// 경로만 `/api/v1/` 로 바꾼다 — 화면 코드는 그대로다.

export const dynamic = "force-dynamic";

export function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const { items, total } = queryConnections({
    q: params.get("q") ?? "",
    type: params.get("type") ?? "",
    page: Number(params.get("page") ?? 0),
    size: Number(params.get("size") ?? 0),
  });

  return NextResponse.json({ items, total });
}

export async function POST(request: Request) {
  const raw = await request.json().catch(() => null);
  const parsed = parseConnectionPayload(raw, { passwordRequired: true });
  if (!parsed.success)
    return NextResponse.json({ detail: "접속 정보를 확인해 주세요." }, { status: 400 });
  const body = parsed.data;
  return NextResponse.json(
    addConnection({
      connection_name: body.connection_name.trim(),
      connection_type: body.connection_type,
      host: body.host.trim(),
      port: body.port,
      username: body.username,
      default_path: body.default_path,
      config: body.config,
      password: body.password!,
    }),
    { status: 201 },
  );
}
