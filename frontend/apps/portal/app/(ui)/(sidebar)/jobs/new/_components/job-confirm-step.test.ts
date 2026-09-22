import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { ConnectionRow } from "@/lib/api/connections";

import { JobConfirmStep } from "./job-confirm-step";
import type { JobSourceSelection } from "./job-source-selection";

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
function render(onRegistered = vi.fn()) {
  return renderToStaticMarkup(
    createElement(JobConfirmStep, {
      source,
      destination,
      onRegistered,
      onBack: vi.fn(),
      onEditSource: vi.fn(),
    }),
  );
}
beforeEach(() => {
  vi.clearAllMocks();
  mocks.create.mockResolvedValue(42);
  mocks.start.mockResolvedValue(undefined);
});

describe("Job registration confirmation", () => {
  // Source 는 Host 를 펴서 보이고 나머지 config 는 Popover 로 넘긴다.
  it("summarizes each Source with its host and the selected total", () => {
    const html = render();
    for (const value of [
      "월간 분석",
      "문서 서버",
      "docs.internal:21",
      "보고서 서버",
      "reports.internal:21",
      "123",
      "130",
      "Job 생성",
    ])
      expect(html).toContain(value);
    expect(mocks.create).not.toHaveBeenCalled();
    expect(mocks.start).not.toHaveBeenCalled();
  });

  // Destination 은 접속 정보를 JSON 으로 펴서 보인다.
  it("shows the Destination config as JSON", () => {
    const html = render();

    expect(html).toContain("db.internal");
    expect(html).toContain("analytics");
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
