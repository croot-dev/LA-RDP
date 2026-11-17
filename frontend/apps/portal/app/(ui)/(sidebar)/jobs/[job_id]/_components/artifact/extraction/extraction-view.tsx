"use client";

import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { useGroupRef } from "react-resizable-panels";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent } from "@/components/ui/popover";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { ArtifactPanelState, type ArtifactState } from "../_components/artifact-panel-state";
import type { ArtifactView, BlockLink } from "../_components/block-link";
import { DocumentModeToggle, type DocumentMode } from "../_components/document-mode-toggle";
import { scrollDocumentItem } from "../_components/document-scroll";
import { SectionNavigation, SectionControls } from "../_components/section-navigation";
import { useSectionDisclosure } from "../_components/use-section-disclosure";
import { BlockDetail } from "./blocks/block-detail";
import { BlockDocument } from "./blocks/block-document";
import { applyBlockTextEdits, updateBlockTextEdit } from "./blocks/block-edits";
import { STATUS_LABEL } from "./blocks/status-label";
import { ExtractionInfo } from "./extraction-info";
import type { AutoStatus, ExtractionModel } from "./model";
import { pdfSourceOf } from "./pdf/pdf-source";
import { SourcePdf } from "./pdf/source-pdf";
import { extractionSectionTitle } from "./sections";
import { SourceText } from "./text/source-text";
import { isTextSource } from "./text/text-source";

const SOURCE_PANEL = "extraction-source";
const DOCUMENT_PANEL = "extraction-document";
const SIDE_PANEL = "extraction-side";
/** 보기 전환 시 영역 너비가 바뀌는 시간(ms). 전환 클래스의 `duration-300` 과 같은 값 */
const VIEW_TRANSITION_MS = 300;

/** 보기 방식별 영역 너비(%). 의미분석 보기에서는 원본을 접고 옆 영역을 펼침. */
function panelLayout(view: ArtifactView, showSource: boolean, hasSide: boolean) {
  const semantic = hasSide && view === "semantic";
  const layout: Record<string, number> = {
    [DOCUMENT_PANEL]: semantic ? 50 : showSource ? 55 : 100,
  };
  if (showSource) layout[SOURCE_PANEL] = semantic ? 0 : 45;
  if (hasSide) layout[SIDE_PANEL] = semantic ? 50 : 0;
  return layout;
}

/**
 * 원본 · 추출 결과 · 옆 영역(의미분석 결과)을 가로로 나란히 놓는 화면.
 *
 * @remarks
 * `view` 가 `extract` 면 원본과 추출 결과를, `semantic` 이면 원본을 접고 추출 결과와 옆 영역을 표시.
 * 옆 영역은 `semantic` 을 처음 고른 뒤에만 그려, 그 전에는 옆 영역의 데이터를 조회하지 않음.
 *
 * @param renderSide - 옆 영역의 내용. 추출 결과와 선택을 주고받는 연결을 받음
 */
