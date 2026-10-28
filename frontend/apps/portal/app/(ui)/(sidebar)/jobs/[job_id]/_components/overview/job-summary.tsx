"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, CircleCheck, CircleHelp, CircleMinus, Download, Loader2 } from "lucide-react";
import Link from "next/link";
import { useEffect, useId, useState, type ReactNode } from "react";

import { detailGrid, DetailRow, JsonBlock } from "@/components/ardp/connection-detail";
import { StatusBadge } from "@/components/ardp/status-badge";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Collapsible, CollapsibleContent } from "@/components/ui/collapsible";
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from "@/components/ui/tooltip";
import { detailOf } from "@/lib/api/client";
import type { JobOverview } from "@/lib/api/jobs";
import dayjs from "@/lib/dayjs";
import { downloadStorageFile } from "@/lib/download";
import { formatDuration, formatWhen } from "@/lib/format";
import { isJobHeld, shouldPollJob } from "@/lib/job-policy";
import { jobConnectionsQueryOptions } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import { STATE_VIEW } from "../../../_components/job-ui";
import { DestinationDetails, SourceDetails } from "./connection-summary";
import { GovernanceSummary } from "./governance-summary";
import { format, panel, textAction } from "./panel";

const ANALYSIS_OPTIONS = [
  { key: "enrichment", label: "의미 보강" },
  { key: "governance", label: "거버넌스" },
  { key: "domain_expert", label: "Expert" },
] as const;
const SECTION_LABELS = {
  time: "상태 및 시간",
  sources: "Source 목록",
  options: "분석 및 패키징 설정",
  result: "패키지 및 Destination",
};
type Section = keyof typeof SECTION_LABELS;

/**
 * 펼친 칸과 상세 영역의 공통 배경. 같은 색으로 두 영역을 연결.
 *
 * @remarks
 * 하단 선 표시는 페이지 탭과 혼동되어 미사용. 농도를 올리면 작은 글자 대비 4.5:1 미달.
 */
const openSurface = "bg-primary/4 dark:bg-primary/8";

function optionState(value: unknown) {
  return value === false ? "미적용" : "적용";
}

/** 대기/보류를 포함한 벽시계 경과. 단계별 실행시간의 합과 다르다. */
export function jobElapsed(job: JobOverview, now: number | null): string {
  if (!job.started_at) return job.status === "DRAFT" ? "미시작" : "미기록";
  const start = dayjs(job.started_at);
  const end = job.finished_at
    ? dayjs(job.finished_at).valueOf()
    : job.status === "RUNNING"
      ? now
      : null;
  if (!start.isValid() || end === null || !Number.isFinite(end) || end < start.valueOf())
    return "미기록";
  return formatDuration((end - start.valueOf()) / 1000);
}

export interface JobSummaryProps {
  job: JobOverview;
  statusLabel: string;
}

