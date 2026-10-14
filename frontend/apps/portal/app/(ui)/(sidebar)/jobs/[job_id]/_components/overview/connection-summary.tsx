"use client";
/* eslint-disable @typescript-eslint/no-explicit-any */

import { MoveRight, ChevronRight } from "lucide-react";
import { useState } from "react";

import {
  detailGrid,
  DetailRow,
  groupLabel,
  hostPortOf,
  JsonPopover,
} from "@/components/ardp/connection-detail";
import { CopyButton } from "@/components/ardp/copy-button";
import { DataTable } from "@/components/ardp/data-table";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobConnectionRow } from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import { format, panel } from "./panel";

export function ConnectionSummary({
  job,
  sources,
  pending,
  error,
  onRetry,
  onExpand,
}: {
  job: any;
  sources: JobConnectionRow[];
  pending: boolean;
  error: string | null;
  onRetry: () => void;
  onExpand: () => void;
}) {
  const [open, setOpen] = useState(false);
  const destination = job.destination;
  const config = destination?.config ?? destination ?? {};
  const packaging = {
    include_original: job.packaging?.include_original ?? false,
    compress: job.packaging?.compress ?? true,
    format: job.packaging?.format ?? "tar",
  };
  const type = destination?.connection_type;
  const typeLabel = type === "postgres" ? "PostgreSQL" : type === "ftp" ? "FTP" : (type ?? "—");
  const display = (value: any) => (value == null ? "—" : String(value));
  const toggle = (value: any) => (value == null ? "—" : value ? "사용" : "미사용");
  return (
    <Collapsible
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        if (next) onExpand();
      }}
      asChild
    >
      <section className={panel} aria-label="Source와 Destination">
        <CollapsibleTrigger className="focus-visible:ring-ring flex w-full items-center gap-2 rounded text-left focus-visible:outline-none focus-visible:ring-2">
          <ChevronRight
            aria-hidden="true"
            className={cn("size-4 shrink-0 transition-transform", open && "rotate-90")}
          />
          <h2 className="text-sm font-semibold">Source · Destination</h2>
          <span className="text-muted-foreground ml-auto flex gap-1 text-xs">
            {pending ? "Source 조회 중" : error ? "Source 조회 실패" : `Source ${sources.length}개`}
            <MoveRight size="16" />
            {destination?.connection_nm ?? typeLabel}
          </span>
        </CollapsibleTrigger>
        {error && (
          <ErrorRetry variant="inline" className="mt-3" message={error} onRetry={onRetry} />
        )}
        <CollapsibleContent>
          <div className="mt-4 grid min-w-0 items-start gap-4 border-t pt-4">
            <div className="min-w-0 space-y-2.5">
              <h3 className={groupLabel}>Source</h3>
              {!error && (
                <DataTable
                  rows={sources}
                  rowKey={(source) => source.job_connection_id}
                  columnCount={7}
                  isPending={pending}
                  empty="등록된 원천 없음"
                  className="[&_table]:min-w-[680px] [&_table]:text-xs"
                  head={
                    <>
                      {["이름", "유형", "Host", "상세"].map((label) => (
                        <TableHead key={label}>{label}</TableHead>
                      ))}
                      {["대상", "성공", "실패"].map((label) => (
                        <TableHead key={label} className="text-right">
                          {label}
                        </TableHead>
                      ))}
                    </>
                  }
                  renderRow={(source) => {
                    const hostPort = hostPortOf(source.config);
                    return (
                      <>
                        <TableHead scope="row">{source.connection_nm}</TableHead>
                        <TableCell>{source.connection_type}</TableCell>
                        <TableCell>
                          <span className="group/copy flex items-center gap-1">
                            <span className="min-w-0 break-all">{hostPort || "—"}</span>
                            {hostPort ? <CopyButton value={hostPort} label="Host" /> : null}
                          </span>
                        </TableCell>
                        <TableCell>
                          <JsonPopover
                            label={`${source.connection_nm} 상세 설정`}
                            value={source.config}
                          />
                        </TableCell>
                        <TableCell className="text-right">{format(source.total)}</TableCell>
                        <TableCell className="text-right">{format(source.completed)}</TableCell>
                        <TableCell
                          className={cn("text-right", source.failed > 0 && "text-status-error")}
                        >
                          {format(source.failed)}
                        </TableCell>
                      </>
                    );
                  }}
                />
              )}
            </div>
            <div className="@container/destination min-w-0 border-t pt-4">
              <div className="@min-[640px]/destination:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] grid min-w-0 gap-4">
                <div className="@container/details min-w-0 space-y-2.5">
                  <h3 className={groupLabel}>Destination</h3>
                  <dl
                    className={cn(
                      detailGrid,
                      "@min-[400px]/details:grid-cols-[84px_minmax(0,1fr)_84px_minmax(0,1fr)]",
                    )}
                  >
                    <DetailRow label="이름" value={display(destination?.connection_nm)} />
                    <DetailRow label="유형" value={typeLabel} />
                    <DetailRow label="Port" value={display(config.port)} />
                    <DetailRow
                      label="Host"
                      value={display(config.host)}
                      copyable={config.host != null}
                    />
                    <DetailRow label="사용자 ID" value={display(config.username)} />
                    <DetailRow
                      label={type === "postgres" ? "데이터베이스" : "저장 경로"}
                      value={display(config.database ?? config.base_path ?? config.path)}
                    />
                    <DetailRow
                      label={type === "ftp" ? "Passive 모드" : "SSL"}
                      value={toggle(
                        type === "ftp"
                          ? (config.is_passive ?? destination?.options?.passive)
                          : (config.is_ssl ?? destination?.options?.ssl),
                      )}
                    />
                  </dl>
                </div>
                <div className="@min-[640px]/destination:border-l @min-[640px]/destination:border-t-0 @min-[640px]/destination:pl-4 @min-[640px]/destination:pt-0 min-w-0 space-y-2.5 border-t pt-4">
                  <h4 className={groupLabel}>패키징 설정</h4>
                  <dl className={detailGrid}>
                    <DetailRow
                      label="원본파일"
                      value={packaging.include_original ? "포함" : "미포함"}
                    />
                    <DetailRow
                      label="압축"
                      value={
                        packaging.compress
                          ? `사용${packaging.format ? ` (${packaging.format})` : ""}`
                          : "미사용"
                      }
                    />
                  </dl>
                </div>
              </div>
            </div>
          </div>
        </CollapsibleContent>
      </section>
    </Collapsible>
  );
}
