import { ArrowLeft, Maximize2, Minimize2, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { AnalysisDocument } from "../data/types";
import styles from "./analysis.module.css";

interface Props {
  hasRelations: boolean;
  document: AnalysisDocument | null;
  refreshing: boolean;
  fullscreen: boolean;
  onOverview: () => void;
  onRefresh: () => void;
  onFullscreen: () => void;
}

export function AnalysisToolbar(props: Props) {
  const { document } = props;

  return (
    <header className={styles.toolbar}>
      {props.hasRelations && document && (
        <Button size="sm" variant="ghost" onClick={props.onOverview}>
          <ArrowLeft /> 전체 문서
        </Button>
      )}
      <div className={styles.documentTitle} title={document?.lineage.source_path}>
        {document?.name ?? (props.hasRelations ? "문서 관계" : "문서 분석")}
      </div>
      <div className={styles.toolbarActions}>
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
