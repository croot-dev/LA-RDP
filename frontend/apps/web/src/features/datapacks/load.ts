import { dataPackList, type DataPackRow } from "./schema";

export async function loadDataPacks(): Promise<DataPackRow[]> {
  const base = process.env.ARDP_WEB_ORIGIN ?? "http://localhost:3000";
  try {
    const res = await fetch(`${base}/api/v1/datapacks`, { cache: "no-store" });
    if (!res.ok) return [];
    return dataPackList.parse(await res.json());
  } catch {
    return [];
  }
}
