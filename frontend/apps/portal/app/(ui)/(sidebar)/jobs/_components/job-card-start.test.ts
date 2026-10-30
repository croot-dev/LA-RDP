import {
  QueryClient,
  QueryClientProvider,
  QueryObserver,
  onlineManager,
} from "@tanstack/react-query";
import { createElement, type ComponentProps, type ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { JobRow } from "@/lib/api/jobs";

import { JobCard } from "./job-card";
import { JobListRow } from "./job-list-row";

const { buttons, confirm, push, toast } = vi.hoisted(() => ({
  buttons: [] as ComponentProps<"button">[],
  push: vi.fn(),
  confirm: vi.fn(),
  toast: vi.fn(),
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
  confirm.mockReset().mockResolvedValue(true);
  push.mockReset();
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

function renderJob(
  view: "expanded" | "list",
  status: JobRow["status"] = "DRAFT",
  held = false,
  stages: JobRow["stages"] = [],
) {
  const component = view === "expanded" ? JobCard : JobListRow;
  renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(component, { job: { ...job, status, held, stages }, onAction: vi.fn() }),
    ),
  );
  const label = (status === "RUNNING" || status === "STANDBY") && held ? "재개" : "실행";
  return buttons.find((candidate) => candidate["aria-label"] === `${job.title} ${label}`);
}

function clickStart(view: "expanded" | "list", status: JobRow["status"] = "DRAFT", held = false) {
  const button = renderJob(view, status, held);
  expect(button?.onClick).toBeTypeOf("function");
  button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
  return button!;
}

function clickMenu(label: string) {
  const button = buttons.find((candidate) => candidate.children === label && candidate.onClick);
  expect(button?.onClick).toBeTypeOf("function");
  button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((settle) => {
    resolve = settle;
  });
  return { promise, resolve };
}

/** Let competing confirmation/mutation promise callbacks finish before inspecting requests. */
const nextTurn = () => new Promise<void>((resolve) => setTimeout(resolve, 0));

describe("Job card start request", () => {
  it("blocks quick start while the menu is waiting for confirmation", async () => {
    const approval = deferred<boolean>();
    confirm.mockReturnValueOnce(approval.promise);
    const button = renderJob("list");
    clickMenu("실행");
    button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
    expect(confirm).toHaveBeenCalledOnce();
    expect(fetchMock).not.toHaveBeenCalled();
    approval.resolve(true);
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
    );
    expect(fetchMock).toHaveBeenCalledOnce();
  });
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
  it.each([
    ["expanded", "STANDBY", true],
    ["list", "STANDBY", true],
    ["expanded", "RUNNING", true],
    ["list", "RUNNING", true],
  ] as const)(
    "opens the %s resume menu for %s held=%s without an execution request",
    (view, status, held) => {
      clickStart(view, status, held);
      expect(fetchMock).not.toHaveBeenCalled();
      expect(toast).not.toHaveBeenCalled();
    },
  );
  it.each(["STANDBY", "RUNNING", "DONE", "FAILED", "CANCELED"] as const)(
    "hides Play for %s",
    (status) => {
      expect(renderJob("expanded", status)).toBeUndefined();
      expect(renderJob("list", status)).toBeUndefined();
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );
  it.each([
    ["expanded", "실행"],
    ["list", "실행"],
    ["expanded", "삭제"],
    ["list", "삭제"],
  ] as const)(
    "blocks the %s popover %s while its Play request is pending",
    async (view, action) => {
      const response = deferred<Response>();
      fetchMock.mockReturnValueOnce(response.promise);
      clickStart(view);
      await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

      clickMenu(action);
      await nextTurn();
      expect(fetchMock).toHaveBeenCalledTimes(1);

      response.resolve(
        new Response(JSON.stringify({ job_id: job.job_id, status: "RUNNING" }), {
          status: 200,
          headers: { "content-type": "application/json" },
        }),
      );
      await vi.waitFor(() =>
        expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
      );
      expect(fetchMock).toHaveBeenCalledTimes(1);
    },
  );
  it("keeps other actions locked until both list and detail caches finish refreshing", async () => {
    const listData = { items: [job] };
    const detailData = { job_id: job.job_id, status: "RUNNING" };
    const listRefresh = deferred<typeof listData>();
    const detailRefresh = deferred<typeof detailData>();
    const listQuery = vi.fn(() => listRefresh.promise);
    const detailQuery = vi.fn(() => detailRefresh.promise);
    const listObserver = new QueryObserver(client, {
      queryKey: ["jobs", { page: 1 }],
      queryFn: listQuery,
      initialData: listData,
      staleTime: Infinity,
    });
    const detailObserver = new QueryObserver(client, {
      queryKey: ["job-overview", String(job.job_id)],
      queryFn: detailQuery,
      initialData: detailData,
      staleTime: Infinity,
    });
    const unsubscribeList = listObserver.subscribe(() => undefined);
    const unsubscribeDetail = detailObserver.subscribe(() => undefined);

    try {
      const button = renderJob("list");
      // 메뉴도 같은 개요 캐시를 참조한다. 지연 응답을 제어하는 테스트 observer를 복원한다.
      detailObserver.setOptions({
        queryKey: ["job-overview", String(job.job_id)],
        queryFn: detailQuery,
        staleTime: Infinity,
      });
      button!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
      await vi.waitFor(() => {
        expect(listQuery).toHaveBeenCalledTimes(1);
        expect(detailQuery).toHaveBeenCalledTimes(1);
      });
      expect(fetchMock).toHaveBeenCalledTimes(1);
      expect(client.isMutating()).toBe(1);
      expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ type: "success" }));

      clickMenu("실행");
      await nextTurn();
      expect(fetchMock).toHaveBeenCalledTimes(1);

      listRefresh.resolve(listData);
      await vi.waitFor(() => expect(listObserver.getCurrentResult().fetchStatus).toBe("idle"));
      expect(client.isMutating()).toBe(1);
      expect(toast).not.toHaveBeenCalledWith(expect.objectContaining({ type: "success" }));
      clickMenu("삭제");
      await nextTurn();
      expect(fetchMock).toHaveBeenCalledTimes(1);

      detailRefresh.resolve(detailData);
      await vi.waitFor(() =>
        expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "success" })),
      );
      expect(client.isMutating()).toBe(0);
      expect(fetchMock).toHaveBeenCalledTimes(1);
    } finally {
      listRefresh.resolve(listData);
      detailRefresh.resolve(detailData);
      unsubscribeList();
      unsubscribeDetail();
      await nextTurn();
    }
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

