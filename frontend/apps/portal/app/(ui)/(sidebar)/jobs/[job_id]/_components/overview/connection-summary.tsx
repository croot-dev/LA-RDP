"use client";

import {
  detailGrid,
  DetailRow,
  hostPortOf,
  JsonPopover,
} from "@/components/ardp/connection-detail";
import { CopyButton } from "@/components/ardp/copy-button";
import { DataTable } from "@/components/ardp/data-table";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { TableCell, TableHead } from "@/components/ui/table";
import type { JobConnectionRow, JobOverview } from "@/lib/api/jobs";
import { format } from "./panel";

/** 선택한 Source 목록을 전체 폭의 공유 상세 영역에 놓는다. */
export function SourceDetails({
  sources,
  pending,
  error,
  onRetry,
}: {
  sources: JobConnectionRow[];
  pending: boolean;
  error: string | null;
  onRetry: () => void;
}) {
  if (error) return <ErrorRetry variant="inline" message={error} onRetry={onRetry} />;
  return (
    <DataTable
      rows={sources}
      rowKey={(source) => source.job_connection_id}
      columnCount={5}
      isPending={pending}
      empty="등록된 Source가 없습니다."
      flush
      className="bg-white [&_table]:min-w-[620px] [&_table]:text-xs [&_td]:py-2 [&_th]:py-2"
      head={
        <>
          {["이름", "유형", "Host"].map((label) => (
            <TableHead key={label}>{label}</TableHead>
          ))}
          <TableHead className="text-right">대상 파일</TableHead>
          <TableHead>상세</TableHead>
        </>
      }
      renderRow={(source) => {
        const host = hostPortOf(source.config);
        return (
          <>
            <TableHead scope="row">{source.connection_nm}</TableHead>
            <TableCell>{source.connection_type}</TableCell>
            <TableCell>
              <span className="group/copy flex items-center gap-1">
                <span className="min-w-0 break-all">{host || "—"}</span>
                {host && <CopyButton value={host} label="Host" />}
              </span>
            </TableCell>
            <TableCell className="text-right tabular-nums">{format(source.total)}개</TableCell>
            <TableCell>
              <JsonPopover
                label={source.connection_nm + " 상세 설정"}
                value={source.config}
                trigger="설정 보기"
              />
            </TableCell>
          </>
        );
      }}
    />
  );
}

export function DestinationDetails({ destination }: { destination: JobOverview["destination"] }) {
  if (!destination)
    return <p className="text-muted-foreground text-sm">지정된 Destination이 없습니다.</p>;
  const config = destination.config;
  const type = destination.connection_type;
  const display = (value: unknown) => (value == null ? "—" : String(value));
  const enabled = type === "ftp" ? config.is_passive : config.is_ssl;
  return (
    <dl className={detailGrid}>
      <DetailRow label="이름" value={destination.connection_nm} />
      <DetailRow label="유형" value={type === "postgres" ? "PostgreSQL" : type.toUpperCase()} />
      <DetailRow label="Host" value={hostPortOf(config) || "—"} copyable={Boolean(config.host)} />
      <DetailRow label="사용자 ID" value={display(config.username)} />
      <DetailRow
        label={type === "postgres" ? "데이터베이스" : "저장 경로"}
        value={display(config.database ?? config.base_path ?? config.path)}
      />
      <DetailRow
        label={type === "ftp" ? "Passive 모드" : "SSL"}
        value={typeof enabled === "boolean" ? (enabled ? "사용" : "미사용") : "—"}
      />
    </dl>
  );
}
