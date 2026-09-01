"use client";

import { Database, RotateCw, Trash2 } from "lucide-react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  sourceState,
  sourceStateLabel,
  sourceSummary,
  type JobSource,
  type SourceState,
} from "./job-source";

const TONES: Record<SourceState, "success" | "error" | "running" | "waiting" | "review"> = {
  pending: "waiting",
  scanning: "running",
  done: "success",
  failed: "error",
  cancelled: "review",
};

/** 추가된 Source 목록. 행 선택 시 하단 File 선택이 해당 Source 를 표시. */
export function SourceTable({
  sources,
  activeKey,
  onSelect,
  onRemove,
  onRescan,
}: {
  sources: JobSource[];
  activeKey: string | null;
  onSelect: (key: string) => void;
  onRemove: (key: string) => void;
  onRescan: (key: string) => void;
}) {
  if (sources.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-6 py-12 text-center">
        <Database className="text-muted-foreground/40 size-10" strokeWidth={1.5} />
        <div className="space-y-1">
          <p className="text-sm font-medium">추가된 Source 가 없습니다</p>
          <p className="text-muted-foreground text-sm">
            수집할 원천과 경로를 추가하면 파일을 스캔합니다.
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="overflow-hidden rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>Source 이름</TableHead>
            <TableHead>경로</TableHead>
            <TableHead className="w-28">상태</TableHead>
            <TableHead>요약</TableHead>
            <TableHead className="w-24 text-right">관리</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {sources.map((source) => {
            const state = sourceState(source);
            const active = source.key === activeKey;
            const selectable = state === "done";

            return (
              <TableRow
                key={source.key}
                data-state={active ? "selected" : undefined}
                aria-selected={active}
                className={cn(selectable && "cursor-pointer")}
                onClick={() => selectable && onSelect(source.key)}
              >
                <TableCell className={cn("font-medium", active && "text-primary")}>
                  {source.connection.name}
                </TableCell>
                <TableCell className="text-muted-foreground font-mono text-xs">
                  {source.path || "/"}
                </TableCell>
                <TableCell>
                  <StatusBadge tone={TONES[state]}>{sourceStateLabel(state)}</StatusBadge>
                </TableCell>
                <TableCell className="text-muted-foreground text-sm">
                  {sourceSummary(source, formatBytes)}
                </TableCell>
                <TableCell className="text-right">
                  <div
                    className="flex justify-end gap-1"
                    onClick={(event) => event.stopPropagation()}
                  >
                    {state === "failed" || state === "cancelled" ? (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={`${source.connection.name} 다시 스캔`}
                        onClick={() => onRescan(source.key)}
                      >
                        <RotateCw className="size-4" />
                      </Button>
                    ) : null}
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      className="hover:text-destructive"
                      aria-label={`${source.connection.name} 제거`}
                      disabled={state === "scanning"}
                      onClick={() => onRemove(source.key)}
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </div>
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
