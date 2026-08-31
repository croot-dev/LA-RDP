import { NextResponse } from "next/server";

import { findJobDetails } from "../../store";

export const dynamic = "force-dynamic";

type Context = { params: Promise<{ job_id: string }> };

/**
 * 펼친 행 하나의 파이프라인 상세.
 *
 * @remarks
 * 목록 전체에 `details=true` 를 붙이지 않고 이 경로를 쓴다. 사람이 한 번에 펼치는 행은
 * 보통 한둘이라 나머지 상세는 만들어도 버려진다.
 */
export async function GET(_request: Request, context: Context) {
  const { job_id } = await context.params;
  const details = findJobDetails(job_id);

  if (!details) {
    return NextResponse.json({ detail: `없는 job 이다 — ${job_id}` }, { status: 404 });
  }

  return NextResponse.json(details);
}
