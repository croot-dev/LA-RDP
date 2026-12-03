"use client";

import { useQueries } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import type { ReactNode } from "react";

import { PageHeader } from "@/components/ardp/page-header";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { DocumentTimeline } from "@/lib/api/performance";
import { documentTimelineQueryOptions } from "@/lib/queries/performance";
import { cn } from "@/lib/utils";

import { MAX_COMPARE } from "./document-list";
import { IGNORED_PARAMETERS, JOB_OPTIONS, optionText } from "./job-labels";
import { barsOf, Gantt, Legend, Section } from "./timeline-parts";
import type { GanttBar, GanttRow } from "./timing-charts";
import { duration, STAGE_ORDER, stageLabel } from "./timing-stats";

/** 열 사이 차이를 강조하는 배수. 가장 느린 값이 가장 빠른 값의 이만큼 이상이면 표시. */
const GAP = 1.5;

const docOrigin = (data: DocumentTimeline) =>
  Math.min(
    ...data.document.runs
      .flatMap((run) => run.attempts.map((attempt) => Date.parse(attempt.ready_at ?? "")))
      .filter(Number.isFinite),
  );

/** 열 값이 서로 다른 조건 행 강조. 값이 하나뿐이면 같음. */
function ConditionRow({ label, values }: { label: string; values: ReactNode[] }) {
  const texts = values.map((value) => String(value ?? ""));
  const differs = new Set(texts).size > 1;
  return (
    <TableRow className={differs ? "bg-primary/5" : undefined}>
      <TableCell className="text-muted-foreground whitespace-nowrap">
        {label}
        {differs && <span className="text-primary ml-1.5 text-xs font-medium">다름</span>}
      </TableCell>
      {values.map((value, index) => (
        <TableCell key={index} className="max-w-64 whitespace-normal text-sm">
          {value}
        </TableCell>
      ))}
    </TableRow>
  );
}

/**
 * 같은 문서를 설정을 바꿔 돌린 작업들의 비교. 데이터가 같으니 남는 차이는 조건 또는 그때의 경합.
 *
 * @remarks
 * 비교 대상은 URL `docs=작업:문서,…`. 같은 문서인지는 사용자가 고를 때 판단. 실행 환경(CPU/GPU)은
 * 기록되지 않아 조건 표에 없음.
 */
export function DocumentCompare() {
  const params = useSearchParams();
  const pairs = (params.get("docs") ?? "")
    .split(",")
    .map((item) => item.split(":"))
    .filter(([job, doc]) => Number(job) > 0 && doc)
    .slice(0, MAX_COMPARE)
    .map(([job, doc]) => ({ jobId: Number(job), docId: doc }));
  const queries = useQueries({
    queries: pairs.map(({ jobId, docId }) => documentTimelineQueryOptions(jobId, docId)),
  });
  const loaded = queries.map((query) => query.data).filter((data) => data !== undefined);
  const ready = loaded.length === pairs.length && pairs.length > 1;
  const listHref = (() => {
    const next = new URLSearchParams(params);
    next.set("view", "documents");
    return `/manage/performance?${next}`;
  })();

  return (
    <div className="min-w-0 max-w-full space-y-5">
      <PageHeader
        title="같은 문서 비교"
        description="같은 문서를 설정을 바꿔 돌린 작업들을 비교합니다."
        path={[{ label: "Manage" }, { label: "Performance" }]}
      />
      <nav aria-label="분석 위치" className="flex items-center gap-2 text-sm">
        <Link className="text-muted-foreground hover:underline" href={listHref}>
          문서 목록
        </Link>
        <span aria-hidden="true">/</span>
        <span className="font-semibold">문서 {pairs.length}개 비교</span>
      </nav>
      {pairs.length < 2 && (
        <p className="text-muted-foreground">문서 목록에서 비교할 문서를 2개 이상 고르세요.</p>
      )}
      {queries.some((query) => query.isFetching) && (
        <p role="status" className="text-muted-foreground flex items-center gap-2 text-sm">
          <Loader2 aria-hidden="true" className="size-4 animate-spin" />
          처리 기록을 불러오는 중
        </p>
      )}
      {queries.map(
        (query, index) =>
          query.error && (
            <p key={index} role="alert" className="text-destructive text-sm">
              #{pairs[index].jobId}: {query.error.message}
            </p>
          ),
      )}
      {ready && <Comparison items={loaded} />}
    </div>
  );
}

