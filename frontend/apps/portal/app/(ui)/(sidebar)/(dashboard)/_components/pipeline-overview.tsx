import { ArrowRight } from "lucide-react";
import Link from "next/link";

import { StatusBadge, type StatusBadgeProps } from "@/components/ardp/status-badge";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { cn } from "@/lib/utils";

import { formatCount } from "../_lib/format";

type Tone = NonNullable<StatusBadgeProps["tone"]>;

/** 대기가 가장 많이 쌓인 단계. */
export interface PipelineBottleneck {
  stage: string;
  waiting: number;
}

/** 단계 하나의 처리 현황. */
export interface PipelineStage {
  label: string;
  tone: Tone;
  /** 상태 배지 문구. 예: `완료`, `실패 1`, `처리 4135` */
  badge: string;
  done: number;
  total: number;
  waiting: number;
}

/** 최근 Job 하나의 Pipeline 현황. */
export interface PipelineSnapshot {
  job: { id: number; title: string; tone: Tone; statusLabel: string };
  bottleneck: PipelineBottleneck | null;
  stages: readonly PipelineStage[];
}

/** {@link PipelineOverview} 의 props. */
export interface PipelineOverviewProps {
  /** Job 이 하나도 없으면 `null` */
  pipeline: PipelineSnapshot | null;
  className?: string;
}

const BAR: Record<Tone, string> = {
  success: "bg-status-success-solid",
  running: "bg-status-running-solid",
  review: "bg-status-review-solid",
  error: "bg-status-error-solid",
  waiting: "bg-status-waiting-solid",
};

/** 최근 Job 의 단계 순서 · 처리량 · 대기량. */
export function PipelineOverview({ pipeline, className }: PipelineOverviewProps) {
  return (
    <Card className={className}>
      <CardHeader className="border-b">
        <CardTitle className="text-lg">전체 Pipeline</CardTitle>
        <CardDescription>최근 Job 의 단계 순서와 대기량입니다.</CardDescription>
        {pipeline ? (
          <CardAction>
            <StatusBadge tone={pipeline.job.tone}>{pipeline.job.statusLabel}</StatusBadge>
          </CardAction>
        ) : null}
      </CardHeader>
      <CardContent className="space-y-5">
        {pipeline ? (
          <>
            <div className="bg-muted flex items-center justify-between rounded-lg p-4">
              <div>
                <p className="text-muted-foreground text-xs">현재 병목</p>
                <p className="mt-1 font-semibold">{pipeline.bottleneck?.stage ?? "없음"}</p>
              </div>
              <div className="text-right">
                <p className="text-2xl font-semibold tabular-nums">
                  {formatCount(pipeline.bottleneck?.waiting ?? 0)}
                </p>
                <p className="text-muted-foreground text-xs">대기 건</p>
              </div>
            </div>

            <ol className="space-y-4">
              {pipeline.stages.map((stage, index) => (
                <StageRow
                  key={stage.label}
                  stage={stage}
                  last={index === pipeline.stages.length - 1}
                />
              ))}
            </ol>

            <Link
              href={`/jobs/${pipeline.job.id}`}
              className="text-primary inline-flex items-center gap-1 text-xs hover:underline"
            >
              #{pipeline.job.id} {pipeline.job.title} 상세
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </Link>
          </>
        ) : (
          <p className="text-muted-foreground py-10 text-center text-sm">Job 이 없습니다.</p>
        )}
      </CardContent>
    </Card>
  );
}

function StageRow({ stage, last }: { stage: PipelineStage; last: boolean }) {
  // 막대 길이는 대기를 뺀 처리 비율. 실패도 처리를 마친 건이라 포함.
  const processed = stage.total ? ((stage.total - stage.waiting) / stage.total) * 100 : 0;
  return (
    <li className="relative pl-6">
      {last ? null : (
        // 행 간격(1rem)과 다음 점의 top(6px)만큼 내려 점끼리 연결.
        <span aria-hidden="true" className="bg-border -bottom-5.5 absolute left-[3px] top-3 w-px" />
      )}
      <span
        aria-hidden="true"
        className="bg-status-waiting-solid absolute left-0 top-1.5 size-[7px] rounded-full"
      />
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-medium">{stage.label}</span>
        <StatusBadge tone={stage.tone}>{stage.badge}</StatusBadge>
      </div>
      <div className="text-muted-foreground mt-1 flex justify-between text-xs tabular-nums">
        <span>
          {formatCount(stage.done)}/{formatCount(stage.total)}
        </span>
        <span>{formatCount(stage.waiting)}건 대기</span>
      </div>
      <div
        role="progressbar"
        aria-label={`${stage.label} 처리율`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={Math.round(processed)}
        className="bg-muted mt-1.5 h-1.5 overflow-hidden rounded-full"
      >
        <div
          className={cn("h-full rounded-full", BAR[stage.tone])}
          style={{ width: `${processed}%` }}
        />
      </div>
    </li>
  );
}
