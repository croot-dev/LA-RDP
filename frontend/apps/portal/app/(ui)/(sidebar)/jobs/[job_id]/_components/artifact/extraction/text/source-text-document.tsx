"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { SourceDocumentProps } from "./source-document";
import { SourceSelectionStatus } from "./source-selection-status";
import { sourceTextSegments, type SourceTextLine } from "./text-source";
import { useSourceTextNavigation } from "./use-source-text-navigation";

function LineContent({
  line,
  selectedBlockId,
  onSelectBlock,
  showBlockDetails,
}: {
  line: SourceTextLine;
  selectedBlockId: string | null;
  onSelectBlock: (id: string) => void;
  showBlockDetails: boolean;
}) {
  if (!line.text) return "\u00a0";
  return sourceTextSegments(line.text, line.start, line.ranges).map(({ text, blockId }) => {
    if (!blockId) return text;
    return (
      <button
        key={blockId}
        type="button"
        aria-label={`${blockId} 추출 블록으로 이동`}
        aria-pressed={selectedBlockId === blockId}
        title={showBlockDetails ? blockId : undefined}
        onClick={() => onSelectBlock(blockId)}
        className={cn(
          "hover:bg-primary/10 focus-visible:outline-ring cursor-pointer whitespace-pre-wrap rounded-sm text-left transition-colors focus-visible:outline-2",
          showBlockDetails &&
            "decoration-primary/30 underline decoration-dotted underline-offset-4",
          selectedBlockId === blockId && "bg-primary/15 text-primary decoration-primary",
        )}
      >
        {text}
      </button>
    );
  });
}

/** 줄 번호와 원본의 들여쓰기를 유지한다. 큰 문서도 한 번에 모든 DOM을 만들지 않는다. */
export function SourceTextDocument({
  mapping,
  selectedBlockId,
  selectionVersion,
  onSelectBlock,
  showBlockDetails = true,
}: SourceDocumentProps & {
  /** 블록 설명의 표시 여부. 매핑과 위치 이동은 항상 유지한다. */
  showBlockDetails?: boolean;
}) {
  const selected = selectedBlockId ? mapping.byBlockId.get(selectedBlockId) : undefined;
  const { containerRef, page, setPage, pageCount, firstLine, lastLine, locateSelection } =
    useSourceTextNavigation(mapping.lines.length, selected, selectionVersion);

  const pagination = pageCount > 1 && (
    <>
      <Button
        type="button"
        variant="ghost"
        size="icon-xs"
        aria-label="원본 이전 페이지"
        disabled={page === 0}
        onClick={() => setPage(page - 1)}
      >
        <ChevronLeft />
      </Button>
      <span className="tabular-nums">
        {page + 1} / {pageCount}
      </span>
      <Button
        type="button"
        variant="ghost"
        size="icon-xs"
        aria-label="원본 다음 페이지"
        disabled={page === pageCount - 1}
        onClick={() => setPage(page + 1)}
      >
        <ChevronRight />
      </Button>
    </>
  );

  return (
    <>
      <div
        ref={containerRef}
        aria-label="텍스트 원본"
        className="min-h-0 flex-1 overflow-auto py-3 font-mono text-xs leading-6"
      >
        {mapping.lines.slice(firstLine, lastLine).map((line, i) => (
          <div
            key={firstLine + i}
            data-source-line={firstLine + i}
            className="grid grid-cols-[3.5rem_minmax(0,1fr)]"
          >
            <span
              aria-hidden
              className="text-muted-foreground/60 select-none border-r pr-3 text-right tabular-nums"
            >
              {firstLine + i + 1}
            </span>
            <div className="min-w-0 whitespace-pre-wrap break-words px-4 [overflow-wrap:anywhere] [tab-size:4]">
              <LineContent
                line={line}
                selectedBlockId={selectedBlockId}
                onSelectBlock={onSelectBlock}
                showBlockDetails={showBlockDetails}
              />
            </div>
          </div>
        ))}
      </div>
      {showBlockDetails ? (
        <SourceSelectionStatus
          selectedBlockId={selectedBlockId}
          selected={selected}
          hint="밑줄 표시된 원문을 선택하면 추출 블록으로 이동합니다."
          onLocate={locateSelection}
        >
          {pagination}
        </SourceSelectionStatus>
      ) : (
        pagination && (
          <div className="text-muted-foreground flex shrink-0 items-center justify-end gap-2 border-t px-3 py-1 text-xs">
            {pagination}
          </div>
        )
      )}
    </>
  );
}
