"use client";

import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { useGroupRef } from "react-resizable-panels";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { extractionInputQueryOptions } from "@/lib/queries/extractions";
import { cn } from "@/lib/utils";
import type { ArtifactView, BlockSelection } from "./_components/block-selection";
import { StagePending } from "./_components/stage-pending";
import { ExtractionPanel } from "./extraction/extraction-panel";
import { sourceFileType } from "./extraction/model";
import { pdfSourceOf } from "./extraction/pdf/pdf-source";
import { SourcePanel } from "./extraction/source-panel";
import { isTextSource } from "./extraction/text/text-source";
import { SemanticPanel } from "./semantic/semantic-panel";

const SOURCE_PANEL = "artifact-source";
const EXTRACTION_PANEL = "artifact-extraction";
const SEMANTIC_PANEL = "artifact-semantic";
/** 보기 전환 시 패널 너비가 바뀌는 시간(ms). 전환 클래스의 `duration-300` 과 같은 값 */
const VIEW_TRANSITION_MS = 300;

/** 보기 방식별 패널 너비(%). 의미분석 보기에서는 원본을 접고 의미분석 결과를 펼침. */
function panelLayout(view: ArtifactView, showSource: boolean) {
  const semantic = view === "semantic";
  const layout: Record<string, number> = {
    [EXTRACTION_PANEL]: semantic ? 50 : showSource ? 55 : 100,
    [SEMANTIC_PANEL]: semantic ? 50 : 0,
  };
  if (showSource) layout[SOURCE_PANEL] = semantic ? 0 : 45;
  return layout;
}

/** {@link ArtifactWorkspace} 의 props. */
export interface ArtifactWorkspaceProps {
  jobId: number;
  /** 추출 단계 run */
  runId: string;
  /** 의미 분석 단계 run. 의미 분석 단계에 도달하지 않았으면 `null` */
  semanticRunId: string | null;
  inputName: string;
  view: ArtifactView;
}

/**
 * 원본 · 추출 결과 · 의미분석 결과 패널의 배치와 블록 선택 공유.
 *
 * @remarks
 * 의미분석 패널은 `semantic` 보기를 처음 고른 뒤에 마운트. 그 전에는 의미분석 결과 미조회.
 */
export function ArtifactWorkspace({
  jobId,
  runId,
  semanticRunId,
  inputName,
  view,
}: ArtifactWorkspaceProps) {
  const input = useQuery(extractionInputQueryOptions(jobId, runId));
  const fileType = sourceFileType(input.data, inputName);
  const showSource = pdfSourceOf(fileType) !== null || isTextSource(fileType);
  const semanticView = view === "semantic";

  const [selection, setSelection] = useState<BlockSelection>({
    blockId: null,
    version: 0,
    reveal: false,
  });
  const onSelectBlock = useCallback(
    (blockId: string | null, reveal = true) =>
      setSelection((previous) => ({ blockId, version: previous.version + 1, reveal })),
    [],
  );

  const groupRef = useGroupRef();
  const [seenView, setSeenView] = useState(view);
  const [semanticMounted, setSemanticMounted] = useState(semanticView);
  const [animating, setAnimating] = useState(false);
  const [sourceCollapsed, setSourceCollapsed] = useState(semanticView);
  if (seenView !== view) {
    setSeenView(view);
    setAnimating(true);
    if (semanticView) setSemanticMounted(true);
  }
  const appliedLayout = useRef({ view, showSource });
  useEffect(() => {
    const applied = appliedLayout.current;
    if (applied.view === view && applied.showSource === showSource) return;
    const viewChanged = applied.view !== view;
    const panelsChanged = applied.showSource !== showSource;
    appliedLayout.current = { view, showSource };
    const target = panelLayout(view, showSource);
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
  }, [view, showSource, groupRef]);
  const layout = panelLayout(view, showSource);

  return (
    <div className="flex min-h-0 flex-1">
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
              <SourcePanel
                jobId={jobId}
                runId={runId}
                fileType={fileType}
                selection={selection}
                onSelectBlock={onSelectBlock}
              />
            </ResizablePanel>
            <ResizableHandle withHandle aria-label="원본과 추출 결과 영역 너비 조절" />
          </>
        )}
        <ResizablePanel
          id={EXTRACTION_PANEL}
          defaultSize={`${layout[EXTRACTION_PANEL]}%`}
          minSize="30%"
          className="flex min-h-0 min-w-0 flex-col"
        >
          <ExtractionPanel
            jobId={jobId}
            runId={runId}
            selection={selection}
            onSelectBlock={onSelectBlock}
          />
        </ResizablePanel>
        <ResizableHandle
          withHandle={semanticView}
          disabled={!semanticView}
          className={cn(!semanticView && "w-0")}
          aria-label="추출 결과와 의미분석 결과 영역 너비 조절"
        />
        <ResizablePanel
          id={SEMANTIC_PANEL}
          defaultSize={`${layout[SEMANTIC_PANEL]}%`}
          minSize="25%"
          collapsible
          collapsedSize="0%"
          inert={!semanticView}
          className="flex min-h-0 min-w-0 flex-col"
        >
          {!semanticMounted ? null : semanticRunId ? (
            <SemanticPanel
              key={semanticRunId}
              jobId={jobId}
              runId={semanticRunId}
              selection={selection}
              onSelectBlock={onSelectBlock}
              active={semanticView && !animating}
            />
          ) : (
            <StagePending stage="의미 분석" />
          )}
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}
