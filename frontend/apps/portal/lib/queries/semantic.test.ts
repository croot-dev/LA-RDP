import { QueryClient, QueryObserver } from "@tanstack/react-query";
import { expect, it, vi } from "vitest";
import { getSemanticEnrichment } from "@/lib/api/semantic";
import { semanticEnrichmentQueryOptions } from "./semantic";

vi.mock("@/lib/api/semantic", () => ({ getSemanticEnrichment: vi.fn() }));

it("fetches only after selecting semantic, keeps the cache, and pauses hidden refetches", async () => {
  const fetch = vi.mocked(getSemanticEnrichment);
  const data = { entries: [], errors: [], errorCount: 0 };
  fetch.mockResolvedValue(data);
  const client = new QueryClient();
  const observer = new QueryObserver(
    client,
    semanticEnrichmentQueryOptions(1, "semantic-run", false),
  );
  const unsubscribe = observer.subscribe(() => {});
  try {
    await client.invalidateQueries();
    expect(fetch).not.toHaveBeenCalled();

    observer.setOptions(semanticEnrichmentQueryOptions(1, "semantic-run", true));
    await vi.waitFor(() => expect(observer.getCurrentResult().isSuccess).toBe(true));
    expect(fetch).toHaveBeenCalledTimes(1);

    observer.setOptions(semanticEnrichmentQueryOptions(1, "semantic-run", false));
    observer.setOptions(semanticEnrichmentQueryOptions(1, "semantic-run", true));
    expect(fetch).toHaveBeenCalledTimes(1);

    observer.setOptions(semanticEnrichmentQueryOptions(1, "semantic-run", false));
    await client.invalidateQueries();
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(observer.getCurrentResult().data).toEqual(data);
  } finally {
    unsubscribe();
    client.clear();
    fetch.mockReset();
  }
});
