"use client";

import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type ReactNode,
  type RefObject,
} from "react";
import { cn } from "@/lib/utils";
import type { BlockView } from "../model";

export type PageSelection = {
  selectedBlock: BlockView | null;
  showAll: boolean;
  containerRef: RefObject<HTMLDivElement | null>;
  focusedRef: RefObject<string | null>;
  onSelectBlock: (id: string) => void;
};

export function blockPage(block: BlockView): number | null {
  const page = Number(block.location.find((item) => item.label === "페이지")?.value);
  return Number.isSafeInteger(page) && page > 0 ? page : null;
}

/** 페이지 자리는 유지하고, 가까운 페이지의 콘텐츠만 마운트한다. */
export function LazySourcePage({
  page,
  width,
  selection,
  children,
}: {
  page: number;
  width: number;
  selection: PageSelection;
  children: (onRatio: (ratio: number) => void) => ReactNode;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const [nearby, setNearby] = useState(false);
  const [ratio, setRatio] = useState(Math.SQRT2);
  const { containerRef, focusedRef, selectedBlock } = selection;
  const selectedId = selectedBlock && blockPage(selectedBlock) === page ? selectedBlock.id : null;

  useEffect(() => {
    const element = ref.current;
    const root = containerRef.current;
    if (!element || !root) return;
    const observer = new IntersectionObserver(([entry]) => setNearby(entry.isIntersecting), {
      root,
      rootMargin: "500px 0px",
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, [containerRef]);

  useEffect(() => {
    const element = ref.current;
    const container = containerRef.current;
    if (!selectedId || focusedRef.current === selectedId || !element || !container) return;
    const bounds = element.getBoundingClientRect();
    const viewport = container.getBoundingClientRect();
    if (bounds.bottom <= viewport.top || bounds.top >= viewport.bottom) {
      container.scrollTo({
        top: container.scrollTop + bounds.top - viewport.top - 12,
        behavior: "instant",
      });
    }
  }, [selectedId, containerRef, focusedRef]);

  return (
    <section aria-label={`${page}페이지`} className="space-y-1">
      <div className="text-muted-foreground text-center text-xs tabular-nums">{page} 페이지</div>
      <div
        ref={ref}
        className="relative bg-white shadow-sm"
        style={{ width: width || "100%", height: width > 0 ? width * ratio : 600 }}
      >
        {nearby && width > 0 ? (
          children(setRatio)
        ) : (
          <div className="text-muted-foreground flex h-full items-center justify-center text-xs">
            {page} 페이지
          </div>
        )}
      </div>
    </section>
  );
}

/** 전체 표시는 비선택 영역을 파란색으로, 선택 영역은 빨간색으로 강조한다. */
export function PageBoxes({
  blocks,
  selection,
  styleOf,
}: {
  blocks: readonly BlockView[];
  selection: PageSelection;
  styleOf: (bbox: number[]) => CSSProperties | null;
}) {
  return (
    <>
      {[...blocks]
        .sort((a, b) => {
          const area = (block: BlockView) =>
            block.bbox ? (block.bbox[2] - block.bbox[0]) * (block.bbox[3] - block.bbox[1]) : 0;
          return area(b) - area(a);
        })
        .map((block) => {
          if (!block.bbox) return null;
          const selected = block.id === selection.selectedBlock?.id;
          const style = styleOf(block.bbox);
          if (!style) return null;
          return (
            <BlockBbox
              key={block.id}
              blockId={block.id}
              selected={selected}
              selection={selection}
              style={style}
            />
          );
        })}
    </>
  );
}

function BlockBbox({
  blockId,
  selected,
  selection,
  style,
}: {
  blockId: string;
  selected: boolean;
  selection: PageSelection;
  style: CSSProperties;
}) {
  const boxRef = useRef<HTMLButtonElement>(null);
  const { containerRef, focusedRef } = selection;
  const { left, top, width, height } = style;
  useEffect(() => {
    const box = boxRef.current;
    const container = containerRef.current;
    // 페이지가 다시 마운트되어도 사용자의 스크롤을 이전 선택 위치로 되돌리지 않는다.
    if (!selected || !box || !container || focusedRef.current === blockId) return;
    const bounds = box.getBoundingClientRect();
    const viewport = container.getBoundingClientRect();
    if (!bounds.width || !bounds.height || !container.clientHeight) return;
    const offset = (start: number, size: number, available: number) => {
      if (size > available - 32) return start - 16;
      return start < 16 || start + size > available - 16 ? start + size / 2 - available / 2 : 0;
    };
    container.scrollTo({
      left:
        container.scrollLeft +
        offset(
          bounds.left - viewport.left - container.clientLeft,
          bounds.width,
          container.clientWidth,
        ),
      top:
        container.scrollTop +
        offset(
          bounds.top - viewport.top - container.clientTop,
          bounds.height,
          container.clientHeight,
        ),
      behavior: "instant",
    });
    focusedRef.current = blockId;
  }, [blockId, selected, containerRef, focusedRef, left, top, width, height]);
  return (
    <button
      type="button"
      ref={boxRef}
      aria-label={`${blockId} bbox 선택`}
      aria-pressed={selected}
      title={`${blockId} · 문서에서 보기`}
      onClick={() => selection.onSelectBlock(blockId)}
      className={cn(
        "focus-visible:ring-ring absolute cursor-pointer border p-0 outline-none focus-visible:ring-2 focus-visible:ring-offset-1",
        selected
          ? "border-2 border-red-600 bg-red-500/15"
          : selection.showAll
            ? "border-blue-500/70 bg-blue-500/5 hover:bg-blue-500/20"
            : "border-transparent bg-transparent hover:border-blue-500/70 hover:bg-blue-500/10 focus-visible:border-blue-500/70",
      )}
      style={style}
    />
  );
}
