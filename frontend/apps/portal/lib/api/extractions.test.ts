import { beforeEach, describe, expect, it, vi } from "vitest";
import { getStorageTextPreview } from "./artifacts";
import { getExtractionInputUri, getExtractionSourceText } from "./extractions";

const { get } = vi.hoisted(() => ({ get: vi.fn() }));
vi.mock("./client", () => ({ apiClient: { GET: get }, detailOf: () => "조회 실패" }));
vi.mock("./artifacts", () => ({ getStorageTextPreview: vi.fn() }));

beforeEach(() => vi.resetAllMocks());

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

describe("extraction original text", () => {
  it("downloads the actual input instead of extracted.md and forwards cancellation", async () => {
    const uri = "s3://ardp/job/7/ingest-run/original.csv";
    get.mockResolvedValue({ data: { job_id: 7, run_id: "run-1", input_uri: uri } });
    vi.mocked(getStorageTextPreview).mockResolvedValue({ text: "a,b", encoding: "utf-8" });
    const controller = new AbortController();
    expect(await getExtractionSourceText(7, "run-1", controller.signal)).toEqual({
      text: "a,b",
      encoding: "utf-8",
      uri,
    });
    expect(getStorageTextPreview).toHaveBeenCalledWith(uri, controller.signal);
    expect(get).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({ signal: controller.signal }),
    );
  });

  it.each(["s3://bucket/folder/", "file:///input.txt", "", "s3://bucket"])(
    "rejects invalid input %s",
    async (uri) => {
      get.mockResolvedValue({ data: { job_id: 7, run_id: "run-1", input_uri: uri } });
      await expect(getExtractionSourceText(7, "run-1")).rejects.toThrow("경로");
      expect(getStorageTextPreview).not.toHaveBeenCalled();
    },
  );
});