export function JobSummary({ job, statusLabel }: JobSummaryProps) {
  const [active, setActive] = useState<Section | null>(null);
  const [now, setNow] = useState<number | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const id = useId();
  const detailId = id + "-detail";
  const connections = useQuery(jobConnectionsQueryOptions(job.job_id));
  const held = isJobHeld(job);
  const parameters = job.parameters ?? {};
  const elapsed = jobElapsed(job, now);
  const packageName = job.package_artifact_uri
    ? job.package_artifact_uri.split("/").pop() || job.package_artifact_uri
    : null;
  const otherParameters = Object.fromEntries(
    Object.entries(parameters).filter(
      ([key]) => !ANALYSIS_OPTIONS.some((item) => item.key === key),
    ),
  );

  useEffect(() => {
    // 서버 렌더와 첫 클라이언트 렌더의 시각을 맞춘 뒤 브라우저에서만 갱신한다.
    if (job.status !== "RUNNING" || !job.started_at) return;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1_000);
    return () => clearInterval(timer);
  }, [job.status, job.started_at]);

  function toggle(section: Section) {
    const next = active === section ? null : section;
    setActive(next);
    if (next === "sources" && connections.isStale && !connections.isFetching)
      void connections.refetch();
  }

  async function downloadArtifact() {
    if (downloading || !job.package_artifact_uri) return;
    setDownloading(true);
    setDownloadError(null);
    try {
      await downloadStorageFile(job.package_artifact_uri);
    } catch (error) {
      setDownloadError(detailOf(error));
    } finally {
      setDownloading(false);
    }
  }

  const sectionProps = (section: Section) => ({
    section,
    active: active === section,
    id: id + "-" + section,
    detailId,
    onToggle: () => toggle(section),
  });

  return (
    <TooltipProvider delayDuration={200}>
      <Collapsible open={active !== null} asChild>
        <section className={cn(panel, "overflow-hidden p-0")} aria-label="작업 개요">
          <div className="min-w-0 border-b px-5 py-3">
            <Tooltip>
              <TooltipTrigger asChild>
                <h3
                  tabIndex={0}
                  className="focus-visible:ring-ring truncate rounded-sm text-lg font-semibold outline-none focus-visible:ring-2"
                >
                  {job.title}
                </h3>
              </TooltipTrigger>
              <TooltipContent className="max-w-[min(36rem,90vw)] break-words">
                {job.title}
              </TooltipContent>
            </Tooltip>
          </div>
          <div className="grid min-w-0 grid-cols-1 sm:grid-cols-2 lg:grid-cols-[1fr_1fr_1.5fr_1fr]">
            <SummaryGroup {...sectionProps("time")}>
              <StatusBadge
                tone={held ? "waiting" : STATE_VIEW[job.status].tone}
                className="h-6 w-fit px-2"
                dot={false}
              >
                {held ? "중지" : statusLabel}
              </StatusBadge>
              <span className="text-muted-foreground mt-3 text-xs">경과</span>
              <span
                className="mt-1 break-words text-xl font-semibold tabular-nums"
                title="최초 시작부터 현재·종료 시간을 까지의 경과시간을 나타냅니다.."
              >
                {elapsed}
              </span>
            </SummaryGroup>
            <SummaryGroup {...sectionProps("sources")}>
              <span className="text-muted-foreground text-xs">대상 파일</span>
              <span className="mt-2 font-semibold tabular-nums">
                <span className="text-4xl leading-none">{format(job.file_count)}</span>
                <span className="ml-1 text-base">개</span>
              </span>
              <span className="text-muted-foreground mt-2 text-xs">
                {connections.isPending
                  ? "Source 조회 중"
                  : connections.isError
                    ? "Source 조회 실패"
                    : "Source " + format(connections.data.items.length) + "개"}
              </span>
            </SummaryGroup>
            <SummaryGroup {...sectionProps("options")}>
              <span className="grid w-full grid-cols-3 gap-2 pt-1">
                {ANALYSIS_OPTIONS.map(({ key, label }) => {
                  const value = parameters[key];
                  const state = optionState(value);
                  const Icon = value === false ? CircleMinus : CircleCheck;
                  return (
                    <Tooltip key={key}>
                      <TooltipTrigger asChild>
                        <span
                          className="flex min-w-0 flex-col items-center gap-2"
                          aria-label={label + " " + state}
                        >
                          <Icon
                            aria-hidden="true"
                            className={cn(
                              "size-6 shrink-0",
                              value === true ? "text-primary" : "text-muted-foreground",
                            )}
                          />
                          <span className="whitespace-nowrap text-xs font-medium">{label}</span>
                        </span>
                      </TooltipTrigger>
                      <TooltipContent>
                        {label} {state}
                      </TooltipContent>
                    </Tooltip>
                  );
                })}
              </span>
              <span className="text-muted-foreground mt-3 w-full text-center text-xs">
                원본 포함 · tar.gz
              </span>
            </SummaryGroup>
            <SummaryGroup {...sectionProps("result")} actions>
              <span className="text-muted-foreground text-xs">검토 대기</span>
              <div className="mt-2 flex min-w-0 flex-1 flex-col items-start gap-2">
                <GovernanceSummary jobId={job.job_id} live={shouldPollJob(job)} />
              </div>
              {job.package_artifact_uri && (
                <Tooltip>
                  <TooltipTrigger asChild>
                    <button
                      type="button"
                      className={cn(
                        textAction,
                        "absolute -right-4 bottom-0",
                        "disabled:text-muted-foreground disabled:cursor-default disabled:no-underline",
                      )}
                      aria-label="패키지 다운로드"
                      disabled={downloading}
                      onClick={() => void downloadArtifact()}
                    >
                      패키지{" "}
                      {downloading ? (
                        <Loader2 aria-hidden="true" className="size-3.5 animate-spin" />
                      ) : (
                        <Download aria-hidden="true" className="size-3.5" />
                      )}
                    </button>
                  </TooltipTrigger>
                  <TooltipContent>패키지 다운로드</TooltipContent>
                </Tooltip>
              )}
              {downloadError && (
                // 마지막 줄에 놓이므로 우측 하단 다운로드 버튼과 겹침 방지
                <p role="alert" className="text-destructive mt-2 break-words pr-12 text-xs">
                  {downloadError}
                </p>
              )}
            </SummaryGroup>
          </div>
          <CollapsibleContent
            id={detailId}
            role="region"
            aria-labelledby={active ? id + "-" + active : undefined}
            className={cn(openSurface, "min-w-0 p-4 sm:p-5")}
          >
            {active === "time" && (
              <dl className="grid gap-4 text-sm sm:grid-cols-2 xl:grid-cols-4">
                {[
                  ["생성 시간", formatWhen(job.created_at, { fallback: "미기록" })],
                  [
                    "시작 시간",
                    formatWhen(job.started_at, {
                      fallback: job.status === "DRAFT" ? "미시작" : "미기록",
                    }),
                  ],
                  [
                    "종료 시간",
                    formatWhen(job.finished_at, {
                      fallback:
                        job.status === "RUNNING"
                          ? "진행 중"
                          : job.status === "DRAFT"
                            ? "—"
                            : "미기록",
                    }),
                  ],
                ].map(([label, value]) => (
                  <div key={label}>
                    <dt className="text-muted-foreground mb-1 text-xs">{label}</dt>
                    <dd className="tabular-nums">{value}</dd>
                  </div>
                ))}
                {job.supersedes_job_id !== null && (
                  <div>
                    <dt className="text-muted-foreground mb-1 text-xs">이전 작업</dt>
                    <dd>
                      <Link
                        className="text-primary hover:underline"
                        href={"/jobs/" + job.supersedes_job_id}
                      >
                        #{job.supersedes_job_id}
                      </Link>
                    </dd>
                  </div>
                )}
                {job.status_msg && (
                  <div className="sm:col-span-2 xl:col-span-4">
                    <dt className="text-muted-foreground mb-1 text-xs">작업 메시지</dt>
                    <dd className="whitespace-pre-wrap break-words">{job.status_msg}</dd>
                  </div>
                )}
              </dl>
            )}
            {active === "sources" && (
              <SourceDetails
                sources={connections.data?.items ?? []}
                pending={connections.isPending}
                error={connections.isError ? connections.error.message : null}
                onRetry={() => void connections.refetch()}
              />
            )}
            {active === "options" && (
              <div className="grid gap-5 md:grid-cols-2">
                <section className="space-y-3">
                  <h3 className="text-sm font-medium">분석 옵션</h3>
                  <dl className={detailGrid}>
                    {ANALYSIS_OPTIONS.map(({ key, label }) => (
                      <DetailRow
                        key={key}
                        label={label === "Expert" ? "도메인 지식" : label}
                        value={optionState(parameters[key])}
                      />
                    ))}
                  </dl>
                </section>
                <section className="space-y-3">
                  <h3 className="text-sm font-medium">패키징 설정</h3>
                  <dl className={detailGrid}>
                    <DetailRow label="원본 파일" value="포함" />
                    <DetailRow label="압축 형식" value="tar.gz" />
                  </dl>
                </section>
                {Object.keys(otherParameters).length > 0 && (
                  <section className="space-y-2 md:col-span-2">
                    <h3 className="text-sm font-medium">기타 실행 옵션</h3>
                    <JsonBlock label="기타 실행 옵션" value={otherParameters} />
                  </section>
                )}
              </div>
            )}
            {active === "result" && (
              <div className="grid min-w-0 gap-6 md:grid-cols-2">
                <section className="min-w-0 space-y-3">
                  <h3 className="text-sm font-medium">Destination</h3>
                  <DestinationDetails destination={job.destination} />
                </section>
                <section className="min-w-0 space-y-3">
                  <h3 className="text-sm font-medium">패키지</h3>
                  <dl className={detailGrid}>
                    {packageName ? (
                      <DetailRow label="파일명" value={packageName}>
                        <TruncatedFilename name={packageName} />
                      </DetailRow>
                    ) : (
                      <DetailRow label="파일" value="생성 전" />
                    )}
                    {
                      <DetailRow
                        label="패키지 주소"
                        value={job.package_artifact_uri ?? "생성 전"}
                        copyable
                      />
                    }
                    <DetailRow label="패키지 크기" value={"생성 전"} copyable />
                    <DetailRow label="생성 시간" value={"생성 전"} copyable />
                    <DetailRow label="전달" value={job.delivered_uri ? "완료" : "전달 전"} />
                  </dl>
                </section>
              </div>
            )}
          </CollapsibleContent>
        </section>
      </Collapsible>
    </TooltipProvider>
  );
}

