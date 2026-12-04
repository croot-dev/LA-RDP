"use client";

import { useCallback, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent } from "@/components/ui/popover";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ArtifactPanelState } from "../_components/artifact-panel-state";
import type { ArtifactPanelProps } from "../_components/block-selection";
import { DocumentModeToggle, type DocumentMode } from "../_components/document-mode-toggle";
import { scrollDocumentItem } from "../_components/document-scroll";
import { PanelHeader } from "../_components/panel-header";
import { RunFolderLink } from "../_components/run-folder-link";
import { SectionNavigation } from "../_components/section-navigation";
import { BlockDetail } from "./blocks/block-detail";
import { BlockDocument } from "./blocks/block-document";
import { applyBlockTextEdits, updateBlockTextEdit } from "./blocks/block-edits";
import { STATUS_LABEL } from "./blocks/status-label";
import { ExtractionWarnings } from "./extraction-warnings";
import type { AutoStatus } from "./model";
import { extractionSectionTitle } from "./sections";
import { useExtractionModel } from "./use-extraction-model";

/** 추출 블록을 섹션 순서로 읽고 수정하는 패널. */
export function ExtractionPanel({ jobId, runId, selection, onSelectBlock }: ArtifactPanelProps) {
  const { model: sourceModel, state } = useExtractionModel(jobId, runId);
  const [textEdits, setTextEdits] = useState<ReadonlyMap<string, string>>(() => new Map());
  const model = useMemo(
    () => applyBlockTextEdits(sourceModel, textEdits),
    [sourceModel, textEdits],
  );
  const [layerContainer, setLayerContainer] = useState<HTMLDivElement | null>(null);
  const { blockId } = selection;
  const [documentMode, setDocumentMode] = useState<DocumentMode>("rendered");
  const [statusFilter, setStatusFilter] = useState<AutoStatus | "all">("all");
  const [detailBlockId, setDetailBlockId] = useState<string | null>(null);
  const [seenVersion, setSeenVersion] = useState(selection.version);
  const documentRef = useRef<HTMLDivElement>(null);
  if (seenVersion !== selection.version) {
    setSeenVersion(selection.version);
    if (selection.reveal) {
      const block = blockId ? model.blockById.get(blockId) : undefined;
      if (block && statusFilter !== "all" && block.auto.status !== statusFilter)
        setStatusFilter("all");
      setDetailBlockId(null);
    }
  }
  useLayoutEffect(() => {
    if (!selection.reveal || !selection.blockId) return;
    scrollDocumentItem(
      documentRef.current,
      `[data-document-block="${CSS.escape(selection.blockId)}"]`,
      "center",
      16,
    );
  }, [selection]);

  const sections = useMemo(
    () =>
      statusFilter === "all"
        ? model.sections
        : model.sections
            .map((section) => ({
              ...section,
              blocks: section.blocks.filter((block) => block.auto.status === statusFilter),
            }))
            .filter((section) => section.blocks.length > 0),
    [model.sections, statusFilter],
  );
  const visibleBlocks = useMemo(
    () =>
      statusFilter === "all"
        ? model.blocks
        : model.blocks.filter((block) => block.auto.status === statusFilter),
    [model.blocks, statusFilter],
  );
  const detailBlock = detailBlockId ? (model.blockById.get(detailBlockId) ?? null) : null;

  const onDocumentBlock = useCallback((id: string) => onSelectBlock(id, false), [onSelectBlock]);
  const onBlockDetail = useCallback(
    (id: string) => {
      onSelectBlock(id, false);
      setDetailBlockId(id);
    },
    [onSelectBlock],
  );
  const onStartEdit = useCallback(
    (id: string) => {
      const block = model.blockById.get(id);
      if (!block || block.generated) return;
      onSelectBlock(id, false);
      setDetailBlockId(null);
    },
    [model, onSelectBlock],
  );
  const onApplyText = useCallback(
    (id: string, text: string) => {
      const original = sourceModel.blockById.get(id);
      if (original) setTextEdits((edits) => updateBlockTextEdit(edits, original, text));
    },
    [sourceModel],
  );

  return (
    <div ref={setLayerContainer} className="flex min-h-0 flex-1 flex-col">
      <PanelHeader title="추출 결과">
        <span
          className="text-muted-foreground text-[11px] tabular-nums"
          role="status"
          aria-label={`전체 ${model.blocks.length}개 중 ${visibleBlocks.length}개 블록 표시`}
          title={`전체 ${model.blocks.length}개 중 ${visibleBlocks.length}개 블록 표시`}
        >
          Block {visibleBlocks.length} of {model.blocks.length}
        </span>
        <div className="flex shrink-0 items-center gap-2 border-l pl-2">
          <Select
            value={statusFilter}
            onValueChange={(value) => {
              setStatusFilter(value as AutoStatus | "all");
              setDetailBlockId(null);
              onSelectBlock(null);
            }}
          >
            <SelectTrigger
              className="w-28 gap-1 px-2 py-0 text-xs data-[size=default]:h-6"
              aria-label="추출 블록 판정 필터"
            >
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">판정 전체</SelectItem>
              {Object.entries(STATUS_LABEL).map(([value, label]) => (
                <SelectItem key={value} value={value}>
                  {label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <SectionNavigation
            container={layerContainer}
            label="추출 섹션 목록"
            items={sections.map((section) => ({
              id: section.id,
              title: extractionSectionTitle(section),
              description: `블록 ${section.blocks.length}개${section.page ? ` · p.${section.page}` : ""}`,
            }))}
            selectedId={
              sections.find((section) => section.blocks.some((block) => block.id === blockId))
                ?.id ?? null
            }
            onSelect={(id) => {
              const block = sections.find((item) => item.id === id)?.blocks[0];
              if (block) onSelectBlock(block.id);
            }}
          />
        </div>
        <ExtractionWarnings model={model} container={layerContainer} />
        {textEdits.size > 0 && (
          <span className="text-primary shrink-0 text-[11px]" role="status">
            {textEdits.size}개 수정됨
          </span>
        )}
        <DocumentModeToggle
          value={documentMode}
          onChange={setDocumentMode}
          label="추출 결과 표시 방식"
        />
        <RunFolderLink jobId={jobId} stage="extract" runId={runId} />
      </PanelHeader>
      <div ref={documentRef} data-lazy-render-root className="min-h-0 flex-1 overflow-auto">
        <Popover
          open={!!detailBlock}
          onOpenChange={(open) => {
            if (!open) setDetailBlockId(null);
          }}
        >
          <ArtifactPanelState query={state}>
            <BlockDocument
              jobId={jobId}
              runId={runId}
              blocks={visibleBlocks}
              sections={sections}
              mode={documentMode}
              selectedBlockId={blockId}
              detailBlockId={detailBlockId}
              onSelectBlock={onDocumentBlock}
              onOpenDetail={onBlockDetail}
              onStartEdit={onStartEdit}
              onApplyText={onApplyText}
            />
          </ArtifactPanelState>
          {detailBlock && (
            <PopoverContent
              container={layerContainer ?? undefined}
              side="bottom"
              align="end"
              sideOffset={8}
              collisionPadding={12}
              className="flex max-h-[min(75vh,48rem)] w-[min(28rem,calc(100vw-2rem))] flex-col overflow-hidden p-0"
              onInteractOutside={(event) => {
                if (
                  event.target instanceof Element &&
                  event.target.closest("[data-block-detail-trigger]")
                ) {
                  event.preventDefault();
                }
              }}
              onCloseAutoFocus={(event) => event.preventDefault()}
            >
              <div className="flex items-center justify-between border-b px-4 py-2">
                <h3 className="text-sm font-semibold">블록 상세 정보</h3>
                <Button
                  type="button"
                  size="xs"
                  variant="ghost"
                  onClick={() => setDetailBlockId(null)}
                >
                  닫기
                </Button>
              </div>
              <div className="min-h-0 overflow-y-auto">
                <BlockDetail key={detailBlock.id} block={detailBlock} model={model} />
              </div>
            </PopoverContent>
          )}
        </Popover>
      </div>
    </div>
  );
}
