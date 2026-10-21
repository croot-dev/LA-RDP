"use client";

import { Info, Pencil, Sparkles } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { statusBadgeVariants } from "@/components/ardp/status-badge";
import { PopoverAnchor } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import { MarkdownImage, markdownAssetUrlTransform } from "../markdown/markdown-assets";
import type { BlockView } from "../model";
import { BlockEditor } from "./block-editor";
import { STATUS_LABEL } from "./status-label";

const STATUS_TONE = {
  green: "success",
  yellow: "review",
  red: "error",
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
        const editing = editingBlockId === block.id && !block.generated;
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
            data-document-block={block.id}
            className={cn(
              "hover:bg-muted/80 border-1 flex items-start gap-1 rounded-md border-transparent py-2 text-sm leading-6",
              selected && "bg-primary/7",
            )}
          >
            <div className="w-30 flex max-w-[30%] shrink-0 flex-col items-start gap-1 px-1 font-mono text-[11px]">
              <div className="flex w-full min-w-0 items-center gap-2">
                <button
                  type="button"
                  aria-pressed={selected}
                  aria-label={`${block.id} 블록 선택`}
                  onClick={() => onSelectBlock(block.id)}
                  className={cn(
                    statusBadgeVariants({
                      tone: block.auto.status ? STATUS_TONE[block.auto.status] : "waiting",
                      emphasis: "subtle",
                    }),
                    "h-auto min-h-6 min-w-0 max-w-full shrink cursor-pointer rounded-md px-2 py-1 text-left outline-none hover:brightness-95",
                  )}
                  title={`${block.id} · ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"}`}
                >
                  <span className="whitespace-normal break-all">{block.id}</span>
                </button>
                {block.generated && (
                  <Tooltip>
                    <TooltipTrigger asChild>
                      <span
                        role="img"
                        tabIndex={0}
                        aria-label="AI가 생성한 설명문 · 수정 불가"
                        className="bg-card text-primary flex size-6 shrink-0 items-center justify-center rounded-full border"
                      >
                        <Sparkles aria-hidden="true" className="size-3.5" />
                      </span>
                    </TooltipTrigger>
                    <TooltipContent>
                      <p>AI가 생성한 설명문</p>
                      {block.source.model && <p>{block.source.model}</p>}
                    </TooltipContent>
                  </Tooltip>
                )}
              </div>
              {!block.generated && textEdits.has(block.id) && (
                <span className="text-primary px-2 font-sans text-[10px]">수정됨</span>
              )}
            </div>
            <div className="min-w-0 flex-1 space-y-2">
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
            </div>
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
                disabled={block.generated || editingBlockId !== null}
                title={
                  block.generated
                    ? "AI가 생성한 설명문은 수정할 수 없습니다."
                    : editingBlockId !== null
                      ? "수정 중인 내용을 적용하거나 취소해 주세요"
                      : "내용 수정"
                }
                className="text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-ring flex size-7 shrink-0 items-center justify-center rounded outline-none focus-visible:ring-2 disabled:cursor-not-allowed disabled:opacity-40"
                onClick={(event) => {
                  if (block.generated) return;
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
