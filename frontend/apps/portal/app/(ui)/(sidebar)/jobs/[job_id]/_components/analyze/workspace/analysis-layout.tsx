import type { ReactNode } from "react";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { cn } from "@/lib/utils";
import { CollapsedPanel } from "../panel-toggle";
import styles from "./analysis.module.css";
import type { AnalysisMode } from "./use-analysis-controller";

interface LayoutState {
  mode: AnalysisMode;
  narrow: boolean;
  stacked: boolean;
  listOpen: boolean;
  inspectorOpen: boolean;
}
interface Props extends LayoutState {
  overlayListOpen: boolean;
  onOpenList: () => void;
  onOpenInspector: () => void;
  documents: ReactNode;
  semantic: ReactNode;
  lineage: ReactNode;
  inspector: ReactNode;
}

function canvasSize(state: LayoutState) {
  if (state.mode === "lineage" || !state.inspectorOpen) return "79%";
  if (state.stacked) return "55%";
  if (state.narrow) return "50%";
  return state.listOpen ? "46%" : "64%";
}

/** 조회·선택 상태와 별개로 패널 크기, 접힘, 좁은 화면의 목록 오버레이를 배치한다. */
export function AnalysisLayout(props: Props) {
  const vertical = props.mode === "semantic" && props.stacked;
  return (
    <div className={styles.layout}>
      {(props.narrow || !props.listOpen) && (
        <CollapsedPanel side="left" onOpen={props.onOpenList} />
      )}
      <div className={styles.panelBody}>
        <ResizablePanelGroup orientation={vertical ? "vertical" : "horizontal"}>
          {!props.narrow && props.listOpen && (
            <>
              <ResizablePanel
                id="analysis-documents"
                defaultSize="21%"
                minSize="200px"
                maxSize="35%"
              >
                {props.documents}
              </ResizablePanel>
              <ResizableHandle withHandle aria-label="문서 목록 너비 조절" />
            </>
          )}
          <ResizablePanel
            id="analysis-canvas"
            defaultSize={canvasSize(props)}
            minSize={vertical ? "30%" : "300px"}
          >
            <div className={cn(styles.canvasSlot, props.mode !== "semantic" && "hidden")}>
              {props.semantic}
            </div>
            <div className={cn(styles.canvasSlot, props.mode !== "lineage" && "hidden")}>
              {props.lineage}
            </div>
          </ResizablePanel>
          {props.mode === "semantic" && props.inspectorOpen && (
            <>
              <ResizableHandle
                withHandle
                aria-label={props.stacked ? "분석과 상세 높이 조절" : "Inspector 너비 조절"}
              />
              <ResizablePanel
                id="analysis-inspector"
                defaultSize={props.stacked ? "45%" : props.narrow ? "50%" : "33%"}
                minSize={props.stacked ? "30%" : "300px"}
              >
                {props.inspector}
              </ResizablePanel>
            </>
          )}
        </ResizablePanelGroup>
      </div>
      {props.mode === "semantic" && !props.inspectorOpen && (
        <CollapsedPanel side="right" onOpen={props.onOpenInspector} />
      )}
      {props.narrow && props.overlayListOpen && (
        <div className={cn(styles.listOverlay, "bg-card border-r shadow-xl")}>
          {props.documents}
        </div>
      )}
    </div>
  );
}
