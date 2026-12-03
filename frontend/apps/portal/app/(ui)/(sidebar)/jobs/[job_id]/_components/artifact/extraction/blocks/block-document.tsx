"use client";

import { Info, Pencil, Sparkles } from "lucide-react";
import { Fragment, useMemo, useRef, useState } from "react";
import type { Components } from "react-markdown";
import { Button } from "@/components/ui/button";
import { PopoverAnchor } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { DocumentBody } from "../../_components/document-body";
import {
  DocumentItem,
  DocumentLabel,
  documentListClassName,
} from "../../_components/document-item";
import { estimateMarkdownHeight, LazyRender } from "../../_components/lazy-render";
import { TableCellPeek } from "../../_components/table-cell-peek";
import { MarkdownImage, markdownAssetUrlTransform } from "../markdown/markdown-assets";
import type { BlockView } from "../model";
import { extractionSectionTitle, type ExtractionSection } from "../sections";
import { formatConfidence } from "./badges";
import { BlockEditor } from "./block-editor";
import { blockMarkdown } from "./block-markdown";
import { STATUS_LABEL } from "./status-label";

const STATUS_TONE = {
  green: "success",
  yellow: "review",
  red: "error",
} as const;

/**
 * 추출 블록 목록. 섹션은 시작 블록 앞의 제목 줄로만 표시.
 *
 * @remarks
 * document.json 의 섹션 범위는 겹침(문서 전체 범위의 `sec-0000`)과 빈 구간(PDF)이 있어
 * 섹션 단위로 묶으면 블록이 중복되거나 누락. 블록 목록을 기준으로 두어 모든 블록을 한 번씩 표시.
 *
 * @param sections - 표시 중인 블록으로 걸러진 섹션. 제목 줄은 각 섹션의 첫 블록 앞에 배치
 */
export function BlockDocument({
  jobId,
  runId,
  blocks,
  sections = [],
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
  sections?: ExtractionSection[];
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
  const sectionsByStart = useMemo(() => {
    const starts = new Map<string, ExtractionSection[]>();
    for (const section of sections) {
      const first = section.blocks[0];
      if (first) starts.set(first.id, [...(starts.get(first.id) ?? []), section]);
    }
    return starts;
  }, [sections]);
  if (!blocks.length) {
    return <p className="text-muted-foreground p-4 text-sm">표시할 블록이 없습니다.</p>;
  }

  const renderBlock = (block: BlockView) => {
    const selected = selectedBlockId === block.id;
    const editing = editingBlockId === block.id && !block.generated;
    const markdown = blockMarkdown(block);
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
        data-document-block={block.id}
        selected={selected}
        onSelectItem={() => onSelectBlock(block.id)}
        aria-label={`${block.id} 블록`}
        header={
          <>
            <DocumentLabel
              label={block.id}
              selected={selected}
              tone={block.auto.status ? STATUS_TONE[block.auto.status] : "waiting"}
              onSelect={() => onSelectBlock(block.id)}
              ariaLabel={`${block.id} 블록 선택`}
              title={`${block.id} · ${block.auto.status ? STATUS_LABEL[block.auto.status] : "판정 없음"} · 신뢰도 ${formatConfidence(block.confidence)}`}
            />
            <span
              className="text-muted-foreground max-w-full break-words px-1.5 font-mono text-[10px] leading-4 [overflow-wrap:anywhere]"
              aria-label={`블록 유형: ${block.type || "미분류"}`}
            >
              {block.type || "미분류"}
            </span>
            {block.generated && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <span
                    role="img"
                    tabIndex={0}
                    aria-label="AI가 생성한 설명문(수정 불가)"
                    className="text-primary mt-1 flex h-4 shrink-0 items-center px-1.5"
                  >
                    <Sparkles aria-hidden="true" className="size-4" />
                  </span>
                </TooltipTrigger>
                <TooltipContent>
                  <p>AI가 생성한 설명문</p>
                  {block.source.model && <p>{block.source.model}</p>}
                </TooltipContent>
              </Tooltip>
            )}
          </>
        }
        actions={
          <>
            <div
              className="flex min-w-0 flex-wrap items-center justify-end gap-0.5"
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
              <LazyRender
                eager={selected || detailBlockId === block.id}
                estimatedHeight={estimateMarkdownHeight(markdown)}
              >
                <DocumentBody
                  text={block.text}
                  markdown={markdown}
                  mode={mode}
                  components={components}
                  urlTransform={markdownAssetUrlTransform}
                  className={
                    ["caption", "footnote", "header", "footer", "page_number"].includes(
                      block.type ?? "",
                    )
                      ? "text-muted-foreground text-xs"
                      : undefined
                  }
                />
              </LazyRender>
            </div>
          )}
        </div>
      </DocumentItem>
    );
  };
  return (
    <TableCellPeek className={documentListClassName}>
      {blocks.map((block) => (
        <Fragment key={block.id}>
          {sectionsByStart.get(block.id)?.map((section) => (
            <h4
              key={section.id}
              data-document-section={section.id}
              className="bg-primary/5 mt-3 flex items-baseline gap-2 rounded-md px-3 py-1.5 text-xs first:mt-0"
            >
              <span
                className="min-w-0 flex-1 truncate font-medium"
                title={extractionSectionTitle(section)}
              >
                {extractionSectionTitle(section)}
              </span>
              <span className="text-muted-foreground shrink-0">
                {section.page && `p.${section.page} · `}블록 {section.blocks.length}개
              </span>
            </h4>
          ))}
          {renderBlock(block)}
        </Fragment>
      ))}
    </TableCellPeek>
  );
}
