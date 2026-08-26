import { NextResponse } from "next/server";

import { cancelScan } from "../../../store";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ scan_id: string }> };

export async function POST(_request: Request, context: Context) {
  const { scan_id } = await context.params;
  const scan = cancelScan(scan_id);

  if (!scan) {
    return NextResponse.json({ detail: `없는 scan 이다 — ${scan_id}` }, { status: 404 });
  }

  return NextResponse.json(scan);
}
