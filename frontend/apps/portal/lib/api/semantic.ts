import { readJsonLines, type JsonLines } from "@/lib/jsonl";
import { getRunArtifactResponse } from "./artifacts";

/**
 * 의미 분석 run 의 `enrichment.jsonl`. 섹션마다 한 줄.
 *
 * @remarks
 * 외주 이미지의 산출물이라 app-api 스키마에 없음. 줄의 형식은 이미지의
 * `GET /v1/schemas/semantic/enrichment.json` 이 정본.
 */
export async function getSemanticEnrichment(
  jobId: number,
  runId: string,
  signal?: AbortSignal,
): Promise<JsonLines> {
  const response = await getRunArtifactResponse(jobId, runId, "enrichment.jsonl", signal);
  return readJsonLines(response, signal);
}
