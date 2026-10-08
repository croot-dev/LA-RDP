import { NextResponse } from "next/server";

import { saveReview } from "../../../../review-store";

export async function PUT(
  request: Request,
  { params }: { params: Promise<{ run_id: string; block_id: string }> },
) {
  const { run_id: runId, block_id: blockId } = await params;
  const body: unknown = await request.json().catch(() => null);
  if (typeof body !== "object" || body === null) {
    return NextResponse.json({ detail: "요청 본문이 올바르지 않습니다." }, { status: 422 });
  }
  const saved = saveReview(runId, blockId, body);
  if (typeof saved === "string") return NextResponse.json({ detail: saved }, { status: 422 });
  return NextResponse.json(saved);
}
