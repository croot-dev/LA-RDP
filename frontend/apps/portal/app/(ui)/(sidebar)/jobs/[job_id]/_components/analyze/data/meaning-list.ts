import { MEANING_LIST_PAGE_SIZE } from "./limits";
import type { MeaningItem } from "./types";

const PREVIEW_SIZE = 3;

/** 목록 이동은 그래프의 표시 범위를 바꾸지 않는다. */
export function meaningList(items: MeaningItem[], requestedPage = 1) {
  const pageSize = MEANING_LIST_PAGE_SIZE;
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const page = Math.max(1, Math.min(pages, Math.trunc(requestedPage) || 1));
  const offset = (page - 1) * pageSize;
  return {
    page,
    pageSize,
    total: items.length,
    preview: items.slice(0, PREVIEW_SIZE),
    items: items.slice(offset, offset + pageSize),
  };
}
export type MeaningListPage = ReturnType<typeof meaningList>;
