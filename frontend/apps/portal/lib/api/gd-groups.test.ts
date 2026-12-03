import { beforeEach, describe, expect, it, vi } from "vitest";

const request = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", () => ({
  requestKnowledge: request,
  detailOf: () => "request failed",
}));

import { createGdGroup, deleteGdGroup, GdGroupError } from "./gd-groups";

const response = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status });

describe("GD group creation", () => {
  beforeEach(() => request.mockReset());
  const files = [new File(["one"], "a.md"), new File(["two"], "b.txt")];

  it("creates the group first, uploads into it, then starts the build", async () => {
    request
      .mockResolvedValueOnce(response({ id: 7, status: "CREATING" }))
      .mockResolvedValueOnce(response({ filename: "a.md" }))
      .mockResolvedValueOnce(response({ filename: "b.txt" }))
      .mockResolvedValueOnce(response({ id: 7, status: "CREATING", gdb_job_id: "job" }));
    const onCreated = vi.fn();
    const result = await createGdGroup({ name: "Example", files, onCreated, onProgress: vi.fn() });
    expect(result.gdb_job_id).toBe("job");
    expect(onCreated).toHaveBeenCalledWith(7);
    expect(request.mock.calls.map((call) => call[1])).toEqual([
      "gd_groups",
      "gd_groups/7/files?filename=a.md",
      "gd_groups/7/files?filename=b.txt",
      "gd_groups/7/start",
    ]);
  });

  it("does not start after a failed upload", async () => {
    request
      .mockResolvedValueOnce(response({ id: 7, status: "CREATING" }))
      .mockResolvedValueOnce(response({}, 502));
    await expect(
      createGdGroup({ name: "Example", files, onCreated: vi.fn(), onProgress: vi.fn() }),
    ).rejects.toThrow();
    expect(request).toHaveBeenCalledTimes(2);
  });

  it("resumes into the same group and skips files already uploaded", async () => {
    request
      .mockResolvedValueOnce(response({ detail: "exists" }, 409))
      .mockResolvedValueOnce(response({ filename: "b.txt" }))
      .mockResolvedValueOnce(response({ id: 7, status: "CREATING", gdb_job_id: "job" }));
    await createGdGroup({
      name: "Example",
      files,
      groupId: 7,
      onCreated: vi.fn(),
      onProgress: vi.fn(),
    });
    expect(request.mock.calls.map((call) => call[1])).toEqual([
      "gd_groups/7/files?filename=a.md",
      "gd_groups/7/files?filename=b.txt",
      "gd_groups/7/start",
    ]);
  });
});

describe("GD group deletion", () => {
  beforeEach(() => request.mockReset());

  it("carries the jobs that block deletion", async () => {
    request.mockResolvedValueOnce(
      response({ detail: { message: "blocked", jobs: [{ job_id: 12 }] } }, 409),
    );
    const error = await deleteGdGroup(1).catch((cause: unknown) => cause);
    expect(error).toBeInstanceOf(GdGroupError);
    expect((error as GdGroupError).jobs).toEqual([{ job_id: 12 }]);
  });
});
