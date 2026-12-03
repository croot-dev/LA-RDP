"use client";

import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ArrowUpDown, Loader2 } from "lucide-react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { Fragment, useState } from "react";

import { EChart } from "@/components/ardp/echarts";
import { PageHeader } from "@/components/ardp/page-header";
import { StatusBadge } from "@/components/ardp/status-badge";
import { Button } from "@/components/ui/button";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import type {
  TimelineContention,
  TimelineDocument,
  TimelineRun,
  TimelineStep,
  TimingPoint,
} from "@/lib/api/performance";
import {
  documentPointsQueryOptions,
  documentTimelineQueryOptions,
  jobTimelineQueryOptions,
} from "@/lib/queries/performance";
import { cn } from "@/lib/utils";

import { jobStateView } from "./job-labels";
import {
  barsOf,
  Gantt,
  largestPart,
  Legend,
  Ms,
  runLabel,
  Section,
  SEGMENT_COLUMNS,
} from "./timeline-parts";
import {
  chunkTimelineOption,
  type GanttBar,
  type GanttRow,
  resolveCssVars,
  type TimelineSpan,
  VISIBLE_ROWS,
} from "./timing-charts";
import { duration, SEGMENTS, stageLabel } from "./timing-stats";

/** 문서 화면에서 시도마다 함께 그리는 동시간 run 수. */
const OVERLAP_ROWS = 6;

/**
 * 작업 하나의 처리 시간 분석. 작업 → 문서 → 섹션 순서로 내려가며 대기와 처리를 가름.
 *
 * @remarks
 * 위치는 URL(`job` · `doc` · `step`)에 보관해 링크로 공유 가능.
 */
export function JobAnalysis() {
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const jobId = Number(params.get("job")) || 0;
  const docId = params.get("doc");
  const step = params.get("step");
  const navigate = (patch: Record<string, string | null>) => {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(patch)) {
      if (value === null) next.delete(key);
      else next.set(key, value);
    }
    router.push(`${pathname}?${next}`, { scroll: false });
  };
  const listHref = (() => {
    const next = new URLSearchParams(params);
    for (const key of ["job", "doc", "step"]) next.delete(key);
    return `/manage/performance?${next}`;
  })();

  const jobQuery = useQuery(jobTimelineQueryOptions(jobId));
  const docQuery = useQuery(documentTimelineQueryOptions(jobId, docId));
  const pointsQuery = useQuery(documentPointsQueryOptions(jobId, step ? docId : null));
  const job = jobQuery.data;
  const now = jobQuery.dataUpdatedAt || 0;
  const document = docQuery.data?.document;
  const state = job ? jobStateView(job.status) : null;

  return (
    <div className="min-w-0 max-w-full space-y-5">
      <PageHeader
        title="처리 시간 분석"
        description="작업 → 문서 → 섹션 순서로 작업 처리를 분석할 수 있습니다."
        path={[{ label: "Manage" }, { label: "Performance" }]}
      />
      <nav aria-label="분석 위치" className="flex flex-wrap items-center gap-2 text-sm">
        <Link className="text-muted-foreground hover:underline" href={listHref}>
          작업 목록
        </Link>
        <span aria-hidden="true">/</span>
        <button
          className={docId ? "text-muted-foreground hover:underline" : "font-semibold"}
          onClick={() => navigate({ doc: null, step: null })}
        >
          작업 #{jobId}
          {job ? ` · ${job.title}` : ""}
        </button>
        {docId && (
          <>
            <span aria-hidden="true">/</span>
            <button
              className={cn(
                "max-w-80 truncate",
                step ? "text-muted-foreground hover:underline" : "font-semibold",
              )}
              onClick={() => navigate({ step: null })}
            >
              {document?.doc_name ?? docId.slice(0, 8)}
            </button>
          </>
        )}
        {step && (
          <>
            <span aria-hidden="true">/</span>
            <span className="font-semibold">의미분석 · {step}</span>
          </>
        )}
        {state && (
          <StatusBadge tone={state.tone} className="ml-auto">
            {state.label}
          </StatusBadge>
        )}
      </nav>

      {!jobId && <p className="text-muted-foreground">작업 목록에서 작업을 고르세요.</p>}
      {[jobQuery, docQuery, pointsQuery].map(
        (query, index) =>
          query.error && (
            <p key={index} role="alert" className="text-destructive text-sm">
              {query.error.message}
            </p>
          ),
      )}
      {(jobQuery.isFetching || docQuery.isFetching || pointsQuery.isFetching) && (
        <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm">
          <Loader2 aria-hidden="true" className="size-4 animate-spin" />
          처리 기록을 불러오는 중
        </p>
      )}

      {job && !docId && (
        <JobLevel
          documents={job.documents}
          jobRuns={job.job_runs}
          now={now}
          onDocument={(id) => navigate({ doc: id, step: null })}
        />
      )}
      {docQuery.data && document && !step && (
        <DocumentLevel
          document={document}
          blockCount={docQuery.data.block_count}
          steps={docQuery.data.steps}
          contention={docQuery.data.contention}
          now={docQuery.dataUpdatedAt}
          onStep={(name) => navigate({ step: name })}
        />
      )}
      {step && pointsQuery.data && <ChunkLevel points={pointsQuery.data} step={step} />}
    </div>
  );
}

