"use client";

import { Database, RotateCw, Trash2 } from "lucide-react";

import { DataTable } from "@/components/ardp/data-table";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import { HoverCard, HoverCardContent, HoverCardTrigger } from "@/components/ui/hover-card";
import { TableCell, TableHead } from "@/components/ui/table";
import type { Scan } from "@/lib/api/scans";
import { formatBytes } from "@/lib/format";
import { cn } from "@/lib/utils";

import {
  displayPathOf,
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

/** {@link SourceTable} 의 props. */
export interface SourceTableProps {
  sources: JobSource[];
  /** Source 의 현재 스캔. 상태 정본이 서버라 조회 결과를 받아 쓴다. */
  scanOf: (source: JobSource) => Scan | undefined;
  activeKey: string | null;
  onSelect: (key: string) => void;
  onRemove: (key: string) => void;
  onRescan: (key: string) => void;
}

/** 추가된 Source 목록. 행 선택 시 하단 File 선택이 해당 Source 를 표시. */
export function SourceTable({
  sources,
  scanOf,
  activeKey,
  onSelect,
  onRemove,
  onRescan,
}: SourceTableProps) {
  // 아직 하나도 없을 때는 「추가하면 무엇이 되는가」를 안내한다. 표 안의 한 줄로는
  // 다음 조작을 알려 줄 자리가 없어, 이 절만 표 대신 안내 상자를 쓴다.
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
    <DataTable
      rows={sources}
      rowKey={(source) => source.key}
      columnCount={5}
      // 위에서 빈 목록을 먼저 걸러 내므로 이 문구는 표시되지 않는다.
      empty="추가된 Source 가 없습니다."
      rowProps={(source) => {
        const state = sourceState(scanOf(source));
        // 스캔 중에도 진행 상황 확인 목적으로 선택 허용. pending 은 scan 부재로 제외.
        const selectable = state !== "pending";
        return {
          selected: source.key === activeKey,
          className: cn(selectable && "cursor-pointer"),
          onClick: () => selectable && onSelect(source.key),
        };
      }}
      head={
        <>
          {/* 잔여 폭을 셋이 분할. 비율 미지정 시 열 폭이 데이터에 따라 변동. */}
          <TableHead className="w-[28%]">Source 이름</TableHead>
          <TableHead className="w-[40%]">경로</TableHead>
          <TableHead className="w-28">상태</TableHead>
          <TableHead className="w-[32%]">요약</TableHead>
          <TableHead className="w-24 text-right">관리</TableHead>
        </>
      }
      renderRow={(source) => {
        const scan = scanOf(source);
        const state = sourceState(scan);
        const active = source.key === activeKey;

        return (
          <>
            {/* max-w-0 부재 시 셀이 내용만큼 확장되어 truncate 미적용. */}
            <TableCell className={cn("max-w-0 font-medium", active && "text-primary")}>
              <span className="block truncate" title={source.connection.name}>
                {source.connection.name}
              </span>
            </TableCell>
            <TableCell className="max-w-0">
              {/* Tooltip 미사용. 포인터를 안으로 옮기면 닫혀 드래그 선택과 복사 불가. */}
              <HoverCard openDelay={200} closeDelay={120}>
                <HoverCardTrigger asChild>
                  {/* span 은 기본적으로 포커스 불가. 키보드로 펼치려면 tabIndex 필요. */}
                  <span
                    tabIndex={0}
                    className="text-muted-foreground focus-visible:ring-ring/50 block cursor-default truncate rounded-sm font-mono text-xs focus-visible:outline-none focus-visible:ring-[3px]"
                    onClick={(event) => event.stopPropagation()}
                  >
                    {displayPathOf(source)}
                  </span>
                </HoverCardTrigger>
                <HoverCardContent className="w-auto max-w-[28rem] p-3">
                  <p className="select-text break-all font-mono text-xs">{displayPathOf(source)}</p>
                </HoverCardContent>
              </HoverCard>
            </TableCell>
            <TableCell>
              <StatusBadge tone={TONES[state]}>{sourceStateLabel(state)}</StatusBadge>
            </TableCell>
            <TableCell className="text-muted-foreground text-sm">
              {sourceSummary(scan, formatBytes)}
            </TableCell>
            <TableCell className="text-right">
              <div className="flex justify-end" onClick={(event) => event.stopPropagation()}>
                {/* queued·running 상태의 재실행 요청은 409 응답. 해당 상태에서만 숨김. */}
                {state !== "scanning" && state !== "pending" ? (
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
          </>
        );
      }}
    />
  );
}
