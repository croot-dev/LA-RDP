"use client";

import { useMemo } from "react";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { cn } from "@/lib/utils";
import type { AnalysisDocument } from "../data/types";
import styles from "../workspace/analysis.module.css";
import { LineageCanvas } from "./lineage-canvas";
import { toDocumentView } from "./model";
import { RunDetail } from "./run-detail";

interface Props {
  document: AnalysisDocument | null;
  runId: string | null;
  onRun: (id: string) => void;
}

export function LineageView({ document, runId, onRun }: Props) {
  const view = useMemo(() => (document ? toDocumentView(document.lineage) : null), [document]);
  const selectedRun = view?.runs.find((run) => run.runId === runId) ?? view?.runs[0];

  if (!view || !selectedRun)
    return (
      <div className="text-muted-foreground flex h-full items-center justify-center p-6 text-sm">
        {view ? "처리 기록이 없습니다." : "문서를 선택해 주세요."}
      </div>
    );

  return (
    <div className={styles.panel} aria-label="문서 처리 계보">
      {!view.explicit && (
        <p role="note" className="text-muted-foreground shrink-0 border-b px-4 py-2 text-xs">
          일부 계보 연결 기록이 없습니다.
        </p>
      )}
      <ResizablePanelGroup orientation="vertical">
        <ResizablePanel id="lineage-canvas" defaultSize="60%" minSize="35%">
          <LineageCanvas
            key={view.id}
            runs={view.runs}
            selectedRunId={selectedRun.runId}
            onSelect={onRun}
          />
        </ResizablePanel>
        <ResizableHandle withHandle aria-label="처리 흐름과 실행 상세 높이 조절" />
        <ResizablePanel id="lineage-detail" defaultSize="40%" minSize="20%">
          <div key={selectedRun.runId} className={cn(styles.scrollBody, "h-full p-4")}>
            <RunDetail run={selectedRun} />
          </div>
        </ResizablePanel>
      </ResizablePanelGroup>
    </div>
  );
}
