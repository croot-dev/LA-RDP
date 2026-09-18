import type { ConnectionType } from "@/lib/api/connections";

export interface JobSourceSummary {
  scanId: number;
  connectionId: number;
  name: string;
  connectionType: ConnectionType;
  /** 접속 설정. 등록 확인 화면이 Host 와 상세를 표시 */
  config: Record<string, unknown>;
  selectedCount: number;
}

/** 단계 사이에 전달하는 선택 결과와 등록 확인용 집계. */
export type JobSourceSelection = {
  jobName: string;
  scanIds: number[];
  sources: JobSourceSummary[];
};
