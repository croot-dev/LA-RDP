import { FALLBACK, productView, type ProductScreen } from "./schema";

// 화면은 자기 BFF(`/api/v1/*`)만 부른다. Python API 주소를 알지 못한다.
async function fetchJson(path: string): Promise<unknown> {
  const base = process.env.ARDP_WEB_ORIGIN ?? "http://localhost:3000";
  const res = await fetch(`${base}${path}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`bff ${res.status}`);
  return res.json();
}

// 플랫폼이 아직 안 떠 있어도 화면은 «비어 있는 채로» 뜬다.
// 첫 화면이 스택트레이스면 아무도 그다음을 보지 않는다.
export async function loadProduct(): Promise<ProductScreen> {
  try {
    return productView.parse(await fetchJson("/api/v1/product"));
  } catch {
    return FALLBACK;
  }
}
