"use client";

import { CircleAlert, CircleCheck, CircleDashed, LoaderCircle } from "lucide-react";
import Link from "next/link";
import { Fragment } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import type {
  JobPipelineDetails,
  JobPipelineStage,
  JobRow,
  JobStageSummary,
  JobState,
  StageStatus,
} from "@/lib/api/jobs";
import { cn } from "@/lib/utils";

import {
  connectorKind,
  isIdle,
  stageBadge,
  stageFill,
  STAGE_LABEL,
  type ConnectorKind,
} from "./job-view";

/** {@link JobStageStrip} 의 props. */
export interface JobStageStripProps {
  /** 단계 구성의 정본. 이름과 상태만으로 띠 렌더링 가능 */
  job: Pick<JobRow, "job_id" | "status" | "stages">;
  /** 펼친 카드에만 전달. 칸 안의 수치 표시 */
  pipelineDetails?: JobPipelineDetails;
  currentStage?: string | null;
  /** 펼쳤고 상세가 아직 오는 중인가. 채워질 자리를 미리 잡아 둔다 */
  pending?: boolean;
}

/**
 * 파이프라인 단계 띠. 접힘·펼침을 같은 칸의 정보 범위 차이로 표현.
 *
 * @remarks
 * 칸의 수와 순서는 `job.stages` 가 결정. 상세가 늦게 도착해도 띠를 다시 그리지 않고
 * 기존 칸만 채우기 위함. `pipelineDetails` 에만 있고 summary 에 없는 단계는 미렌더링.
 */
export function JobStageStrip({
  job,
  pipelineDetails,
  currentStage,
  pending = false,
}: JobStageStripProps) {
  // 펼친 순간부터 칸이 넓어지고 값 자리가 생긴다. 도착한 뒤에 넓어지면 띠가 튄다.
  const expanded = Boolean(pipelineDetails) || pending;

  return (
    <TooltipProvider>
      <ol className="flex w-full items-stretch overflow-x-auto pb-1" aria-label="파이프라인 단계">
        {job.stages.map((stage, index) => {
          const previous = job.stages[index - 1];
          const details = pipelineDetails?.stages.find((candidate) => candidate.id === stage.id);
          // 파이프 위의 수는 이 단계가 받아 두고 아직 시작하지 않은 일감(`requested`).
          const queued = details?.counts.requested ?? null;

          return (
            <Fragment key={stage.id}>
              {previous ? (
                <Connector
                  kind={connectorKind(
                    pipelineDetails?.stages.find((candidate) => candidate.id === previous.id)
                      ?.status ?? previous.status,
                    queued,
                  )}
                  count={queued}
                  detailed={expanded}
                />
              ) : null}
              <StageBox
                jobId={job.job_id}
                stage={stage}
                details={details}
                current={stage.id === currentStage}
                expanded={expanded}
                state={job.status}
              />
            </Fragment>
          );
        })}
      </ol>
    </TooltipProvider>
  );
}

interface StageBoxProps {
  current: boolean;
  jobId: JobRow["job_id"];
  stage: JobStageSummary;
  /** 없으면 값 자리가 비어 있다. 펼쳤는데 아직 안 온 것과 접힌 것을 {@link expanded} 가 가름 */
  details?: JobPipelineStage;
  /** 펼친 칸인가. 값과 막대의 자리를 잡는다 */
  expanded: boolean;
  /** 미착수 표기를 `대기`/`미수행` 으로 가름 */
  state: JobState;
}

