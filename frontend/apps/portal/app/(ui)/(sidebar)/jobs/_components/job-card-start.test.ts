import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query";
import { createElement, type ComponentProps, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobRow } from "@/lib/api/jobs";

import { JobCard } from "./job-card";

const { buttons, toast } = vi.hoisted(() => ({
  buttons: [] as ComponentProps<"button">[],
  toast: vi.fn(),
}));
vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/components/ui/button", () => ({
  Button: (props: ComponentProps<"button">) => { buttons.push(props); return null; },
}));
vi.mock("@/components/ui/popover", () => {
  const content = ({ children }: { children: ReactNode }) => children;
  return { Popover: content, PopoverTrigger: content, PopoverContent: content };
});

const job: JobRow = {
  job_id: 42, title: "시작 테스트", status: "DRAFT", file_count: 1,
  created_at: null, progress: { percent: 0, at: null }, stages: [],
};
let client: QueryClient;
const fetchMock = vi.fn();
beforeEach(() => {
  buttons.length = 0;
  toast.mockReset();
  fetchMock.mockReset();
  fetchMock.mockResolvedValue(new Response(JSON.stringify({ job_id: 42, status: "RUNNING" }), {
    status: 200, headers: { "content-type": "application/json" },
  }));
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_API_HOST", "gateway.test");
  vi.stubEnv("NEXT_PUBLIC_API_PORT", "8080");
  client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: Infinity } } });
  onlineManager.setOnline(true);
});
afterEach(() => {
  client.clear();
  onlineManager.setOnline(true);
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function clickStart() {
  renderToStaticMarkup(createElement(QueryClientProvider, { client },
    createElement(JobCard, { job, onMenu: vi.fn(), onAction: vi.fn() })));
  const button = buttons.find((candidate) => candidate.children === "실행");
  expect(button?.onClick).toBeTypeOf("function");
  button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
  return button!;
}

describe("Job card start request", () => {
  it("sends a POST through the real API client after clicking start", async () => {
    const button = clickStart();
    button.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(fetchMock.mock.calls[0][0]).toBe("http://gateway.test:8080/api/v1/jobs/definitions/jobs/42/start");
    expect(fetchMock.mock.calls[0][1].method).toBe("POST");
    await vi.waitFor(() => expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })));
  });
});
