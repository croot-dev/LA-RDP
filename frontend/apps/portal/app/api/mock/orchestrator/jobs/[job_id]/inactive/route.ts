import { NextResponse } from "next/server";

import { deactivateJob } from "../../store";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ job_id: string }> };

export async function POST(_request: Request, context: Context) {
  const { job_id } = await context.params;
  const next = deactivateJob(job_id);

  if (!next) {
    return NextResponse.json({ detail: `없는 job 이다 — ${job_id}` }, { status: 404 });
  }

  return NextResponse.json(next);
}