function StageBox({ jobId, stage, details, expanded, state, current }: StageBoxProps) {
  const status = details?.status ?? stage.status;
  const badge = stageBadge(stage, state, details);
  // 실패 여부는 상태가 정한다. `counts.failed` 가 있어도 끝난 단계는 완료다.
  const broken = status === "FAILED";
  const label = STAGE_LABEL[stage.id] ?? stage.id;

  return (
    <li
      aria-current={current ? "step" : undefined}
      className={cn(
        // 칸끼리 남는 폭을 나눠 가진다. 모드마다 폭을 따로 정하지 않아도 같아지고,
        // 좁아지면 `min-w-fit` 까지만 줄어든 뒤 띠가 가로 스크롤된다.
        // `overflow-hidden` 이 자동 최소 폭을 0 으로 만들므로 `min-w-fit` 을 명시한다.
        "bg-card relative min-w-fit flex-1 basis-0 overflow-hidden rounded-md border px-3 pt-2.5",
        "focus-within:ring-ring hover:border-primary/40 focus-within:ring-2",
        status === "RUNNING" && "ardp-stage-running",
        expanded ? "pb-3.5" : "pb-2.5",
        isIdle({ ...stage, status }) && "opacity-60",
        broken ? "border-status-error" : current && "ring-status-running/30",
      )}
    >
      {/*
        칸 전체가 상세의 해당 STEP 으로 가는 링크다. 안쪽 툴팁 트리거가 링크 자식이 되지
        않도록 겹쳐 깔고, 수치 위에 뜨지 않게 `z-0` 으로 배경 층에 둔다.
      */}
      <Link
        href={`/jobs/${jobId}?step=${encodeURIComponent(stage.id)}`}
        title={`${label} 단계 상세 보기`}
        aria-label={`${label} 단계 상세 보기`}
        className="absolute inset-0 z-0 rounded-md focus:outline-none"
      />

      {/* 뱃지(`h-6`)와 아이콘이 같은 높이를 차지해야 칸 머리 높이가 어긋나지 않는다. */}
      <div className="pointer-events-none relative flex h-6 items-center justify-between gap-2">
        <span className="text-xs font-medium">{label}</span>
        {details ? (
          <StatusBadge tone={badge.tone}>{badge.label}</StatusBadge>
        ) : (
          // 툴팁 트리거만 클릭을 되살린다. 나머지는 칸 전체 링크가 받는다.
          <StageStatusIcon status={status} label={badge.label} />
        )}
      </div>

      {/* 접힌 칸은 이름과 상태까지. 수치와 진행 막대는 펼쳤을 때의 정보다. */}
      {expanded ? (
        <>
          {details ? (
            <StageValue details={details} broken={broken} />
          ) : (
            // 로딩 전후 높이 유지를 위해 `StageValue`와 동일한 반응형 높이 확보.
            <div className="pointer-events-none mt-2 flex h-11 items-start sm:h-7">
              <Skeleton className="h-5 w-12 rounded-sm" />
            </div>
          )}

          <StageProgress status={status} details={details} />
        </>
      ) : null}
    </li>
  );
}

const STATUS_STYLE: Record<StageStatus, { icon: typeof CircleDashed; tone: string }> = {
  DRAFT: { icon: CircleDashed, tone: "text-status-waiting" },
  RUNNING: { icon: LoaderCircle, tone: "text-status-running" },
  DONE: { icon: CircleCheck, tone: "text-status-success" },
  FAILED: { icon: CircleAlert, tone: "text-status-error" },
  CANCELED: { icon: CircleDashed, tone: "text-status-waiting" },
};

interface StageProgressProps {
  status: StageStatus;
  details?: JobPipelineStage;
}

/** 실제 진행률 막대와 실행 상태를 나타내는 장식 레이어. */
function StageProgress({ status, details }: StageProgressProps) {
  const running = Boolean(details) && status === "RUNNING";
  const tone = !details
    ? "bg-muted-foreground/20"
    : status === "FAILED"
      ? "bg-status-error"
      : status === "DONE"
        ? "bg-status-success"
        : "bg-status-running";
  const width = details ? Math.round(stageFill(details) * 100) : 100;

  return (
    <>
      <span
        aria-hidden="true"
        className={cn(
          "absolute inset-x-0 bottom-0 h-1.5 rounded-e-md",
          tone,
          !details && "animate-pulse",
          running && "ardp-progress-fill",
        )}
        style={{ width: `${width}%` }}
      />
      {running ? (
        <span
          aria-hidden="true"
          className="ardp-progress-waves pointer-events-none absolute inset-x-0 bottom-0 h-1.5 overflow-hidden"
        />
      ) : null}
    </>
  );
}

/**
 * 접힌 칸의 상태 아이콘. 마우스오버 시 상태 이름과 설명 노출.
 *
 * @remarks
 * 접힌 칸은 폭이 좁아 상태 문구를 넣으면 단계 이름이 밀린다. 아이콘만으로는 의미가
 * 전달되지 않으므로 툴팁과 `aria-label` 양쪽으로 문구 보완.
 */
