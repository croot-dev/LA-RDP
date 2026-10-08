import { NextResponse } from "next/server";

import { reviewsOf } from "../../../review-store";

export async function GET(_request: Request, { params }: { params: Promise<{ run_id: string }> }) {
  const { run_id: runId } = await params;
  return NextResponse.json({ items: reviewsOf(runId) });
}
