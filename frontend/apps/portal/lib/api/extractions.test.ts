import { beforeEach, describe, expect, it, vi } from "vitest";
import { getExtractionInputUri } from "./extractions";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("./client", () => ({ apiClient: { GET: get }, detailOf: () => "조회 실패" }));

beforeEach(() => get.mockReset());

describe("extraction source PDF", () => {
  it("uses the extraction run input URI rather than a file in its output folder", async () => {
    get.mockResolvedValue({
      data: {
        job_id: 7,
        run_id: "extract-run",
        input_uri: "s3://ardp/job/7/3/ingest-run/manual.pdf",
      },
    });
    await expect(getExtractionInputUri(7, "extract-run")).resolves.toBe(
      "s3://ardp/job/7/3/ingest-run/manual.pdf",
    );
    expect(get).toHaveBeenCalledWith("/api/v1/jobs/definitions/runs/{run_id}", {
      params: { path: { run_id: "extract-run" } },
      signal: undefined,
    });
  });

  it("rejects an unrelated run", async () => {
    get.mockResolvedValue({
      data: { job_id: 8, run_id: "extract-run", input_uri: "s3://ardp/a.pdf" },
    });
    await expect(getExtractionInputUri(7, "extract-run")).rejects.toThrow("다릅니다");
  });
});
