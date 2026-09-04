import type { ConnectionType } from "@/lib/api/connections";

export type JobSourceSelection = {
  jobName: string;
  scanIds: number[];
};

export type JobCreatePayload = {
  job_name: string;
  scan_ids: number[];
  destination: {
    connection_type: ConnectionType;
    config: Record<string, unknown>;
    secret: string;
  };
};
