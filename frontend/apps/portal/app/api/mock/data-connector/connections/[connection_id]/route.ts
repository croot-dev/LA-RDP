import { NextResponse } from "next/server";

import { parseConnectionPayload } from "../connection-payload";
import { patchConnection, removeConnection } from "../store";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ connection_id: string }> };

export async function PUT(request: Request, context: Context) {
  const { connection_id } = await context.params;
  const raw = await request.json().catch(() => null);
  const parsed = parseConnectionPayload(raw, { passwordRequired: false });
  if (!parsed.success)
    return NextResponse.json({ detail: "접속 정보를 확인해 주세요." }, { status: 400 });
  const body = parsed.data;

  const next = patchConnection(
    connection_id,
    {
      connection_name: body.connection_name,
      connection_type: body.connection_type,
      host: body.host,
      port: body.port,
      username: body.username,
      default_path: body.default_path,
      config: body.config,
    },
    body.password,
  );

  if (!next) {
    return NextResponse.json(
      { detail: `없는 connection 이다 — ${connection_id}` },
      { status: 404 },
    );
  }

  return NextResponse.json(next);
}

export async function DELETE(_request: Request, context: Context) {
  const { connection_id } = await context.params;

  if (!removeConnection(connection_id)) {
    // 없는 것을 지웠는데 성공이라고 하면, 화면은 「지워졌다」로 표시하고 새로고침하면 살아 있다.
    return NextResponse.json(
      { detail: `없는 connection 이다 — ${connection_id}` },
      { status: 404 },
    );
  }

  return new NextResponse(null, { status: 204 });
}
