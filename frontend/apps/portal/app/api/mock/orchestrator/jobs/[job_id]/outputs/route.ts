/* eslint-disable @typescript-eslint/no-explicit-any */

import { NextResponse } from "next/server";

const STEP_NAMES: Record<string, string> = {
  collect: "collect",
  extract: "extract",
  semantic: "semantic",
  relation: "relation",
  package: "package",
};

export async function GET(request: Request) {
  const searchParams = new URL(request.url).searchParams;
  const step = searchParams.get("step") ?? "collect";
  const keyword = (searchParams.get("q") ?? "").trim().toLocaleLowerCase();
  const page = Math.max(Number(searchParams.get("page")) || 1, 1);
  const size = Math.max(Number(searchParams.get("size")) || 5, 1);
  const prefix = STEP_NAMES[step] ?? step;

  const outputs: any[] = Array.from({ length: 12 }, (_, index) => ({
    outputId: `${step}-output-${index + 1}`,
    name: `${prefix}-output-${String(index + 1).padStart(2, "0")}.${index % 2 ? "json" : "parquet"}`,
    size: `${(index + 1) * 12} MB`,
    status: "생성 완료",
  }));
  const filtered = keyword
    ? outputs.filter((output) => output.name.toLocaleLowerCase().includes(keyword))
    : outputs;
  const start = (page - 1) * size;

  return NextResponse.json({
    items: filtered.slice(start, start + size),
    total: filtered.length,
    page,
    size,
  });
}
