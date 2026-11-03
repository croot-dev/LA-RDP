import { Maximize2, Minimize2, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { cn } from "@/lib/utils";
import type { AnalysisDocument } from "../data/types";
import styles from "./analysis.module.css";
import type { AnalysisMode } from "./use-analysis-controller";

interface Props {
  mode: AnalysisMode;
  document: AnalysisDocument | null;
  refreshing: boolean;
  fullscreen: boolean;
  onMode: (mode: AnalysisMode) => void;
  onRefresh: () => void;
  onFullscreen: () => void;
}

export function AnalysisToolbar(props: Props) {
  const { document } = props;

  return (
    <header className={styles.toolbar}>
      <div className={styles.documentTitle} title={document?.lineage.source_path}>
        {document?.name ?? "문서 분석"}
      </div>
      <div className={styles.toolbarActions}>
        <ButtonGroup aria-label="캔버스 보기 방식">
          {(["semantic", "lineage"] as const).map((value) => (
            <Button
              key={value}
              size="sm"
              variant={props.mode === value ? "default" : "outline"}
              aria-pressed={props.mode === value}
              onClick={() => props.onMode(value)}
            >
              {value === "lineage" ? "Lineage" : "의미 분석"}
            </Button>
          ))}
        </ButtonGroup>
        <span className="bg-border mx-1 h-4 w-px" />
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label="분석 새로고침"
          title="새로고침"
          disabled={props.refreshing}
          onClick={props.onRefresh}
        >
          <RefreshCw className={cn(props.refreshing && "animate-spin")} />
        </Button>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={props.fullscreen ? "전체 화면 닫기" : "전체 화면"}
          title="전체 화면"
          onClick={props.onFullscreen}
        >
          {props.fullscreen ? <Minimize2 /> : <Maximize2 />}
        </Button>
      </div>
    </header>
  );
}