function Comparison({ items }: { items: DocumentTimeline[] }) {
  const heads = items.map((item) => `#${item.job_id}`);
  const lanes = STAGE_ORDER.filter((lane) =>
    items.some((item) => item.document.runs.some((run) => run.lane === lane)),
  );
  const extra = [
    ...new Set(
      items.flatMap((item) =>
        Object.keys(item.parameters ?? {}).filter(
          (key) => !(key in JOB_OPTIONS) && !IGNORED_PARAMETERS.has(key),
        ),
      ),
    ),
  ].sort();
  const show = (value: unknown) =>
    value === undefined ? "—" : typeof value === "object" ? JSON.stringify(value) : String(value);

  // 출발선: 문서마다 첫 준비 시각. 행은 Stage 별로 묶어 작업끼리 위아래로 비교.
  const rows: GanttRow[] = [];
  const bars: GanttBar[] = [];
  for (const lane of lanes)
    items.forEach((item, index) => {
      const origin = docOrigin(item);
      for (const run of item.document.runs.filter((candidate) => candidate.lane === lane)) {
        const title = `${stageLabel(lane)} · ${heads[index]}`;
        const row = rows.push({ key: `${lane}:${index}:${run.run_id}`, label: title }) - 1;
        for (const attempt of run.attempts)
          bars.push(...barsOf(run, attempt, row, Date.now(), title, origin));
      }
    });

  const stepKeys = [
    ...new Map(
      items.flatMap((item) => item.steps.map((step) => [`${step.lane}:${step.step}`, step])),
    ).values(),
  ].sort((a, b) => STAGE_ORDER.indexOf(a.lane) - STAGE_ORDER.indexOf(b.lane));

  return (
    <>
      <Section title="조건" note="값이 다른 행에 `다름` 표시. 실행 환경(CPU/GPU)은 미기록.">
        <div className="overflow-auto rounded-lg border">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead />
                {items.map((item) => (
                  <TableHead key={item.job_id} className="min-w-48">
                    #{item.job_id} {item.title}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              <ConditionRow label="문서" values={items.map((item) => item.document.doc_name)} />
              <ConditionRow
                label="작업 옵션"
                values={items.map((item) => optionText(item.parameters))}
              />
              {extra.map((key) => (
                <ConditionRow
                  key={key}
                  label={key}
                  values={items.map((item) => show(item.parameters?.[key]))}
                />
              ))}
              {lanes.map((lane) => (
                <ConditionRow
                  key={`model:${lane}`}
                  label={`${stageLabel(lane)} 모델`}
                  values={items.map(
                    (item) =>
                      [
                        ...new Set(
                          item.steps
                            .filter((step) => step.lane === lane)
                            .flatMap((step) => step.models),
                        ),
                      ].join(", ") || "—",
                  )}
                />
              ))}
              {lanes.map((lane) => (
                <ConditionRow
                  key={`version:${lane}`}
                  label={`${stageLabel(lane)} 버전`}
                  values={items.map(
                    (item) =>
                      item.document.runs.find((run) => run.lane === lane)?.attempts.at(-1)
                        ?.component_version ?? "—",
                  )}
                />
              ))}
              <ConditionRow
                label="크기"
                values={items.map(
                  (item) =>
                    [
                      item.document.file_size != null &&
                        `${(item.document.file_size / 1024 / 1024).toFixed(1)}MB`,
                      item.block_count != null && `block ${item.block_count.toLocaleString()}`,
                      item.document.chunk_count != null &&
                        `섹션 ${item.document.chunk_count.toLocaleString()}`,
                    ]
                      .filter(Boolean)
                      .join(" · ") || "—",
                )}
              />
              {lanes.map((lane) => (
                <ConditionRow
                  key={`contention:${lane}`}
                  label={`${stageLabel(lane)} 같은 시간 다른 run`}
                  values={items.map((item) => {
                    const ids = new Set(
                      item.document.runs
                        .filter((run) => run.lane === lane)
                        .map((run) => run.run_id),
                    );
                    return item.contention
                      .filter((entry) => ids.has(entry.run_id))
                      .reduce((sum, entry) => sum + entry.total, 0);
                  })}
                />
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section title="출발선을 맞춘 타임라인" note="문서마다 시작을 0 으로 맞춤.">
        <Legend />
        <Gantt rows={rows} bars={bars} relative />
      </Section>

      <Section title="구간 비교" note={`최댓값이 최솟값의 ${GAP}배 이상이면 굵게.`}>
        <CompareTable
          heads={heads}
          rows={[
            { label: "경과", values: items.map((item) => item.document.elapsed_ms) },
            { label: "보내기 전 대기", values: items.map((item) => item.document.queue_ms) },
            { label: "컴포넌트 안 대기", values: items.map((item) => item.document.inner_ms) },
            { label: "step 처리", values: items.map((item) => item.document.steps_ms) },
            { label: "기록 없음", values: items.map((item) => item.document.tail_ms) },
            { label: "실패 시도", values: items.map((item) => item.document.failed_ms) },
          ]}
        />
      </Section>

      <Section title="step 비교" note="실제 경과 (평균 동시 수).">
        <CompareTable
          heads={heads}
          rows={stepKeys.map((key) => ({
            label: `${stageLabel(key.lane)} · ${key.step}`,
            values: items.map(
              (item) =>
                item.steps.find((step) => step.lane === key.lane && step.step === key.step)
                  ?.wall_ms ?? null,
            ),
            notes: items.map((item) => {
              const step = item.steps.find(
                (candidate) => candidate.lane === key.lane && candidate.step === key.step,
              );
              return step?.wall_ms ? `×${(step.sum_ms / step.wall_ms).toFixed(1)}` : null;
            }),
          }))}
        />
      </Section>
    </>
  );
}

function CompareTable({
  heads,
  rows,
}: {
  heads: string[];
  rows: { label: string; values: (number | null | undefined)[]; notes?: (string | null)[] }[];
}) {
  return (
    <div className="overflow-auto rounded-lg border">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead />
            {heads.map((head) => (
              <TableHead key={head} className="text-right">
                {head}
              </TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((row) => {
            const present = row.values.filter((value): value is number => !!value);
            const max = Math.max(...present);
            const wide = present.length > 1 && max >= GAP * Math.min(...present);
            return (
              <TableRow key={row.label}>
                <TableCell className="whitespace-nowrap">{row.label}</TableCell>
                {row.values.map((value, index) => (
                  <TableCell
                    key={index}
                    className={cn(
                      "whitespace-nowrap text-right tabular-nums",
                      wide && value === max && "font-semibold",
                    )}
                  >
                    {value ? duration(value) : "—"}
                    {row.notes?.[index] && (
                      <span className="text-muted-foreground ml-1 text-xs font-normal">
                        ({row.notes[index]})
                      </span>
                    )}
                  </TableCell>
                ))}
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
