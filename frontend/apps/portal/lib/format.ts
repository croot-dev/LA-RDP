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
 * 초 단위 경과 시간을 `1시간 5분 3초` 형식으로 바꾼다. 0 인 단위는 생략.
 *
 * @param seconds - 경과 초.
 * @returns 0 이면 `"0초"`, 음수·`NaN`·`Infinity` 는 `"-"`.
 *
 * @example
 * ```ts
 * formatDuration(3903); // "1시간 5분 3초"
 * formatDuration(120);  // "2분"
 * ```
 */
export function formatDuration(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "-";
  const span = day.duration(Math.round(seconds), "seconds");
  const parts = (
    [
      [Math.floor(span.asHours()), "시간"],
      [span.minutes(), "분"],
      [span.seconds(), "초"],
    ] as const
  ).filter(([value]) => value > 0);
  return parts.length ? parts.map(([value, unit]) => `${value}${unit}`).join(" ") : "0초";
}

/**
 * ISO 8601 시각의 `YYYY-MM-DD HH:mm:ss` 표기. 시간대는 보는 사람 기준.
 *
 * @param iso - ISO 8601 문자열.
 * @param options - 표시 옵션.
 * @param options.precision - 표시 단위. 기본 `"second"`.
 * @param options.fallback - `iso` 가 비었을 때의 대체 문구. 기본 `"-"`.
 * @returns 파싱 불가 시 입력 그대로. 잘못된 값을 빈 값과 구분하기 위함.
 *
 * @example
 * ```ts
 * // KST 브라우저에서
 * formatWhen("2026-07-20T10:15:32Z");                           // "2026-07-20 19:15:32"
 * formatWhen("2026-07-20T10:15:32Z", { precision: "minute" }); // "2026-07-20 19:15"
 * formatWhen(null, { fallback: "미기록" });                     // "미기록"
 * ```
 */
export function formatWhen(
  iso: string | null | undefined,
  {
    precision = "second",
    fallback = "-",
  }: { precision?: "second" | "minute"; fallback?: string } = {},
): string {
  if (!iso) return fallback;
  const at = day(iso);
  if (!at.isValid()) return iso;
  return at.format(precision === "second" ? "YYYY-MM-DD HH:mm:ss" : "YYYY-MM-DD HH:mm");
}
