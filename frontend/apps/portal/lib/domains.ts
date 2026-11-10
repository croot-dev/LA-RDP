import type { Domain } from "@/lib/api/terms";

/** 서버가 전체 데이터에서 집계한 도메인만 남긴 선택지. 이름·계층은 코드표 기준. */
export function availableDomains(
  domains: Domain[] | undefined,
  codes: readonly string[] | undefined,
) {
  const available = new Set(codes ?? []);
  return (domains ?? []).filter((domain) => available.has(domain.code));
}

/**
 * Domain 코드의 화면 표시명을 찾는다.
 *
 * @remarks
 * 선택지를 화면에 적어 두지 않는다. `gov_domain` 은 코드표이고 고객마다 값이 달라,
 * 목록을 코드에 두면 도메인이 늘 때마다 화면을 고쳐야 한다.
 *
 * @param domains - 도메인 코드표 조회 결과. 아직 도착 전이면 `undefined`
 * @param code - 찾을 도메인 코드
 * @returns `이름(코드)` 형식. 코드표에 없거나 미도착이면 코드 그대로
 */
export function getDomainLabel(domains: Domain[] | undefined, code: string) {
  const name = domains?.find((domain) => domain.code === code)?.name;
  return name ? `${name}(${code})` : code;
}
