import { NextResponse } from "next/server";

import { countJobs, queryJobs } from "./store";

export const dynamic = "force-dynamic";

export function GET(request: Request) {
  const params = new URL(request.url).searchParams;
  const { items, total } = queryJobs({
    q: params.get("q") ?? "",
    state: params.get("state") ?? "",
    page: Number(params.get("page") ?? 1),
    size: Number(params.get("size") ?? 0),
  });

  return NextResponse.json({ items, total, counts: countJobs() });
}

/** Job 생성 API가 확정되기 전 payload 확인용 임시 endpoint. */
export async function POST(request: Request) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const payload: any = await request.json();
  console.log("[MOCK] Job 생성 API payload", payload);
  return NextResponse.json(payload, { status: 201 });
}
