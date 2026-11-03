import { Maximize, Minus, Plus } from "lucide-react";
import type { ComponentProps, ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { GRAPH_ZOOM_STEP, MAX_GRAPH_ZOOM, MIN_GRAPH_ZOOM } from "@/lib/charts/graph-runtime";

export const GRAPH_SURFACE_CLASS =
  "focus-visible:ring-ring relative min-w-0 overflow-hidden bg-[#fafcff] outline-none focus-visible:ring-2 focus-visible:ring-inset dark:bg-[#0c192c]";

export function GraphBackdrop() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 opacity-40 dark:opacity-15"
      style={{
        backgroundImage: "radial-gradient(#a5b4cc 0.8px, transparent 0.8px)",
        backgroundSize: "24px 24px",
      }}
    />
  );
}

export function GraphControl({
  label,
  children,
  ...props
}: ComponentProps<typeof Button> & { label: string }) {
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <Button type="button" variant="ghost" size="icon-sm" aria-label={label} {...props}>
          {children}
        </Button>
      </TooltipTrigger>
      <TooltipContent side="top">{label}</TooltipContent>
    </Tooltip>
  );
}

/** {@link GraphZoomControls} 의 props. */
interface GraphZoomControlsProps {
  /** 버튼 이름 앞에 붙는 그래프 이름. 예: `관계도` → `관계도 확대` */
  subject: string;
  zoom: number;
  /** 표시할 노드가 없을 때의 전체 비활성 */
  disabled: boolean;
  /** 확대·축소 배율. 확대는 {@link GRAPH_ZOOM_STEP}, 축소는 그 역수 */
  onZoom: (factor: number) => void;
  onFit: () => void;
  /** 미지정 시 `{subject} 화면에 맞추기` */
  fitLabel?: string;
  /** 맞추기 버튼 뒤에 배치할 추가 버튼 */
  children?: ReactNode;
}

/** 그래프 좌하단의 확대·축소·화면 맞추기 버튼 묶음. */
export function GraphZoomControls({
  subject,
  zoom,
  disabled,
  onZoom,
  onFit,
  fitLabel,
  children,
}: GraphZoomControlsProps) {
  return (
    <TooltipProvider>
      <div
        className="absolute bottom-5 left-5 flex items-center gap-1 rounded-full border bg-white/95 p-1.5 shadow-sm backdrop-blur dark:bg-slate-900/95"
        aria-label="관계도 화면 조작"
      >
        <GraphControl
          label={`${subject} 확대`}
          disabled={disabled || zoom >= MAX_GRAPH_ZOOM}
          onClick={() => onZoom(GRAPH_ZOOM_STEP)}
        >
          <Plus className="size-4" />
        </GraphControl>
        <span className="text-muted-foreground w-10 text-center text-[11px] tabular-nums">
          {Math.round(zoom * 100)}%
        </span>
        <GraphControl
          label={`${subject} 축소`}
          disabled={disabled || zoom <= MIN_GRAPH_ZOOM}
          onClick={() => onZoom(1 / GRAPH_ZOOM_STEP)}
        >
          <Minus className="size-4" />
        </GraphControl>
        <span className="bg-border mx-1 h-4 w-px" />
        <GraphControl
          label={fitLabel ?? `${subject} 화면에 맞추기`}
          disabled={disabled}
          onClick={onFit}
        >
          <Maximize className="size-4" />
        </GraphControl>
        {children}
      </div>
    </TooltipProvider>
  );
}
