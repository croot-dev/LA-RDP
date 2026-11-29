import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";

import { DEFAULT_ANALYSIS_PREVIEW, type AnalysisPreviewOptions } from "../../_lib/analysis-options";
import type { JobSourceSelection } from "../../_lib/job-source-selection";
import { JobConfirmStep } from "./job-confirm-step";

const mocks = vi.hoisted(() => ({
  create: vi.fn(),
  start: vi.fn(),
  push: vi.fn(),
  toast: vi.fn(),
  submit: null as null | (() => Promise<void>),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }));
vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast: mocks.toast }) }));
vi.mock("@/lib/queries/connection-types", () => ({
  useConnectionTypeLabel: () => (type: string) => type,
}));
vi.mock("@/lib/queries/jobs", () => ({
  useCreateJob: () => ({ mutateAsync: mocks.create }),
  useStartJob: () => ({ mutateAsync: mocks.start }),
}));
vi.mock("@/lib/api/jobs", () => ({ createJob: mocks.create }));
vi.mock("@/hooks/use-form-submit", () => ({
  useFormSubmit: (action: () => Promise<void>) => {
    mocks.submit = action;
    return { submitting: false, error: "", handleSubmit: vi.fn() };
  },
}));

const source: JobSourceSelection = {
  jobName: "월간 분석",
  scanIds: [1, 2],
  sources: [
    {
      scanId: 1,
      connectionId: 11,
      name: "문서 서버",
      connectionType: "ftp",
      config: { host: "docs.internal", port: 21 },
      selectedCount: 123,
    },
    {
      scanId: 2,
      connectionId: 12,
      name: "보고서 서버",
      connectionType: "ftp",
      config: { host: "reports.internal", port: 21 },
      selectedCount: 7,
    },
  ],
};
const destination = {
  connection_id: 21,
  name: "분석 DB",
  connection_type: "postgres",
  config: { host: "db.internal", port: 5432, database: "analytics", username: "writer" },
} as unknown as ConnectionRow;
function render(
  onRegistered = vi.fn(),
  enrichment = true,
  governance = true,
  domainExpert = true,
  analysisPreview?: AnalysisPreviewOptions,
) {
  return renderToStaticMarkup(
    createElement(JobConfirmStep, {
      source,
      destination,
      enrichment,
      governance,
      domainExpert,
      analysisPreview,
      onRegistered,
      onBack: vi.fn(),
      onEditSource: vi.fn(),
      onEditAnalysis: vi.fn(),
    }),
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  mocks.create.mockResolvedValue(42);
  mocks.start.mockResolvedValue(undefined);
});

describe("Job registration confirmation", () => {
  it("sends every analysis option in the job API payload", async () => {
    render(vi.fn(), false, true, false, {
      ...DEFAULT_ANALYSIS_PREVIEW,
      confidenceThresholds: [0.6, 0.9],
      generateCandidates: false,
      analyzeRelations: false,
    });
    await mocks.submit!();
    expect(mocks.create).toHaveBeenCalledWith({
      job_name: source.jobName,
      scan_ids: source.scanIds,
      destination_connection_id: destination.connection_id,
      priority: 0,
      parameters: {
        domain_expert: false,
        governance: false,
        enrichment: false,
        thresholds: { green_min: 0.9, yellow_min: 0.6 },
        generate_candidates: false,
        analyze_relations: false,
      },
    });
  });

  it.each([
    [true, true, true],
    [true, true, false],
    [true, false, true],
    [true, false, false],
    [false, true, true],
    [false, true, false],
    [false, false, true],
    [false, false, false],
  ])(
    "enforces enrichment=%s, governance=%s and domain_expert=%s dependencies",
    async (enrichment, governance, domainExpert) => {
      render(vi.fn(), enrichment, governance, domainExpert);
      await mocks.submit!();
      expect(mocks.create).toHaveBeenCalledWith(
        expect.objectContaining({
          parameters: {
            domain_expert: enrichment && domainExpert,
            governance: enrichment && governance,
            enrichment,
            ...(enrichment && governance ? { gd_job_ids: [] } : {}),
            thresholds: { green_min: 0.85, yellow_min: 0.5 },
            generate_candidates: true,
            analyze_relations: true,
          },
        }),
      );
    },
  );

  it("does not create or start a job before submission", () => {
    render();
    expect(mocks.create).not.toHaveBeenCalled();
    expect(mocks.start).not.toHaveBeenCalled();
  });

  it("registers without starting and returns to the list", async () => {
    const onRegistered = vi.fn();
    render(onRegistered);
    await mocks.submit!();
    expect(mocks.create).toHaveBeenCalledWith(
      expect.objectContaining({ job_name: source.jobName, scan_ids: [1, 2] }),
    );
    expect(mocks.start).not.toHaveBeenCalled();
    expect(onRegistered).toHaveBeenCalledOnce();
    expect(mocks.push).toHaveBeenCalledWith("/jobs");
  });
  it("allows retry after registration fails", async () => {
    mocks.create.mockRejectedValueOnce(new Error("create failed"));
    render();
    await expect(mocks.submit!()).rejects.toThrow("create failed");
    expect(mocks.push).not.toHaveBeenCalled();
    await mocks.submit!();
    expect(mocks.create).toHaveBeenCalledTimes(2);
    expect(mocks.start).not.toHaveBeenCalled();
  });
  it("does not create again after success while navigating", async () => {
    render();
    await mocks.submit!();
    await mocks.submit!();
    expect(mocks.create).toHaveBeenCalledOnce();
    expect(mocks.push).toHaveBeenCalledOnce();
  });
});
