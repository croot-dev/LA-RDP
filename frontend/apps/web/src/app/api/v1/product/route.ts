import { NextResponse } from "next/server";

import { platformFetch } from "@/server/gateways/platform";
import type { ProductView } from "@ardp/api-client";

export const dynamic = "force-dynamic";

// 화면 구성은 «데이터»다. 고객 오버레이는 백엔드에서 이미 병합되어 온다 —
// 병합을 프론트에서 하면 규칙(고정/열림)이 두 곳에 생긴다.
export async function GET() {
  const product = await platformFetch<ProductView>("/product");
  return NextResponse.json(product);
}
