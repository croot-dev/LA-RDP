import { ArrowLeft } from "lucide-react";
import { useRef } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import { RELATION_DEPTHS } from "../data/limits";
import { itemTypeLabel, type AnalysisGraph } from "../data/types";
import styles from "../workspace/analysis.module.css";
import { MeaningSearch, GraphExpansion } from "./meaning-navigation";
import { SemanticGraph } from "./semantic-graph";

interface Props {
  graph: AnalysisGraph;
  focusedId: string | null;
  selectedItem: string | null;
  selectedEdge: string | null;
  search: string;
  onSearch: (value: string) => void;
  onExpand: () => void;
  onDepth: (depth: number) => void;
  onBack: () => void;
  onShowAll: () => void;
  hiddenTypes: string[];
  onToggleType: (type: string) => void;
  itemPending: boolean;
  itemError: Error | null;
  onRetryItems: () => void;
  onNode: (id: string) => void;
  onEdge: (id: string) => void;
}
export function AnalysisCanvas(props: Props) {
  const captureView = useRef<(() => void) | null>(null);
  const { exploration } = props.graph;
  const title =
    exploration?.mode === "item"
      ? `중심 · ${props.graph.nodes.find((node) => node.id === props.focusedId)?.label ?? "의미 항목"}`
      : exploration?.mode === "search"
        ? "검색 결과"
        : exploration?.type
          ? itemTypeLabel(exploration.type)
          : "의미 연결";
  return (
    <div className={styles.panel}>
      <header className={cn(styles.panelHeader, styles.canvasHeader)}>
        {exploration && exploration.mode !== "overview" && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={props.onBack}
            aria-label={exploration.mode === "item" ? "이전 탐색으로" : "문서 개요로"}
            title={exploration.mode === "item" ? "이전 탐색" : "문서 개요"}
          >
            <ArrowLeft />
          </Button>
        )}
        <h3 className="max-w-40 truncate text-xs font-semibold" title={title}>
          {title}
        </h3>
        {exploration && (
          <MeaningSearch
            query={props.search}
            onQuery={props.onSearch}
            disabled={props.itemPending}
          />
        )}
        {exploration?.mode === "item" && (
          <label className="text-muted-foreground flex items-center gap-1.5 text-[11px]">
            관계 깊이
            <Select
              value={String(exploration.depth)}
              onValueChange={(value) => props.onDepth(Number(value))}
              disabled={props.itemPending}
            >
              <SelectTrigger size="sm" className="h-7 w-20 text-[11px]" aria-label="관계 깊이">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {RELATION_DEPTHS.map((depth) => (
                  <SelectItem key={depth} value={String(depth)}>
                    {depth}단계
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </label>
        )}
      </header>
      {props.itemError && (
        <ErrorRetry
          variant="inline"
          message={props.itemError.message}
          onRetry={props.onRetryItems}
        />
      )}
      {props.itemPending && (
        <p role="status" className="text-muted-foreground border-b px-3 py-2 text-xs">
          의미 항목 불러오는 중…
        </p>
      )}
      <div className={styles.panelBody}>
        <SemanticGraph
          graph={props.graph}
          focusedId={props.focusedId}
          hiddenTypes={props.hiddenTypes}
          onToggleType={props.onToggleType}
          onNode={props.onNode}
          onEdge={props.onEdge}
          selectedItem={props.selectedItem}
          selectedEdge={props.selectedEdge}
          onShowAll={props.onShowAll}
          captureView={captureView}
        />
      </div>
      {exploration && (
        <GraphExpansion
          exploration={exploration}
          disabled={props.itemPending}
          onExpand={() => {
            captureView.current?.();
            props.onExpand();
          }}
        />
      )}
      {Boolean(props.graph.omittedEdges) && (
        <p className="text-muted-foreground px-3 pb-2 text-[11px]">
          연결선 {props.graph.omittedEdges}개 생략 · 항목 상세에서 확인
        </p>
      )}
    </div>
  );
}
