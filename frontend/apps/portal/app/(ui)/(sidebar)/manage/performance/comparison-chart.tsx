"use client";

import type { ECharts, EChartsOption } from "echarts";
import { BoxplotChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, MarkAreaComponent } from "echarts/components";
import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { EChart } from "@/components/ardp/echarts";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Checkbox } from "@/components/ui/checkbox";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { useGraphPreferences } from "@/hooks/use-graph-preferences";
import type { JobStageTimings, TimingPoint } from "@/lib/api/performance";
import { echarts } from "@/lib/charts/echarts";
import { ECHARTS_THEME } from "@/lib/charts/theme";
import { formatBytes, formatElapsed } from "@/lib/format";
import { cn } from "@/lib/utils";

import { escapeHtml, resolveCssVars } from "./timing-charts";
import { concurrencyLabel, fileTimingPoints, quantile, stageLabel, unitKey } from "./timing-stats";

// Stage 그룹 배경(markArea)은 등록하지 않으면 오류 없이 무시되므로 함께 등록.
echarts.use([DataZoomComponent, MarkAreaComponent, BoxplotChart, ScatterChart]);

const STAGES = ["ingest", "extract", "semantic", "relation", "package"];
const record = (value: unknown) => (value == null ? "기록없음" : escapeHtml(value));
const tooltip = (pairs: [string, unknown][]) => {
  const [title, metric, ...details] = pairs;
  // ECharts 툴팁 컨테이너가 nowrap 이라 고정 폭 안의 긴 키 · 값이 영역 밖으로 넘침.
  // 폭은 범위로 두고 키 열은 내용 폭, 값은 줄바꿈 허용.
  return `<div style="min-width:220px;max-width:320px;font-size:11px;line-height:1.35;white-space:normal">
    <div style="font-size:12px;font-weight:600;overflow-wrap:anywhere">${record(title[1])}</div>
    <div style="display:flex;justify-content:space-between;gap:12px;align-items:baseline;padding:5px 0;margin-bottom:4px;border-bottom:1px solid rgba(128,128,128,.25)"><span style="opacity:.65;white-space:nowrap">${escapeHtml(metric[0])}</span><strong style="font-size:14px;white-space:nowrap">${record(metric[1])}</strong></div>
    <div style="display:grid;grid-template-columns:max-content minmax(0,1fr);gap:2px 10px">${details
      .map(([key, value]) => {
        const compact =
          key.endsWith("ID") && typeof value === "string" && value.length > 18
            ? `${value.slice(0, 8)}…${value.slice(-6)}`
            : value;
        if (!key)
          return `<span style="grid-column:1/-1;opacity:.65;margin-top:4px">${record(compact)}</span>`;
        return `<span style="opacity:.65;white-space:nowrap">${escapeHtml(key)}</span><span style="font-weight:500;overflow-wrap:anywhere">${record(compact)}</span>`;
      })
      .join("")}</div></div>`;
};
const elapsed = (ms: number | null | undefined) => (ms == null ? null : formatElapsed(ms / 1000));
/** 초 단위 y축 눈금. 1분 이상은 `1시간 5분` 형식. */
const secondsAxisLabel = {
  color: ECHARTS_THEME.mutedForeground,
  formatter: (value: number) => formatElapsed(value),
};

/** x축에서 연속한 같은 Stage 의 열 묶음. */
type StageGroup = { stage: string; start: number; span: number };

const GROUP_SERIES = "stage-groups";

/** 하단 확대 막대. 범위 글자는 축 라벨과 겹쳐 끔. */
const ZOOM_SLIDER = { type: "slider", bottom: 8, height: 18, showDetail: false } as const;
/** 축 라벨 아래 · 확대 막대 위 여백을 포함한 grid 아래 여백. */
const ZOOM_SPACE = 60;
/** x축 끝 제목 공간을 포함한 grid 오른쪽 여백. `containLabel` 이 축 제목 미포함이라 필요. */
const GRID_RIGHT = 88; /** y축 제목 왼쪽 정렬. 가운데 정렬이면 grid 왼쪽 밖으로 잘림. */
const Y_NAME = {
  nameTextStyle: { color: ECHARTS_THEME.mutedForeground, align: "left" as const },
};

/** Stage 그룹 배경. 번갈아 옅게 칠하고, `active` 그룹은 진하게. */
function groupAreas(groups: StageGroup[], active: string | null) {
  return groups.map((group, index) => [
    {
      name: stageLabel(group.stage),
      xAxis: group.start - 0.5,
      itemStyle: {
        color:
          group.stage === active
            ? "rgba(128,128,128,0.22)"
            : index % 2
              ? "rgba(128,128,128,0.10)"
              : "rgba(128,128,128,0.04)",
      },
    },
    { xAxis: group.start + group.span - 0.5 },
  ]);
}

/** 표 행의 DOM id. 이상치 점 클릭 시 스크롤 대상. */
function rowDomId(rowId: string): string {
  return `timing-row-${encodeURIComponent(rowId)}`;
}

/** 표 정렬 기준. `name` 은 첫 열, 숫자는 값 열의 위치. */
type TableSort = { key: "name" | number; desc: boolean };

/** 정렬 가능한 열 머리. 숫자 열은 내림차순부터, 세 번째 클릭에 정렬 해제. */
function SortableHead({
  label,
  sort,
  sortKey,
  onSort,
  className,
}: {
  label: ReactNode;
  sort: TableSort | null;
  sortKey: TableSort["key"];
  onSort: (key: TableSort["key"]) => void;
  className?: string;
}) {
  const active = sort?.key === sortKey;
  const Icon = !active ? ArrowUpDown : sort.desc ? ArrowDown : ArrowUp;
  return (
    <TableHead
      className={className}
      aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}
    >
      <button
        type="button"
        className="hover:text-foreground inline-flex items-center gap-1"
        onClick={() => onSort(sortKey)}
      >
        {label}
        <Icon aria-hidden="true" className={active ? "size-3.5" : "size-3.5 opacity-40"} />
      </button>
    </TableHead>
  );
}

/**
 * 작업 비교 · Step 차트와 아래 값 표.
 *
 * @remarks
 * Stage 보기에서 점은 그 작업의 Step 보기, 점이 없는 Stage 배경과 축 라벨은 선택한 작업 전체의
 * 그 Stage Step 보기로 진입. Step 보기는 작업 여러 개의 File · Chunk 를 series 로 함께 표시.
 */
