import { QueryClient } from "@tanstack/react-query";
import { afterEach, describe, expect, it, vi } from "vitest";
import { getRunFileUrl } from "@/lib/api/artifacts";
import { runFileUrlQueryOptions } from "./artifacts";
vi.mock("@/lib/api/artifacts", () => ({ getRunFileUrl: vi.fn() }));
afterEach(() => {
  vi.resetAllMocks();
  vi.useRealTimers();
});
describe("file URL cache", () => {
  it("shares duplicate file requests and refreshes before real signature expiry", async () => {
    vi.useFakeTimers();
    vi.mocked(getRunFileUrl).mockResolvedValue({ url: "signed", expires_in: 10 });
    const client = new QueryClient();
    const options = runFileUrlQueryOptions(7, "run", "data/extract/a.png");
    await Promise.all([client.fetchQuery(options), client.fetchQuery(options)]);
    await client.fetchQuery(options);
    expect(getRunFileUrl).toHaveBeenCalledTimes(1);
    vi.setSystemTime(Date.now() + 6000);
    await client.fetchQuery(options);
    expect(getRunFileUrl).toHaveBeenCalledTimes(2);
    client.clear();
  });
  it("isolates signed URLs by Job, Run and file", () => {
    const key = runFileUrlQueryOptions(7, "run", "a.png").queryKey;
    expect(key).not.toEqual(runFileUrlQueryOptions(8, "run", "a.png").queryKey);
    expect(key).not.toEqual(runFileUrlQueryOptions(7, "other", "a.png").queryKey);
    expect(key).not.toEqual(runFileUrlQueryOptions(7, "run", "b.png").queryKey);
  });
});
