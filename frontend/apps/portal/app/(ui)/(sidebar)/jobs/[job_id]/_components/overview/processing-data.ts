import type { components } from "@ardp/api-client";

import type { JobState } from "@/lib/api/jobs";

import type { ConnectionDraft } from "../../../../connections/_components/connection-form";
import type { JobSourceSelection } from "../../../new/_components/job-source-selection";

type Schemas = components["schemas"];

type JobSourceConnection = JobSourceSelection["sources"][number] &
  Pick<ConnectionDraft, "host" | "port" | "username">;

export const registration: Omit<JobSourceSelection, "sources"> & {
  sources: JobSourceConnection[];
} = {
  jobName: "고객 지원 지식베이스 동기화",
  scanIds: [101, 102, 103],
  sources: [
    {
      scanId: 101,
      name: "고객 지원 가이드",
      connectionType: "ftp",
      path: "/support/guides",
      selectedCount: 720,
      host: "support-ftp.internal",
      port: "21",
      username: "support_reader",
    },
    {
      scanId: 102,
      name: "제품 매뉴얼",
      connectionType: "ftp",
      path: "/products/manuals",
      selectedCount: 420,
      host: "product-ftp.internal",
      port: "21",
      username: "manual_reader",
    },
    {
      scanId: 103,
      name: "고객 지원 FAQ",
      connectionType: "postgres",
      path: "support_faq",
      selectedCount: 140,
      host: "support-db.internal",
      port: "5432",
      username: "faq_reader",
    },
  ],
};
/**
 * 원천의 접속 정보 전체.
 *
 * @remarks
 * 계약이 `config` 를 해석하지 않고 그대로 낸다 — 모양은 유형이 정하고 유형별 분기는
 * 커넥터의 `drivers/` 안에서 끝난다. 표의 칸으로 쓰는 넷(`host`·`port`·`username`·
 * `path`)도 여기 들어 있고, 화면은 나머지 키를 보려고 이것을 편다.
 *
 * `secret` 은 이 안에도 없다 (평문이라 어떤 응답에도 안 싣는다).
 */
export function sourceConfig(source: JobSourceConnection): Record<string, unknown> {
  const common = {
    host: source.host,
    port: source.port,
    username: source.username,
    path: source.path,
  };
  return source.connectionType === "ftp"
    ? { ...common, passive: true, encoding: "UTF-8", timeout_s: 30 }
    : { ...common, ssl: true, schema: "public", statement_timeout_ms: 60000 };
}

export const destination: Omit<ConnectionDraft, "password"> = {
  name: "지식베이스 저장소",
  connection_type: "postgres",
  host: "knowledge-db.internal",
  port: "5432",
  username: "knowledge_writer",
  path: "support_knowledge",
  ssl: true,
  passive: false,
};
// Destination 등록 Form의 읽기 전용 기본 옵션.
export const packagingOptions = {
  includeOriginal: false,
  compress: true,
  format: "tar",
} as const;
/**
 * 화면이 미리 보는 Job 상태. 계약의 상태 어휘를 그대로 사용.
 *
 * @remarks
 * 값을 손으로 적으면 계약이 상태를 늘릴 때 화면만 모른 채로 남음.
 */
export type Scenario = JobState;

/**
 * `pipeline` 의 한 줄. `PIPELINE` 표 그대로라 화면 칸 다섯 개와 목록이 다름 —
 * `ardp-packager` 가 `bundling` 과 `publishing` 두 줄.
 */
const PIPELINE_ROWS: [number, string, string, string][] = [
  [1, "ardp-connector", "main", "1-file"],
  [2, "ardp-extractor", "main", "1-file"],
  [3, "ardp-domain-agent", "semantic_analysis", "n-file"],
  [4, "ardp-domain-agent", "relation_extraction", "n-file"],
  [5, "ardp-packager", "bundling", "n-file"],
  [6, "ardp-packager", "publishing", "n-file"],
];

/**
 * `GET /jobs/definitions/jobs/{job_id}` 응답의 mock.
 *
 * @remarks
 * 실제 호출로 바뀔 때까지의 임시값이라 계약 타입을 그대로 지어 필드가 어긋나지 않게 함.
 * `parameters` 가 빈 객체이고 `supersedes_job_id` 가 `null` 인 것이 흔한 응답 —
 * 화면은 그 경우를 기본으로 두고 값이 있을 때만 더 보여줌.
 *
 * @param scenario - 미리 볼 상태
 */
