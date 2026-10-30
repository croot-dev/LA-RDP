import { QueryClient, QueryClientProvider, onlineManager } from "@tanstack/react-query";
import { createElement, type ComponentProps, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobState } from "@/lib/api/jobs";

import { JobExecutionMenu } from "./job-execution-actions";

const { buttons, confirm, toast, push } = vi.hoisted(() => ({
  buttons: [] as ComponentProps<"button">[],
  confirm: vi.fn(),
  toast: vi.fn(),
  push: vi.fn(),
}));

vi.mock("@/components/ardp/toast-provider", () => ({ useToast: () => ({ toast }) }));
vi.mock("@/hooks/use-confirm", () => ({ useConfirm: () => confirm }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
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

const API_HOST = "gateway.test";
const API_PORT = "8080";
const jobId = 42;
const fetchMock = vi.fn();
let client: QueryClient;

function successResponse() {
  return new Response(JSON.stringify({ job_id: 43, supersedes_job_id: jobId }), {
    status: 200,
    headers: { "content-type": "application/json" },
  });
}

beforeEach(() => {
  buttons.length = 0;
  confirm.mockReset().mockResolvedValue(true);
  toast.mockReset();
  push.mockReset();
  fetchMock.mockReset().mockImplementation(async () => successResponse());
  vi.stubGlobal("fetch", fetchMock);
  vi.stubEnv("NEXT_PUBLIC_API_HOST", API_HOST);
  vi.stubEnv("NEXT_PUBLIC_API_PORT", API_PORT);
  client = new QueryClient({
    defaultOptions: {
      queries: { retry: false, gcTime: Infinity },
      mutations: { retry: false, gcTime: Infinity },
    },
  });
  onlineManager.setOnline(true);
});

afterEach(() => {
  client.clear();
  onlineManager.setOnline(true);
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

function renderMenu(status: JobState, held = false) {
  buttons.length = 0;
  renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(JobExecutionMenu, { jobId, title: "검토 작업", status, held }),
    ),
  );
  return new Map(
    buttons
      .filter((button) => button.onClick)
      .map((button) => {
        const label = renderToStaticMarkup(createElement("span", null, button.children))
          .replace(/<[^>]*>/g, "")
          .trim();
        return [label, button] as const;
      }),
  );
}

function click(button: ComponentProps<"button"> | undefined) {
  expect(button?.onClick).toBeTypeOf("function");
  expect(button?.disabled).not.toBe(true);
  button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((settle) => {
    resolve = settle;
  });
  return { promise, resolve };
}

describe("Job execution menu", () => {
  it.each([
    ["DRAFT", false, ["실행", "삭제"]],
    ["STANDBY", false, ["실행", "재실행", "삭제"]],
    ["RUNNING", false, ["중지", "재실행"]],
    ["RUNNING", true, ["실행", "재실행", "삭제"]],
    ["DONE", false, ["재실행", "삭제"]],
    ["FAILED", false, ["재실행", "삭제"]],
    ["CANCELED", false, ["재실행", "삭제"]],
  ] as const)("renders the allowed labels for %s with held=%s", (status, held, labels) => {
    const menu = renderMenu(status, held);

    expect([...menu.keys()]).toEqual(labels);
    expect(confirm).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ["DRAFT", false, "실행", "POST", "/start"],
    ["STANDBY", false, "실행", "POST", "/start"],
    ["RUNNING", true, "실행", "DELETE", "/holds/all"],
    ["RUNNING", false, "중지", "POST", "/holds"],
    ["STANDBY", false, "재실행", "POST", "/rerun"],
    ["RUNNING", false, "재실행", "POST", "/rerun"],
    ["RUNNING", true, "삭제", "DELETE", ""],
  ] as const)("routes %s held=%s %s to %s %s", async (status, held, label, method, suffix) => {
    click(renderMenu(status, held).get(label));

    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    expect(fetchMock.mock.calls[0][0]).toBe(
      `http://${API_HOST}:${API_PORT}/api/v1/jobs/definitions/jobs/${jobId}${suffix}`,
    );
    expect(fetchMock.mock.calls[0][1].method).toBe(method);
    expect(confirm).toHaveBeenCalledTimes(1);
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
    );
    if (label === "재실행" || label === "삭제") expect(push).toHaveBeenCalledWith("/jobs");
    else expect(push).not.toHaveBeenCalled();
  });

  it.each([
    ["DRAFT", false, "실행"],
    ["RUNNING", true, "실행"],
    ["RUNNING", false, "중지"],
    ["STANDBY", false, "재실행"],
    ["RUNNING", true, "삭제"],
  ] as const)(
    "does not request canceled %s held=%s %s and permits retry",
    async (status, held, label) => {
      confirm.mockResolvedValueOnce(false);
      const button = renderMenu(status, held).get(label);
      click(button);
      await Promise.resolve();

      expect(confirm).toHaveBeenCalledTimes(1);
      expect(fetchMock).not.toHaveBeenCalled();
      expect(toast).not.toHaveBeenCalled();
      expect(push).not.toHaveBeenCalled();

      click(button);
      await vi.waitFor(() =>
        expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
      );
      expect(confirm).toHaveBeenCalledTimes(2);
      expect(fetchMock).toHaveBeenCalledTimes(1);
    },
  );

  it.each(["실행", "재실행", "삭제"])(
    "blocks duplicate and competing actions while %s is confirming and pending",
    async (label) => {
      const approval = deferred<boolean>();
      const response = deferred<Response>();
      confirm.mockReturnValueOnce(approval.promise);
      fetchMock.mockReturnValueOnce(response.promise);
      const menu = renderMenu("RUNNING", true);
      const button = menu.get(label);

      click(button);
      for (const other of menu.values()) click(other);
      expect(confirm).toHaveBeenCalledTimes(1);
      expect(fetchMock).not.toHaveBeenCalled();

      approval.resolve(true);
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
      for (const other of menu.values()) click(other);
      expect(confirm).toHaveBeenCalledTimes(1);
      expect(fetchMock).toHaveBeenCalledTimes(1);

      response.resolve(successResponse());
      await vi.waitFor(() =>
        expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
      );
      click(button);
      await vi.waitFor(() => expect(toast).toHaveBeenCalledTimes(2));
      expect(confirm).toHaveBeenCalledTimes(2);
      expect(fetchMock).toHaveBeenCalledTimes(2);
    },
  );

  it.each(["실행", "재실행", "삭제"])("allows retry after a failed %s request", async (label) => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "unavailable" }), {
        status: 503,
        headers: { "content-type": "application/json" },
      }),
    );
    const button = renderMenu("RUNNING", true).get(label);
    click(button);
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "error" })),
    );
    expect(push).not.toHaveBeenCalled();

    click(button);
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
    );
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(confirm).toHaveBeenCalledTimes(2);
  });
});
