import type { PDFPageProxy } from "pdfjs-dist";

type Viewport = ReturnType<PDFPageProxy["getViewport"]>;

/** 추출기 bbox는 페이지 왼쪽 위 원점의 PDF point다. PDF.js viewport로 변환한다. */
export function bboxToViewportRect(bbox: number[], view: number[], viewport: Viewport) {
  if (
    bbox.length !== 4 ||
    view.length !== 4 ||
    !bbox.every(Number.isFinite) ||
    !view.every(Number.isFinite)
  )
    return null;
  const [x1, y1, x2, y2] = bbox;
  const [left, bottom, right, top] = view;
  const width = right - left;
  const height = top - bottom;
  if (x1 < -1 || y1 < -1 || x2 <= x1 || y2 <= y1 || x2 > width + 1 || y2 > height + 1) {
    return null;
  }
  const [vx1, vy1] = viewport.convertToViewportPoint(
    left + Math.min(width, Math.max(0, x1)),
    top - Math.min(height, y2),
  );
  const [vx2, vy2] = viewport.convertToViewportPoint(
    left + Math.min(width, x2),
    top - Math.min(height, Math.max(0, y1)),
  );
  return {
    x: Math.min(vx1, vx2),
    y: Math.min(vy1, vy2),
    width: Math.abs(vx2 - vx1),
    height: Math.abs(vy2 - vy1),
  };
}