export function ComparisonChart({
  jobs,
  points,
  unit,
  fileId,
  stageView,
  step,
  boxPlot = false,
  onJob,
  onStage,
  onStep,
  onFile,
}: {
  /** Chunk 단위 Step 보기에서 선 대신 step 별 Chunk 처리시간 분포(박스플롯). */
  boxPlot?: boolean;
  jobs: JobStageTimings[];
  points: TimingPoint[];
  unit: "file" | "chunk";
  /** 고른 문서명. 같은 이름의 문서는 작업이 달라도 함께 표시. */
  fileId: string | null;
  stageView: boolean;
  /** Step 보기에서 고른 step. 지정 시 그 step 하나의 문서 · Chunk 별 막대 차트. */
  step: string | null;
  onJob: (id: number, stageId: string) => void;
  onStage: (stageId: string) => void;
  onStep: (step: string) => void;
  onFile: (id: string) => void;
}) {
  const { dark } = useGraphPreferences();
  // 차트 준비 시 한 번 묶는 zrender 핸들러가 최신 모드와 콜백을 읽도록 ref 로 전달.
  // 전체 단계 보기는 Stage, Step 보기는 step 으로 진입. step 을 고른 뒤에는 배경 클릭 없음.
  const columnClick = useRef<((index: number) => void) | null>(null);
  /** x축 열마다의 Stage. hover 한 Stage 그룹 판정. */
  const columnStageRef = useRef<string[]>([]);
  const groupRef = useRef<StageGroup[]>([]);
  const bindStageClick = (chart: ECharts) => {
    const zr = chart.getZr();
    const columnAt = (event: { offsetX: number; offsetY: number; target?: unknown }) => {
      // 점 · 선 · 라벨 위의 클릭은 각자의 이벤트가 처리.
      if (!columnClick.current || event.target) return null;
      const pixel = [event.offsetX, event.offsetY];
      if (!chart.containPixel({ gridIndex: 0 }, pixel)) return null;
      const [index] = chart.convertFromPixel({ gridIndex: 0 }, pixel) as number[];
      const column = Math.round(index);
      return column >= 0 && column < columnStageRef.current.length ? column : null;
    };
    zr.on("click", (event) => {
      const column = columnAt(event);
      if (column !== null) columnClick.current?.(column);
    });
    // hover 한 Stage 그룹만 진하게. option 을 다시 만들면 확대 범위가 풀리므로 그룹 배경만 병합.
    let active: string | null = null;
    const highlight = (stageId: string | null) => {
      if (stageId === active || !groupRef.current.length) return;
      active = stageId;
      chart.setOption({
        series: [
          {
            id: GROUP_SERIES,
            markArea: { data: groupAreas(groupRef.current, stageId) },
          },
        ],
      });
    };
    zr.on("mousemove", (event) => {
      const column = columnAt(event);
      if (column !== null) zr.setCursorStyle("pointer");
      highlight(column === null ? null : (columnStageRef.current[column] ?? null));
    });
    zr.on("globalout", () => highlight(null));
  };
  const { series, rows, columns, columnKeys, columnStages, groups, crowded, jobLevel } =
    useMemo(() => {
      // 전체 단계 보기는 작업 단위 series, Step 보기는 문서 · Chunk 단위 series.
      const multiple = stageView;
      const titles = new Map(jobs.map((job) => [job.job_id, job.title]));
      const jobPrefix = (id: number) => (jobs.length > 1 ? `#${id} · ` : "");
      const filtered = (unit === "file" ? fileTimingPoints(points) : points).filter(
        (p) =>
          (!fileId || (p.doc_name || p.doc_id) === fileId) &&
          (stageView || !step || p.step === step) &&
          (unit === "file" ? p.chunk_no === null : p.chunk_no !== null),
      );
      const steps = [...new Map(filtered.map((p) => [`${p.stage}:${p.step}`, p])).values()].sort(
        (a, b) =>
          STAGES.indexOf(a.stage) - STAGES.indexOf(b.stage) ||
          a.step_seq - b.step_seq ||
          a.step.localeCompare(b.step),
      );
      const units = new Map<string, TimingPoint[]>();
      for (const point of filtered) {
        const key = unitKey(point);
        const items = units.get(key) ?? [];
        items.push(point);
        units.set(key, items);
      }
      const chunksByDoc = new Map<string, Set<string>>();
      const docKey = (point: TimingPoint) => `${point.job_id}:${point.doc_id}`;
      for (const point of points)
        if (point.chunk_no !== null) {
          const chunks = chunksByDoc.get(docKey(point)) ?? new Set<string>();
          chunks.add(unitKey(point));
          chunksByDoc.set(docKey(point), chunks);
        }
      // 전체 단계 보기: Stage 를 step 으로 펼친 열. 값은 작업 안 같은 step 의 건당 중앙값.
      const stageSteps = stageView
        ? [...new Map(points.map((p) => [`${p.stage}:${p.step}`, p])).values()].sort(
            (a, b) =>
              STAGES.indexOf(a.stage) - STAGES.indexOf(b.stage) ||
              a.step_seq - b.step_seq ||
              a.step.localeCompare(b.step),
          )
        : [];
      const durations = new Map<string, number[]>();
      if (multiple)
        for (const point of points) {
          const key = `${point.job_id}|${point.stage}:${point.step}`;
          const values = durations.get(key) ?? [];
          values.push(point.duration_ms);
          durations.set(key, values);
        }
      const series = multiple
        ? jobs.map((job) => ({
            name: `#${job.job_id} ${job.title}`,
            type: "line" as const,
            connectNulls: true,
            showSymbol: true,
            symbolSize: 7,
            data: stageSteps.map(({ stage: stageId, step }) => {
              const values = durations.get(`${job.job_id}|${stageId}:${step}`);
              if (!values) return { value: null };
              const sorted = [...values].sort((a, b) => a - b);
              const median = quantile(sorted, 0.5);
              const stage = job.stages.find((s) => s.stage_id === stageId);
              const per =
                stageId === "semantic" ? "Chunk" : stageId === "relation" ? "작업" : "문서";
              return {
                value: median / 1000,
                jobId: job.job_id,
                stageId,
                tip: tooltip([
                  ["작업", job.title],
                  [`${per}당 중앙값`, elapsed(median)],
                  ["Step", step],
                  ["Stage", `${stageLabel(stageId)} (${stageId})`],
                  ["기록 수", `${sorted.length.toLocaleString()}건`],
                  ["합계", elapsed(sorted.reduce((sum, value) => sum + value, 0))],
                  ["최대", elapsed(sorted.at(-1))],
                  ["Stage 처리시간", elapsed(stage?.processing_ms)],
                  ["작업 ID", job.job_id],
                ]),
              };
            }),
          }))
        : [...units.values()].map((items) => {
            const first = items[0];
            const name = first.doc_id
              ? `${jobPrefix(first.job_id)}${first.doc_name || first.doc_id}(${first.doc_id.slice(0, 8)})${first.chunk_no === null ? "" : ` - ${first.section_id ? ` ${first.section_id}` : ""}${first.section_piece != null ? `/${first.section_piece}` : ""}`}`
              : `#${first.job_id} ${titles.get(first.job_id) ?? ""}`;
            return {
              name,
              type: "line" as const,
              // 문서가 건너뛴 step 은 점 없이 앞뒤 step 을 이어 선 끊김 방지.
              connectNulls: true,
              showSymbol: true,
              symbolSize: 7,
              data: steps.map((step) => {
                const point = items.find((p) => p.stage === step.stage && p.step === step.step);
                if (!point) return { value: null };
                if (!point.doc_id)
                  return {
                    value: point.duration_ms / 1000,
                    tip: tooltip([
                      ["작업", titles.get(point.job_id)],
                      ["처리시간", elapsed(point.duration_ms)],
                      ["Step", point.step],
                      ["Stage", `${stageLabel(point.stage)} (${point.stage})`],
                      ["단위", "작업 전체"],
                      ["작업 ID", point.job_id],
                    ]),
                  };
                const pairs: [string, unknown][] = [
                  [
                    "문서",
                    point.chunk_no == null
                      ? point.doc_name || point.doc_id
                      : `${point.doc_name || point.doc_id} · 청크 #${point.chunk_no}`,
                  ],
                  [
                    unit === "file" && point.stage === "semantic" ? "Chunk 시간 합계" : "처리시간",
                    elapsed(point.duration_ms),
                  ],
                  ["Step", point.step],
                  ["Stage", `${stageLabel(point.stage)} (${point.stage})`],
                  ["작업", titles.get(point.job_id)],
                ];
                if (point.chunk_no === null)
                  pairs.push(
                    ["문서 문자 수", point.file_length],
                    ["청크 수", chunksByDoc.get(docKey(point))?.size],
                  );
                else
                  pairs.push(
                    ["청크 번호", point.chunk_no],
                    ["청크 문자 수", point.chunk_length],
                    ["청크 재시도 수", point.chunk_retry_count],
                  );
                pairs.push([concurrencyLabel(point), point.concurrent_count]);
                pairs.push(
                  ["문서 크기", point.file_size == null ? null : formatBytes(point.file_size)],
                  ["작업 ID", point.job_id],
                  ["문서 ID", point.doc_id],
                );
                if (point.chunk_no !== null)
                  pairs.push(
                    ["섹션 ID", point.section_id || null],
                    ["섹션 내 조각", point.section_piece],
                  );
                return {
                  value: point.duration_ms / 1000,
                  docName: point.doc_name || point.doc_id,
                  tip: tooltip(pairs),
                };
              }),
            };
          });
      // 축 라벨은 step 이름만. Stage 는 전체 단계 보기의 배경 그룹과 표 머리 윗줄이 표시.
      const columnSteps = stageView ? stageSteps : steps;
      const columns = columnSteps.map((p) => p.step);
      const columnKeys = columnSteps.map((p) => `${p.stage}:${p.step}`);
      const columnStages = columnSteps.map((p) => p.stage);
      const groups: StageGroup[] = [];
      if (stageView)
        columnStages.forEach((stage, index) => {
          const last = groups.at(-1);
          if (last?.stage === stage) last.span += 1;
          else groups.push({ stage, start: index, span: 1 });
        });
      const crowded = columns.length > 4 || columns.some((label) => label.length > 14);
      const unitFirsts = [...units.values()].map((items) => items[0]);
      // 같은 문서명은 작업 · Chunk 가 달라도 같은 색. 표에서도 한 그룹으로 묶음.
      const fileNames = [
        ...new Set(unitFirsts.map((first) => (first.doc_id ? first.doc_name || first.doc_id : ""))),
      ];
      const rows = series.map((item, index) => {
        const first = unitFirsts[index];
        const colorIndex =
          multiple || !first.doc_id ? index : fileNames.indexOf(first.doc_name || first.doc_id);
        return {
          id: multiple ? String(jobs[index].job_id) : [...units.keys()][index],
          jobId: multiple ? jobs[index].job_id : first.job_id,
          name: item.name,
          /** 표의 첫 줄. 문서 행은 확장자를 남기는 말줄임 사용. 작업 단위 행은 `null`. */
          file: multiple || !first.doc_id ? null : first.doc_name || first.doc_id,
          /** 이름 정렬 기준. 문서명 → 작업 번호 → Chunk 번호 순. 작업 행은 작업 번호. */
          sortName:
            multiple || !first.doc_id
              ? `#${first?.job_id ?? jobs[index].job_id}`
              : `${first.doc_name || first.doc_id}\u0000${first.job_id}\u0000${first.chunk_no ?? ""}`,
          /** Chunk 행의 첫 줄. Chunk 번호 · 섹션/조각. 문서명은 둘째 줄로 내림. */
          chunk:
            multiple || first.chunk_no === null
              ? null
              : [
                  `Chunk #${first.chunk_no}`,
                  `${first.section_id ?? ""}${first.section_piece != null ? `/${first.section_piece}` : ""}` ||
                    null,
                ]
                  .filter(Boolean)
                  .join(" · "),
          /** 표의 둘째 줄. 작업 번호 · 문서 ID 앞 8자 · 섹션/조각. Chunk 행은 작업 번호 · 문서명. */
          detail: multiple
            ? null
            : !first.doc_id
              ? "작업 전체"
              : first.chunk_no !== null
                ? [jobs.length > 1 ? `#${first.job_id}` : null, first.doc_name || first.doc_id]
                    .filter(Boolean)
                    .join(" · ")
                : [
                    jobs.length > 1 ? `#${first.job_id}` : null,
                    first.doc_id.slice(0, 8),
                    first.chunk_no === null
                      ? null
                      : `${first.section_id ?? ""}${first.section_piece != null ? `/${first.section_piece}` : ""}` ||
                        null,
                  ]
                    .filter(Boolean)
                    .join(" · "),
          color: ECHARTS_THEME.categorical[colorIndex % ECHARTS_THEME.categorical.length],
          lineStyle: { width: 1 },
          values: item.data.map((point, column) => ({
            value: point.value,
            missing:
              multiple &&
              ["not_run", "standby", "running", "adopted"].includes(
                jobs[index].stages.find((stage) => stage.stage_id === columnStages[column])
                  ?.status ?? "",
              )
                ? "미실행"
                : "기록없음",
          })),
        };
      });
      // 관계 분석처럼 Job 단위 run 만 있는 Stage. 표 머리를 `작업` 으로 표기.
      const jobLevel = !stageView && rows.length > 0 && unitFirsts.every((first) => !first.doc_id);
      return { series, rows, columns, columnKeys, columnStages, groups, crowded, jobLevel };
    }, [jobs, points, unit, fileId, stageView, step]);
  /** step 하나만 보는 막대 차트. x축이 step 이 아니라 문서 · Chunk. */
  const barView = !stageView && Boolean(step);
  useEffect(() => {
    columnStageRef.current = barView ? [] : columnStages;
    groupRef.current = groups;
    columnClick.current = stageView
      ? (index) => onStage(columnStages[index])
      : barView
        ? null
        : (index) => onStep(columns[index]);
  });
  const listUnit = stageView || jobLevel ? "작업" : unit === "file" ? "문서" : "Chunk";
  /** 차트 y축 · 표 오른쪽 위 단위 문구. */
  const metric = stageView
    ? "Step별 건당 중앙값"
    : unit === "file" && points.some((point) => point.stage === "semantic")
      ? "Chunk 시간 합계"
      : "처리시간";
  // 범례 대신 아래 표의 체크박스로 series 표시 여부를 고름. 기본은 전부 표시.
  const [hidden, setHidden] = useState<ReadonlySet<string>>(() => new Set());
  const shownCount = rows.filter((row) => !hidden.has(row.id)).length;
  const toggleRow = (id: string, show: boolean) =>
    setHidden((current) => {
      const next = new Set(current);
      if (show) next.delete(id);
      else next.add(id);
      return next;
    });
  const [sort, setSort] = useState<TableSort | null>(null);
  const toggleSort = (key: TableSort["key"]) =>
    setSort((current) => {
      const first = key !== "name";
      if (current?.key !== key) return { key, desc: first };
      return current.desc === first ? { key, desc: !first } : null;
    });
  // 값이 없는 행은 정렬 방향과 무관하게 항상 아래.
  const sortedRows = useMemo(() => {
    // 정렬하지 않았을 때도 문서명 오름차순이 기본.
    const byName = (a: (typeof rows)[number], b: (typeof rows)[number]) =>
      a.sortName.localeCompare(b.sortName, "ko", { numeric: true });
    if (!sort || (sort.key !== "name" && sort.key >= columns.length)) return [...rows].sort(byName);
    const { key, desc } = sort;
    return [...rows].sort((a, b) => {
      if (key === "name") return (desc ? -1 : 1) * byName(a, b);
      const x = a.values[key].value;
      const y = b.values[key].value;
      if (x == null || y == null) return (x == null ? 1 : 0) - (y == null ? 1 : 0);
      return desc ? y - x : x - y;
    });
  }, [rows, columns.length, sort]);
  const boxView = boxPlot && !stageView && !barView && unit === "chunk";
  /** 이상치 점 클릭으로 강조한 표 행. */
  const [focused, setFocused] = useState<string | null>(null);
  /** 표 행 클릭으로 고른 series. 다시 누르면 해제. 선 차트에서만 사용. */
  const [picked, setPicked] = useState<string | null>(null);
  const option = useMemo(() => {
    const multiple = stageView;
    if (boxView) {
      // (step, 작업) 마다 상자 하나를 한 칸에 배치. 작업이 여럿이면 step 을 배경 그룹으로 묶음.
      // series 를 작업별로 나누면 상자 위치가 자동 오프셋되어 이상치 점과 어긋나기 때문.
      // 수염은 1.5×IQR(Tukey). 범위 밖 Chunk 는 이상치 점. 체크를 끈 Chunk 는 분포에서 제외.
      const shownRows = rows.filter((row) => !hidden.has(row.id));
      const jobIds = [...new Set(shownRows.map((row) => row.jobId))].sort((a, b) => a - b);
      const titles = new Map(jobs.map((job) => [job.job_id, job.title]));
      const grouped = jobIds.length > 1;
      const colorOf = (jobId: number) =>
        ECHARTS_THEME.categorical[jobIds.indexOf(jobId) % ECHARTS_THEME.categorical.length];
      const cells = columns.flatMap((stepName, column) =>
        jobIds.map((jobId) => ({ stepName, column, jobId })),
      );
      const boxes: unknown[] = [];
      const outliers: unknown[] = [];
      cells.forEach(({ stepName, column, jobId }, index) => {
        const members = shownRows
          .filter((row) => row.jobId === jobId && row.values[column].value != null)
          .map((row) => ({ row, value: row.values[column].value as number }))
          .sort((a, b) => a.value - b.value);
        if (!members.length) {
          boxes.push({ value: [] });
          return;
        }
        const values = members.map((member) => member.value);
        const [q1, median, q3, p95] = [0.25, 0.5, 0.75, 0.95].map((fraction) =>
          quantile(values, fraction),
        );
        const fence = 1.5 * (q3 - q1);
        const inside = values.filter((value) => value >= q1 - fence && value <= q3 + fence);
        const low = inside[0] ?? q1;
        const high = inside.at(-1) ?? q3;
        const far = members.filter(({ value }) => value < low || value > high);
        const color = colorOf(jobId);
        boxes.push({
          value: [low, q1, median, q3, high],
          itemStyle: { color: "transparent", borderColor: color },
          tip: tooltip([
            ["작업", `#${jobId} ${titles.get(jobId) ?? ""}`],
            ["중앙값", formatElapsed(median)],
            ["Step", stepName],
            ["Chunk 수", `${values.length.toLocaleString()}개`],
            ["사분위", `${formatElapsed(q1)} ~ ${formatElapsed(q3)}`],
            ["수염", `${formatElapsed(low)} ~ ${formatElapsed(high)}`],
            ["P95", formatElapsed(p95)],
            ["이상치", `${far.length.toLocaleString()}개`],
            ["최대", formatElapsed(values[values.length - 1])],
          ]),
        });
        // 박스 수염 밖의 이상치만 표시.
        const dots = members.filter(({ value }) => value < low || value > high);
        for (const { row, value } of dots)
          outliers.push({
            value: [index, value],
            rowId: row.id,
            itemStyle: { color: ECHARTS_THEME.destructive },
            symbolSize: 8,
            tip: tooltip([
              ["Chunk", row.chunk ?? row.name],
              ["처리시간", formatElapsed(value)],
              ["문서", row.detail ?? row.file ?? ""],
              ["Step", stepName],
              ["중앙값 대비", median > 0 ? `${(value / median).toFixed(1)}배` : "—"],
              ["이상치 기준", "Q1 − 1.5×IQR 미만 / Q3 + 1.5×IQR 초과"],
              ["", "클릭하면 아래 표의 행으로 이동"],
            ]),
          });
      });
      const pickedRow = shownRows.find((row) => row.id === picked);
      const pickedMarks = pickedRow
        ? cells.flatMap(({ stepName, column, jobId }, index) => {
            const value = pickedRow.values[column].value;
            return jobId === pickedRow.jobId && value != null
              ? [
                  {
                    value: [index, value],
                    tip: tooltip([
                      ["Chunk", pickedRow.chunk ?? pickedRow.name],
                      ["처리시간", formatElapsed(value)],
                      ["문서", pickedRow.detail ?? pickedRow.file ?? ""],
                      ["Step", stepName],
                    ]),
                  },
                ]
              : [];
          })
        : [];
      const stepGroups: StageGroup[] = grouped
        ? columns.map((stepName, column) => ({
            stage: stepName,
            start: column * jobIds.length,
            span: jobIds.length,
          }))
        : [];
      const itemTip = (params: { data?: { tip?: string } }) => params.data?.tip ?? "기록없음";
      return resolveCssVars(
        {
          animation: false,
          aria: { enabled: true },
          grid: {
            left: 40,
            right: GRID_RIGHT,
            top: grouped ? 56 : 40,
            bottom: ZOOM_SPACE,
            containLabel: true,
          },
          xAxis: [
            {
              type: "category",
              data: cells.map(({ column, jobId }) => `${column}:${jobId}`),
              name: grouped ? "작업" : "Step",
              nameTextStyle: { color: ECHARTS_THEME.mutedForeground },
              axisLabel: {
                interval: 0,
                color: ECHARTS_THEME.mutedForeground,
                formatter: (_: string, index: number) =>
                  grouped ? `#${cells[index].jobId}` : cells[index].stepName,
                ...((grouped ? cells.length > 12 : crowded) && {
                  rotate: 35,
                  width: 140,
                  overflow: "truncate",
                }),
              },
            },
            // step 그룹 배경 전용 숨은 축. category 띠 경계(i ± 0.5)에 맞춤.
            { type: "value", show: false, min: -0.5, max: Math.max(cells.length - 0.5, 0.5) },
          ],
          yAxis: { type: "value", name: metric, min: 0, axisLabel: secondsAxisLabel, ...Y_NAME },
          dataZoom: [
            { ...ZOOM_SLIDER, xAxisIndex: [0, 1], filterMode: "none" },
            { type: "inside", xAxisIndex: [0, 1], filterMode: "none" },
          ],
          tooltip: {
            padding: 8,
            trigger: "axis",
            confine: true,
            axisPointer: { type: "line", snap: true },
            formatter: (raw: unknown) => {
              const entries = (Array.isArray(raw) ? raw : [raw]) as {
                seriesType?: string;
                data?: { tip?: string };
              }[];
              return (
                entries.find((entry) => entry.seriesType === "boxplot")?.data?.tip ??
                entries.find((entry) => entry.data?.tip)?.data?.tip ??
                "기록없음"
              );
            },
          },
          series: [
            {
              type: "boxplot",
              boxWidth: [8, 36],
              tooltip: { trigger: "item", formatter: itemTip },
              data: boxes,
            },
            {
              type: "scatter",
              z: 4,
              tooltip: { trigger: "item", formatter: itemTip },
              data: outliers,
            },
            // 표에서 고른 Chunk 의 step 별 위치. 상자 안 어디쯤인지 표시.
            {
              type: "scatter",
              z: 6,
              symbol: "diamond",
              symbolSize: 12,
              tooltip: { trigger: "item", formatter: itemTip },
              itemStyle: {
                color: ECHARTS_THEME.foreground,
                borderColor: ECHARTS_THEME.card,
                borderWidth: 1.5,
              },
              data: pickedMarks,
            },
            {
              type: "line",
              lineStyle: { width: 1 },
              xAxisIndex: 1,
              data: [],
              silent: true,
              markArea: {
                silent: true,
                label: {
                  position: "insideTop" as const,
                  distance: -18,
                  color: ECHARTS_THEME.mutedForeground,
                  fontWeight: 600,
                  width: 140,
                  overflow: "truncate" as const,
                },
                data: groupAreas(stepGroups, null),
              },
            },
          ],
        } as EChartsOption,
        dark ? "dark" : "light",
      );
    }
    if (barView) {
      // step 하나: 문서 · Chunk 마다 막대 하나. 색은 표의 색 점과 같음.
      // 같은 문서명은 x축에서 붙여 놓음. 라벨은 문서명, 작업 · 문서 ID · 섹션은 툴팁에서 구분.
      const order = new Map<string, number>();
      for (const row of rows)
        if (!order.has(row.file ?? row.id)) order.set(row.file ?? row.id, order.size);
      const visible = rows
        .flatMap((row, index) =>
          hidden.has(row.id) ? [] : [{ row, point: series[index].data[0] }],
        )
        .sort(
          (a, b) =>
            (order.get(a.row.file ?? a.row.id) ?? 0) - (order.get(b.row.file ?? b.row.id) ?? 0),
        );
      // x축 묶음 규칙.
      // - 문서 여러 개 · 작업 여러 개: 작업별 묶음(배경 위 작업 이름). 막대 라벨은 문서명(· Chunk).
      // - 문서 여러 개 · 작업 하나: 문서명 묶음. 묶음 가운데 막대에만 문서명.
      // - 문서 하나: 묶음 없음. 문서명은 위치 표시에 있으므로 막대 라벨은 작업 또는 Chunk.
      const titles = new Map(jobs.map((job) => [job.job_id, job.title]));
      const docName = (row: (typeof rows)[number]) => row.file ?? row.name;
      const jobName = (jobId: number) => `#${jobId} ${titles.get(jobId) ?? ""}`;
      const jobCount = new Set(visible.map(({ row }) => row.jobId)).size;
      const singleDoc =
        new Set(visible.map(({ row }) => docName(row))).size === 1 && visible.length > 1;
      const byJob = !singleDoc && jobCount > 1;
      const labels = new Map<string, string>();
      /** 이어지는 같은 키의 막대 묶음. 배경 그룹과 묶음 라벨의 재료. */
      const runsOf = (keyOf: (row: (typeof rows)[number]) => string) => {
        const result: StageGroup[] = [];
        visible.forEach(({ row }, index) => {
          const key = keyOf(row);
          const last = result.at(-1);
          if (last?.stage === key) last.span += 1;
          else result.push({ stage: key, start: index, span: 1 });
        });
        return result;
      };
      let backgroundGroups: StageGroup[];
      if (byJob) {
        visible.sort(
          (a, b) =>
            a.row.jobId - b.row.jobId ||
            a.row.sortName.localeCompare(b.row.sortName, "ko", { numeric: true }),
        );
        backgroundGroups = runsOf((row) => jobName(row.jobId));
        for (const { row } of visible)
          labels.set(row.id, row.chunk ? `${docName(row)} · ${row.chunk}` : docName(row));
      } else if (singleDoc) {
        backgroundGroups = [];
        for (const { row } of visible)
          labels.set(
            row.id,
            row.chunk
              ? jobCount > 1
                ? `#${row.jobId} · ${row.chunk}`
                : row.chunk
              : jobName(row.jobId),
          );
      } else {
        backgroundGroups = runsOf(docName);
        for (const group of backgroundGroups)
          for (let index = group.start; index < group.start + group.span; index += 1)
            labels.set(
              visible[index].row.id,
              index === group.start + Math.floor((group.span - 1) / 2) ? group.stage : "",
            );
      }
      const groupLabel = byJob;
      /** 실제로 글자가 찍히는 라벨 수. 문서명 묶음 라벨은 묶음당 하나. */
      const shownLabels = byJob || singleDoc ? visible.length : backgroundGroups.length;
      const axisName = singleDoc
        ? unit === "chunk"
          ? "Chunk"
          : "작업"
        : unit === "chunk"
          ? "Chunk"
          : "문서";
      return resolveCssVars(
        {
          animation: false,
          aria: { enabled: true },
          grid: {
            left: 40,
            right: GRID_RIGHT,
            top: groupLabel ? 56 : 40,
            bottom: ZOOM_SPACE,
            containLabel: true,
          },
          xAxis: [
            {
              type: "category",
              // 문서명이 겹칠 수 있어 행 id 로 구분하고 라벨만 문서명.
              data: visible.map(({ row }) => row.id),
              name: axisName,
              nameTextStyle: { color: ECHARTS_THEME.mutedForeground },
              // 라벨 hover 시 잘리지 않은 문서명을 툴팁으로 표시.
              triggerEvent: true,
              tooltip: { show: true },
              axisLabel: {
                interval: 0,
                color: ECHARTS_THEME.mutedForeground,
                formatter: (id: string) => labels.get(id) ?? "",
                // 라벨이 많으면 기울여 겹침 방지. 그래도 겹치는 라벨은 숨기고 툴팁으로 확인.
                ...(shownLabels > 6
                  ? { rotate: 40, width: 110 }
                  : { width: Math.max(60, Math.min(160, 900 / Math.max(shownLabels, 1))) }),
                overflow: "truncate",
                hideOverlap: true,
              },
            },
            // 문서 묶음 배경 전용 숨은 축. category 띠 경계(i ± 0.5)에 맞춤.
            { type: "value", show: false, min: -0.5, max: Math.max(visible.length - 0.5, 0.5) },
          ],
          yAxis: {
            type: "value",
            name: `${step} · ${metric}`,
            min: 0,
            axisLabel: secondsAxisLabel,
            ...Y_NAME,
          },
          dataZoom: [
            { ...ZOOM_SLIDER, xAxisIndex: [0, 1], filterMode: "none" },
            { type: "inside", xAxisIndex: [0, 1], filterMode: "none" },
          ],
          tooltip: {
            padding: 8,
            // 막대가 낮거나 없는 칸도 칸 전체 hover 로 툴팁 표시. 칸은 음영으로 강조.
            trigger: "axis",
            axisPointer: { type: "line", snap: true },
            confine: true,
            formatter: (params: unknown) => {
              if (Array.isArray(params)) {
                const bar = (params as { data?: { tip?: string } }[]).find(
                  (item) => item.data?.tip,
                );
                return bar?.data?.tip ?? "기록없음";
              }
              const { componentType, value, data } = params as {
                componentType?: string;
                value?: string;
                data?: { tip?: string };
              };
              if (componentType !== "xAxis") return data?.tip ?? "기록없음";
              if (singleDoc || byJob) {
                const row = visible.find((item) => item.row.id === value)?.row;
                const label = labels.get(String(value)) ?? "";
                return escapeHtml(byJob && row ? `${jobName(row.jobId)} · ${label}` : label);
              }
              const name = visible.find(({ row }) => row.id === value)?.row;
              const label = name?.file ?? name?.name ?? "";
              const count = visible.filter(({ row }) => (row.file ?? row.name) === label).length;
              return escapeHtml(count > 1 ? `${label} · ${count}건` : label);
            },
          },
          series: [
            {
              type: "bar",
              barMaxWidth: 28,
              // hover 한 막대만 남기고 나머지는 흐리게. 표에서 고른 행 외에는 회색.
              emphasis: { focus: "self" as const },
              blur: { itemStyle: { opacity: 0.25 } },
              data: visible.map(({ row, point }) => {
                const dim = picked !== null && picked !== row.id;
                return {
                  ...point,
                  itemStyle: {
                    color: dim ? ECHARTS_THEME.mutedForeground : row.color,
                    opacity: dim ? 0.35 : 1,
                    ...(picked === row.id && {
                      borderColor: ECHARTS_THEME.foreground,
                      borderWidth: 1.5,
                    }),
                  },
                };
              }),
            },
            // 문서 묶음 배경. 이름은 x축 라벨이 표시하므로 배경 글자 없음.
            {
              type: "line",
              xAxisIndex: 1,
              data: [],
              lineStyle: { width: 1 },
              silent: true,
              markArea: {
                silent: true,
                label: groupLabel
                  ? {
                      position: "insideTop" as const,
                      distance: -18,
                      color: ECHARTS_THEME.mutedForeground,
                      fontWeight: 600,
                      width: 160,
                      overflow: "truncate" as const,
                    }
                  : { show: false },
                data: groupAreas(backgroundGroups, null),
              },
            },
          ],
        } as EChartsOption,
        dark ? "dark" : "light",
      );
    }
    return resolveCssVars(
      {
        animation: false,
        aria: { enabled: true },
        // 라벨 길이에 맞춰 아래 여백을 잡아 회전 라벨과 slider 의 겹침 방지.
        grid: {
          left: 40,
          right: GRID_RIGHT,
          top: multiple ? 56 : 40,
          bottom: ZOOM_SPACE,
          containLabel: true,
        },
        xAxis: [
          {
            type: "category",
            // step 이름이 Stage 사이에 겹칠 수 있어 `stage:step` 키로 구분하고 라벨만 step 이름.
            data: columnKeys,
            name: "Step",
            nameTextStyle: { color: ECHARTS_THEME.mutedForeground },
            tooltip: { show: true },
            axisLabel: {
              interval: 0,
              color: ECHARTS_THEME.mutedForeground,
              formatter: (key: string) => key.slice(key.indexOf(":") + 1),
              ...(crowded && { rotate: 35, width: 140, overflow: "truncate" }),
            },
            // 축 라벨도 클릭 대상. 전체 단계는 Stage 그룹, Step 보기는 step 한 칸을 hover 강조.
            triggerEvent: true,
            ...(!multiple && {
              axisPointer: {
                show: true,
                type: "line",
                triggerTooltip: true,
                label: { show: false },
              },
            }),
          },
          // Stage 그룹 배경 전용 숨은 축. category 띠 경계(i ± 0.5)에 맞춰 배경을 칠하기 위함.
          {
            type: "value",
            show: false,
            min: -0.5,
            max: Math.max(columnKeys.length - 0.5, 0.5),
          },
        ],
        yAxis: {
          type: "value",
          name: metric,
          min: 0,
          axisLabel: secondsAxisLabel,
          ...Y_NAME,
        },
        dataZoom: [
          { ...ZOOM_SLIDER, xAxisIndex: [0, 1], filterMode: "none" },
          { type: "inside", xAxisIndex: [0, 1], filterMode: "none" },
        ],
        tooltip: {
          padding: 8,
          trigger: "axis",
          axisPointer: { type: "line", snap: true, lineStyle: { type: "dashed", width: 1 } },
          confine: true,
          formatter: (params: unknown) => {
            if (Array.isArray(params)) {
              const entries = (
                params as {
                  seriesName?: string;
                  axisValue?: string;
                  value?: unknown;
                  data?: { value?: unknown };
                }[]
              )
                .map((entry) => ({
                  name: entry.seriesName ?? "",
                  key: entry.axisValue ?? "",
                  value: entry.data?.value ?? entry.value,
                }))
                .filter(
                  (entry): entry is { name: string; key: string; value: number } =>
                    typeof entry.value === "number" && Number.isFinite(entry.value),
                )
                .sort((a, b) => b.value - a.value);
              if (!entries.length) return "기록없음";
              const key = entries[0].key;
              return `<div style="max-height:320px;overflow:auto;min-width:220px"><strong>${escapeHtml(`${stageLabel(key.split(":")[0])} / ${key.slice(key.indexOf(":") + 1)}`)}</strong>${entries
                .slice(0, 5)
                .map(
                  (entry) =>
                    `<div style="display:flex;justify-content:space-between;gap:20px"><span>${escapeHtml(entry.name)}</span><b>${escapeHtml(formatElapsed(entry.value))}</b></div>`,
                )
                .join(
                  "",
                )}${entries.length > 5 ? `<div style="margin-top:6px;opacity:.65">외 ${entries.length - 5}건</div>` : ""}</div>`;
            }
            const { componentType, value, data } = params as {
              componentType?: string;
              value?: string;
              data?: { tip?: string };
            };
            if (componentType !== "xAxis") return data?.tip ?? "기록없음";
            // 축 라벨 hover: 잘리지 않은 `Stage · step`.
            const key = String(value ?? "");
            const stageId = key.slice(0, key.indexOf(":"));
            return escapeHtml(`${stageLabel(stageId)} · ${key.slice(key.indexOf(":") + 1)}`);
          },
        },
        // 숨긴 series 를 빼도 색이 바뀌지 않도록 표의 색 점과 같은 색을 고정.
        series: [
          ...series.flatMap((item, index) =>
            hidden.has(rows[index].id)
              ? []
              : [
                  (() => {
                    // 표에서 고른 행은 굵게 위로, 나머지는 회색으로 뒤에 깔아 구분.
                    const dim = picked !== null && picked !== rows[index].id;
                    const color = dim ? ECHARTS_THEME.mutedForeground : rows[index].color;
                    return {
                      ...item,
                      tooltip: { trigger: "axis" as const },
                      z: picked === rows[index].id ? 5 : dim ? 1 : 2,
                      itemStyle: { color, opacity: dim ? 0.35 : 1 },
                      lineStyle: {
                        color,
                        width: picked === rows[index].id ? 3 : 1,
                        opacity: dim ? 0.35 : 1,
                      },
                      // hover 한 선만 남기고 나머지는 흐리게.
                      emphasis: { focus: "series" as const, lineStyle: { width: 3 } },
                      blur: { lineStyle: { opacity: 0.15 }, itemStyle: { opacity: 0.15 } },
                    };
                  })(),
                ],
          ),
          // Stage 그룹 배경과 이름. 클릭을 막지 않도록 silent.
          ...series.flatMap((item, index) =>
            hidden.has(rows[index].id)
              ? []
              : [
                  {
                    type: "scatter" as const,
                    name: item.name,
                    symbolSize: 7,
                    z: 7,
                    // 원래 line 심볼을 유지하고 이 시리즈는 상세 tooltip의 hit 영역만 담당.
                    itemStyle: { opacity: 0 },
                    emphasis: { disabled: true, itemStyle: { opacity: 0 } },
                    tooltip: {
                      trigger: "item" as const,
                      formatter: (raw: unknown) =>
                        (raw as { data?: { tip?: string } }).data?.tip ?? "",
                    },
                    data: item.data.flatMap((point, column) =>
                      point.value == null ? [] : [{ ...point, value: [column, point.value] }],
                    ),
                  },
                ],
          ),
          ...(multiple && groups.length
            ? [
                {
                  type: "line" as const,
                  id: GROUP_SERIES,
                  xAxisIndex: 1,
                  data: [],
                  silent: true,
                  markArea: {
                    silent: true,
                    label: {
                      position: "insideTop" as const,
                      distance: -18,
                      color: ECHARTS_THEME.mutedForeground,
                      fontWeight: 600,
                    },
                    data: groupAreas(groups, null),
                  },
                },
              ]
            : []),
        ],
      } as EChartsOption,
      dark ? "dark" : "light",
    );
  }, [
    series,
    rows,
    columns,
    columnKeys,
    groups,
    crowded,
    hidden,
    stageView,
    barView,
    boxView,
    jobs,
    unit,
    step,
    metric,
    picked,
    dark,
  ]);
  /**
   * 박스플롯과 같은 1.5×IQR 경계. 키는 `작업:열 위치`.
   *
   * @remarks
   * 차트처럼 체크를 끈 행은 분포에서 제외. 표의 빨간 값과 차트의 빨간 점을 일치시키기 위함.
   */
  const tailCut = useMemo(() => {
    const cut = new Map<string, { low: number; high: number }>();
    if (!boxView) return cut;
    const shownRows = rows.filter((row) => !hidden.has(row.id));
    for (const jobId of new Set(shownRows.map((row) => row.jobId)))
      columns.forEach((_, column) => {
        const values = shownRows
          .filter((row) => row.jobId === jobId)
          .map((row) => row.values[column].value)
          .filter((value): value is number => value != null)
          .sort((a, b) => a - b);
        if (values.length) {
          const q1 = quantile(values, 0.25),
            q3 = quantile(values, 0.75);
          const fence = 1.5 * (q3 - q1);
          cut.set(`${jobId}:${column}`, { low: q1 - fence, high: q3 + fence });
        }
      });
    return cut;
  }, [boxView, rows, hidden, columns]);
  const overTail = (row: (typeof rows)[number], column: number) => {
    const value = row.values[column].value;
    const cut = tailCut.get(`${row.jobId}:${column}`);
    return value != null && cut != null && (value < cut.low || value > cut.high);
  };
  const tailRow = (row: (typeof rows)[number]) =>
    !hidden.has(row.id) && row.values.some((_, column) => overTail(row, column));
  const [tailOnly, setTailOnly] = useState(false);
  const tailFilter = boxView && tailOnly;
  /** 같은 문서명끼리 묶은 표 그룹. 그룹 · 그룹 안 순서는 정렬 결과를 따름. 1건이면 머리 없음. */
  const tableGroups = useMemo(() => {
    const byName = new Map<string, typeof sortedRows>();
    for (const row of tailFilter ? sortedRows.filter(tailRow) : sortedRows) {
      const key = row.file ?? `row:${row.id}`;
      byName.set(key, [...(byName.get(key) ?? []), row]);
    }
    return [...byName].map(([key, members]) => ({
      key,
      name: members.length > 1 ? members[0].file : null,
      rows: members,
    }));
    // tailRow 는 tailCut · hidden 에서 파생.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sortedRows, tailFilter, tailCut, hidden]);
  const toggleRows = (ids: string[], show: boolean) =>
    setHidden((current) => {
      const next = new Set(current);
      for (const id of ids) {
        if (show) next.delete(id);
        else next.add(id);
      }
      return next;
    });
  return (
    <div className="space-y-4">
      {stageView && (
        <div className="space-y-2">
          <p className="text-muted-foreground text-xs">
            그래프 값은 Stage 처리시간이 아니라 step별 1건당 중앙값입니다. 점을 누르면 그 작업만,
            배경을 누르면 선택한 작업 전체의 Stage 상세로 이동합니다.
          </p>
        </div>
      )}
      {boxView && (
        <p className="text-muted-foreground text-right text-xs">
          <span className="text-destructive font-medium">빨간 점</span>은 수염 밖
          이상치(1.5×IQR)입니다. 점을 누르면 아래 표의 행으로 이동합니다.
        </p>
      )}
      <EChart
        option={option}
        height={460}
        onChartReady={bindStageClick}
        onEvents={{
          click: (event) => {
            if (event.componentType === "xAxis") {
              const key = String(event.value);
              const stageId = key.split(":")[0];
              if (stageView && STAGES.includes(stageId)) onStage(stageId);
              else if (!stageView && !barView) onStep(key.slice(key.indexOf(":") + 1));
              return;
            }
            const data = event.data as
              { jobId?: number; stageId?: string; docName?: string } | undefined;
            const rowId = (event.data as { rowId?: string } | undefined)?.rowId;
            if (rowId) {
              setFocused(rowId);
              setPicked(rowId);
              document
                .getElementById(rowDomId(rowId))
                ?.scrollIntoView({ behavior: "smooth", block: "center" });
              return;
            }
            if (data?.jobId && data.stageId) onJob(data.jobId, data.stageId);
            else if (data?.docName && !fileId) onFile(data.docName);
          },
        }}
      />
      {picked &&
        !stageView &&
        (() => {
          const selected = rows.find((row) => row.id === picked);
          if (!selected) return null;
          return (
            <section
              className="bg-muted/20 space-y-3 rounded-lg border p-4"
              aria-label="선택 기록 비교"
            >
              <div className="flex items-center justify-between gap-3">
                <h3 className="font-medium">
                  {selected.chunk || selected.name} · {selected.detail}
                </h3>
                <button type="button" className="text-sm underline" onClick={() => setPicked(null)}>
                  선택 해제
                </button>
              </div>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Step</TableHead>
                    <TableHead>선택 기록</TableHead>
                    <TableHead>현재 목록 중앙값</TableHead>
                    <TableHead>p95</TableHead>
                    <TableHead>표본 수</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {columns.map((column, index) => {
                    const values = rows
                      .map((row) => row.values[index]?.value)
                      .filter((value): value is number => value != null)
                      .sort((a, b) => a - b);
                    return (
                      <TableRow key={columnKeys[index]}>
                        <TableCell>{column}</TableCell>
                        <TableCell>
                          {selected.values[index]?.value == null
                            ? "미기록"
                            : formatElapsed(selected.values[index].value!)}
                        </TableCell>
                        <TableCell>
                          {values.length ? formatElapsed(quantile(values, 0.5)) : "미기록"}
                        </TableCell>
                        <TableCell>
                          {values.length >= 5 ? formatElapsed(quantile(values, 0.95)) : "표본 부족"}
                        </TableCell>
                        <TableCell>{values.length}</TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </section>
          );
        })()}
      <div className="space-y-2">
        <div className="flex items-center justify-between text-sm">
          <h3 className="font-medium">
            {listUnit} 목록 · {rows.length}개
            {shownCount < rows.length && (
              <span className="text-muted-foreground font-normal"> · 차트 표시 {shownCount}개</span>
            )}
          </h3>
          <div className="flex items-center gap-3">
            {boxView && (
              <label className="flex items-center gap-1.5 text-xs">
                <Checkbox
                  checked={tailOnly}
                  onCheckedChange={(checked) => setTailOnly(checked === true)}
                />
                <span className="text-destructive font-medium">이상치</span>만 보기 ·{" "}
                {rows.filter(tailRow).length}개
              </label>
            )}
            <span className="text-muted-foreground">{metric}</span>
          </div>
        </div>
        <div className="max-h-96 overflow-auto rounded-lg border">
          <Table>
            <TableHeader>
              {stageView && groups.length > 0 && (
                <TableRow>
                  <TableHead colSpan={2} />
                  {groups.map((group) => (
                    <TableHead
                      key={group.stage}
                      colSpan={group.span}
                      className="border-l text-center font-semibold"
                    >
                      {stageLabel(group.stage)}
                    </TableHead>
                  ))}
                </TableRow>
              )}
              <TableRow>
                <TableHead className="w-10">
                  <Checkbox
                    aria-label="전체 차트에 표시"
                    disabled={!rows.length}
                    checked={
                      shownCount === rows.length && rows.length > 0
                        ? true
                        : shownCount
                          ? "indeterminate"
                          : false
                    }
                    onCheckedChange={(checked) =>
                      setHidden(checked === true ? new Set() : new Set(rows.map((row) => row.id)))
                    }
                  />
                </TableHead>
                <SortableHead
                  label={listUnit === "Chunk" ? "문서 / Chunk" : listUnit}
                  sort={sort}
                  sortKey="name"
                  onSort={toggleSort}
                />
                {columns.map((column, index) => (
                  <SortableHead
                    key={columnKeys[index]}
                    className={cn(
                      "whitespace-nowrap text-right",
                      stageView && groups.some((group) => group.start === index) && "border-l",
                    )}
                    label={column}
                    sort={sort}
                    sortKey={index}
                    onSort={toggleSort}
                  />
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {tableGroups.map((group) => {
                const ids = group.rows.map((row) => row.id);
                const shown = ids.filter((id) => !hidden.has(id)).length;
                return (
                  <Fragment key={group.key}>
                    {group.name && (
                      <TableRow className="bg-muted/40 hover:bg-muted/40">
                        <TableCell>
                          <Checkbox
                            aria-label={`${group.name} 묶음 차트에 표시`}
                            checked={shown === ids.length ? true : shown ? "indeterminate" : false}
                            onCheckedChange={(checked) => toggleRows(ids, checked === true)}
                          />
                        </TableCell>
                        <TableCell colSpan={columns.length + 1} className="max-w-72 font-semibold">
                          <div className="flex min-w-0 items-center gap-2">
                            <span
                              className="inline-block size-2 shrink-0 rounded-full"
                              style={{ backgroundColor: group.rows[0].color }}
                              aria-hidden="true"
                            />
                            <TruncatedFilename name={group.name} />
                            <span className="text-muted-foreground shrink-0 text-xs font-normal">
                              {ids.length}개
                            </span>
                          </div>
                        </TableCell>
                      </TableRow>
                    )}
                    {group.rows.map((row) => (
                      <TableRow
                        key={row.id}
                        id={rowDomId(row.id)}
                        aria-selected={picked === row.id}
                        onClick={(event) => {
                          // 체크박스 · 링크 클릭은 각자 처리.
                          if ((event.target as HTMLElement).closest("button, a, input")) return;
                          setPicked((current) => (current === row.id ? null : row.id));
                        }}
                        className={cn(
                          "cursor-pointer",
                          picked === row.id && "bg-primary/10 hover:bg-primary/15",
                          hidden.has(row.id) && "text-muted-foreground",
                          focused === row.id && "bg-primary/10 ring-primary ring-1 ring-inset",
                          group.name && "[&>td:nth-child(2)]:pl-8",
                        )}
                      >
                        <TableCell>
                          <Checkbox
                            aria-label={`${row.name} 차트에 표시`}
                            checked={!hidden.has(row.id)}
                            onCheckedChange={(checked) => toggleRow(row.id, checked === true)}
                          />
                        </TableCell>
                        {/* 긴 이름은 폭을 고정하지 않고 말줄임. 전체 이름은 title 로 확인. */}
                        <TableCell className="max-w-72 font-medium">
                          <div className="flex min-w-0 items-center gap-2">
                            <span
                              className={cn(
                                "inline-block size-2 shrink-0 rounded-full",
                                hidden.has(row.id) && "opacity-30",
                              )}
                              // 차트와 같은 기준. Step 하나라도 수염 밖이면 빨강.
                              style={{
                                backgroundColor: tailRow(row) ? "var(--destructive)" : row.color,
                              }}
                              aria-hidden="true"
                            />
                            <div className="min-w-0">
                              {row.chunk ? (
                                <span className="block truncate" title={row.name}>
                                  {row.chunk}
                                </span>
                              ) : row.file ? (
                                <TruncatedFilename name={row.file} />
                              ) : (
                                <span className="block truncate" title={row.name}>
                                  {row.name}
                                </span>
                              )}
                              {row.detail && (
                                <span className="text-muted-foreground block truncate text-xs font-normal">
                                  {row.detail}
                                </span>
                              )}
                            </div>
                          </div>
                        </TableCell>
                        {row.values.map((point, column) => (
                          <TableCell
                            key={columnKeys[column]}
                            className={cn(
                              "whitespace-nowrap text-right tabular-nums",
                              overTail(row, column) && "text-destructive font-medium",
                              stageView &&
                                groups.some((group) => group.start === column) &&
                                "border-l",
                            )}
                          >
                            {point.value == null ? point.missing : formatElapsed(point.value)}
                          </TableCell>
                        ))}
                      </TableRow>
                    ))}
                  </Fragment>
                );
              })}
            </TableBody>
          </Table>
        </div>
      </div>
    </div>
  );
}
