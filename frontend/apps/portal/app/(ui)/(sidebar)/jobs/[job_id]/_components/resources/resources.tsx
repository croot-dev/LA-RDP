"use client";

import { useQuery } from "@tanstack/react-query";
import { CheckCircle2, TriangleAlert } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { connectionUriOf } from "@/lib/connection-uri";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { jobConnectionsQueryOptions } from "@/lib/queries/jobs";

import { JobStepOutputs } from "./outputs-table";
import {
  ExtractResources,
  PackageResources,
  RelationResources,
  SemanticResources,
} from "./resource-cards";

/** 수집 단계의 원천별 결과. 등록 시 고른 Connection 마다 대상·수집·실패 건수. */
function CollectResources({ jobId }: { jobId: string }) {
  const labelOfType = useConnectionTypeLabel();
  const query = useQuery(jobConnectionsQueryOptions(Number(jobId)));
  const rows = query.data?.items ?? [];
  // 원천 하나가 여러 건을 담으므로 Source 수는 건수의 합이다.
  const sources = rows.reduce((sum, row) => sum + row.total, 0);
  const failures = rows
    .filter((row) => row.failed > 0)
    .map((row) => `${row.connection_nm} ${row.failed.toLocaleString()}건`)
    .join(" · ");

  return (
    <Card className="h-full min-h-0">
      <CardHeader>
        <CardTitle>Connections</CardTitle>
      </CardHeader>
      <CardContent className="flex min-h-0 flex-1 flex-col gap-3">
        {/* 산출물 카드와 같은 자리에 둔다 — 두 카드가 나란히 서므로 건수가 서로 다른
            높이에 있으면 눈이 한 번 더 움직인다. */}
        {query.data ? (
          <p className="text-muted-foreground text-sm">
            <span className="text-foreground font-semibold tabular-nums">{rows.length}</span>개 원천
            ·{" "}
            <span className="text-foreground font-semibold tabular-nums">
              {sources.toLocaleString()}
            </span>
            건 대상
          </p>
        ) : null}
        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto pr-1">
          {query.isPending ? (
            <>
              <Skeleton className="h-16 w-full rounded-lg" />
              <Skeleton className="h-16 w-full rounded-lg" />
            </>
          ) : query.isError ? (
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border p-4">
              <p className="text-status-error text-sm">원천 정보를 불러오지 못했습니다.</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void query.refetch()}
              >
                다시 시도
              </Button>
            </div>
          ) : rows.length === 0 ? (
            <p className="text-muted-foreground rounded-lg border p-4 text-sm">
              등록된 원천이 없습니다.
            </p>
          ) : (
            rows.map((row) => {
              const target = connectionUriOf(row, { withScheme: true });

              return (
                <div
                  key={row.job_connection_id}
                  className="grid gap-2 rounded-lg border px-3 py-2.5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      {row.failed > 0 ? (
                        <TriangleAlert className="text-status-error size-4 shrink-0" />
                      ) : (
                        <CheckCircle2 className="text-status-success size-4 shrink-0" />
                      )}
                      <strong className="truncate text-sm">{row.connection_nm}</strong>
                      <Badge variant="outline" className="shrink-0">
                        {labelOfType(row.connection_type)}
                      </Badge>
                    </div>
                    {target ? (
                      <p
                        className="text-muted-foreground mt-0.5 truncate pl-6 text-xs"
                        title={target}
                      >
                        {target}
                      </p>
                    ) : null}
                  </div>
                  <div className="flex gap-4 text-right text-xs tabular-nums">
                    <span>
                      <b className="block text-sm">{row.total.toLocaleString()}</b>대상
                    </span>
                    <span className="text-status-success">
                      <b className="block text-sm">{row.completed.toLocaleString()}</b>수집
                    </span>
                    <span className={row.failed ? "text-status-error" : "text-muted-foreground"}>
                      <b className="block text-sm">{row.failed.toLocaleString()}</b>실패
                    </span>
                  </div>
                </div>
              );
            })
          )}
        </div>
        {failures ? (
          <div
            role="status"
            className="bg-status-error-subtle text-status-error flex min-w-0 max-w-full items-center gap-2 rounded-md px-3 py-2.5 text-xs"
          >
            <TriangleAlert className="size-4 shrink-0" />
            <p className="min-w-0 overflow-x-auto whitespace-nowrap leading-5">
              <span className="font-medium">일부 파일 수집 실패</span>
              <span> · {failures}</span>
            </p>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

function StepSpecificResources({ stepId, jobId }: { stepId: string; jobId: string }) {
  switch (stepId) {
    case "collect":
      return <CollectResources jobId={jobId} />;
    case "extract":
      return <ExtractResources />;
    case "semantic":
      return <SemanticResources />;
    case "relation":
      return <RelationResources />;
    case "package":
      return <PackageResources />;
    default:
      return null;
  }
}

export function JobResources({ jobId, stepId }: { jobId: string; stepId: string }) {
  // 두 칸이 남는 폭을 똑같이 나눈다. `minmax(0,1fr)` 은 안의 긴 값이 칸을 밀어내지 않게 한다.
  return (
    <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <StepSpecificResources stepId={stepId} jobId={jobId} />
      <JobStepOutputs key={stepId} jobId={jobId} stepId={stepId} />
    </div>
  );
}
