/* eslint-disable @typescript-eslint/no-explicit-any */

import { apiClient } from "@/lib/api/client";

// Mock 단계에서는 화면 변경을 빠르게 반영할 수 있도록 응답 계약을 열어 둔다.
export async function getJobOverview(jobId: string): Promise<any> {
  const path = `/api/mock/orchestrator/jobs/${jobId}` as const;
  const { data, error } = await apiClient.GET(path);

  if (error || !data) throw new Error("Job 상세 정보를 불러오지 못했습니다.");
  return data;
}
