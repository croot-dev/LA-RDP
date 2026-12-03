"use client";

import { useQueries } from "@tanstack/react-query";
import type { EChartsOption } from "echarts";
import { Loader2 } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useState, type ReactNode } from "react";

import { EChart } from "@/components/ardp/echarts";
import { PageHeader } from "@/components/ardp/page-header";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import type { DocumentTimeline } from "@/lib/api/performance";
import { ECHARTS_THEME } from "@/lib/charts/theme";
import { documentTimelineQueryOptions } from "@/lib/queries/performance";
import { cn } from "@/lib/utils";

import { MAX_COMPARE } from "./document-list";
import { IGNORED_PARAMETERS, JOB_OPTIONS, optionText } from "./job-labels";
import { SEGMENT_COLUMNS, Section } from "./timeline-parts";
import { escapeHtml, resolveCssVars, tooltipSwatch } from "./timing-charts";
import { duration, SEGMENTS, type SegmentKind, STAGE_ORDER, stageLabel } from "./timing-stats";

/** 열 사이 차이를 강조하는 배수. 가장 느린 값이 가장 빠른 값의 이만큼 이상이면 표시. */
const GAP = 1.5;

const segmentStyle = (kind: SegmentKind) =>
  kind === "failed"
    ? { color: ECHARTS_THEME.destructive, opacity: 1 }
    : kind === "steps"
      ? { color: ECHARTS_THEME.categorical[0], opacity: 1 }
      : {
          color: ECHARTS_THEME.mutedForeground,
          opacity: kind === "queue" ? 0.3 : kind === "inner" ? 0.7 : 0.5,
        };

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
        title="문서 비교"
        description="문서 간에 조건과 처리결과를 비교합니다."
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
  const { dark } = useGraphPreferences();
  const [groupBy, setGroupBy] = useState<"document" | "stage">("document");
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

  const categories = groupBy === "document" ? items.map((item) => `#${item.job_id}`) : lanes;
  const seriesNames =
    groupBy === "document" ? lanes.map(stageLabel) : items.map((item) => `#${item.job_id}`);
  const segmentTime = (
    item: DocumentTimeline,
    lane: string,
    key: (typeof SEGMENT_COLUMNS)[number][0],
  ) =>
    item.document.runs
      .filter((run) => run.lane === lane)
      .flatMap((run) => run.attempts)
      .reduce((sum, attempt) => sum + (attempt.segments[key] ?? 0), 0);
  const segmentValue = (
    memberIndex: number,
    categoryIndex: number,
    key: (typeof SEGMENT_COLUMNS)[number][0],
  ) =>
    groupBy === "document"
      ? segmentTime(items[categoryIndex], lanes[memberIndex], key)
      : segmentTime(items[memberIndex], lanes[categoryIndex], key);
  const chartOption: EChartsOption = {
    animation: false,
    aria: { enabled: true },
    legend: { top: 0, selectedMode: false, textStyle: { color: ECHARTS_THEME.foreground } },
    grid: { left: 8, right: 28, top: 36, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "axis",
      axisPointer: { type: "none" },
      confine: true,
      backgroundColor: ECHARTS_THEME.card,
      borderColor: ECHARTS_THEME.border,
      textStyle: { color: ECHARTS_THEME.foreground },
      formatter: (raw: unknown) => {
        const index = Number((raw as { axisValue?: string }[])[0]?.axisValue);
        const category = categories[index];
        if (category == null) return "";
        return `<div style="font-size:11px;line-height:1.4;white-space:normal;max-width:320px;overflow-wrap:anywhere"><b>${escapeHtml(groupBy === "document" ? category : stageLabel(category))}</b>${seriesNames
          .map((name, memberIndex) => {
            const parts = SEGMENT_COLUMNS.map(([key, kind]) => ({
              kind,
              ms: segmentValue(memberIndex, index, key),
            })).filter((part) => part.ms > 0);
            return parts.length
              ? `<div style="margin-top:3px"><b>${escapeHtml(name)}</b> · ${parts.map((part) => `${tooltipSwatch(segmentStyle(part.kind).color, segmentStyle(part.kind).opacity)}${escapeHtml(SEGMENTS[part.kind].label)} ${duration(part.ms)}`).join(" / ")}</div>`
              : "";
          })
          .join("")}</div>`;
      },
    },
    xAxis: {
      type: "value",
      axisLabel: { formatter: (value: number) => duration(value) },
      splitLine: { lineStyle: { color: ECHARTS_THEME.border } },
    },
    yAxis: {
      type: "category",
      inverse: true,
      data: categories.map((_, index) => String(index)),
      axisLabel: {
        formatter: (value: string) =>
          groupBy === "document"
            ? (categories[Number(value)] ?? value)
            : stageLabel(categories[Number(value)] ?? value),
        color: ECHARTS_THEME.foreground,
      },
    },
    series: seriesNames.flatMap((_, memberIndex) =>
      SEGMENT_COLUMNS.map(([key, kind]) => ({
        name: SEGMENTS[kind].label,
        type: "bar" as const,
        stack: `member-${memberIndex}`,
        barMaxWidth: 24,
        emphasis: { disabled: true },
        itemStyle: segmentStyle(kind),
        data: categories.map((_, categoryIndex) => segmentValue(memberIndex, categoryIndex, key)),
      })),
    ),
  };

  return (
    <>
      <Section title="조건" note="값이 다른 행에 `다름` 표시.">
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

      <Section
        title="단계별 총 소요 시간"
        note="대기·처리·기록 없음·실패 시도를 포함한 구간 시간의 합"
      >
        <ButtonGroup aria-label="그래프 보기 기준">
          <Button
            size="sm"
            variant={groupBy === "document" ? "default" : "outline"}
            aria-pressed={groupBy === "document"}
            onClick={() => setGroupBy("document")}
          >
            문서별 보기
          </Button>
          <Button
            size="sm"
            variant={groupBy === "stage" ? "default" : "outline"}
            aria-pressed={groupBy === "stage"}
            onClick={() => setGroupBy("stage")}
          >
            단계별 보기
          </Button>
        </ButtonGroup>
        <EChart
          option={resolveCssVars(chartOption, dark ? "dark" : "light")}
          height={Math.max(240, categories.length * 56 + 65)}
        />
      </Section>

      <Section title="구간 비교" note={`최댓값이 최솟값의 ${GAP}배 이상이면 굵게.`}>
        <CompareTable
          heads={heads}
          rows={[
            { label: "경과", values: items.map((item) => item.document.elapsed_ms) },
            { label: "전송 대기", values: items.map((item) => item.document.queue_ms) },
            { label: "내부 대기", values: items.map((item) => item.document.inner_ms) },
            { label: "step 처리", values: items.map((item) => item.document.steps_ms) },
            { label: "기록 없음", values: items.map((item) => item.document.tail_ms) },
            { label: "실패 시도", values: items.map((item) => item.document.failed_ms) },
          ]}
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
  rows: {
    label: string;
    values: (number | null | undefined)[];
  }[];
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
