"use client";

import "@xyflow/react/dist/base.css";

import { Background, type FitViewOptions, Panel, ReactFlow, useReactFlow } from "@xyflow/react";
import { Minus, Plus, Scan } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";

import type { RunView } from "../model";
import { runGraph, runX, stepGraph } from "./lineage-layout";
import { NODE_TYPES } from "./lineage-nodes";

function ZoomControls({ fitOptions }: { fitOptions: FitViewOptions }) {
  const flow = useReactFlow();
  return (
    <Panel position="bottom-right" className="flex gap-1">
      <Button
        type="button"
        variant="outline"
        size="sm"
        onClick={() => void flow.fitView({ ...fitOptions, duration: 200 })}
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
 * run은 `sequence_no` 순서로 가로 배치하고 선택한 run의 step을 세로로 연결한다.
 * run 사이의 선은 처리 순서 안내이며 실제 부모·자식 간선을 뜻하지 않는다.
 * step 사이의 선은 기록된 `sequence` 순서를 표시한다.
 * 휠 확대는 끔. 페이지 스크롤을 가로채지 않게 하고 확대는 버튼으로만.
 */
export function LineageCanvas({ runs, selectedRunId, onSelect }: LineageCanvasProps) {
  const [stepSelection, setStepSelection] = useState<{ runId: string; key: string } | null>(null);
  const selectedStepKey = stepSelection?.runId === selectedRunId ? stepSelection.key : null;

  const handleStepOpenChange = (key: string, open: boolean) =>
    setStepSelection((current) => {
      if (open) return { runId: selectedRunId, key };
      return current?.runId === selectedRunId && current.key === key ? null : current;
    });

  const { nodes, edges } = runGraph(runs, selectedRunId);
  const selectedIndex = runs.findIndex((run) => run.runId === selectedRunId);
  const selectedRun = runs[selectedIndex];
  if (selectedRun?.steps.length) {
    const steps = stepGraph(
      selectedRun,
      runX(selectedIndex),
      selectedStepKey,
      handleStepOpenChange,
    );
    nodes.push(...steps.nodes);
    edges.push(...steps.edges);
  }

  // step 이 길어도 run 줄 전체가 보이도록 run 노드만 기준으로 맞춤
  const fitOptions: FitViewOptions = {
    nodes: runs.map((run) => ({ id: run.runId })),
    padding: 0.05,
    maxZoom: 1,
  };

  return (
    <ReactFlow
      key={selectedRunId}
      aria-label="처리 흐름 그래프"
      nodes={nodes}
      edges={edges}
      nodeTypes={NODE_TYPES}
      onNodeClick={(_, node) => {
        if (node.type === "run") onSelect(node.id);
      }}
      onPaneClick={() => setStepSelection(null)}
      fitView
      fitViewOptions={fitOptions}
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
      <ZoomControls fitOptions={fitOptions} />
    </ReactFlow>
  );
}
