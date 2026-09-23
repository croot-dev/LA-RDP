"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import { useQuery } from "@tanstack/react-query";
import { Check } from "lucide-react";

import { ErrorRetry } from "@/components/ardp/error-retry";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { stagePipelineQueryOptions } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { JobLogDialog } from "../job-logs";
import { pipelineStatusRows, stageIdOf, statusColor } from "./pipeline-data";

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

  const pipeline = useQuery(stagePipelineQueryOptions(Number(jobId), stageIdOf(step.id)));

  const counts = pipeline.data?.counts;
  const statusRows = counts ? pipelineStatusRows(counts) : [];
  // 비율의 분모는 그 단계의 대상 건수다. run 이 없으면 `total` 이 null 이라 0 으로 둔다.
  const input = counts?.total ?? 0;

  return (
    <Card>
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

          <section className="mt-3">
            <h3 className="font-semibold">{step.label} Pipeline 상태</h3>
            <div className="mt-4 space-y-3">
              {pipeline.isPending ? (
                Array.from({ length: 6 }, (_, index) => (
                  <Skeleton key={index} className="h-5 w-full" />
                ))
              ) : pipeline.isError ? (
                <ErrorRetry
                  message="진행 정보를 불러오지 못했습니다."
                  onRetry={() => void pipeline.refetch()}
                />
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
      </CardContent>
    </Card>
  );
}