export function ExtractionView({
  jobId,
  sourceModel,
  blocksState,
  view = "extract",
  renderSide,
}: {
  jobId: number;
  sourceModel: ExtractionModel;
  blocksState: ArtifactState;
  view?: ArtifactView;
  renderSide?: (link: BlockLink) => ReactNode;
}) {
  const [documentMode, setDocumentMode] = useState<DocumentMode>("rendered");
  const [statusFilter, setStatusFilter] = useState<AutoStatus | "all">("all");
  const [textEdits, setTextEdits] = useState<ReadonlyMap<string, string>>(() => new Map());
  const model = useMemo(
    () => applyBlockTextEdits(sourceModel, textEdits),
    [sourceModel, textEdits],
  );
  const showSourcePdf = pdfSourceOf(model.fileType) !== null;
  const showSourceText = isTextSource(model.fileType);
  const showSource = showSourcePdf || showSourceText;
  const allSections = model.sections;
  const sections = useMemo(
    () =>
      statusFilter === "all"
        ? allSections
        : allSections
            .map((section) => ({
              ...section,
              blocks: section.blocks.filter((block) => block.auto.status === statusFilter),
            }))
            .filter((section) => section.blocks.length > 0),
    [allSections, statusFilter],
  );
  const visibleBlocks = useMemo(
    () =>
      statusFilter === "all"
        ? model.blocks
        : model.blocks.filter((block) => block.auto.status === statusFilter),
    [model.blocks, statusFilter],
  );
  const [sectionLayerContainer, setSectionLayerContainer] = useState<HTMLDivElement | null>(null);
  const {
    collapsed: collapsedSections,
    reveal,
    toggle,
    expandAll,
    collapseAll,
  } = useSectionDisclosure<string>();
  const pendingScroll = useRef<string | null>(null);
  const revealSection = useCallback(
    (id: string) => {
      const section = allSections.find((item) => item.blocks.some((block) => block.id === id));
      if (section) reveal(section.id);
    },
    [allSections, reveal],
  );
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
      const block = model.blockById.get(id);
      if (!block) return;
      if (statusFilter !== "all" && block.auto.status !== statusFilter) setStatusFilter("all");
      pendingScroll.current = id;
      revealSection(id);
      selectBlock(id);
      setDetailBlockId(null);
    },
    [model, selectBlock, revealSection, statusFilter],
  );
  useLayoutEffect(() => {
    const id = pendingScroll.current;
    if (!id) return;
    pendingScroll.current = null;
    scrollDocumentItem(
      documentRef.current,
      `[data-document-block="${CSS.escape(id)}"]`,
      "center",
      16,
    );
  }, [selectionVersion, collapsedSections]);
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

  const hasSide = renderSide !== undefined;
  const semanticView = hasSide && view === "semantic";
  const groupRef = useGroupRef();
  const [seenView, setSeenView] = useState(view);
  const [sideMounted, setSideMounted] = useState(semanticView);
  const [animating, setAnimating] = useState(false);
  const [sourceCollapsed, setSourceCollapsed] = useState(semanticView);
  if (seenView !== view) {
    setSeenView(view);
    if (hasSide) setAnimating(true);
    if (semanticView) setSideMounted(true);
  }
  const appliedLayout = useRef({ view, showSource });
  useEffect(() => {
    const applied = appliedLayout.current;
    if (applied.view === view && applied.showSource === showSource) return;
    const viewChanged = applied.view !== view;
    const panelsChanged = applied.showSource !== showSource;
    appliedLayout.current = { view, showSource };
    const target = panelLayout(view, showSource, hasSide);
    // `setLayout` 은 그룹에 등록된 패널 수와 레이아웃의 키 수가 다르면 예외를 던진다.
    // 수가 다르면 적용하지 않고 각 패널의 `defaultSize` 에 맡긴다.
    const apply = () => {
      const group = groupRef.current;
      if (!group) return;
      if (Object.keys(group.getLayout()).length !== Object.keys(target).length) return;
      group.setLayout(target);
    };
    // 원본 패널이 생기거나 사라진 커밋에서는 그룹에 아직 반영되지 않아 다음 프레임에 적용한다.
    const frame = panelsChanged ? window.requestAnimationFrame(apply) : null;
    if (!panelsChanged) apply();
    const timer = viewChanged
      ? window.setTimeout(() => setAnimating(false), VIEW_TRANSITION_MS)
      : null;
    return () => {
      if (frame !== null) window.cancelAnimationFrame(frame);
      if (timer !== null) window.clearTimeout(timer);
    };
  }, [view, showSource, hasSide, groupRef]);
  const layout = panelLayout(view, showSource, hasSide);
  const selectLinkedBlock = useCallback(
    (id: string) => {
      if (!model.blockById.has(id)) return false;
      onSourceBlock(id);
      return true;
    },
    [model, onSourceBlock],
  );

  const documentPanel = (
    <>
      <div className="bg-primary/[0.03] flex min-h-9 shrink-0 flex-wrap items-center gap-x-2 gap-y-1 border-b px-3 py-1">
        <div className="flex shrink-0 items-center gap-1.5">
          <h3 className="text-xs font-semibold">추출 결과</h3>
          <span
            className="text-muted-foreground text-[11px] tabular-nums"
            role="status"
            aria-label={`전체 ${model.blocks.length}개 중 ${visibleBlocks.length}개 블록 표시`}
            title={`전체 ${model.blocks.length}개 중 ${visibleBlocks.length}개 블록 표시`}
          >
            {visibleBlocks.length}/{model.blocks.length}
          </span>
        </div>
        <Select
          value={statusFilter}
          onValueChange={(value) => {
            setStatusFilter(value as AutoStatus | "all");
            setDetailBlockId(null);
            setSelection((previous) => ({ ...previous, blockId: null }));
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
        <div className="flex shrink-0 items-center gap-1 border-l pl-2">
          <SectionNavigation
            container={sectionLayerContainer}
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
              if (block) onSourceBlock(block.id);
            }}
          />
          <SectionControls
            onExpandAll={expandAll}
            onCollapseAll={() => {
              collapseAll(sections.map((section) => section.id));
              setDetailBlockId(null);
            }}
          />
        </div>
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
      </div>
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
              blocks={visibleBlocks}
              sections={model.sections.length ? sections : undefined}
              collapsedSections={collapsedSections}
              onToggleSection={(id) => {
                setDetailBlockId(null);
                toggle(id);
              }}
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
              container={sectionLayerContainer ?? undefined}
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
      <div ref={setSectionLayerContainer} className="flex min-h-0 flex-1">
        <ResizablePanelGroup
          groupRef={groupRef}
          orientation="horizontal"
          className={cn(
            "min-h-0 min-w-0 flex-1",
            animating &&
              "motion-safe:[&>[data-panel]]:transition-[flex-grow] motion-safe:[&>[data-panel]]:duration-300 motion-safe:[&>[data-panel]]:ease-in-out",
          )}
        >
          {showSource && (
            <>
              <ResizablePanel
                id={SOURCE_PANEL}
                defaultSize={`${layout[SOURCE_PANEL]}%`}
                minSize="20%"
                collapsible
                collapsedSize="0%"
                inert={sourceCollapsed}
                onResize={(size) => setSourceCollapsed(size.asPercentage === 0)}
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
            id={DOCUMENT_PANEL}
            defaultSize={`${layout[DOCUMENT_PANEL]}%`}
            minSize="30%"
            className="flex min-h-0 min-w-0 flex-col"
          >
            {documentPanel}
          </ResizablePanel>
          {renderSide && (
            <>
              <ResizableHandle
                withHandle={semanticView}
                disabled={!semanticView}
                className={cn(!semanticView && "w-0")}
                aria-label="추출 결과와 의미분석 결과 영역 너비 조절"
              />
              <ResizablePanel
                id={SIDE_PANEL}
                defaultSize={`${layout[SIDE_PANEL]}%`}
                minSize="25%"
                collapsible
                collapsedSize="0%"
                inert={!semanticView}
                className="flex min-h-0 min-w-0 flex-col"
              >
                {sideMounted &&
                  renderSide({
                    blockId,
                    sectionId: selectedBlock?.sectionId?.trim() || null,
                    version: selectionVersion,
                    active: semanticView && !animating,
                    onSelectBlock: selectLinkedBlock,
                  })}
              </ResizablePanel>
            </>
          )}
        </ResizablePanelGroup>
      </div>
    </>
  );
}
