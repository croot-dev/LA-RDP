"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

/** 미리 렌더링을 시작하는 스크롤 영역 밖 거리. 빠르게 스크롤해도 자리 표시가 보이지 않게 하는 여유. */
const PRELOAD_MARGIN = "800px 0px";

/** 결과 표 한 행의 높이(px). `document.module.css` 의 `.fixedTable` 셀 줄 높이 · 여백 · 테두리 합. */
const TABLE_ROW_HEIGHT = 29;

const TEXT_LINE_HEIGHT = 24;
const TEXT_LINE_CHARS = 60;

type Watchers = { observer: IntersectionObserver; callbacks: Map<Element, () => void> };

/** 스크롤 영역마다 하나씩 공유하는 observer. 뷰포트 기준은 `null` 키. */
const watchersByRoot = new Map<Element | null, Watchers>();

function watch(root: Element | null, target: Element, onVisible: () => void) {
  let watchers = watchersByRoot.get(root);
  if (!watchers) {
    const callbacks = new Map<Element, () => void>();
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) callbacks.get(entry.target)?.();
        }
      },
      { root, rootMargin: PRELOAD_MARGIN },
    );
    watchers = { observer, callbacks };
    watchersByRoot.set(root, watchers);
  }
  const current = watchers;
  current.callbacks.set(target, onVisible);
  current.observer.observe(target);
  return () => {
    current.observer.unobserve(target);
    current.callbacks.delete(target);
    if (current.callbacks.size === 0) {
      current.observer.disconnect();
      watchersByRoot.delete(root);
    }
  };
}

/**
 * 마크다운 본문의 렌더링 전 추정 높이(px).
 *
 * @remarks
 * 표는 `.fixedTable` 이 한 행 높이를 고정하므로 행 수로 추정 가능.
 * 그 밖의 줄은 줄 길이로 줄바꿈 수를 어림.
 */
export function estimateMarkdownHeight(markdown: string): number {
  let tableLines = 0;
  let textLines = 0;
  for (const line of markdown.split("\n")) {
    if (line.trimStart().startsWith("|")) tableLines += 1;
    else if (line.trim()) textLines += Math.ceil(line.length / TEXT_LINE_CHARS);
  }
  // 헤더 구분 줄(`|---|`)은 화면에 행으로 나타나지 않음
  const rows = Math.max(tableLines - 1, 0);
  return rows * TABLE_ROW_HEIGHT + Math.max(textLines, 1) * TEXT_LINE_HEIGHT;
}

/**
 * 스크롤 영역 근처에 왔을 때 처음 렌더링하는 영역. 그 전에는 추정 높이의 자리 표시만 배치.
 *
 * @remarks
 * 큰 엑셀은 블록 수백 개가 모두 수십 열의 표라 한 번에 렌더링하면 진입이 수 초 이상 멈추기 때문.
 * 한 번 렌더링한 내용은 스크롤로 벗어나도 유지. 다시 지우면 높이가 바뀌어 스크롤 위치가 흔들림.
 * 기준 스크롤 영역은 가장 가까운 `[data-lazy-render-root]` 조상. 없으면 뷰포트.
 * `IntersectionObserver` 가 없는 환경(서버 렌더링 · 테스트)에서는 바로 렌더링.
 *
 * @param eager - 바로 렌더링. 선택된 항목처럼 스크롤 이동 대상이 되는 항목에 지정. 실제 높이로 위치를 계산하기 위함
 * @param estimatedHeight - 자리 표시 높이(px). {@link estimateMarkdownHeight} 참고
 */
export function LazyRender({
  eager = false,
  estimatedHeight,
  children,
}: {
  eager?: boolean;
  estimatedHeight: number;
  children: ReactNode;
}) {
  const [shown, setShown] = useState(() => eager || typeof IntersectionObserver === "undefined");
  if (eager && !shown) setShown(true);
  const placeholder = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const target = placeholder.current;
    if (shown || !target) return;
    return watch(target.closest("[data-lazy-render-root]"), target, () => setShown(true));
  }, [shown]);

  if (shown) return children;
  return (
    <div
      ref={placeholder}
      aria-hidden="true"
      className="bg-muted/40 rounded-sm"
      style={{ height: estimatedHeight }}
    />
  );
}
