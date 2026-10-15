import { type Edge, MarkerType } from "@xyflow/react";

import type { RunView, StepView } from "../model";
import { type LineageNode, RUN_WIDTH, STEP_WIDTH } from "./lineage-nodes";

/** {@link runGraph} · {@link stepGraph} 의 결과. */
export interface Graph {
  nodes: LineageNode[];
  edges: Edge[];
}

/** run 노드 간격. 노드 사이 화살표가 보일 만큼 띄움. */
const RUN_GAP = 36;
/** step 목록의 시작 높이. run 노드의 배지·카드·소요 시간 아래. */
const STEP_TOP = 170;
const STEP_HEIGHT = 36;
const STEP_GAP = 28;

function stepId(runId: string, key: string): string {
  return `${runId}:step:${key}`;
}

function orderedSteps(steps: StepView[], nested: boolean): StepView[] {
  if (!nested) return steps;
  return steps
    .flatMap((step) => [step, ...orderedSteps(step.children, true)])
    .sort((a, b) => (a.sequence ?? 0) - (b.sequence ?? 0));
}

/**
 * run 노드의 x 좌표.
 *
 * @param index - `runs` 안의 순서
 */
export function runX(index: number): number {
  return index * (RUN_WIDTH + RUN_GAP);
}

/** run 을 가로 한 줄로 잇는 노드·간선. */
export function runGraph(runs: RunView[], selectedRunId: string): Graph {
  const nodes: LineageNode[] = runs.map((run, index) => ({
    id: run.runId,
    type: "run",
    position: { x: runX(index), y: 0 },
    data: { run, selected: run.runId === selectedRunId },
    draggable: false,
    connectable: false,
  }));
  const edges: Edge[] = runs.slice(1).map((run, index) => ({
    id: `${runs[index].runId}->${run.runId}`,
    source: runs[index].runId,
    target: run.runId,
    sourceHandle: "run-next",
    targetHandle: "run-prev",
    type: "smoothstep",
    markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14 },
    style: { stroke: "var(--border)", strokeWidth: 1.5 },
  }));
  return { nodes, edges };
}

/**
 * run 아래로 step 을 세로로 잇는 노드·간선.
 *
 * @param x - run 노드의 x 좌표. step 은 그 가운데에 정렬
 * @param selectedKey - Popover 를 연 step. 그 step 아래쪽 간선을 강조
 * @param onOpenChange - step Popover 열림 변경 콜백
 */
export function stepGraph(
  run: RunView,
  x: number,
  selectedKey: string | null,
  onOpenChange: (key: string, open: boolean) => void,
): Graph {
  const steps = orderedSteps(run.steps, run.nested);
  // const selectedIndex = steps.findIndex((step) => step.key === selectedKey);
  const stepX = x + RUN_WIDTH / 2 - STEP_WIDTH / 2;
  const nodes: LineageNode[] = [];
  const edges: Edge[] = [];
  steps.forEach((step, index) => {
    const id = stepId(run.runId, step.key);
    const source = index === 0 ? run.runId : stepId(run.runId, steps[index - 1].key);
    nodes.push({
      id,
      type: "step",
      position: { x: stepX, y: STEP_TOP + index * (STEP_HEIGHT + STEP_GAP) },
      data: {
        step,
        selected: step.key === selectedKey,
        onOpenChange: (open) => onOpenChange(step.key, open),
      },
      draggable: false,
      connectable: false,
    });
    edges.push({
      id: `${source}->${id}`,
      source,
      target: id,
      sourceHandle: index === 0 ? "run-steps" : "step-next",
      targetHandle: "step-prev",
      type: "smoothstep",
      style: {
        stroke: "var(--border)",
        strokeDasharray: "4 2",
      },
      markerEnd: { type: MarkerType.ArrowClosed, width: 12, height: 12 },
    });
  });
  return { nodes, edges };
}
