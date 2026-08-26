/**
 * 화면 표시용 포매터.
 *
 * @packageDocumentation
 */

import { convert } from "convert";
import day from "./dayjs";

/**
 * 바이트 수를 단위가 붙은 문자열로 바꾼다. 단위는 SI 기준이다 (1 KB = 1000 B).
 *
 * @param bytes - 바이트 수.
 * @returns `"1.3 MB"` 형식. 1 미만이면 `"0 B"`, 음수·`NaN`·`Infinity` 는 `"-"`.
 *
 * @example
 * ```ts
 * formatBytes(512);        // "512 B"
 * formatBytes(1_288_490);  // "1.3 MB"
 * formatBytes(Number.NaN); // "-"
 * ```
 */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "-";
  // 1 미만을 넘기면 to("best") 가 바이트 아래로 내려가 `3.2 bits` 를 돌려준다.
  if (bytes < 1) return "0 B";
  const best = convert(bytes, "bytes").to("best");
  return best.toString(best.unit === "B" ? 0 : 1);
}

/**
 * ISO 8601 시각을 `YYYY-MM-DD HH:mm` 으로 바꾼다. 표시 시간대는 UTC 로 고정한다.
 *
 * @param iso - ISO 8601 문자열.
 * @param options - 표시 옵션.
 * @param options.seconds - 초까지 붙인다. 기본 `false`.
 * @returns 빈 문자열이면 `"-"`, 파싱하지 못하면 입력을 그대로 돌려준다.
 *
 * @example
 * ```ts
 * formatWhen("2026-07-20T10:15:32Z");                     // "2026-07-20 10:15"
 * formatWhen("2026-07-20T10:15:32Z", { seconds: true });   // "2026-07-20 10:15:32"
 * ```
 */
export function formatWhen(iso: string, options?: { seconds?: boolean }): string {
  if (!iso) return "-";
  const at = day.utc(iso);
  if (!at.isValid()) return iso;
  return at.format(options?.seconds ? "YYYY-MM-DD HH:mm:ss" : "YYYY-MM-DD HH:mm");
}
