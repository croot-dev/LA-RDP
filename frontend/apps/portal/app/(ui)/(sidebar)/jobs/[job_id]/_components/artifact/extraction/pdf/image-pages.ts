/**
 * 추출기가 내보내는 원본 페이지 이미지의 run 폴더 기준 경로.
 *
 * @param page - 1부터 시작하는 페이지 번호
 */
export function pageImageFile(page: number) {
  return `images/page-${String(page).padStart(4, "0")}.jpg`;
}

/** 문서에 기록된 페이지 수를 읽는다. 누락되거나 유효하지 않으면 추정하지 않는다. */
export function pageImageCount(documentText?: string): number | null {
  try {
    const document: unknown = JSON.parse(documentText ?? "");
    if (typeof document !== "object" || document === null || Array.isArray(document)) return null;
    const pages = (document as { pages?: unknown }).pages;
    if (typeof pages !== "object" || pages === null || Array.isArray(pages)) return null;
    const { count } = pages as Record<string, unknown>;
    return typeof count === "number" && Number.isSafeInteger(count) && count > 0 ? count : null;
  } catch {
    return null;
  }
}

/**
 * 이미지 원본 픽셀 bbox 의 이미지 대비 비율 위치.
 *
 * @returns CSS `%` 값. bbox 가 4개 좌표가 아니거나 이미지 밖이면 `null`
 */
export function imageBoxStyle(bbox: number[], imageWidth: number, imageHeight: number) {
  if (bbox.length !== 4 || imageWidth <= 0 || imageHeight <= 0) return null;
  const [x0, y0, x1, y1] = bbox;
  if (x1 <= x0 || y1 <= y0 || x0 >= imageWidth || y0 >= imageHeight || x1 <= 0 || y1 <= 0) {
    return null;
  }
  const percent = (value: number, total: number) => `${(value / total) * 100}%`;
  return {
    left: percent(x0, imageWidth),
    top: percent(y0, imageHeight),
    width: percent(x1 - x0, imageWidth),
    height: percent(y1 - y0, imageHeight),
  };
}
