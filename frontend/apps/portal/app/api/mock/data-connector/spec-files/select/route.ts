import { NextResponse } from "next/server";

import { setSelected } from "../../store";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const body = (await request.json()) as {
    spec_id?: string;
    file_ids?: string[];
    value?: boolean;
  };

  const specId = body.spec_id;
  if (!specId || !body.file_ids) {
    return NextResponse.json({ detail: "spec_id · file_ids 가 없다" }, { status: 400 });
  }

  setSelected(specId, body.file_ids, body.value ?? true);
  return new NextResponse(null, { status: 204 });
}
