import { NextResponse } from "next/server";

import { applySpec } from "../store";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const body = (await request.json()) as { spec_id?: string };

  const specId = body.spec_id;
  if (!specId) {
    return NextResponse.json({ detail: "spec_id 가 없다" }, { status: 400 });
  }

  const result = applySpec(specId);
  if (result === "not_found") {
    return NextResponse.json({ detail: `없는 spec 이다 — ${specId}` }, { status: 404 });
  }
  if (result === "empty") {
    return NextResponse.json({ detail: "선택된 파일이 없다" }, { status: 400 });
  }

  return NextResponse.json(result);
}
