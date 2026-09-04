"use client";

/* eslint-disable @typescript-eslint/no-explicit-any */

import { Check } from "lucide-react";
import dynamic from "next/dynamic";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { ECHARTS_THEME } from "@/lib/charts/theme";
import { cn } from "@/lib/utils";

const JobSankeyChart = dynamic(
  () => import("./job-sankey-chart").then((module) => module.JobSankeyChart),
  {
    ssr: false,
    loading: () => <div className="h-72" aria-label="차트 로딩 중" />,
  },
);

function summaryColor(id: string) {
  const colors = ECHARTS_THEME.sankey;
  if (id === "input" || id === "REGISTERED") return colors.input;
  if (id === "REQUESTED") return colors.source;
  if (id === "RUNNING") return colors.scan;
  if (id === "success" || id === "COMPLETED") return colors.success;
  if (id === "failed" || id === "FAILED") return colors.failed;
  if (id === "review") return colors.review;
  return colors.excluded;
}

export function JobStepOverview({
  steps,
  connections,
  selectedId,
  onSelect,
}: {
  steps: any[];
  connections: any[];
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  const selectedIndex = Math.max(
    steps.findIndex((step) => step.id === selectedId),
    0,
  );
  const step = steps[selectedIndex];
  const pipelineStatuses = step.pipelineStatuses ?? [];
  const input = step.total ?? 0;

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
                    <span className="bg-status-success absolute right-1/2 top-4 h-px w-full" />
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
          <div className="flex items-center gap-2">
            <h2 className="text-lg font-semibold">{step.label}</h2>
            <Badge className="bg-status-success-subtle text-status-success hover:bg-status-success-subtle">
              {step.status}
            </Badge>
          </div>

          <div className="mt-3 lg:grid lg:grid-cols-[minmax(0,1fr)_240px] lg:divide-x">
            <section className="pb-5 lg:pb-0">
              <JobSankeyChart step={step} connections={connections} />
            </section>

            <section className="border-t pt-5 lg:border-t-0 lg:pl-5 lg:pt-0">
              <h3 className="font-semibold">{step.label} Pipeline 상태</h3>
              <div className="mt-4 space-y-3">
                {pipelineStatuses.map((node: any) => (
                  <div key={node.id} className="flex items-center justify-between gap-4 text-sm">
                    <span className="flex min-w-0 items-center gap-2">
                      <i
                        className="size-2 rounded-full"
                        style={{ background: summaryColor(node.id) }}
                      />
                      {node.label}
                    </span>
                    <strong>
                      {node.value.toLocaleString()}{" "}
                      <span className="text-muted-foreground text-xs font-normal">
                        {input ? ((node.value / input) * 100).toFixed(1) : 0}%
                      </span>
                    </strong>
                  </div>
                ))}
                {!pipelineStatuses.length ? (
                  <p className="text-muted-foreground py-8 text-center text-sm">
                    요약 데이터가 없습니다.
                  </p>
                ) : null}
              </div>
            </section>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}
