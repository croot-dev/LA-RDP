import { NextResponse } from "next/server";

import { platformFetch } from "@/server/gateways/platform";
import type { DataPackView } from "@ardp/api-client";

export const dynamic = "force-dynamic";

export async function GET() {
  return NextResponse.json(await platformFetch<DataPackView[]>("/datapacks"));
}