function StageStatusIcon({ status, label }: { status: StageStatus; label: string }) {
  const { icon: Icon, tone } = STATUS_STYLE[status];

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span tabIndex={0} aria-label={label} className="pointer-events-auto relative">
          <Icon
            aria-hidden="true"
            className={cn("size-4", tone, status === "RUNNING" && "animate-spin")}
          />
        </span>
      </TooltipTrigger>
      <TooltipContent className="max-w-52">
        <p className="font-semibold">{label}</p>
      </TooltipContent>
    </Tooltip>
  );
}

/** {@link StageValue} 의 props. */
interface StageValueProps {
  details: JobPipelineStage;
  broken: boolean;
}

/**
 * 펼친 칸의 진행률과 처리 수치 표시.
 *
 * @remarks
 * 값 영역의 최소 높이와 목록의 `items-stretch`로 수치 유무에 따른 칸 높이 차이 방지.
 * 보조기술에는 `aria-label`로 두 값을 전달하고 시각 요소의 중복 낭독 방지.
 */
function StageValue({ details, broken }: StageValueProps) {
  const { percent: progress, counts } = details;
  const percent = `${progress}%`;
  // 화면 수치는 완료 건수이며, 상세 상태별 수치는 `aria-label`로 전달.
  const countLine =
    counts.total === null
      ? null
      : `${counts.completed.toLocaleString()} / ${counts.total.toLocaleString()}`;

  return (
    <p
      aria-label={`진행률 ${percent}${countLine === null ? "" : `, 처리 ${countLine}`}${counts.total === null ? "" : `, 완료 ${counts.completed}, 실패 ${counts.failed}, 중단 ${counts.aborted}`}`}
      className="pointer-events-none relative mt-2 flex min-h-11 flex-col gap-x-3 sm:min-h-7 sm:flex-row sm:flex-wrap sm:items-baseline sm:justify-between"
    >
      <span
        aria-hidden="true"
        className={cn(
          "block text-xl font-semibold tabular-nums",
          broken && "text-status-error",
          progress === 0 && "text-muted-foreground",
        )}
      >
        {percent}
      </span>
      {countLine !== null ? (
        <span
          aria-hidden="true"
          className="text-muted-foreground block whitespace-nowrap text-xs tabular-nums"
        >
          {countLine}
        </span>
      ) : null}
    </p>
  );
}

/** 파이프 내부 색. 상태를 색으로만 말하므로 아이콘 미사용. */
const PIPE_TONE: Record<ConnectorKind, string> = {
  queued: "bg-status-running/15 text-status-running",
  done: "bg-status-success/20 text-status-success",
  blocked: "bg-status-error/20 text-status-error",
  plain: "bg-muted-foreground/15 text-muted-foreground",
};

/** {@link Connector} 의 props. */
interface ConnectorProps {
  count: number | null;
  kind: ConnectorKind;
  /** 펼친 카드인가. 파이프 두께를 가름 */
  detailed: boolean;
}

/**
 * 단계 사이를 잇는 파이프.
 *
 * @remarks
 * 아이콘 대신 색과 두께로만 상태 표현. 칸 사이는 흐름을 보여주는 자리이므로 기호가
 * 들어가면 칸의 뱃지와 정보가 중복.
 *
 * 접힌 카드에서는 `h-1` 로 가늘어진다. 칸이 이름과 상태까지만 담아 낮아지므로 같은
 * 두께면 파이프가 칸보다 도드라진다.
 */
function Connector({ kind, count, detailed }: ConnectorProps) {
  // `queued` 는 `connectorKind` 가 수를 1 이상으로 확인한 경우에만 나온다.
  const flowing = kind === "queued" && count !== null;

  return (
    <li
      aria-hidden="true"
      className="relative flex min-w-[3rem] shrink-0 items-center justify-center"
    >
      <span
        className={cn(
          "absolute inset-x-0 top-1/2 -translate-y-1/2 overflow-hidden border-y",
          detailed ? "h-3" : "h-1",
          PIPE_TONE[kind],
        )}
      >
        {flowing ? <span className="ardp-pipe-flow block size-full" /> : null}
      </span>
      {flowing ? (
        <span className="bg-card text-muted-foreground relative rounded-full border px-1.5 py-0.5 text-[0.625rem] font-semibold tabular-nums">
          {count}
        </span>
      ) : null}
    </li>
  );
}
