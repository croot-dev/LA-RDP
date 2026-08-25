import { NextResponse } from "next/server";

import { createSpec } from "../store";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const body = (await request.json()) as {
    name?: string;
    connection_id?: string;
    include_archives?: boolean;
  };

  const connectionId = body.connection_id;
  if (!connectionId) {
    return NextResponse.json({ detail: "connection_id 가 없다" }, { status: 400 });
  }

  const spec = createSpec({
    name: body.name ?? "",
    connection_id: connectionId,
    include_archives: body.include_archives ?? false,
  });

  return NextResponse.json(spec, { status: 201 });
}
