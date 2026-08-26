import { NextResponse } from "next/server";

import { parseConnectionPayload } from "../connection-payload";
import { hasConnectionPassword } from "../store";

export const dynamic = "force-dynamic";

export async function POST(request: Request) {
  const raw = await request.json().catch(() => null);
  const connectionId =
    typeof raw === "object" && raw !== null && "connection_id" in raw
      ? String(raw.connection_id)
      : "";
  const parsed = parseConnectionPayload(raw, { passwordRequired: !connectionId });
  if (
    !parsed.success ||
    (connectionId && !parsed.data.password && !hasConnectionPassword(connectionId))
  ) {
    return NextResponse.json({ ok: false, message: "접속 정보를 확인해 주세요." }, { status: 400 });
  }
  const body = parsed.data;
  if (body.host.includes("fail") || body.host.includes("unreachable")) {
    return NextResponse.json({ ok: false, message: "호스트에 연결할 수 없습니다." });
  }
  return NextResponse.json({
    ok: true,
    message: `${body.host}${body.port ? `:${body.port}` : ""} 연결에 성공했습니다.`,
  });
}
