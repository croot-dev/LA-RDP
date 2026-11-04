"use client";

import styles from "../workspace/analysis.module.css";
import { LineageCanvas } from "./lineage-canvas";
import type { DocumentView, RunView } from "./model";

interface Props {
  view: DocumentView | null;
  selectedRun: RunView | null;
  onRun: (id: string) => void;
}

export function LineageView({ view, selectedRun, onRun }: Props) {
  if (!view || !selectedRun)
    return (
      <div className="text-muted-foreground flex h-full items-center justify-center p-6 text-sm">
        {view ? "처리 기록이 없습니다." : "문서를 선택해 주세요."}
      </div>
    );

  return (
    <div className={styles.panel} aria-label="문서 처리 계보">
      <header className={styles.panelHeader}>
        <h3 className="text-xs font-semibold">Lineage</h3>
      </header>
      {!view.explicit && (
        <p role="note" className="text-muted-foreground shrink-0 border-b px-4 py-2 text-xs">
          일부 계보 연결 기록이 없습니다.
        </p>
      )}
      <div className={styles.panelBody}>
        <LineageCanvas
          key={view.id}
          runs={view.runs}
          selectedRunId={selectedRun.runId}
          onSelect={onRun}
        />
      </div>
    </div>
  );
}
