import { NextResponse } from "next/server";

import { patchConnection, removeConnection, type MockConnectionType } from "../store";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ connection_id: string }> };

const TYPES: readonly MockConnectionType[] = ["postgresql", "oracle", "mysql", "ftp", "s3"];

/** 모르는 값은 «없는 것»으로 다룬다 — 캐스팅으로 밀어 넣으면 목록이 빈 배지를 그린다. */
function toType(value: unknown): MockConnectionType | undefined {
  return TYPES.find((type) => type === value);
}

export async function PUT(request: Request, context: Context) {
  const { connection_id } = await context.params;
  const body = (await request.json()) as {
    connection_name?: string;
    connection_type?: string;
    host?: string;
    port?: number | null;
    username?: string;
    default_path?: string;
    config?: Record<string, unknown>;
  };

  const next = patchConnection(connection_id, {
    connection_name: body.connection_name,
    connection_type: toType(body.connection_type),
    host: body.host,
    port: body.port,
    username: body.username,
    default_path: body.default_path,
    config: body.config,
  });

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
