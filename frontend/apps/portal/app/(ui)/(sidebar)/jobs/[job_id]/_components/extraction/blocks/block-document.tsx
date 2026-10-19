"use client";

import { Info, Pencil } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { PopoverAnchor } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import { MarkdownImage, markdownAssetUrlTransform } from "../markdown/markdown-assets";
import type { BlockView } from "../model";
import { BlockEditor } from "./block-editor";
import { STATUS_LABEL } from "./status-label";

const STATUS_DOT = {
  green: "bg-status-success",
  yellow: "bg-status-review",
  red: "bg-status-error",
} as const;

export function BlockDocument({
  jobId,
  runId,
  blocks,
  mode,
  selectedBlockId,
  detailBlockId,
  onSelectBlock,
  onOpenDetail,
  textEdits,
  onStartEdit,
  onApplyText,
}: {
  jobId: number;
  runId: string;
  blocks: BlockView[];
  mode: "rendered" | "text";
  selectedBlockId: string | null;
  detailBlockId: string | null;
  onSelectBlock: (id: string) => void;
  onOpenDetail: (id: string) => void;
  textEdits: ReadonlyMap<string, string>;
  onStartEdit: (id: string) => void;
  onApplyText: (id: string, text: string) => void;
}) {
  const [editingBlockId, setEditingBlockId] = useState<string | null>(null);
  const editTrigger = useRef<HTMLButtonElement | null>(null);
  const closeEditor = () => {
    setEditingBlockId(null);
    requestAnimationFrame(() => editTrigger.current?.focus());
  };
  const components = useMemo<Components>(
    () => ({
      img: ({ src, alt, title }) => (
        <MarkdownImage
          jobId={jobId}
          runId={runId}
          src={typeof src === "string" && src.trim() ? src : undefined}
          alt={alt}
          title={title}
        />
      ),
    }),
    [jobId, runId],
  );
  if (!blocks.length) {
    return <p className="text-muted-foreground p-4 text-sm">표시할 블록이 없습니다.</p>;
  }

  return (
    <div className="space-y-0.5 p-3">
      {blocks.map((block) => {
        const selected = selectedBlockId === block.id;
        const editing = editingBlockId === block.id;
        const detailButton = (
          <button
            type="button"
            data-block-detail-trigger={block.id}
            aria-haspopup="dialog"
            aria-expanded={detailBlockId === block.id}
            aria-label={`${block.id}, ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"} 상세 정보`}
            onClick={() => onOpenDetail(block.id)}
            className="text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-ring flex size-7 shrink-0 items-center justify-center rounded outline-none focus-visible:ring-2"
            title={`${block.id} 상세 보기`}
          >
            <Info className="size-3.5" aria-hidden="true" />
          </button>
        );

        return (
          <div
            key={block.id}
            className={cn(
              "hover:bg-muted/50 flex items-start gap-2 rounded-md border-l-2 border-transparent py-2 text-sm leading-6",
              selected && "border-primary bg-primary/5",
            )}
          >
            <div className="flex w-28 shrink-0 flex-col items-start gap-1 px-1 font-mono text-[11px]">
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
              {textEdits.has(block.id) && (
                <span className="text-primary pl-4 font-sans text-[10px]">수정됨</span>
              )}
            </div>
            {editing ? (
              <div className="min-w-0 flex-1">
                <BlockEditor
                  key={block.id}
                  blockId={block.id}
                  text={block.text}
                  onApply={(text) => {
                    onApplyText(block.id, text);
                    closeEditor();
                  }}
                  onCancel={closeEditor}
                />
              </div>
            ) : (
              <div
                role="button"
                tabIndex={0}
                aria-pressed={selected}
                aria-label={`${block.id} 블록 선택`}
                onClick={() => onSelectBlock(block.id)}
                onKeyDown={(event) => {
                  if (event.target !== event.currentTarget) return;
                  if (event.key === "Enter" || event.key === " ") {
                    event.preventDefault();
                    onSelectBlock(block.id);
                  }
                }}
                className="focus-visible:ring-ring min-w-0 flex-1 cursor-pointer rounded-sm outline-none focus-visible:ring-2"
              >
                {mode === "text" ? (
                  <pre className="whitespace-pre-wrap break-words font-mono text-xs">
                    {block.text}
                  </pre>
                ) : (
                  <div className="space-y-2 [&_h1]:text-xl [&_h1]:font-semibold [&_h2]:text-lg [&_h2]:font-semibold [&_ol]:list-decimal [&_ol]:pl-5 [&_table]:w-full [&_td]:border [&_td]:p-2 [&_th]:border [&_th]:p-2 [&_ul]:list-disc [&_ul]:pl-5">
                    <ReactMarkdown
                      remarkPlugins={[remarkGfm]}
                      components={components}
                      urlTransform={markdownAssetUrlTransform}
                    >
                      {block.text}
                    </ReactMarkdown>
                  </div>
                )}
              </div>
            )}
            <div
              className="flex shrink-0 items-center gap-0.5 pr-1"
              role="group"
              aria-label={`${block.id} 작업`}
            >
              {detailBlockId === block.id ? (
                <PopoverAnchor asChild>{detailButton}</PopoverAnchor>
              ) : (
                detailButton
              )}
              <button
                type="button"
                aria-label={`${block.id} 내용 수정`}
                aria-expanded={editing}
                disabled={editingBlockId !== null}
                title={
                  editingBlockId !== null
                    ? "수정 중인 내용을 적용하거나 취소해 주세요"
                    : "내용 수정"
                }
                className="text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-ring flex size-7 shrink-0 items-center justify-center rounded outline-none focus-visible:ring-2 disabled:cursor-not-allowed disabled:opacity-40"
                onClick={(event) => {
                  editTrigger.current = event.currentTarget;
                  onStartEdit(block.id);
                  setEditingBlockId(block.id);
                }}
              >
                <Pencil className="size-3.5" aria-hidden="true" />
              </button>
            </div>
          </div>
        );
      })}
    </div>
  );
}
