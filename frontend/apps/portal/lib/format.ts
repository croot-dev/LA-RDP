// 화면에 «사람이 읽는 값»으로 바꾸는 곳. 컴포넌트마다 다시 만들면 같은 크기가
// 화면마다 다르게 보인다 — 「1.2 GB」와 「1258 MB」가 같은 값이라는 것을
// 아무도 즉시 알아보지 못한다.

const UNITS = ["B", "KB", "MB", "GB", "TB"] as const;

/** 237개 파일의 합계를 「1.2 GB」로. 1000 이 아니라 1024 다 — 파일 크기는 그렇게 센다. */
export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  let value = bytes;
  let unit = 0;
  while (value >= 1024 && unit < UNITS.length - 1) {
    value /= 1024;
    unit += 1;
  }
  return `${value.toFixed(unit === 0 ? 0 : 1)} ${UNITS[unit]}`;
}

/**
 * ISO 시각을 「2026-07-20 10:15」로.
 *
 * 서버가 UTC 로 주고 브라우저가 지역 시간으로 그리면, 목록의 «수정일»과 원천
 * 서버에서 본 값이 달라 보인다. 그래서 표시도 UTC 로 고정한다 — 다르게 하려면
 * 그때 «어느 시간대인지»를 화면에 같이 적어야 한다.
 */
export function formatWhen(iso: string): string {
  if (!iso) return "-";
  const at = new Date(iso);
  if (Number.isNaN(at.getTime())) return iso;
  const pad = (n: number) => String(n).padStart(2, "0");
  return (
    `${at.getUTCFullYear()}-${pad(at.getUTCMonth() + 1)}-${pad(at.getUTCDate())}` +
    ` ${pad(at.getUTCHours())}:${pad(at.getUTCMinutes())}`
  );
}