describe("Job list review navigation", () => {
  function reviewTag(view: "expanded" | "list", stages: JobRow["stages"] = []) {
    renderJob(view, "STANDBY", false, stages);
    expect(buttons.some((button) => button["aria-label"] === `${job.title} 검토하기`)).toBe(false);
    const tag = buttons.find(
      (button) => button["aria-label"] === `${job.title} 검토필요 항목 보기`,
    );
    expect(tag?.onClick).toBeTypeOf("function");
    expect(fetchMock).not.toHaveBeenCalled();
    return () =>
      tag!.onClick!({} as Parameters<NonNullable<ComponentProps<"button">["onClick"]>>[0]);
  }

  function candidateResponse(pending: number) {
    return new Response(JSON.stringify({ items: [], counts: { CANDIDATE: pending } }), {
      status: 200,
      headers: { "content-type": "application/json" },
    });
  }

  it.each(["expanded", "list"] as const)(
    "opens extraction review directly from the %s tag",
    (view) => {
      const click = reviewTag(view, [
        { id: "extract", status: "STANDBY", failed: 0 },
        { id: "relation", status: "STANDBY", failed: 0 },
      ]);
      click();
      expect(push).toHaveBeenCalledWith(`/jobs/${job.job_id}`);
      expect(fetchMock).not.toHaveBeenCalled();
    },
  );

  it.each([
    ["expanded", 2, "?tab=review"],
    ["list", 2, "?tab=review"],
    ["expanded", 0, ""],
    ["list", 0, ""],
  ] as const)("routes the %s tag with %s pending candidates", async (view, pending, suffix) => {
    fetchMock.mockResolvedValueOnce(candidateResponse(pending));
    const click = reviewTag(view, [{ id: "relation", status: "STANDBY", failed: 0 }]);
    click();
    await vi.waitFor(() => expect(push).toHaveBeenCalledWith(`/jobs/${job.job_id}${suffix}`));
    expect(fetchMock).toHaveBeenCalledOnce();
    const url = new URL(fetchMock.mock.calls[0][0]);
    expect(url.pathname).toBe("/api/v1/governance/candidates");
    expect(url.searchParams.get("job_id")).toBe(String(job.job_id));
    expect(url.searchParams.get("status")).toBe("CANDIDATE");
    expect(fetchMock.mock.calls[0][1].method).toBe("GET");
  });

  it("ignores repeated clicks while resolving the review destination", async () => {
    const response = deferred<Response>();
    fetchMock.mockReturnValueOnce(response.promise);
    const click = reviewTag("list");
    click();
    click();
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledOnce());
    expect(push).not.toHaveBeenCalled();
    response.resolve(candidateResponse(1));
    await vi.waitFor(() => expect(push).toHaveBeenCalledOnce());
  });

  it("keeps the user on the list after a lookup failure and allows retry", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ detail: "unavailable" }), {
        status: 503,
        headers: { "content-type": "application/json" },
      }),
    );
    const click = reviewTag("list");
    click();
    await vi.waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ type: "error" })),
    );
    expect(push).not.toHaveBeenCalled();
    fetchMock.mockResolvedValueOnce(candidateResponse(1));
    click();
    await vi.waitFor(() => expect(push).toHaveBeenCalledWith(`/jobs/${job.job_id}?tab=review`));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
});
