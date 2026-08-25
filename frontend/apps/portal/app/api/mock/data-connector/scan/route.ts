import { NextResponse } from "next/server";

import { startScan } from "../store";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const body = (await request.json()) as { spec_id?: string };

  const specId = body.spec_id;
  if (!specId) {
    return NextResponse.json({ detail: "spec_id 가 없다" }, { status: 400 });
  }

  const scan = startScan(specId);
  if (!scan) {
    return NextResponse.json({ detail: `없는 spec 이다 — ${specId}` }, { status: 404 });
  }

  return NextResponse.json(scan, { status: 202 });
}
