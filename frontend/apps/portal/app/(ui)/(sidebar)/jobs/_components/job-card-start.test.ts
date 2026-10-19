import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query";
import { createElement, type ComponentProps, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobRow } from "@/lib/api/jobs";

import { JobCard } from "./job-card";
import { JobListRow } from "./job-list-row";

const { buttons, toast } = vi.hoisted(() => ({
  buttons: [] as ComponentProps<"button">[],
  toast: vi.fn(),
}));
vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/hooks/use-confirm", () => ({ useConfirm: () => vi.fn().mockResolvedValue(true) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/components/ui/button", () => ({
  Button: (props: ComponentProps<"button">) => {
    buttons.push(props);
    return null;
  },
}));
vi.mock("@/components/ui/popover", () => {
  const content = ({ children }: { children: ReactNode }) => children;
  return { Popover: content, PopoverTrigger: content, PopoverContent: content };
});

const job: JobRow = {
  job_id: 42,
  title: "시작 테스트",
  status: "DRAFT",
  file_count: 1,
  created_at: null,
  held: false,
  priority: 0,
  progress: { percent: 0, at: null },
  stages: [],
};
/** 주소의 정본은 `lib/api/client.ts` 다. 여기서 문자열로 다시 적으면 그 규칙을 검사하지 못한다. */
const API_HOST = "gateway.test";
const API_PORT = "8080";
let client: QueryClient;
const fetchMock = vi.fn();
beforeEach(() => {
  buttons.length = 0;
  toast.mockReset();
  fetchMock.mockReset();
  fetchMock.mockResolvedValue(
    new Response(JSON.stringify({ job_id: 42, status: "RUNNING" }), {
      status: 200,
      headers: { "content-type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_API_HOST", API_HOST);
  vi.stubEnv("NEXT_PUBLIC_API_PORT", API_PORT);
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  onlineManager.setOnline(true);
});
afterEach(() => {
  client.clear();
  onlineManager.setOnline(true);
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function renderJob(view: "expanded" | "list", status: JobRow["status"] = "DRAFT") {
  const component = view === "expanded" ? JobCard : JobListRow;
  renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(component, { job: { ...job, status }, onAction: vi.fn() }),
    ),
  );
  return buttons.find((candidate) => candidate["aria-label"] === `${job.title} 실행`);
}

function clickStart(view: "expanded" | "list") {
  const button = renderJob(view);
  expect(button?.onClick).toBeTypeOf("function");
  button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
  return button!;
}

describe("Job card start request", () => {
  it.each(["expanded", "list"] as const)("starts once from the visible %s action", async (view) => {
    const button = clickStart(view);
    button.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/${job.job_id}/start`,
    );
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
    );
  });
  it.each(["RUNNING", "DONE", "FAILED", "CANCELED"] as const)("hides Play for %s", (status) => {
    expect(renderJob("expanded", status)).toBeUndefined();
    expect(renderJob("list", status)).toBeUndefined();
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it("reports a start failure and allows retry", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "unavailable" }), {
        status: 503,
        headers: { "content-type": "application/json" },
      }),
    );
    const button = clickStart("list");
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "error" })),
    );
    button.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
    );
  });
});
