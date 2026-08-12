import { lineageView, type LineageScreen } from "./schema";

export async function loadLineage(uri: string): Promise<LineageScreen | null> {
  const base = process.env.ARDP_WEB_ORIGIN ?? "http://localhost:3000";
  try {
    const res = await fetch(`${base}/api/v1/lineage?uri=${encodeURIComponent(uri)}`, {
      cache: "no-store",
    });
    if (!res.ok) return null;
    return lineageView.parse(await res.json());
  } catch {
    return null;
  }
}
