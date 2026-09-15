"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";
import dynamic from "next/dynamic";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { jobConnectionsQueryOptions, stagePipelineQueryOptions } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { JobLogDialog } from "../job-logs";
import { collectSankeyData, pipelineStatusRows, stageIdOf, statusColor } from "./pipeline-data";

const JobSankeyChart = dynamic(
  () => import("./sankey-chart").then((module) => module.JobSankeyChart),
  {
    ssr: false,
    loading: () => <div className="h-72" aria-label="차트 로딩 중" />,
  },
);

export function JobStepOverview({
  steps,
  jobId,
  selectedId,
  onSelect,
}: {
  steps: any[];
  jobId: string;
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  const selectedIndex = Math.max(
    steps.findIndex((step) => step.id === selectedId),
    0,
  );
  const step = steps[selectedIndex];

  // 상태 목록과 sankey 의 결과는 pipeline 이, sankey 의 원천 칸만 connections 가 낸다.
  const pipeline = useQuery(stagePipelineQueryOptions(Number(jobId), stageIdOf(step.id)));
  const connectionsQuery = useQuery(jobConnectionsQueryOptions(Number(jobId)));

  const counts = pipeline.data?.counts;
  const statusRows = counts ? pipelineStatusRows(counts) : [];
  // 비율의 분모는 그 단계의 대상 건수다. run 이 없으면 `total` 이 null 이라 0 으로 둔다.
  const input = counts?.total ?? 0;

  // 수집만 원천별 흐름을 그린다. 나머지 단계는 원천 개념이 아직 없다.
  const rows = connectionsQuery.data?.items ?? [];
  const sankey = step.id === "collect" ? collectSankeyData(rows, counts) : { nodes: [], links: [] };
  const sankeyPending = step.id === "collect" && (connectionsQuery.isPending || pipeline.isPending);

  return (
    <Card className="">
      <CardContent className="space-y-7 px-6">
        <section aria-label="STEP 선택">
          <p className="mb-5 text-sm font-semibold">STEP 선택</p>
          <div className="grid grid-cols-5">
            {steps.map((item, index) => {
              const selected = item.id === selectedId;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => onSelect(item.id)}
                  className="group relative flex min-w-0 flex-col items-center gap-2"
                >
                  {index > 0 ? (
                    <span className="bg-status-success-solid absolute right-1/2 top-4 h-px w-full" />
                  ) : null}
                  <span
                    className={cn(
                      "bg-background relative z-10 flex size-8 items-center justify-center rounded-full border-2",
                      selected
                        ? "border-primary bg-primary text-primary-foreground ring-primary/10 ring-4"
                        : "border-status-success text-status-success",
                    )}
                  >
                    <Check className="size-4" />
                  </span>
                  <span className={cn("text-sm font-semibold", selected && "text-primary")}>
                    {item.label}
                  </span>
                </button>
              );
            })}
          </div>
        </section>

        <div className="border-t pt-6">
          <div className="flex items-center justify-between gap-4">
            <div className="flex min-w-0 items-center gap-2">
              <h2 className="text-lg font-semibold">{step.label}</h2>
              <Badge className="bg-status-success-subtle text-status-success hover:bg-status-success-subtle">
                {step.status}
              </Badge>
            </div>
            <JobLogDialog key={step.id} jobId={jobId} stepLabel={step.label} />
          </div>

          <div className="mt-3 lg:grid lg:grid-cols-[minmax(0,1fr)_240px] lg:divide-x">
            <section className="pb-5 lg:pb-0">
              {sankeyPending ? (
                <Skeleton className="h-72 w-full" />
              ) : (
                <JobSankeyChart data={sankey} total={input} />
              )}
            </section>

            <section className="border-t pt-5 lg:border-t-0 lg:pl-5 lg:pt-0">
              <h3 className="font-semibold">{step.label} Pipeline 상태</h3>
              <div className="mt-4 space-y-3">
                {pipeline.isPending ? (
                  Array.from({ length: 6 }, (_, index) => (
                    <Skeleton key={index} className="h-5 w-full" />
                  ))
                ) : pipeline.isError ? (
                  <p className="text-status-error py-8 text-center text-sm">
                    진행 정보를 불러오지 못했습니다.
                  </p>
                ) : (
                  statusRows.map((node) => (
                    <div key={node.id} className="flex items-center justify-between gap-4 text-sm">
                      <span className="flex min-w-0 items-center gap-2">
                        <i
                          className="size-2 rounded-full"
                          style={{ background: statusColor(node.id) }}
                        />
                        {node.label}
                      </span>
                      <strong className="tabular-nums">
                        {node.value.toLocaleString()}{" "}
                        <span className="text-muted-foreground text-xs font-normal">
                          {input ? ((node.value / input) * 100).toFixed(1) : 0}%
                        </span>
                      </strong>
                    </div>
                  ))
                )}
              </div>
            </section>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
