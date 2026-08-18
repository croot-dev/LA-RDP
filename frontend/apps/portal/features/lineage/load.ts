import { apiClientWithFallback } from "@/lib/api";

import { lineageView, type LineageScreen } from "./schema";

export async function loadLineage(uri: string): Promise<LineageScreen | null> {
  const raw = await apiClientWithFallback<unknown>(`/lineage?uri=${encodeURIComponent(uri)}`, null);
  if (raw === null) return null;
  const parsed = lineageView.safeParse(raw);
  return parsed.success ? parsed.data : null;
}
