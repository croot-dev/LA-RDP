"use client";

import { useCallback, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { ArtifactPanelState, type ArtifactState } from "../_components/artifact-panel-state";
import { DocumentModeToggle, type DocumentMode } from "../_components/document-mode-toggle";
import { PanelHeader } from "../_components/panel-header";
import { BlockDetail } from "./blocks/block-detail";
import { BlockDocument } from "./blocks/block-document";
import { applyBlockTextEdits, updateBlockTextEdit } from "./blocks/block-edits";
import { ExtractionInfo } from "./extraction-info";
import type { ExtractionModel } from "./model";
import { pdfSourceOf } from "./pdf/pdf-source";
import { SourcePdf } from "./pdf/source-pdf";
import { SourceText } from "./text/source-text";
import { isTextSource } from "./text/text-source";

export function ExtractionView({
  jobId,
  sourceModel,
  blocksState,
}: {
  jobId: number;
  sourceModel: ExtractionModel;
  blocksState: ArtifactState;
}) {
  const [documentMode, setDocumentMode] = useState<DocumentMode>("rendered");
  const [textEdits, setTextEdits] = useState<ReadonlyMap<string, string>>(() => new Map());
  const model = useMemo(
    () => applyBlockTextEdits(sourceModel, textEdits),
    [sourceModel, textEdits],
  );
  const showSourcePdf = pdfSourceOf(model.fileType) !== null;
  const showSourceText = isTextSource(model.fileType);
  const showSource = showSourcePdf || showSourceText;
  const [{ blockId, selectionVersion }, setSelection] = useState({
    blockId: null as string | null,
    selectionVersion: 0,
  });
  const selectBlock = useCallback((id: string) => {
    setSelection((previous) => ({ blockId: id, selectionVersion: previous.selectionVersion + 1 }));
  }, []);
  const [detailBlockId, setDetailBlockId] = useState<string | null>(null);
  const documentRef = useRef<HTMLDivElement>(null);

  const selectedBlock = blockId ? (model.blockById.get(blockId) ?? null) : null;
  const detailBlock = detailBlockId ? (model.blockById.get(detailBlockId) ?? null) : null;

  const onDocumentBlock = useCallback(
    (id: string) => {
      if (model.blockById.has(id)) selectBlock(id);
    },
    [model, selectBlock],
  );
  const onSourceBlock = useCallback(
    (id: string) => {
      if (!model.blockById.has(id)) return;
      selectBlock(id);
      setDetailBlockId(null);
      const container = documentRef.current;
      const block = container?.querySelector<HTMLElement>(
        `[data-document-block="${CSS.escape(id)}"]`,
      );
      if (!container || !block) return;
      const bounds = block.getBoundingClientRect();
      const viewport = container.getBoundingClientRect();
      const top = bounds.top - viewport.top - container.clientTop;
      if (top < 16 || top + bounds.height > container.clientHeight - 16) {
        container.scrollTo({
          top:
            container.scrollTop +
            top -
            (bounds.height > container.clientHeight - 32
              ? 16
              : (container.clientHeight - bounds.height) / 2),
          behavior: "instant",
        });
      }
    },
    [model, selectBlock],
  );
  const onBlockDetail = useCallback(
    (id: string) => {
      if (!model.blockById.has(id)) return;
      selectBlock(id);
      setDetailBlockId(id);
    },
    [model, selectBlock],
  );
  const onStartEdit = useCallback(
    (id: string) => {
      const block = sourceModel.blockById.get(id);
      if (!block || block.generated) return;
      selectBlock(id);
      setDetailBlockId(null);
    },
    [sourceModel, selectBlock],
  );
  const onApplyText = useCallback(
    (id: string, text: string) => {
      const original = sourceModel.blockById.get(id);
      if (original && !original.generated)
        setTextEdits((edits) => updateBlockTextEdit(edits, original, text));
    },
    [sourceModel],
  );

  const documentPanel = (
    <>
      <PanelHeader title="추출 결과">
        {textEdits.size > 0 && (
          <span className="text-primary text-xs" role="status">
            {textEdits.size}개 수정됨
          </span>
        )}
        <DocumentModeToggle
          value={documentMode}
          onChange={setDocumentMode}
          label="추출 결과 표시 방식"
        />
      </PanelHeader>
      <div ref={documentRef} className="min-h-0 flex-1 overflow-auto">
        <Popover
          open={!!detailBlock}
          onOpenChange={(open) => {
            if (!open) setDetailBlockId(null);
          }}
        >
          <ArtifactPanelState query={blocksState}>
            <BlockDocument
              jobId={jobId}
              runId={model.runId}
              blocks={model.blocks}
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
    </>
  );

  return (
    <>
      <ExtractionInfo model={model} />
      <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
        {showSource && (
          <>
            <ResizablePanel
              id="extraction-source"
              defaultSize="45%"
              minSize="20%"
              className="flex min-h-0 min-w-0 flex-col"
            >
              {showSourcePdf ? (
                <SourcePdf
                  key={model.runId}
                  jobId={jobId}
                  runId={model.runId}
                  fileType={model.fileType}
                  selectedBlock={selectedBlock}
                  onSelectBlock={onSourceBlock}
                  blocks={model.blocks}
                />
              ) : (
                <SourceText
                  key={model.runId}
                  jobId={jobId}
                  runId={model.runId}
                  fileType={model.fileType}
                  blocks={sourceModel.blocks}
                  selectedBlockId={blockId}
                  selectionVersion={selectionVersion}
                  onSelectBlock={onSourceBlock}
                />
              )}
            </ResizablePanel>
            <ResizableHandle withHandle aria-label="원본과 추출 결과 영역 너비 조절" />
          </>
        )}
        <ResizablePanel
          id="extraction-document"
          defaultSize={showSource ? "55%" : "100%"}
          minSize="30%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          {documentPanel}
        </ResizablePanel>
      </ResizablePanelGroup>
    </>
  );
}
