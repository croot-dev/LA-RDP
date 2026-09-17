"use client";

import { ChevronRight } from "lucide-react";
import { useState } from "react";

import { DataTable } from "@/components/ardp/data-table";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import { TableCell, TableHead } from "@/components/ui/table";
import { cn } from "@/lib/utils";

import { CopyCell, detailGrid, DetailRow, groupLabel, JsonCell } from "./detail-row";
import { format, panel } from "./panel";
import {
  destination,
  packagingOptions,
  registration,
  sourceConfig,
  type SourceCounts,
} from "./processing-data";

/** {@link ConnectionSummary} 의 props. */
export interface ConnectionSummaryProps {
  /** 원천별 수집 결과. `scanId` 로 찾는다 */
  counts: Record<number, SourceCounts>;
}

/**
 * Source와 Destination의 접속 정보.
 *
 * @remarks
 * 등록 시점에 고정되는 값이라 실행 중에는 거의 보지 않는다. 기본으로 접어 두고 닫힌
 * 줄에 요약(원천 수·수집 실패·목적지 유형)을 실어, 펴지 않아도 이상을 알아챌 수 있게 한다.
 */
export function ConnectionSummary({ counts }: ConnectionSummaryProps) {
  const [open, setOpen] = useState(false);
  const failedTotal = registration.sources.reduce(
    (sum, source) => sum + (counts[source.scanId]?.failed ?? 0),
    0,
  );
  const destinationType = destination.connection_type === "postgres" ? "PostgreSQL" : "FTP";

  return (
    <Collapsible open={open} onOpenChange={setOpen} asChild>
      <section className={panel} aria-label="Source와 Destination">
        <CollapsibleTrigger className="focus-visible:ring-ring flex w-full items-center gap-2 rounded text-left focus-visible:outline-none focus-visible:ring-2">
          <ChevronRight
            aria-hidden="true"
            className={cn("size-4 shrink-0 transition-transform", open && "rotate-90")}
          />
          <h2 className="text-sm font-semibold">Source · Destination</h2>
          {/* 닫힌 채로도 이상을 알아채야 하므로 요약은 접힘과 무관하게 항상 보인다. */}
          <span className="text-muted-foreground ml-auto text-xs">
            원천 {registration.sources.length}개{` · → ${destinationType}`}
          </span>
        </CollapsibleTrigger>
        {/*
          레이아웃은 «안쪽» 래퍼가 진다. CollapsibleContent 는 Radix 가 높이를 재는
          자리라 여기에 grid·여백을 얹으면 닫힌 상태에서도 테두리와 빈칸이 남는다.
        */}
        <CollapsibleContent>
          {/*
            Source 표는 7열이라 좁은 칸에서 늘 가로 스크롤이 생긴다. 2열로 가르는 것은
            Destination 을 나란히 둘 만큼 넓을 때(2xl)뿐이고, 그 아래는 위아래로 쌓는다.
          */}
          <div className="mt-4 grid items-start gap-4 border-t pt-4 2xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] 2xl:gap-0">
            <div className="min-w-0 space-y-2.5 2xl:pr-4">
              <h3 className={groupLabel}>Source</h3>
              {/* 원천은 최대 5개의 동질 레코드 — 라벨을 원천마다 되풀이하지 않도록 표로 둔다. */}
              <DataTable
                rows={registration.sources}
                rowKey={(source) => source.scanId}
                columnCount={7}
                className="[&_table]:min-w-[680px] [&_table]:text-xs"
                head={
                  <>
                    <TableHead scope="col">이름</TableHead>
                    <TableHead scope="col">유형</TableHead>
                    <TableHead scope="col">Host</TableHead>
                    <TableHead scope="col">상세</TableHead>
                    {["대상", "성공", "실패"].map((label) => (
                      <TableHead key={label} scope="col" className="text-right">
                        {label}
                      </TableHead>
                    ))}
                  </>
                }
                renderRow={(source) => {
                  const count = counts[source.scanId];
                  return (
                    <>
                      <TableHead scope="row" className="font-medium">
                        {source.name}
                      </TableHead>
                      <TableCell className="text-muted-foreground">
                        {source.connectionType === "ftp" ? "FTP" : "PostgreSQL"}
                      </TableCell>
                      <CopyCell label="Host" value={`${source.host}:${source.port}`} />
                      <JsonCell label={`${source.name} 상세 설정`} value={sourceConfig(source)} />
                      <TableCell className="text-muted-foreground text-right tabular-nums">
                        {format(count.total)}
                      </TableCell>
                      <TableCell className="text-right font-semibold tabular-nums">
                        {format(count.completed)}
                      </TableCell>
                      <TableCell
                        className={cn(
                          "text-right tabular-nums",
                          count.failed > 0
                            ? "text-status-error font-semibold"
                            : "text-muted-foreground",
                        )}
                      >
                        {format(count.failed)}
                      </TableCell>
                    </>
                  );
                }}
              />
            </div>
            {/* 좁을 땐 위쪽 선, 나란히 설 땐 왼쪽 선 — 단계별 처리 현황과 같은 방식. */}
            <div className="min-w-0 space-y-2.5 border-t pt-4 2xl:border-l 2xl:border-t-0 2xl:pl-4 2xl:pt-0">
              <div className="flex items-baseline justify-between gap-2">
                <h3 className={groupLabel}>Destination</h3>
                <span className="text-muted-foreground text-xs">{destinationType}</span>
              </div>
              <dl className={detailGrid}>
                {[
                  ["Host", `${destination.host}:${destination.port}`, true],
                  [
                    destination.connection_type === "postgres" ? "데이터베이스" : "저장 경로",
                    destination.path,
                    true,
                  ],
                  ["사용자 ID", destination.username, true],
                  [
                    destination.connection_type === "postgres" ? "SSL" : "Passive 모드",
                    (
                      destination.connection_type === "postgres"
                        ? destination.ssl
                        : destination.passive
                    )
                      ? "사용"
                      : "미사용",
                    false,
                  ],
                ].map(([label, value, copyable]) => (
                  <DetailRow
                    key={label as string}
                    label={label as string}
                    value={value as string}
                    copyable={copyable as boolean}
                  />
                ))}
              </dl>
              <div className="space-y-2.5 border-t pt-2.5">
                <h4 className={groupLabel}>패키징</h4>
                <dl className={detailGrid}>
                  <DetailRow
                    label="원본파일"
                    value={packagingOptions.includeOriginal ? "포함" : "미포함"}
                  />
                  <DetailRow
                    label="압축"
                    value={
                      packagingOptions.compress ? `사용 (${packagingOptions.format})` : "미사용"
                    }
                  />
                </dl>
              </div>
            </div>
          </div>
        </CollapsibleContent>
      </section>
    </Collapsible>
  );
}
