import { NextResponse } from "next/server";

import { queryFiles } from "../store";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const body = (await request.json()) as {
    spec_id?: string;
    query?: string;
    offset?: number;
    limit?: number;
  };

  const specId = body.spec_id;
  if (!specId) {
    return NextResponse.json({ detail: "spec_id 가 없다" }, { status: 400 });
  }

  const page = queryFiles({
    spec_id: specId,
    query: body.query,
    offset: body.offset,
    limit: body.limit,
  });

  return NextResponse.json(page);
}
