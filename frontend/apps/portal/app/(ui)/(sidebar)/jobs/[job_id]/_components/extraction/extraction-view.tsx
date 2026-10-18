"use client";

import { useCallback, useState } from "react";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Popover, PopoverContent } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { ArtifactPanelState, type ArtifactState } from "./artifact-panel-state";
import { BlockDetail } from "./blocks/block-detail";
import { BlockDocument } from "./blocks/block-document";
import { ExtractionInfo } from "./extraction-info";
import type { ExtractionModel } from "./model";
import { PanelHeader } from "./panel-header";
import { SourcePdf } from "./pdf/source-pdf";

export function ExtractionView({
  jobId,
  sourceModel,
  blocksState,
}: {
  jobId: number;
  sourceModel: ExtractionModel;
  blocksState: ArtifactState;
}) {
  const [documentMode, setDocumentMode] = useState<"rendered" | "text">("rendered");
  const model = sourceModel;
  const [blockId, setBlockId] = useState<string | null>(null);
  const [detailBlockId, setDetailBlockId] = useState<string | null>(null);

  const selectedBlock = blockId ? (model.blockById.get(blockId) ?? null) : null;
  const detailBlock = detailBlockId ? (model.blockById.get(detailBlockId) ?? null) : null;

  const onDocumentBlock = useCallback(
    (id: string) => {
      if (model.blockById.has(id)) setBlockId(id);
    },
    [model],
  );
  const onBlockDetail = useCallback(
    (id: string) => {
      if (!model.blockById.has(id)) return;
      setBlockId(id);
      setDetailBlockId(id);
    },
    [model],
  );

  const documentModeButtons = (
    <ButtonGroup className="ml-auto" aria-label="문서 표시 방식">
      <Button
        type="button"
        size="xs"
        variant={documentMode === "rendered" ? "secondary" : "outline"}
        aria-pressed={documentMode === "rendered"}
        onClick={() => setDocumentMode("rendered")}
      >
        문서 보기
      </Button>
      <Button
        type="button"
        size="xs"
        variant={documentMode === "text" ? "secondary" : "outline"}
        aria-pressed={documentMode === "text"}
        onClick={() => setDocumentMode("text")}
      >
        Text
      </Button>
    </ButtonGroup>
  );

  const documentPanel = (
    <>
      <PanelHeader title="문서">{documentModeButtons}</PanelHeader>
      <div className="min-h-0 flex-1 overflow-auto">
        <Popover
          open={!!detailBlock}
          onOpenChange={(open) => {
            if (!open) setDetailBlockId(null);
          }}
        >
          <ArtifactPanelState query={blocksState}>
            <BlockDocument
              blocks={model.blocks}
              mode={documentMode}
              selectedBlockId={blockId}
              detailBlockId={detailBlockId}
              onSelectBlock={onDocumentBlock}
              onOpenDetail={onBlockDetail}
            />
          </ArtifactPanelState>
          {detailBlock && (
            <PopoverContent
              side="left"
              align="start"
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
        <ResizablePanel
          id="extraction-source-pdf"
          defaultSize="50%"
          minSize="20%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          <SourcePdf
            key={model.runId}
            jobId={jobId}
            runId={model.runId}
            fileType={model.fileType}
            selectedBlock={selectedBlock}
          />
        </ResizablePanel>
        <ResizableHandle withHandle aria-label="PDF와 문서 영역 너비 조절" />
        <ResizablePanel
          id="extraction-document"
          defaultSize="50%"
          minSize="30%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          {documentPanel}
        </ResizablePanel>
      </ResizablePanelGroup>
    </>
  );
}
