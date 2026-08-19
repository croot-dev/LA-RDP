import { apiClient } from "@/lib/api/client";

export type { LineageView } from "@ardp/api-client";

export async function loadLineage(uri: string) {
  try {
    const { data, error } = await apiClient.GET("/api/v1/lineage", {
      params: { query: { uri } },
    });
    return error ? null : data;
  } catch {
    return null;
  }
}