/**
 * 상세 펼침 버튼을 겸하는 요약 칸.
 *
 * @remarks
 * `actions` 칸은 링크와 버튼을 포함하므로 칸 전체를 덮는 펼침 버튼 위에 내용을 배치해 중첩 버튼 방지.
 * 내용 영역은 클릭을 펼침 버튼으로 통과시키고 링크·버튼만 직접 클릭 수신.
 */
function SummaryGroup({
  section,
  active,
  id,
  detailId,
  onToggle,
  children,
  actions = false,
}: {
  section: Section;
  active: boolean;
  id: string;
  detailId: string;
  onToggle: () => void;
  children: ReactNode;
  actions?: boolean;
}) {
  const className = cn(
    "relative min-w-0 px-4 py-4 pr-9 text-left sm:px-5 sm:pr-10",
    section === "time" && "border-b sm:border-b-0 sm:border-r",
    section === "sources" && "border-b sm:border-b-0 lg:border-r",
    section === "options" && "border-b sm:border-b-0 sm:border-r sm:border-t lg:border-t-0",
    section === "result" && "sm:border-t lg:border-t-0",
    active && openSurface,
  );
  const trigger = {
    id,
    type: "button" as const,
    "aria-expanded": active,
    "aria-controls": detailId,
    "aria-label": SECTION_LABELS[section] + (active ? " 접기" : " 펼치기"),
    onClick: onToggle,
  };
  const chevron = (
    <ChevronDown
      aria-hidden="true"
      className={cn(
        "size-4 transition-transform motion-reduce:transition-none",
        active && "rotate-180",
      )}
    />
  );
  const toggleClassName = cn(
    "absolute right-3 top-3 inline-flex size-7 items-center justify-center rounded-full",
    active ? "bg-primary text-primary-foreground" : "text-muted-foreground",
  );
  if (actions)
    return (
      <div className={cn(className, !active && "hover:bg-muted/40")}>
        <button
          {...trigger}
          className="focus-visible:ring-ring absolute inset-0 outline-none focus-visible:ring-2 focus-visible:ring-inset"
        >
          <span className={toggleClassName}>{chevron}</span>
        </button>
        <div className="pointer-events-none relative flex h-full min-w-0 flex-col items-start [&_:is(a,button)]:pointer-events-auto">
          {children}
        </div>
      </div>
    );
  return (
    <button
      {...trigger}
      className={cn(
        className,
        "focus-visible:ring-ring outline-none focus-visible:ring-2 focus-visible:ring-inset",
        !active && "hover:bg-muted/40",
      )}
    >
      <span className={toggleClassName}>{chevron}</span>
      <span className="flex min-w-0 flex-col items-start">{children}</span>
    </button>
  );
}
