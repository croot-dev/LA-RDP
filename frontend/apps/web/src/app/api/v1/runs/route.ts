import { NextResponse } from "next/server";

import { platformFetch } from "@/server/gateways/platform";
import { currentSession } from "@/server/session";
import type { RunView } from "@ardp/api-client";

export const dynamic = "force-dynamic";

// 실행 상태는 «플랫폼 API» 를 통한다. 엔진의 GraphQL 을 직접 부르면
// 엔진을 바꿀 때 화면이 같이 깨진다.
export async function POST(request: Request) {
  currentSession();
  const body = await request.json().catch(() => ({}));
  const run = await platformFetch<RunView>("/runs", {
    method: "POST",
    body: JSON.stringify(body),
  });
  return NextResponse.json(run, { status: 202 });
}
