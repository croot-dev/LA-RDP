import { requestPendingContract } from "@/lib/api/client";

export type TimingJob = {
  job_id: number;
  title: string;
  extract_runs: number;
  semantic_runs: number;
};

export type TimingPoint = {
  stage: "semantic" | "extract";
  job_id: number;
  run_id: string;
  attempt_seq: number;
  doc_id: string;
  chunk_no: number | null;
  section_id: string | null;
  section_piece: number | null;
  step: string;
  models: string;
  duration_ms: number;
};

export type ChunkRun = {
  job_id: number;
  run_id: string;
  attempt_seq: number;
  doc_id: string;
  chunk_count: number;
  duration_ms: number;
  models: string[];
};

async function read<T>(path: string, signal: AbortSignal): Promise<T> {
  const response = await requestPendingContract(
    `/api/v1/jobs/definitions/kpis/step-timings${path}`,
    "GET",
    signal,
  );
  if (!response.ok) throw new Error(`처리 시간 조회 실패 (${response.status})`);
  return response.json() as Promise<T>;
}

export function listTimingJobs(dateFrom: string, dateTo: string, signal: AbortSignal) {
  const query = new URLSearchParams({ date_from: dateFrom, date_to: dateTo });
  return read<{ jobs: TimingJob[] }>(`/jobs?${query}`, signal);
}

export function getStepTimings(
  jobIds: number[],
  dateFrom: string,
  dateTo: string,
  signal: AbortSignal,
) {
  const query = new URLSearchParams();
  jobIds.forEach((jobId) => query.append("job_ids", String(jobId)));
  if (dateFrom) query.set("date_from", dateFrom);
  if (dateTo) query.set("date_to", dateTo);
  return read<{ points: TimingPoint[]; chunks: ChunkRun[]; truncated: boolean }>(
    `?${query}`,
    signal,
  );
}
