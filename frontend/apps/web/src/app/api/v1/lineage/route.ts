import { NextResponse } from "next/server";

import { platformFetch } from "@/server/gateways/platform";
import type { LineageView } from "@ardp/api-client";

export const dynamic = "force-dynamic";

export async function GET(request: Request) {
  const uri = new URL(request.url).searchParams.get("uri");
  if (!uri) {
    return NextResponse.json({ error: "uri 가 필요하다" }, { status: 400 });
  }
  const view = await platformFetch<LineageView>(
    `/lineage?uri=${encodeURIComponent(uri)}`,
  );
  return NextResponse.json(view);
}
