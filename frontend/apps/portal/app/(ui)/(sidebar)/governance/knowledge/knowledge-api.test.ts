import { beforeEach, describe, expect, it, vi } from "vitest";
const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", () => ({
  requestKnowledge: request,
  detailOf: () => "request failed",
}));
import { uploadAndStartKnowledge } from "./knowledge-api";

const response = (data: unknown) => new Response(JSON.stringify(data));
const options = () => ({
  files: [new File(["one"], "a.md"), new File(["two"], "b.txt")],
  outputUri: "s3://bucket/output",
  embeddingModel: "model",
  mode: "upsert" as const,
  trackedJobId: "",
  onProgress: vi.fn(),
});

describe("knowledge build sequence", () => {
  beforeEach(() => request.mockReset());
  it("does not upload when a known job is running", async () => {
    request
      .mockResolvedValueOnce(response({ code: "success" }))
      .mockResolvedValueOnce(response({ data: { status: "running" } }));
    await expect(
      uploadAndStartKnowledge({ ...options(), trackedJobId: "active" }),
    ).rejects.toThrow();
    expect(request).toHaveBeenCalledTimes(2);
  });
  it("submits one upsert only after all files upload to the same batch", async () => {
    request
      .mockResolvedValueOnce(response({ code: "success" }))
      .mockResolvedValueOnce(response({ input_uri: "s3://bucket/upload/batch" }))
      .mockResolvedValueOnce(response({ input_uri: "s3://bucket/upload/batch" }))
      .mockResolvedValueOnce(response({ data: { job_id: "created" } }));
    expect(await uploadAndStartKnowledge(options())).toBe("created");
    const first = new URLSearchParams(request.mock.calls[1][1].split("?")[1]);
    const second = new URLSearchParams(request.mock.calls[2][1].split("?")[1]);
    expect(first.get("batch")).toMatch(/^\d{14}_[a-f0-9]{8}$/);
    expect(second.get("batch")).toBe(first.get("batch"));
    expect(request.mock.calls[3][2].body).toMatchObject({
      input_uri: "s3://bucket/upload/batch",
      mode: "upsert",
      embedding_model: "model",
    });
  });
  it("submits the chosen replace mode", async () => {
    request
      .mockResolvedValueOnce(response({ code: "success" }))
      .mockResolvedValueOnce(response({ input_uri: "s3://bucket/upload/batch" }))
      .mockResolvedValueOnce(response({ input_uri: "s3://bucket/upload/batch" }))
      .mockResolvedValueOnce(response({ data: { job_id: "created" } }));
    await uploadAndStartKnowledge({ ...options(), mode: "replace" });
    expect(request.mock.calls[3][2].body).toMatchObject({ mode: "replace" });
  });
  it("does not create a job after a failed upload", async () => {
    request
      .mockResolvedValueOnce(response({ code: "success" }))
      .mockResolvedValueOnce(new Response("{}", { status: 502 }));
    await expect(uploadAndStartKnowledge(options())).rejects.toThrow();
    expect(request).toHaveBeenCalledTimes(2);
  });
});
