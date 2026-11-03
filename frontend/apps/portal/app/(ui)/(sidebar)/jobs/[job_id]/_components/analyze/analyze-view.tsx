"use client";

import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { itemNodeId } from "./data/types";
import { DocumentList } from "./explorer/document-list";
import { AnalysisCanvas } from "./graph/analysis-canvas";
import { Inspector } from "./inspector/inspector";
import { LineageView } from "./lineage/lineage-view";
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
      loadingManifest={analysis.selectedLoading}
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
        mode={route.mode}
        document={selected}
        refreshing={query.isFetching}
        fullscreen={workspace.fullscreen}
        onMode={actions.changeMode}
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
      {query.isPending ? (
        <div className="grid min-h-0 flex-1 grid-cols-[1fr_2fr_1fr] gap-px">
          <Skeleton className="rounded-none" />
          <Skeleton className="rounded-none" />
          <Skeleton className="rounded-none" />
        </div>
      ) : (
        <AnalysisLayout
          mode={route.mode}
          narrow={narrow}
          stacked={workspace.width < 700}
          listOpen={panels.listOpen}
          inspectorOpen={panels.inspectorOpen}
          overlayListOpen={panels.overlayListOpen}
          onOpenList={panels.openList}
          onOpenInspector={panels.openInspector}
          documents={documents}
          inspector={inspector}
          semantic={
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
              itemPending={analysis.items.isFetching || analysis.selectedLoading}
              itemError={analysis.items.error}
              onRetryItems={actions.retryItems}
              onNode={actions.selectNode}
              onEdge={actions.selectEdge}
            />
          }
          lineage={
            selection.lineageMounted && (
              <LineageView document={selected} runId={route.runId} onRun={actions.selectRun} />
            )
          }
        />
      )}
    </section>
  );
}
