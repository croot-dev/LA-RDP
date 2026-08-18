import { apiClientWithFallback } from "@/lib/api";

import { dataPackList, type DataPackRow } from "./schema";

// 화면은 API door 만 부른다 (ADR 0004). BFF 경유가 아니다.
export async function loadDataPacks(): Promise<DataPackRow[]> {
  const raw = await apiClientWithFallback<unknown>("/datapacks", []);
  const parsed = dataPackList.safeParse(raw);
  return parsed.success ? parsed.data : [];
}
