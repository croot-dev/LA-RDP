"use client";

import { useEffect, useState } from "react";
import { BrandLoading } from "@/components/ardp/brand-loading";
import { cn } from "@/lib/utils";
import { itemNodeId } from "./data/types";
import { DocumentList } from "./explorer/document-list";
import { AnalysisCanvas } from "./graph/analysis-canvas";
import { DocumentRelations } from "./inspector/document-relations";
import { Inspector } from "./inspector/inspector";
import { LineageView } from "./lineage/lineage-view";
import { RunDetail } from "./lineage/run-detail";
import { useWorkspace } from "./use-workspace";
import { AnalysisLayout } from "./workspace/analysis-layout";
import { AnalysisNotices } from "./workspace/analysis-notices";
import { AnalysisToolbar } from "./workspace/analysis-toolbar";
import styles from "./workspace/analysis.module.css";
import { useAnalysisController } from "./workspace/use-analysis-controller";

export interface AnalyzeViewProps {
  jobId: number;
  revision?: string;
}

export function AnalyzeView({ jobId, revision = "" }: AnalyzeViewProps) {
  const workspace = useWorkspace();
  const narrow = workspace.width < 1050;
  const { route, selection, panels, analysis, actions } = useAnalysisController(
    jobId,
    revision,
    narrow,
  );
  const { query, data, selected } = analysis;
  const pending =
    query.isPending ||
    (analysis.hasRelations && analysis.relations.isPending) ||
    (route.mode === "semantic" && analysis.items.isLoading);
  const [initialized, setInitialized] = useState(false);
  const initializing = !initialized && pending;
  useEffect(() => {
    if (!pending) setInitialized(true);
  }, [pending]);

  if (initializing)
    return (
      <section
        ref={workspace.ref}
        data-job-analysis
        className={styles.workspace}
        style={{ height: workspace.height }}
        aria-label="작업 분석"
        aria-busy="true"
      >
        <BrandLoading
          description={
            query.isPending
              ? "문서 목록을 불러오고 있습니다."
              : analysis.hasRelations && analysis.relations.isPending
                ? "문서 간 관계를 확인하고 있습니다."
                : "문서의 의미 분석을 준비하고 있습니다."
          }
        />
      </section>
    );

  const documents = (
    <DocumentList
      data={data}
      selectedId={selected?.id ?? null}
      search={route.search}
      page={route.page}
      onSearch={actions.changeSearch}
      onPage={actions.changePage}
      onSelect={actions.selectDocument}
      onCollapse={panels.collapseList}
    />
  );
  const inspector = (
    <Inspector
      key={selected?.id ?? "overview"}
      jobId={jobId}
      data={data}
      document={selected}
      relation={analysis.selectedRelation}
      hasRelations={analysis.hasRelations}
      relationContent={
        selected && (
          <DocumentRelations
            document={selected}
            documents={data.documents}
            relations={analysis.documentRelations}
            selected={analysis.selectedRelation}
            pending={analysis.relations.isFetching}
            error={analysis.relations.error}
            onRetry={actions.retryRelations}
            onSelect={actions.selectEdge}
            onDocument={actions.selectDocument}
          />
        )
      }
      mode={route.mode}
      onMode={actions.changeMode}
      onSelectDocument={actions.selectDocument}
      lineage={
        analysis.selectedRun ? (
          <RunDetail key={analysis.selectedRun.runId} run={analysis.selectedRun} />
        ) : (
          <p className="text-muted-foreground text-sm">처리 기록이 없습니다.</p>
        )
      }
      items={analysis.items}
      selectedItem={selection.selectedItem}
      selectedEdge={analysis.graph.edges.find((edge) => edge.id === selection.selectedEdge) ?? null}
      exploration={analysis.graph.exploration ?? null}
      graphItems={analysis.graphItems}
      listing={analysis.listing}
      onListPage={actions.changeListPage}
      onCloseDetail={actions.closeDetail}
      onFocusItem={actions.focusItem}
      onSelectItem={actions.selectItem}
      onCollapse={panels.collapseInspector}
    />
  );

  return (
    <section
      ref={workspace.ref}
      data-job-analysis
      className={cn(styles.workspace, workspace.fullscreen && "w-screen rounded-none")}
      style={{ height: workspace.height }}
      aria-label="작업 분석"
    >
      <AnalysisToolbar
        hasRelations={analysis.hasRelations}
        document={selected}
        refreshing={query.isFetching || analysis.relations.isFetching}
        fullscreen={workspace.fullscreen}
        onOverview={() => actions.selectDocument(null)}
        onRefresh={actions.refresh}
        onFullscreen={() => void workspace.toggle()}
      />
      <AnalysisNotices
        workspaceError={workspace.error}
        queryError={query.isError ? query.error : null}
        warnings={analysis.warnings}
        missingDocument={analysis.missingDocument}
        onRetry={actions.retry}
        onClearDocument={() => actions.selectDocument(null)}
      />
      <AnalysisLayout
        narrow={narrow}
        stacked={workspace.width < 700}
        listOpen={panels.listOpen}
        inspectorOpen={panels.inspectorOpen}
        inspectorAvailable={panels.inspectorAvailable}
        overlayListOpen={panels.overlayListOpen}
        onOpenList={panels.openList}
        onOpenInspector={panels.openInspector}
        documents={documents}
        inspector={inspector}
        canvas={
          <>
            <div
              className={cn("h-full", route.mode === "lineage" && "hidden")}
              aria-hidden={route.mode === "lineage"}
            >
              <AnalysisCanvas
                graph={analysis.graph}
                focusedId={
                  analysis.graph.exploration?.itemId
                    ? itemNodeId(analysis.graph.exploration.itemId)
                    : (selected?.id ?? null)
                }
                selectedItem={selection.selectedItem}
                selectedEdge={selection.selectedEdge}
                onShowAll={actions.showAllItems}
                search={analysis.graph.exploration?.itemId ? "" : selection.meaningSearch}
                onSearch={actions.changeMeaningSearch}
                onExpand={actions.expandMeanings}
                onDepth={actions.changeRelationDepth}
                onBack={actions.backToMeanings}
                hiddenTypes={selection.hiddenTypes}
                onToggleType={actions.toggleType}
                itemPending={
                  analysis.showRelations ? analysis.relations.isFetching : analysis.items.isFetching
                }
                itemError={analysis.showRelations ? analysis.relations.error : analysis.items.error}
                onRetryItems={analysis.showRelations ? actions.retryRelations : actions.retryItems}
                warnings={analysis.showRelations ? analysis.relationWarnings : []}
                onNode={actions.selectNode}
                onEdge={actions.selectEdge}
              />
            </div>
            {route.mode === "lineage" && (
              <LineageView
                view={analysis.lineage}
                selectedRun={analysis.selectedRun}
                onRun={actions.selectRun}
              />
            )}
          </>
        }
      />
    </section>
  );
}
