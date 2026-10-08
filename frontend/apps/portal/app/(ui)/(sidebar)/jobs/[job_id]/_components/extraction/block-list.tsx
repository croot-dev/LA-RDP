"use client";

import { useEffect, useRef } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Pagination } from "@/components/ardp/pagination";
import { TableCell, TableHead } from "@/components/ui/table";
import type { BlockReview } from "@/lib/api/extractions";
import { pageSlice } from "@/lib/pagination";
import { cn } from "@/lib/utils";

import { AutoStatusBadge, formatConfidence, UserReviewBadge } from "./badges";
import type { BlockView } from "./model";

/** {@link BlockList} 의 props. */
export interface BlockListProps {
  /** 표시할 블록 전체. 쪽 나눔은 이 컴포넌트가 수행 */
  blocks: BlockView[];
  reviews: ReadonlyMap<string, BlockReview>;
  selectedBlockId: string | null;
  page: number;
  pageSize: number;
  onPage: (page: number) => void;
  onPageSize: (size: number) => void;
  onSelect: (blockId: string) => void;
  empty: string;
}

/** 블록 목록. confidence 는 값만 간단히 표시하고 의미 설명은 상세 영역에 위임. */
export function BlockList({
  blocks,
  reviews,
  selectedBlockId,
  page,
  pageSize,
  onPage,
  onPageSize,
  onSelect,
  empty,
}: BlockListProps) {
  const container = useRef<HTMLDivElement>(null);
  const rows = pageSlice(blocks, page, pageSize);

  useEffect(() => {
    if (!selectedBlockId) return;
    container.current
      ?.querySelector('tr[data-state="selected"]')
      ?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [selectedBlockId, page]);

  return (
    <div ref={container} className="space-y-2 p-3">
      <DataTable
        rows={rows}
        rowKey={(block) => block.id}
        columnCount={4}
        empty={empty}
        className="[&_table]:table-fixed [&_table]:text-xs [&_td]:py-2"
        rowProps={(block) => ({
          selected: block.id === selectedBlockId,
          onClick: () => onSelect(block.id),
          className: "cursor-pointer data-[state=selected]:bg-primary/5",
        })}
        head={
          <>
            <TableHead className="w-24">블록 ID</TableHead>
            <TableHead>추출 내용 요약</TableHead>
            <TableHead className="w-32">상태</TableHead>
            <TableHead className="w-20 text-right">Confidence</TableHead>
          </>
        }
        renderRow={(block) => (
          <>
            <TableCell
              className={cn(
                "border-l-2 tabular-nums",
                block.id === selectedBlockId ? "border-l-primary" : "border-l-transparent",
              )}
            >
              <button
                type="button"
                className="focus-visible:ring-ring rounded outline-none focus-visible:ring-2"
                aria-label={`${block.id} 선택`}
                onClick={(event) => {
                  event.stopPropagation();
                  onSelect(block.id);
                }}
              >
                {block.id}
              </button>
            </TableCell>
            <TableCell>
              <span
                className={cn("block truncate", !block.text && "text-muted-foreground")}
                title={block.text || undefined}
              >
                {block.text || "(빈 내용)"}
              </span>
              {block.type ? (
                <span className="text-muted-foreground text-[11px]">{block.type}</span>
              ) : null}
            </TableCell>
            <TableCell>
              <div className="flex flex-col items-start gap-1">
                <AutoStatusBadge auto={block.auto} />
                <UserReviewBadge review={reviews.get(block.id)} />
              </div>
            </TableCell>
            <TableCell className="text-right tabular-nums">
              {formatConfidence(block.confidence)}
            </TableCell>
          </>
        )}
      />
      <Pagination
        page={page}
        pageSize={pageSize}
        total={blocks.length}
        unit="개"
        jumpable={false}
        onPage={onPage}
        onPageSize={onPageSize}
        className="[&_p]:text-xs"
      />
    </div>
  );
}
