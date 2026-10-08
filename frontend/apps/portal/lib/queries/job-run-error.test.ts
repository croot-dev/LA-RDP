import { QueryClient } from "@tanstack/react-query";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type * as JobsApi from "@/lib/api/jobs";
import { getJobErrors } from "@/lib/api/jobs";
import { jobRunErrorQueryOptions } from "./jobs";
vi.mock("@/lib/api/jobs", async (original) => ({
  ...(await original<typeof JobsApi>()),
  getJobErrors: vi.fn(),
}));
const error = {
  run_id: "target",
  stage_id: "extract",
  file_name: "",
  error_msg: "failed",
  retry_count: 0,
  completed_at: null,
};
const page = (items: (typeof error)[], current: number, totalPages: number) => ({
  items,
  total: 101,
  page: current,
  size: 100,
  total_pages: totalPages,
});
beforeEach(() => vi.resetAllMocks());
describe("output run errors", () => {
  it("requests the exact run once without depending on a file name", async () => {
    vi.mocked(getJobErrors).mockResolvedValue(page([error], 1, 1));
    const client = new QueryClient();
    expect(await client.fetchQuery(jobRunErrorQueryOptions(7, "extract", "target"))).toEqual(error);
    expect(getJobErrors).toHaveBeenCalledTimes(1);
    expect(getJobErrors).toHaveBeenCalledWith(
      7,
      { stage_id: "extract", run_id: "target", page: 1, size: 1 },
      expect.any(AbortSignal),
    );
    client.clear();
  });
  it("returns no current error when the run is absent after a successful retry", async () => {
    vi.mocked(getJobErrors).mockResolvedValue(page([], 1, 0));
    const client = new QueryClient();
    expect(await client.fetchQuery(jobRunErrorQueryOptions(7, "extract", "target"))).toBeNull();
    expect(getJobErrors).toHaveBeenCalledTimes(1);
    client.clear();
  });
  it("keeps API failures distinct from missing errors", async () => {
    vi.mocked(getJobErrors).mockRejectedValue(new Error("조회 실패"));
    const client = new QueryClient();
    await expect(
      client.fetchQuery(jobRunErrorQueryOptions(7, "extract", "target")),
    ).rejects.toThrow("조회 실패");
    client.clear();
  });
});
