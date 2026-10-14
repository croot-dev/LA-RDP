"use client";

import { useCallback, useDeferredValue, useMemo, useState } from "react";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { DEFAULT_CONFIDENCE_THRESHOLDS } from "@/lib/confidence";
import { DEFAULT_PAGE_SIZE, pageCount } from "@/lib/pagination";
import { ArtifactPanelState, type ArtifactState } from "./artifact-panel-state";
import { BlockDetail } from "./block-detail";
import { BlockList } from "./block-list";
import { ExtractionInfo } from "./extraction-info";
import { MarkdownPanel, type ScrollRequest } from "./markdown-panel";
import { applyConfidenceThresholds, type ExtractionModel } from "./model";
import { PanelHeader } from "./panel-header";

export function ExtractionView({
  split,
  jobId,
  sourceModel,
  markdownState,
  blocksState,
  metadataState,
}: {
  split: boolean;
  jobId: number;
  sourceModel: ExtractionModel;
  markdownState: ArtifactState;
  blocksState: ArtifactState;
  metadataState: ArtifactState;
}) {
  const [markdownMode, setMarkdownMode] = useState<"rendered" | "text">("rendered");
  const [thresholds, setThresholds] = useState(() => ({ ...DEFAULT_CONFIDENCE_THRESHOLDS }));
  const deferredThresholds = useDeferredValue(thresholds);
  const model = useMemo(
    () => applyConfidenceThresholds(sourceModel, deferredThresholds),
    [sourceModel, deferredThresholds],
  );
  const confidenceCounts = useMemo(() => {
    const counts = { green: 0, yellow: 0, red: 0, unknown: 0 };
    for (const block of model.blocks) counts[block.auto.status ?? "unknown"] += 1;
    return counts;
  }, [model]);
  const [blockId, setBlockId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [scrollRequest, setScrollRequest] = useState<ScrollRequest | null>(null);

  const selectedBlock = blockId ? (model.blockById.get(blockId) ?? null) : null;
  const listed = model.blocks;

  const currentPage = Math.min(page, pageCount(listed.length, pageSize));

  const selectBlock = useCallback(
    (id: string, options: { scroll: boolean }) => {
      const block = model.blockById.get(id);
      if (!block) return;
      setBlockId(id);
      const index = listed.findIndex((item) => item.id === id);
      if (index >= 0) setPage(Math.floor(index / pageSize) + 1);
      if (options.scroll && block.segmentIndex !== null) {
        setScrollRequest({ segmentIndex: block.segmentIndex, key: Date.now() });
      }
    },
    [model, listed, pageSize],
  );

  const onMarkdownBlock = useCallback(
    (id: string) => selectBlock(id, { scroll: false }),
    [selectBlock],
  );

  const markdownModeButtons = (
    <ButtonGroup className="ml-auto" aria-label="Markdown 표시 방식">
      <Button
        type="button"
        size="xs"
        variant={markdownMode === "rendered" ? "secondary" : "outline"}
        aria-pressed={markdownMode === "rendered"}
        onClick={() => setMarkdownMode("rendered")}
      >
        문서 보기
      </Button>
      <Button
        type="button"
        size="xs"
        variant={markdownMode === "text" ? "secondary" : "outline"}
        aria-pressed={markdownMode === "text"}
        onClick={() => setMarkdownMode("text")}
      >
        Markdown
      </Button>
    </ButtonGroup>
  );

  // 나란히 보기에서는 Markdown 헤더 행을 추출 개요 행과 합침. 보기 방식 버튼만 그쪽으로 이동
  const documentPanel = (
    <>
      {split ? <PanelHeader title="Markdown">{markdownModeButtons}</PanelHeader> : null}
      <div className="min-h-0 flex-1 overflow-auto">
        <ArtifactPanelState query={markdownState} optional>
          <MarkdownPanel
            jobId={jobId}
            mode={markdownMode}
            model={model}
            selectedBlockId={blockId}
            scrollRequest={scrollRequest}
            onSelectBlock={onMarkdownBlock}
          />
        </ArtifactPanelState>
      </div>
    </>
  );
  const blocksPanel = (
    <>
      <ResizablePanelGroup orientation="vertical">
        <ResizablePanel defaultSize="45" minSize="30" className="flex min-h-0 flex-col">
          <PanelHeader title={`Blocks (${listed.length})`} />
          <div className="min-h-0 flex-1 overflow-auto">
            <ArtifactPanelState query={blocksState}>
              <BlockList
                blocks={listed}
                selectedBlockId={blockId}
                page={currentPage}
                pageSize={pageSize}
                onPage={setPage}
                onPageSize={setPageSize}
                onSelect={(id) => selectBlock(id, { scroll: true })}
                empty="블록이 없습니다."
              />
            </ArtifactPanelState>
          </div>
        </ResizablePanel>
        <ResizableHandle withHandle />
        <ResizablePanel defaultSize="55" minSize="20" className="flex min-h-0 flex-col">
          <PanelHeader title="블록 상세 정보">
            <Button
              type="button"
              size="xs"
              variant="ghost"
              className="ml-auto"
              disabled={!selectedBlock || selectedBlock.segmentIndex === null}
              onClick={() => {
                if (!selectedBlock) return;
                selectBlock(selectedBlock.id, { scroll: true });
              }}
            >
              문서에서 보기
            </Button>
          </PanelHeader>
          <div className="min-h-0 flex-1 overflow-auto">
            {selectedBlock ? (
              <BlockDetail key={selectedBlock.id} block={selectedBlock} model={model} />
            ) : (
              <p className="text-muted-foreground p-4 text-sm">Block을 선택해 주세요.</p>
            )}
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </>
  );

  return (
    <>
      <ExtractionInfo
        model={model}
        thresholds={thresholds}
        counts={confidenceCounts}
        updating={thresholds !== deferredThresholds}
        blocksState={blocksState}
        metadataState={metadataState}
        onThresholdsChange={(next) => {
          setThresholds(next);
          setPage(1);
        }}
        actions={split ? undefined : markdownModeButtons}
      />

      {split ? (
        <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
          <ResizablePanel
            id="extraction-blocks"
            defaultSize="35%"
            minSize="25%"
            className="flex min-h-0 min-w-0 flex-col"
          >
            {blocksPanel}
          </ResizablePanel>
          <ResizableHandle withHandle aria-label="블록과 문서 영역 너비 조절" />
          <ResizablePanel
            id="extraction-document"
            defaultSize="65%"
            minSize="30%"
            className="flex min-h-0 min-w-0 flex-col"
          >
            {documentPanel}
          </ResizablePanel>
        </ResizablePanelGroup>
      ) : (
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">{documentPanel}</div>
      )}
    </>
  );
}
