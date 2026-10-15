"use client";

import "@xyflow/react/dist/base.css";

import {
  Background,
  type Edge,
  Handle,
  MarkerType,
  type Node,
  type NodeProps,
  Panel,
  Position,
  ReactFlow,
  useReactFlow,
} from "@xyflow/react";
import { FileText, Minus, Plus, Scan } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import dayjs from "@/lib/dayjs";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { RunView } from "./model";

type RunNode = Node<{ run: RunView; selected: boolean }, "run">;

/** 노드 폭과 간격. 노드 사이 화살표가 보일 만큼 띄움 */
const NODE_WIDTH = 120;
const NODE_GAP = 36;

function RunNodeCard({ data }: NodeProps<RunNode>) {
  const { run, selected } = data;
  return (
    <div className="flex flex-col items-center gap-2" style={{ width: NODE_WIDTH }}>
      <Badge variant="secondary" className="max-w-full truncate text-[11px]">
        {run.label}
        {run.detail ? ` · ${run.detail}` : ""}
      </Badge>
      <div
        className={cn(
          "bg-card shadow-xs relative w-full cursor-pointer rounded-lg border px-3 py-3 text-center transition-colors",
          selected ? "border-primary ring-primary bg-primary/5 ring-1" : "hover:border-primary/50",
        )}
      >
        <Handle
          type="target"
          position={Position.Left}
          isConnectable={false}
          className="!size-1.5 !min-h-0 !min-w-0 !border-0 !bg-transparent"
        />
        <FileText aria-hidden="true" className="text-muted-foreground mx-auto size-6" />
        <p
          className="mt-1.5 line-clamp-2 break-all text-xs font-medium"
          title={run.outputName ?? undefined}
        >
          {run.outputName ?? run.componentNm}
        </p>
        <Handle
          type="source"
          position={Position.Right}
          isConnectable={false}
          className="!size-1.5 !min-h-0 !min-w-0 !border-0 !bg-transparent"
        />
      </div>
      <span className="bg-background text-muted-foreground rounded-md border px-2 py-0.5 text-[11px] tabular-nums">
        {formatDuration(dayjs(run.completedAt).diff(run.requestedAt, "second", true))}
      </span>
    </div>
  );
}

/** 컴포넌트 밖에 두어야 렌더마다 노드 타입이 새로 만들어지지 않음 */
const NODE_TYPES = { run: RunNodeCard };

function ZoomControls() {
  const flow = useReactFlow();
  return (
    <Panel position="bottom-right" className="flex gap-1">
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => void flow.fitView({ padding: 0.05, maxZoom: 1, duration: 200 })}
      >
        <Scan /> 전체 맞춤
      </Button>
      <Button
        type="button"
        variant="outline"
        size="icon-sm"
        aria-label="확대"
        onClick={() => void flow.zoomIn()}
      >
        <Plus />
      </Button>
      <Button
        type="button"
        variant="outline"
        size="icon-sm"
        aria-label="축소"
        onClick={() => void flow.zoomOut()}
      >
        <Minus />
      </Button>
    </Panel>
  );
}

/** {@link LineageCanvas} 의 props. */
export interface LineageCanvasProps {
  runs: RunView[];
  selectedRunId: string;
  onSelect: (runId: string) => void;
}

/**
 * 문서 하나의 처리 흐름 그래프.
 *
 * @remarks
 * 노드는 반환된 run 만 `sequence_no` 순서로 가로 배치. 선은 처리 순서 안내이며 run 사이의
 * 실제 부모·자식 간선을 뜻하지 않음. 분기·병합은 간선 계약을 확보한 뒤 배치 계산을 바꿈.
 * 휠 확대는 끔. 페이지 스크롤을 가로채지 않게 하고 확대는 버튼으로만.
 */
export function LineageCanvas({ runs, selectedRunId, onSelect }: LineageCanvasProps) {
  const nodes: RunNode[] = runs.map((run, index) => ({
    id: run.runId,
    type: "run",
    position: { x: index * (NODE_WIDTH + NODE_GAP), y: 0 },
    data: { run, selected: run.runId === selectedRunId },
    draggable: false,
    connectable: false,
  }));
  const edges: Edge[] = runs.slice(1).map((run, index) => ({
    id: `${runs[index].runId}->${run.runId}`,
    source: runs[index].runId,
    target: run.runId,
    type: "smoothstep",
    markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 },
    style: { stroke: "var(--border)", strokeWidth: 1.5 },
  }));
  return (
    <ReactFlow
      aria-label="처리 흐름 그래프"
      nodes={nodes}
      edges={edges}
      nodeTypes={NODE_TYPES}
      onNodeClick={(_, node) => onSelect(node.id)}
      fitView
      fitViewOptions={{ padding: 0.05, maxZoom: 1 }}
      minZoom={0.3}
      maxZoom={1.5}
      nodesDraggable={false}
      nodesConnectable={false}
      elementsSelectable={false}
      zoomOnScroll={false}
      preventScrolling={false}
      proOptions={{ hideAttribution: true }}
    >
      <Background gap={16} size={1} color="var(--border)" />
      <ZoomControls />
    </ReactFlow>
  );
}
