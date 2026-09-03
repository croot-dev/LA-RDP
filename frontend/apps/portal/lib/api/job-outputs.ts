/* eslint-disable @typescript-eslint/no-explicit-any */

import { apiClient } from "@/lib/api/client";

export async function listJobOutputs(
  jobId: string,
  query: { step: string; q: string; page: number; size: number },
): Promise<any> {
  const path = `/api/mock/orchestrator/jobs/${jobId}/outputs` as const;
  const { data, error } = await apiClient.GET(path, {
    params: {
      query: {
        step: query.step,
        q: query.q,
        page: String(query.page),
        size: String(query.size),
      },
    },
  });

  if (error || !data) throw new Error("STEP 산출물을 불러오지 못했습니다.");
  return data;
}
