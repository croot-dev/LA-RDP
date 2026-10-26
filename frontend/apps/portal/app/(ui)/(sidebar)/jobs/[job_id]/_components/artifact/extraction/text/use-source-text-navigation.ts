"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { scrollToSourceElement } from "./source-document";
import type { SourceTextRange } from "./text-source";

const LINES_PER_PAGE = 300;

/** 선택·재선택·페이지 전환 시 같은 규칙으로 원문의 줄을 찾는다. */
export function useSourceTextNavigation(
  lineCount: number,
  selected: SourceTextRange | undefined,
  selectionVersion: number,
) {
  const [page, setPage] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const selectedLine = selected?.startLine;
  const locateSelection = useCallback(() => {
    if (selectedLine === undefined) return;
    setPage(Math.floor(selectedLine / LINES_PER_PAGE));
    scrollToSourceElement(containerRef.current, `[data-source-line="${selectedLine}"]`);
  }, [selectedLine]);

  useEffect(() => {
    locateSelection();
  }, [locateSelection, selected, selectionVersion]);

  useEffect(() => {
    containerRef.current?.scrollTo({ top: 0, behavior: "instant" });
  }, [page]);

  useEffect(() => {
    if (selectedLine !== undefined)
      scrollToSourceElement(containerRef.current, `[data-source-line="${selectedLine}"]`);
  }, [page, selectedLine, selected, selectionVersion]);

  return {
    containerRef,
    page,
    setPage,
    pageCount: Math.ceil(lineCount / LINES_PER_PAGE),
    firstLine: page * LINES_PER_PAGE,
    lastLine: (page + 1) * LINES_PER_PAGE,
    locateSelection,
  };
}
