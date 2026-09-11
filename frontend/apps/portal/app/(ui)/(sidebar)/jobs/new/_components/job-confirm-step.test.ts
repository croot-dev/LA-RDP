import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { emptyConnectionDraft } from "../../../connections/_components/connection-form";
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
vi.mock("@/lib/queries/jobs", () => ({ useStartJob: () => ({ mutateAsync: mocks.start }) }));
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
    { scanId: 1, name: "문서 서버", connectionType: "ftp", path: "/docs", selectedCount: 123 },
    { scanId: 2, name: "보고서 서버", connectionType: "ftp", path: "/reports", selectedCount: 7 },
  ],
};
const destination = {
  ...emptyConnectionDraft(),
  host: "db.internal",
  port: "5432",
  path: "analytics",
  username: "writer",
  password: "secret-never-render",
};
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
  it("summarizes each Source and the total without exposing credentials", () => {
    const html = render();
    for (const value of [
      "월간 분석",
      "문서 서버",
      "보고서 서버",
      "123",
      "130",
      "analytics",
      "등록 및 실행",
    ])
      expect(html).toContain(value);
    expect(html).not.toContain(destination.password);
    expect(mocks.create).not.toHaveBeenCalled();
    expect(mocks.start).not.toHaveBeenCalled();
  });
  it("registers and starts only on final submission", async () => {
    const onRegistered = vi.fn();
    render(onRegistered);
    await mocks.submit!();
    expect(mocks.create).toHaveBeenCalledWith(
      expect.objectContaining({ job_name: source.jobName, scan_ids: [1, 2] }),
    );
    expect(mocks.start).toHaveBeenCalledWith(42);
    expect(onRegistered).toHaveBeenCalledOnce();
    expect(mocks.push).toHaveBeenCalledWith("/jobs");
  });
  it("retries starting the same Job after a start failure", async () => {
    mocks.start.mockRejectedValueOnce(new Error("start failed"));
    render();
    await expect(mocks.submit!()).rejects.toThrow("start failed");
    await mocks.submit!();
    expect(mocks.create).toHaveBeenCalledOnce();
    expect(mocks.start.mock.calls).toEqual([[42], [42]]);
  });
});
