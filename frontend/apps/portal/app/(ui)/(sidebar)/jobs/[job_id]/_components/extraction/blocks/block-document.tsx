"use client";

import { Info } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { PopoverAnchor } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import type { BlockView } from "../model";
import { STATUS_LABEL } from "./status-label";

const STATUS_DOT = {
  green: "bg-status-success",
  yellow: "bg-status-review",
  red: "bg-status-error",
} as const;

export function BlockDocument({
  blocks,
  mode,
  selectedBlockId,
  detailBlockId,
  onSelectBlock,
  onOpenDetail,
}: {
  blocks: BlockView[];
  mode: "rendered" | "text";
  selectedBlockId: string | null;
  detailBlockId: string | null;
  onSelectBlock: (id: string) => void;
  onOpenDetail: (id: string) => void;
}) {
  if (!blocks.length) {
    return <p className="text-muted-foreground p-4 text-sm">표시할 블록이 없습니다.</p>;
  }

  return (
    <div className="space-y-0.5 p-3">
      {blocks.map((block) => {
        const selected = selectedBlockId === block.id;
        const detailButton = (
          <button
            type="button"
            data-block-detail-trigger={block.id}
            aria-haspopup="dialog"
            aria-expanded={detailBlockId === block.id}
            aria-label={`${block.id}, ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"} 상세 정보`}
            onClick={() => onOpenDetail(block.id)}
            className="text-muted-foreground hover:bg-muted focus-visible:ring-ring flex size-6 shrink-0 items-center justify-center rounded outline-none focus-visible:ring-2"
            title={`${block.id} 상세 보기`}
          >
            <Info className="size-3.5" aria-hidden="true" />
          </button>
        );

        return (
          <div
            key={block.id}
            className={cn(
              "hover:bg-muted/50 flex rounded-md border-l-2 border-transparent py-1.5 text-sm leading-6",
              selected && "border-primary bg-primary/5",
            )}
          >
            <div className="flex w-32 shrink-0 items-start gap-1 px-1 font-mono text-[11px]">
              <button
                type="button"
                aria-pressed={selected}
                aria-label={`${block.id} 블록 선택`}
                onClick={() => onSelectBlock(block.id)}
                className="text-muted-foreground hover:bg-muted focus-visible:ring-ring flex min-w-0 flex-1 items-start gap-2 rounded px-1 text-left outline-none focus-visible:ring-2"
                title={`${block.id} · ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"}`}
              >
                <span
                  className={cn(
                    "mt-2 size-1.5 shrink-0 rounded-full",
                    block.auto.status ? STATUS_DOT[block.auto.status] : "bg-muted-foreground/40",
                  )}
                />
                <span className="truncate">{block.id}</span>
              </button>
              {detailBlockId === block.id ? (
                <PopoverAnchor asChild>{detailButton}</PopoverAnchor>
              ) : (
                detailButton
              )}
            </div>
            <div
              role="button"
              tabIndex={0}
              aria-pressed={selected}
              aria-label={`${block.id} 블록 선택`}
              onClick={() => onSelectBlock(block.id)}
              onKeyDown={(event) => {
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  onSelectBlock(block.id);
                }
              }}
              className="focus-visible:ring-ring min-w-0 flex-1 cursor-pointer rounded-sm pr-3 outline-none focus-visible:ring-2"
            >
              {mode === "text" ? (
                <pre className="whitespace-pre-wrap break-words font-mono text-xs">
                  {block.text}
                </pre>
              ) : (
                <div className="space-y-2 [&_h1]:text-xl [&_h1]:font-semibold [&_h2]:text-lg [&_h2]:font-semibold [&_ol]:list-decimal [&_ol]:pl-5 [&_table]:w-full [&_td]:border [&_td]:p-2 [&_th]:border [&_th]:p-2 [&_ul]:list-disc [&_ul]:pl-5">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{block.text}</ReactMarkdown>
                </div>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}