export function jobDetail(scenario: Scenario): Schemas["Orchestrator_JobOut"] {
  const draft = scenario === "DRAFT";
  return {
    job_id: 81,
    title: registration.jobName,
    status: scenario,
    status_msg: scenario === "FAILED" ? "의미분석 실패 · 520건 중단" : null,
    file_count: draft ? 0 : 3781,
    delivered_uri:
      scenario === "DONE"
        ? "s3://ardp/job/81/7/8aea097a-85e2-5263-b981-3ec98f6959ba/document.json"
        : null,
    supersedes_job_id: null,
    parameters: {},
    pipeline: PIPELINE_ROWS.map(([sequence_no, component_nm, module_nm, run_type]) => {
      const total = draft ? 0 : run_type === "1-file" ? 3781 : 1;
      const failed = !draft && sequence_no === 1 ? 1 : 0;
      return {
        sequence_no,
        component_nm,
        module_nm,
        run_type,
        // run 이 하나도 없으면 `PENDING` — 계약이 「아직 안 왔다」와 「없다」를 가르는 값.
        status: draft ? "PENDING" : "COMPLETED",
        total,
        completed: total - failed,
        failed,
      };
    }),
  };
}

/**
 * Job 개요에 띄우는 세 시각. 값이 없으면 `null`.
 *
 * @remarks
 * `GET /jobs/{job_id}` 는 시각을 하나도 싣지 않아 {@link jobDetail} 과 따로 둔다 —
 * 계약에 없는 필드를 `JobOut` 에 얹으면 실제 응답과 어긋남. 실제 출처는 셋이 다르다.
 *
 * - `createdAt` — 목록 API(`GET /jobs`)의 `JobListRowOut.created_at`
 * - `startedAt` · `endedAt` — run 의 `requested_at` · `completed_at` (`.../runs`)
 *   Job 은 run 을 여럿 가지므로 첫 run 의 시작과 마지막 run 의 종료.
 *
 * @param scenario - 미리 볼 상태
 */
export function jobTimestamps(scenario: Scenario): {
  createdAt: string | null;
  startedAt: string | null;
  endedAt: string | null;
} {
  const createdAt = "2026.09.17 08:52";
  if (scenario === "DRAFT") return { createdAt, startedAt: null, endedAt: null };
  return {
    createdAt,
    startedAt: "2026.09.17 09:00",
    endedAt: scenario === "RUNNING" ? null : "2026.09.17 09:18",
  };
}

/** {@link sourceCounts} 한 줄. 계약의 `JobConnectionOut.counts` 와 같은 모양. */
export type SourceCounts = { total: number; completed: number; failed: number };

/**
 * 원천별 수집 결과.
 *
 * @remarks
 * 1단계(`ingest`) run 을 원천으로 접은 수다. 뒤 단계의 실패는 세지 않는다 — 그것은
 * 원천의 문제가 아니라 처리의 문제이고 {@link processingStages} 가 낸다. 그래서 여기
 * `failed` 의 합은 `ingest` 단계의 `failed` 와 같다.
 *
 * @param scenario - 미리 볼 상태
 * @returns `scanId` 로 찾는 표. 실행 전이면 셋 다 0
 */
export function sourceCounts(scenario: Scenario): Record<number, SourceCounts> {
  // ingest 단계의 실패 20건을 원천에 나눈 것 — 합이 어긋나면 화면이 서로 다른 말을 한다.
  const failures: Record<number, number> = { 101: 12, 102: 6, 103: 2 };
  return Object.fromEntries(
    registration.sources.map((source) => {
      const total = source.selectedCount;
      if (scenario === "DRAFT") return [source.scanId, { total, completed: 0, failed: 0 }];
      const failed = failures[source.scanId] ?? 0;
      return [source.scanId, { total, completed: total - failed, failed }];
    }),
  );
}

export const stageIds = ["ingest", "extract", "semantic", "relation", "package"] as const;
export type ProcessingStage = {
  id: string;
  status: Scenario;
  total: number | null;
  completed: number;
  failed: number;
  running: number;
  waiting: number;
  aborted: number;
  seconds: number;
};
export function processingStages(scenario: Scenario): ProcessingStage[] {
  return stageIds.map((id, index) => {
    const base: ProcessingStage = {
      id,
      status: "DRAFT",
      total: null,
      completed: 0,
      failed: 0,
      running: 0,
      waiting: 0,
      aborted: 0,
      seconds: 0,
    };
    if (scenario === "DRAFT" || (scenario !== "DONE" && index > 2)) return base;
    const total = [1280, 1260, 1248, 1240, 1240][index];
    if (scenario !== "DONE" && index === 2)
      return {
        ...base,
        status: scenario,
        total,
        completed: 720,
        failed: 8,
        running: scenario === "RUNNING" ? 120 : 0,
        waiting: scenario === "RUNNING" ? 400 : 0,
        aborted: scenario === "RUNNING" ? 0 : 520,
        seconds: 270,
      };
    const failed = [20, 12, 8, 0, 0][index];
    return {
      ...base,
      status: "DONE",
      total,
      completed: total - failed,
      failed,
      seconds: [134, 272, 436, 128, 110][index],
    };
  });
}
