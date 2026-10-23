/**
 * 페이지 이미지 파일 경로.
 *
 * @remarks
 * extractor 계약에 없는 이름 규칙. 계약에 페이지 이미지가 정해지면 교체 필요.
 *
 * @param page - 1부터 시작하는 페이지 번호
 */
export function pageImageFile(page: number) {
  return `images/page-${String(page).padStart(4, "0")}.jpg`;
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