/** 1단계: 문서마다 한 줄. 어느 문서가, 어느 구간에서 시간을 썼나. */
function JobLevel({
  documents,
  jobRuns,
  now,
  onDocument,
}: {
  documents: TimelineDocument[];
  jobRuns: TimelineRun[];
  now: number;
  onDocument: (docId: string) => void;
}) {
  type SortKey = "name" | "elapsed" | (typeof SEGMENT_COLUMNS)[number][0] | "largest" | "size";
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: "elapsed", desc: true });
  const sortedDocuments = [...documents].sort((a, b) => {
    const value = (document: TimelineDocument): string | number | null => {
      switch (sort.key) {
        case "name":
          return document.doc_name ?? document.doc_id;
        case "elapsed":
          return document.elapsed_ms;
        case "largest":
          return largestPart(document)?.ms ?? null;
        case "size":
          return document.file_size;
        default:
          return document[sort.key];
      }
    };
    const left = value(a);
    const right = value(b);
    if (left == null) return right == null ? a.doc_id.localeCompare(b.doc_id) : 1;
    if (right == null) return -1;
    const order =
      typeof left === "string" && typeof right === "string"
        ? left.localeCompare(right, "ko")
        : Number(left) - Number(right);
    return (sort.desc ? -order : order) || a.doc_id.localeCompare(b.doc_id);
  });
  const sortHead = (key: SortKey, label: string, note?: string) => {
    const active = sort.key === key;
    const Icon = active ? (sort.desc ? ArrowDown : ArrowUp) : ArrowUpDown;
    return (
      <TableHead
        aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}
        title={note}
      >
        <button
          type="button"
          className="hover:text-foreground inline-flex items-center gap-1 whitespace-nowrap"
          onClick={() =>
            setSort((current) =>
              current.key === key ? { key, desc: !current.desc } : { key, desc: key !== "name" },
            )
          }
        >
          {label}
          <Icon aria-hidden="true" className="size-3.5" />
        </button>
      </TableHead>
    );
  };
  const rows: GanttRow[] = [];
  const bars: GanttBar[] = [];
  for (const run of jobRuns) {
    const row = rows.push({ key: `job:${run.run_id}`, label: `작업 단위 · ${runLabel(run)}` }) - 1;
    for (const attempt of run.attempts) bars.push(...barsOf(run, attempt, row, now, runLabel(run)));
  }
  for (const document of documents) {
    const name = document.doc_name ?? document.doc_id.slice(0, 8);
    const row = rows.push({ key: `doc:${document.doc_id}`, label: name }) - 1;
    for (const run of document.runs)
      for (const attempt of run.attempts)
        bars.push(...barsOf(run, attempt, row, now, `${name} · ${runLabel(run)}`));
  }
  return (
    <>
      <Section
        title="작업 타임라인"
        note="문서별 한 줄, 경과가 긴 순. 행을 누르면 해당 문서 상세 페이지로 이동합니다."
      >
        <Legend />
        <Gantt
          rows={rows}
          bars={bars}
          rowTooltip="summary"
          onRow={(key) => key.startsWith("doc:") && onDocument(key.slice(4))}
        />
      </Section>
      <Section title={`문서 ${documents.length}개`} note="재시도 포함 합계.">
        <div className="max-h-[28rem] overflow-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                {sortHead("name", "문서")}
                {sortHead("elapsed", "경과")}
                {SEGMENT_COLUMNS.map(([key, kind]) => (
                  <Fragment key={key}>
                    {sortHead(key, SEGMENTS[kind].label, SEGMENTS[kind].note)}
                  </Fragment>
                ))}
                {sortHead("largest", "가장 긴 구간")}
                {sortHead("size", "크기")}
              </TableRow>
            </TableHeader>
            <TableBody>
              {sortedDocuments.map((document) => {
                const largest = largestPart(document);
                return (
                  <TableRow
                    key={document.doc_id}
                    className="cursor-pointer"
                    onClick={() => onDocument(document.doc_id)}
                  >
                    <TableCell
                      className="max-w-72 truncate font-medium"
                      title={document.doc_name ?? ""}
                    >
                      {document.doc_name ?? document.doc_id.slice(0, 8)}
                      {document.failed_attempts > 0 && (
                        <span className="text-destructive text-xs">
                          {" "}
                          · 실패 {document.failed_attempts}
                        </span>
                      )}
                    </TableCell>
                    <Ms value={document.elapsed_ms} />
                    {SEGMENT_COLUMNS.map(([key]) => (
                      <Ms key={key} value={document[key]} />
                    ))}
                    <TableCell className="whitespace-nowrap text-xs">
                      {largest ? `${largest.label} ${duration(largest.ms)}` : "—"}
                    </TableCell>
                    <TableCell className="whitespace-nowrap text-right text-xs tabular-nums">
                      {[
                        document.file_size != null &&
                          `${(document.file_size / 1024 / 1024).toFixed(1)}MB`,
                        document.chunk_count != null &&
                          `섹션 ${document.chunk_count.toLocaleString()}`,
                      ]
                        .filter(Boolean)
                        .join(" / ") || "—"}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </Section>
    </>
  );
}

/** 2단계: 문서의 시도별 타임라인과 같은 시간 같은 컴포넌트를 쓴 다른 run. */
function DocumentLevel({
  document,
  blockCount,
  steps,
  contention,
  now,
  onStep,
}: {
  document: TimelineDocument;
  blockCount: number | null;
  steps: TimelineStep[];
  contention: TimelineContention[];
  now: number;
  onStep: (step: string) => void;
}) {
  const others = new Map(contention.map((item) => [`${item.run_id}:${item.attempt_seq}`, item]));
  const rows: GanttRow[] = [];
  const bars: GanttBar[] = [];
  const attempts = document.runs.flatMap((run) =>
    run.attempts.map((attempt) => ({ run, attempt })),
  );
  // 시도마다 한 묶음: 이 문서의 시도 한 줄 + 같은 시간 같은 컴포넌트에 가 있던 다른 run 들.
  attempts.forEach(({ run, attempt }, group) => {
    const key = `${run.run_id}:${attempt.attempt_seq}`;
    const title = `${runLabel(run)} · 시도 ${attempt.attempt_seq}`;
    const row = rows.push({ key, label: title, group }) - 1;
    bars.push(...barsOf(run, attempt, row, now, title));
    for (const other of others.get(key)?.overlaps.slice(0, OVERLAP_ROWS) ?? []) {
      const label = `[동시간] #${other.job_id} ${other.doc_name ?? other.run_id.slice(0, 8)}`;
      const otherRow =
        rows.push({
          key: `${key}:${other.run_id}:${other.attempt_seq}`,
          label,
          muted: true,
          group,
        }) - 1;
      bars.push(
        ...barsOf(
          run,
          {
            ...attempt,
            ...other,
            ready_at: other.sent_at,
            reason: null,
            component_version: null,
          },
          otherRow,
          now,
          `${stageLabel(run.lane)} ${label}`,
        )
          .filter((bar) => bar.kind !== "queue")
          .map((bar) => ({ ...bar, thin: true, opacity: bar.opacity * 0.5 })),
      );
    }
  });
  const largest = largestPart(document);
  const slowestStep = Math.max(0, ...steps.map((row) => row.wall_ms ?? 0));
  return (
    <>
      <Section
        title="문서 타임라인"
        note={<>굵은 줄이 현재 문서, 흐린 줄은 동시간 처리 run 입니다.</>}
      >
        <Legend context />
        <Gantt rows={rows} bars={bars} rowTooltip="details" />
      </Section>
      <Section
        title="시도별 구간"
        note={
          blockCount != null
            ? `추출 block ${blockCount.toLocaleString()}개 · 재시도와 긴 구간 확인`
            : "재시도와 긴 구간 확인"
        }
      >
        <div className="overflow-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>단계 · 시도</TableHead>
                <TableHead>상태</TableHead>
                <TableHead className="text-right">구간 합</TableHead>
                <TableHead className="whitespace-nowrap text-right">동시간 run</TableHead>
                <TableHead>사유</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {attempts.map(({ run, attempt }) => {
                const parts = SEGMENT_COLUMNS.map(([key, kind]) => ({
                  label: SEGMENTS[kind].label,
                  ms: attempt.segments[key] ?? 0,
                }));
                return (
                  <TableRow key={`${run.run_id}:${attempt.attempt_seq}`}>
                    <TableCell className="whitespace-nowrap">
                      {runLabel(run)} · {attempt.attempt_seq}
                    </TableCell>
                    <TableCell className="text-xs">{attempt.status}</TableCell>
                    <TableCell className="text-right tabular-nums">
                      {duration(parts.reduce((sum, part) => sum + part.ms, 0))}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {others.get(`${run.run_id}:${attempt.attempt_seq}`)?.total ?? "—"}
                    </TableCell>
                    <TableCell className="max-w-80 truncate text-xs" title={attempt.reason ?? "—"}>
                      {attempt.reason ?? ""}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </Section>
      {steps.length > 0 && (
        <Section
          title="step 요약"
          note="실행 시간 합은 병렬 실행을 중복 계산하며, 실제 경과는 겹친 시간을 한 번만 계산합니다. 의미분석 step에서 섹션별 상세를 볼 수 있습니다."
        >
          <div className="overflow-auto rounded-lg border">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>step</TableHead>
                  <TableHead className="text-right">실행 건수</TableHead>
                  <TableHead className="text-right">실행 시간 합</TableHead>
                  <TableHead className="text-right">실제 경과</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {steps.map((row, index) => (
                  <Fragment key={`${row.run_id}:${row.step}`}>
                    {row.lane !== steps[index - 1]?.lane && (
                      <TableRow className="bg-muted/50">
                        <TableCell colSpan={4} className="py-2 font-semibold">
                          {stageLabel(row.lane)}
                        </TableCell>
                      </TableRow>
                    )}
                    <TableRow>
                      <TableCell className="font-medium">
                        {row.lane === "semantic" ? (
                          <Button
                            size="sm"
                            variant="link"
                            className="h-auto p-0"
                            onClick={() => onStep(row.step)}
                          >
                            {row.step}
                          </Button>
                        ) : (
                          row.step
                        )}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {row.count.toLocaleString()}
                      </TableCell>
                      <Ms value={row.sum_ms} />
                      <TableCell
                        className={cn(
                          "text-right tabular-nums",
                          slowestStep > 0 && row.wall_ms === slowestStep && "font-semibold",
                        )}
                      >
                        {row.wall_ms == null ? "—" : duration(row.wall_ms)}
                      </TableCell>
                    </TableRow>
                  </Fragment>
                ))}
              </TableBody>
            </Table>
          </div>
        </Section>
      )}
    </>
  );
}

/** 3단계: 의미분석 run 안의 섹션(Chunk)별 step 실행. */
function ChunkLevel({ points, step }: { points: TimingPoint[]; step: string }) {
  const { dark } = useGraphPreferences();
  const mine = points.filter((point) => point.stage === "semantic" && point.chunk_no !== null);
  const starts = mine.map((point) => Date.parse(point.started_at ?? "")).filter(Number.isFinite);
  const origin = starts.length ? Math.min(...starts) : 0;
  const keys = [...new Set(mine.map((point) => `${point.chunk_no}:${point.section_piece ?? 1}`))];
  // 고른 step 이 오래 걸린 Chunk 가 위로.
  const longest = new Map<string, number>();
  for (const point of mine)
    if (point.step === step) {
      const key = `${point.chunk_no}:${point.section_piece ?? 1}`;
      longest.set(key, Math.max(longest.get(key) ?? 0, point.duration_ms));
    }
  keys.sort((a, b) => (longest.get(b) ?? -1) - (longest.get(a) ?? -1));
  const rowOf = new Map(keys.map((key, index) => [key, index]));
  const spans: TimelineSpan[] = mine.flatMap((point) => {
    const start = Date.parse(point.started_at ?? "");
    const end = Date.parse(point.ended_at ?? "");
    return Number.isFinite(start) && Number.isFinite(end)
      ? [
          {
            row: rowOf.get(`${point.chunk_no}:${point.section_piece ?? 1}`) ?? 0,
            start: (start - origin) / 1000,
            end: (end - origin) / 1000,
            point,
          },
        ]
      : [];
  });
  const rows = keys.map((key) => {
    const [chunk, piece] = key.split(":");
    return piece === "1" ? `Chunk ${chunk}` : `Chunk ${chunk}-${piece}`;
  });
  return (
    <Section
      title={`섹션 타임라인 · ${step}`}
      note="고른 step 이 오래 걸린 순. 많이 겹치면 모델 차례 대기."
    >
      {spans.length ? (
        <EChart
          option={resolveCssVars(chunkTimelineOption(rows, spans, step), dark ? "dark" : "light")}
          height={Math.min(rows.length, VISIBLE_ROWS) * 22 + 90}
          renderer="canvas"
        />
      ) : (
        <p className="text-muted-foreground py-8 text-center text-sm">
          이 문서의 의미분석 step 시각이 기록되지 않았습니다.
        </p>
      )}
    </Section>
  );
}
