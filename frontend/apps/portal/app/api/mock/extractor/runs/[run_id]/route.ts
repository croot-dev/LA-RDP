import { readFile } from "node:fs/promises";
import path from "node:path";

import { NextResponse } from "next/server";

import type { ExtractionFiles } from "@/lib/api/extractions";

/**
 * 저장소의 extractor 샘플 산출물 위치.
 *
 * @remarks
 * 개발 서버(`apps/portal`)에서 실행할 때만 존재. 컨테이너처럼 `frontend/` 만 마운트한
 * 환경에서는 없으므로 404 응답.
 */
const SAMPLES = path.resolve(process.cwd(), "../../../tools/samples/extractor");

/** 입력 파일 확장자별 샘플. 목록에 없는 확장자는 run 식별자로 고정 배정. */
const SAMPLE_BY_EXTENSION: Readonly<Record<string, string>> = {
  hwp: "travel-hwp",
  hwpx: "tour-hwpx",
  xls: "aoi-xlsm",
  xlsx: "aoi-xlsm",
  xlsm: "aoi-xlsm",
  docx: "xcal5-docx",
  pdf: "xcal5-docx",
  pptx: "xcal5-docx",
};

const SAMPLE_NAMES = ["travel-hwp", "tour-hwpx", "aoi-xlsm", "xcal5-docx"] as const;

function sampleFor(runId: string, inputName: string) {
  const extension = inputName.split(".").pop()?.toLowerCase() ?? "";
  const known = SAMPLE_BY_EXTENSION[extension];
  if (known) return known;
  const hash = [...runId].reduce((sum, char) => sum + char.charCodeAt(0), 0);
  return SAMPLE_NAMES[hash % SAMPLE_NAMES.length];
}

async function readOptional(directory: string, ...names: string[]) {
  for (const name of names) {
    try {
      return await readFile(path.join(directory, name), "utf8");
    } catch {
      // 다음 후보 이름 확인
    }
  }
  return null;
}

export async function GET(request: Request, { params }: { params: Promise<{ run_id: string }> }) {
  const { run_id: runId } = await params;
  const inputName = new URL(request.url).searchParams.get("input_name") ?? "";
  const directory = path.join(SAMPLES, sampleFor(runId, inputName));

  const [markdown, document, blocks, manifest] = await Promise.all([
    readOptional(directory, "extracted.md"),
    readOptional(directory, "document.json"),
    readOptional(directory, "blocks.jsonl"),
    readOptional(directory, "extractor_manifest.json", "구성명세.json"),
  ]);
  if (markdown === null && document === null && blocks === null) {
    return NextResponse.json({ detail: "추출 산출물 샘플이 없습니다." }, { status: 404 });
  }

  const body: ExtractionFiles = {
    run_id: runId,
    markdown,
    document,
    blocks,
    manifest,
  };
  return NextResponse.json(body);
}
