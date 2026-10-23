"use client";

import { Info, Pencil, Sparkles } from "lucide-react";
import { useMemo, useRef, useState } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import { Button } from "@/components/ui/button";
import { PopoverAnchor } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import {
  DocumentItem,
  DocumentLabel,
  documentListClassName,
} from "../../_components/document-item";
import { MarkdownImage, markdownAssetUrlTransform } from "../markdown/markdown-assets";
import type { BlockView } from "../model";
import { formatConfidence } from "./badges";
import { BlockEditor } from "./block-editor";
import { blockMarkdown } from "./block-markdown";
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
    <div className={documentListClassName}>
      {blocks.map((block) => {
        const selected = selectedBlockId === block.id;
        const editing = editingBlockId === block.id && !block.generated;
        const detailButton = (
          <Button
            type="button"
            variant="ghost"
            size="icon-xs"
            data-block-detail-trigger={block.id}
            aria-haspopup="dialog"
            aria-expanded={detailBlockId === block.id}
            aria-label={`${block.id}, ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"} 상세 정보`}
            onClick={() => onOpenDetail(block.id)}
            className="text-muted-foreground"
            title={`${block.id} 상세 보기`}
          >
            <Info aria-hidden="true" />
          </Button>
        );

        return (
          <DocumentItem
            key={block.id}
            data-document-block={block.id}
            className="group/block"
            selected={selected}
            onSelectItem={() => onSelectBlock(block.id)}
            aria-label={`${block.id} 블록`}
            header={
              <>
                <div className="flex min-w-0 flex-col items-start gap-1 font-mono text-[11px]">
                  <div className="flex w-full min-w-0 items-center gap-2">
                    <DocumentLabel
                      label={block.id}
                      selected={selected}
                      tone={block.auto.status ? STATUS_TONE[block.auto.status] : "waiting"}
                      onSelect={() => onSelectBlock(block.id)}
                      ariaLabel={`${block.id} 블록 선택`}
                      title={`${block.id} · ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"}`}
                    />
                    <div className="flex items-center gap-2 opacity-0 transition-opacity duration-200 group-focus-within/block:opacity-100 group-hover/block:opacity-100 motion-reduce:transition-none [@media(hover:none)]:opacity-100">
                      <span className="text-muted-foreground font-sans text-xs">
                        신뢰도 {formatConfidence(block.confidence)}
                      </span>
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
                  </div>
                </div>
              </>
            }
            actions={
              <>
                <div
                  className="flex shrink-0 items-center gap-0.5 opacity-0 transition-opacity duration-200 group-focus-within/block:opacity-100 group-hover/block:opacity-100 motion-reduce:transition-none [@media(hover:none)]:opacity-100"
                  role="group"
                  aria-label={`${block.id} 작업`}
                >
                  {detailBlockId === block.id ? (
                    <PopoverAnchor asChild>{detailButton}</PopoverAnchor>
                  ) : (
                    detailButton
                  )}
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon-xs"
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
                    // 비활성 사유(`title`)를 hover 로 보여 주려면 포인터 이벤트 필요
                    className="text-muted-foreground disabled:pointer-events-auto disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-transparent"
                    onClick={(event) => {
                      if (block.generated) return;
                      editTrigger.current = event.currentTarget;
                      onStartEdit(block.id);
                      setEditingBlockId(block.id);
                    }}
                  >
                    <Pencil aria-hidden="true" />
                  </Button>
                </div>
              </>
            }
          >
            <div className="min-w-0 space-y-2">
              {editing ? (
                <div data-document-interactive className="min-w-0 flex-1 cursor-auto">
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
                <div className="min-w-0 flex-1">
                  {mode === "text" ? (
                    <pre className="whitespace-pre-wrap break-words font-mono text-xs">
                      {block.text}
                    </pre>
                  ) : (
                    <div
                      className={cn(
                        "space-y-2 [&_h1]:text-xl [&_h1]:font-semibold [&_h2]:text-lg [&_h2]:font-semibold [&_h3]:text-base [&_h3]:font-semibold [&_h4]:text-sm [&_h4]:font-semibold [&_h5]:text-sm [&_h5]:font-medium [&_h6]:text-xs [&_h6]:font-medium [&_ol]:list-decimal [&_ol]:pl-5 [&_table]:w-full [&_td]:border [&_td]:p-2 [&_th]:border [&_th]:p-2 [&_ul]:list-disc [&_ul]:pl-5",
                        block.type === "heading" && "py-1",
                        ["caption", "footnote", "header", "footer", "page_number"].includes(
                          block.type ?? "",
                        ) && "text-muted-foreground text-xs",
                      )}
                    >
                      <ReactMarkdown
                        remarkPlugins={[remarkGfm]}
                        components={components}
                        urlTransform={markdownAssetUrlTransform}
                      >
                        {blockMarkdown(block)}
                      </ReactMarkdown>
                    </div>
                  )}
                </div>
              )}
            </div>
          </DocumentItem>
        );
      })}
    </div>
  );
}
