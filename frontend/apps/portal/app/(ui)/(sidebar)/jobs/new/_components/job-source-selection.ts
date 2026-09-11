import type { ConnectionType } from "@/lib/api/connections";

export interface JobSourceSummary {
  scanId: number;
  name: string;
  connectionType: ConnectionType;
  path: string;
  selectedCount: number;
}

/** 단계 사이에 전달하는 선택 결과와 등록 확인용 집계. */
export type JobSourceSelection = {
  jobName: string;
  scanIds: number[];
  sources: JobSourceSummary[];
};
