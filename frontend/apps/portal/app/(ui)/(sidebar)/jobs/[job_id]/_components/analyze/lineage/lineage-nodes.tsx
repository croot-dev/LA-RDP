"use client";

import { Handle, type Node, type NodeProps, Position } from "@xyflow/react";
import { FileText, Sparkles } from "lucide-react";

import { JsonBlock } from "@/components/ardp/connection-detail";
import { Badge } from "@/components/ui/badge";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import dayjs from "@/lib/dayjs";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { RunView, StepView } from "../model";

export type RunNode = Node<{ run: RunView; selected: boolean }, "run">;
export type StepNode = Node<
  { step: StepView; selected: boolean; onOpenChange: (open: boolean) => void },
  "step"
>;
export type LineageNode = RunNode | StepNode;

/** 노드 카드 폭. 배치 계산의 가운데 정렬 기준과 동일해야 함. */
export const RUN_WIDTH = 120;
export const STEP_WIDTH = 184;

/** 연결선 위치만 잡는 보이지 않는 핸들. */
const RUN_HANDLE_CLASS = "!size-1.5 !min-h-0 !min-w-0 !border-0 !bg-transparent";
const STEP_HANDLE_CLASS = "!size-1 !border-0";

/** 소요 시간 문구. 시각이 없거나 잘못되었거나 끝이 시작보다 앞서면 `null`. */
function duration(start: string | null, end: string | null): string | null {
  if (!start || !end) return null;
  const seconds = dayjs(end).diff(start, "second", true);
  return Number.isFinite(seconds) && seconds >= 0 ? formatDuration(seconds) : null;
}

/** 소요 시간 표시. run 과 step 공통. 유효한 소요 시간이 없으면 미렌더링. */
function DurationPill({
  start,
  end,
  className,
}: {
  start: string | null;
  end: string | null;
  className?: string;
}) {
  const text = duration(start, end);
  if (!text) return null;
  return (
    <span
      className={cn(
        "bg-background text-muted-foreground whitespace-nowrap rounded-md border px-2 py-0.5 text-[11px] tabular-nums",
        className,
      )}
    >
      {text}
    </span>
  );
}

/** 전체 화면 중 Popover 를 띄울 컨테이너. body 에 띄우면 전체 화면 요소 밖이라 미표시. */
function fullscreenContainer(): HTMLElement | undefined {
  if (typeof document === "undefined") return undefined;
  return document.fullscreenElement instanceof HTMLElement ? document.fullscreenElement : undefined;
}

function RunNodeCard({ data }: NodeProps<RunNode>) {
  const { run, selected } = data;
  return (
    <div className="relative flex flex-col items-center gap-2" style={{ width: RUN_WIDTH }}>
      <Badge variant="secondary" className="max-w-full truncate text-[11px]">
        {run.label}
        {run.detail}
      </Badge>
      <div
        className={cn(
          "bg-card shadow-xs relative w-full cursor-pointer rounded-lg border px-3 py-3 text-center transition-colors",
          selected ? "border-primary ring-primary bg-primary/5 ring-1" : "hover:border-primary/50",
        )}
      >
        <Handle
          type="target"
          id="run-prev"
          position={Position.Left}
          isConnectable={false}
          className={RUN_HANDLE_CLASS}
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
          id="run-next"
          position={Position.Right}
          isConnectable={false}
          className={RUN_HANDLE_CLASS}
        />
      </div>
      <DurationPill start={run.requestedAt} end={run.completedAt} />
      <Handle
        type="source"
        id="run-steps"
        position={Position.Bottom}
        isConnectable={false}
        className={RUN_HANDLE_CLASS}
      />
    </div>
  );
}

function StepNodeCard({ data }: NodeProps<StepNode>) {
  const { step, selected, onOpenChange } = data;
  return (
    <div className="relative" style={{ width: STEP_WIDTH }}>
      <Handle
        type="target"
        id="step-prev"
        position={Position.Top}
        isConnectable={false}
        className={STEP_HANDLE_CLASS}
      />
      {step.models.length ? (
        // 모델 아이콘은 카드 왼쪽, 소요 시간은 오른쪽 밖에 띄워 카드 높이와 무관
        <Tooltip>
          <TooltipTrigger asChild>
            <span
              role="img"
              tabIndex={0}
              aria-label={`사용 모델: ${step.models.join(", ")}`}
              className="bg-card text-primary absolute right-full top-1/2 mr-2 flex size-6 -translate-y-1/2 items-center justify-center rounded-full border"
            >
              <Sparkles aria-hidden="true" className="size-3.5" />
            </span>
          </TooltipTrigger>
          <TooltipContent side="left">
            {step.models.map((model) => (
              <p key={model}>{model}</p>
            ))}
          </TooltipContent>
        </Tooltip>
      ) : null}
      <Popover open={selected} onOpenChange={onOpenChange}>
        <PopoverTrigger asChild>
          <button
            type="button"
            className={cn(
              "bg-card shadow-xs flex w-full cursor-pointer flex-col items-center gap-1 rounded-md border px-3 py-2 text-center text-xs",
              selected ? "border-primary ring-primary/30 ring-2" : "hover:border-primary/50",
            )}
          >
            <span className="line-clamp-2 break-all font-medium" title={step.name}>
              {step.name}
            </span>
          </button>
        </PopoverTrigger>
        <PopoverContent
          side="right"
          align="start"
          container={fullscreenContainer()}
          className="w-96 p-2"
        >
          <JsonBlock label={`${step.name} step JSON`} value={step.raw} className="max-h-96" />
        </PopoverContent>
      </Popover>
      <DurationPill
        start={step.startedAt}
        end={step.endedAt}
        className="absolute left-full top-1/2 ml-2 -translate-y-1/2"
      />
      <Handle
        type="source"
        id="step-next"
        position={Position.Bottom}
        isConnectable={false}
        className={STEP_HANDLE_CLASS}
      />
    </div>
  );
}

/** ReactFlow `nodeTypes`. 모듈 상수여야 렌더마다 노드 타입 재생성 방지. */
export const NODE_TYPES = { run: RunNodeCard, step: StepNodeCard };
