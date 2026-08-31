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
