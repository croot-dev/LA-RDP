"use client";

import { useQuery } from "@tanstack/react-query";
import type { EChartsOption } from "echarts";
import { GraphChart } from "echarts/charts";
import { MaximizeIcon, MinusIcon, PlusIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { EChart } from "@/components/ardp/echarts";
import { MultiSelect } from "@/components/ardp/multi-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { TermDetail } from "@/lib/api/terms";
import { echarts } from "@/lib/charts/echarts";

import { domainsQueryOptions, getDomainLabel } from "../../../_lib/domains";
import { getExpressionTypeLabel, STATUS_OPTIONS, STATUS_STYLE } from "../term-ui";
import {
  createTermGraphOption,
  getTermGraphHeight,
  MAX_HEIGHT,
  MAX_ZOOM,
  MIN_ZOOM,
} from "./term-graph-options";

echarts.use([GraphChart]);

const ZOOM_STEP = 0.25;
const INITIAL_ZOOM = 1;
const ALL_STATUSES = STATUS_OPTIONS.map((option) => option.code);

function clampZoom(zoom: number) {
  return Math.min(MAX_ZOOM, Math.max(MIN_ZOOM, zoom));
}

/** OS의 동작 줄이기 설정을 구독하고 변경 시 함께 갱신한다. */
function useReducedMotion() {
  const [reduced, setReduced] = useState(false);
  useEffect(() => {
    const media = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setReduced(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return reduced;
}

/** 빈 그래프에서 내용이 생길 때도 크기 관찰을 시작한다. */
function useGraphViewport(hasExpressions: boolean) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(640);
  useEffect(() => {
    const viewport = ref.current;
    if (!viewport) return;
    const update = () => setWidth(viewport.clientWidth);
    update();
    const observer = new ResizeObserver(update);
    observer.observe(viewport);
    return () => observer.disconnect();
  }, [hasExpressions]);
  return { ref, width };
}

function filterExpressions(term: TermDetail, query: string, statuses: string[]) {
  const keyword = query.trim().toLocaleLowerCase();
  return term.expressions.filter(
    (expression) =>
      statuses.includes(expression.status) &&
      (!keyword ||
        [
          expression.expression,
          expression.expression_type,
          getExpressionTypeLabel(expression.expression_type),
        ].some((value) => value.toLocaleLowerCase().includes(keyword))),
  );
}

/** 세 버튼의 모양은 공유하고 동작·활성 조건만 다르게 둔다. */
function ZoomControls({
  zoom,
  viewChanged,
  onStep,
  onReset,
}: {
  zoom: number;
  viewChanged: boolean;
  onStep: (delta: number) => void;
  onReset: () => void;
}) {
  const controls = [
    { label: "확대", Icon: PlusIcon, disabled: zoom >= MAX_ZOOM, onClick: () => onStep(ZOOM_STEP) },
    {
      label: "축소",
      Icon: MinusIcon,
      disabled: zoom <= MIN_ZOOM,
      onClick: () => onStep(-ZOOM_STEP),
    },
    { label: "원래 크기로", Icon: MaximizeIcon, disabled: !viewChanged, onClick: onReset },
  ];
  return (
    <div className="absolute right-2 top-2 flex gap-1 rounded-md bg-white/85 p-0.5 backdrop-blur-sm">
      {controls.map(({ label, Icon, disabled, onClick }) => (
        <Button
          key={label}
          type="button"
          variant="outline"
          size="icon"
          className="size-7"
          disabled={disabled}
          onClick={onClick}
          aria-label={label}
        >
          <Icon className="size-3.5" />
        </Button>
      ))}
    </div>
  );
}

/** {@link TermGraph} 의 props. */
export interface TermGraphProps {
  term: TermDetail;
  /** 표현 노드를 선택했을 때 상세 표의 같은 표현으로 이동한다. */
  onExpressionSelect?: (expressionId: number) => void;
}

/**
 * 표준용어와 변형표현의 관계도. 중심에 용어, 주변에 표현을 두는 hub-and-spoke.
 *
 * @remarks
 * 겹치지 않는 시작 좌표에서 힘 배치로 자연스럽게 이동한다. 1~2개는 고정 배치한다.
 *
 * 드래그로 그래프 이동, 휠로 확대. 확대 버튼은 차트 위에 떠 있어 세로를 차지하지 않음.
 */
export function TermGraph({ term, onExpressionSelect }: TermGraphProps) {
  const hasExpressions = term.expressions.length > 0;
  // 툴팁의 Domain 표시명.
  const domains = useQuery(domainsQueryOptions);
  const { ref: viewportRef, width: viewportWidth } = useGraphViewport(hasExpressions);
  const reduceMotion = useReducedMotion();
  const [zoom, setZoom] = useState(INITIAL_ZOOM);
  const [query, setQuery] = useState("");
  const [statuses, setStatuses] = useState<string[]>(ALL_STATUSES);
  const [chartKey, setChartKey] = useState(0);
  const [viewChanged, setViewChanged] = useState(false);
  const [keyboardIndex, setKeyboardIndex] = useState(0);
  // 줌을 한 번이라도 만졌는지. 등장 애니메이션을 첫 렌더에만 재생하기 위한 값.
  const [zoomed, setZoomed] = useState(false);

  useEffect(() => {
    setQuery("");
    setStatuses(ALL_STATUSES);
    setZoom(INITIAL_ZOOM);
    setZoomed(false);
    setViewChanged(false);
    setKeyboardIndex(0);
  }, [term.term_id]);

  const filteredTerm = useMemo(
    () => ({ ...term, expressions: filterExpressions(term, query, statuses) }),
    [query, statuses, term],
  );
  const expressionCount = filteredTerm.expressions.length;
  const filterKey = `${query}:${statuses.join(",")}`;
  const height = Math.min(MAX_HEIGHT, getTermGraphHeight(expressionCount));
  const domainLabel = getDomainLabel(domains.data, term.domain_cd);
  const baseOption = useMemo(
    () => createTermGraphOption(filteredTerm, { width: viewportWidth, height }, domainLabel),
    [filteredTerm, viewportWidth, height, domainLabel],
  );
  const option = useMemo<EChartsOption>(
    () => ({
      ...baseOption,
      // notMerge로 교체할 때 확대 조작 이후에는 등장 애니메이션을 재생하지 않는다.
      animation: !zoomed && !reduceMotion,
      series: [
        {
          ...baseOption.series[0],
          zoom,
          force: { ...baseOption.series[0].force, layoutAnimation: !reduceMotion },
        },
      ],
    }),
    [baseOption, reduceMotion, zoom, zoomed],
  );
  const onEvents = useMemo(
    () => ({
      graphroam: (params: Record<string, unknown>) => {
        setViewChanged(true);
        setZoomed(true);
        // 이동 이벤트에는 배율이 없다. 휠 배율을 버튼의 확대 상태와 동기화한다.
        const factor = params.zoom;
        if (typeof factor !== "number" || !Number.isFinite(factor) || factor <= 0) return;
        setZoom((current) => clampZoom(current * factor));
      },
      click: (params: Record<string, unknown>) => {
        if (params.dataType !== "node" || !onExpressionSelect) return;
        const data = params.data;
        if (!data || typeof data !== "object" || !("id" in data)) return;
        const expressionId = Number(data.id);
        if (Number.isInteger(expressionId)) onExpressionSelect(expressionId);
      },
    }),
    [onExpressionSelect],
  );

  const step = (delta: number) => {
    setZoomed(true);
    setViewChanged(true);
    setZoom((current) => clampZoom(current + delta));
  };

  const reset = () => {
    setZoomed(true);
    setZoom(INITIAL_ZOOM);
    setChartKey((current) => current + 1);
    setViewChanged(false);
  };

  const resetFilterView = () => {
    setZoom(INITIAL_ZOOM);
    setViewChanged(false);
    setKeyboardIndex(0);
  };

  const handleQueryChange = (next: string) => {
    setQuery(next);
    resetFilterView();
  };

  const handleStatusChange = (next: string[]) => {
    setStatuses(next);
    setZoomed(true);
    resetFilterView();
  };

  const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    if (expressionCount === 0) return;
    const direction =
      event.key === "ArrowRight" || event.key === "ArrowDown"
        ? 1
        : event.key === "ArrowLeft" || event.key === "ArrowUp"
          ? -1
          : 0;
    if (direction) {
      event.preventDefault();
      setKeyboardIndex((current) => (current + direction + expressionCount) % expressionCount);
    } else if (event.key === "Enter") {
      const expression = filteredTerm.expressions[keyboardIndex];
      if (expression) onExpressionSelect?.(expression.expression_id);
    }
  };

  if (!hasExpressions) return null;

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <Input
          value={query}
          onChange={(event) => handleQueryChange(event.target.value)}
          placeholder="표현 또는 유형 검색"
          aria-label="표현 관계 검색"
          className="h-8 w-full min-w-0 sm:w-56 sm:shrink-0"
        />
        <div className="w-full min-w-0 sm:w-auto sm:flex-1">
          <MultiSelect
            options={STATUS_OPTIONS}
            value={statuses}
            onValueChange={handleStatusChange}
            getOptionValue={(option) => option.code}
            getOptionLabel={(option) => option.name}
            placeholder="상태 선택"
            showSearch={false}
            maxVisibleTags={STATUS_OPTIONS.length}
            className="h-auto min-h-8 py-1 [&>span]:flex-wrap"
          />
        </div>
      </div>

      <div
        className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-600"
        aria-label="표현 상태 범례"
      >
        {STATUS_OPTIONS.map(({ code, name }) => {
          const palette = STATUS_STYLE[code];
          return (
            <span key={code} className="inline-flex items-center gap-1">
              <span
                className="size-2.5 rounded-full border"
                style={{
                  backgroundColor: palette.bg,
                  borderColor: palette.border,
                  borderStyle: palette.line,
                }}
              />
              {name}
            </span>
          );
        })}
      </div>

      {/* 확대해도 컨테이너 크기는 유지하고 그래프만 이동·확대한다. */}
      <div className="relative min-w-0">
        <div
          ref={viewportRef}
          className="min-w-0 overflow-hidden outline-none focus-visible:ring-2 focus-visible:ring-inset"
          style={{ maxHeight: MAX_HEIGHT }}
          role="region"
          tabIndex={expressionCount > 0 ? 0 : undefined}
          aria-label="표현 관계도. 방향키로 표현을 선택하고 Enter 키로 상세 표로 이동합니다."
          onKeyDown={handleKeyDown}
        >
          {expressionCount === 0 ? (
            <p className="text-muted-foreground flex h-32 items-center justify-center text-sm">
              조건에 맞는 표현이 없습니다.
            </p>
          ) : (
            <div className="w-full min-w-0">
              <EChart
                key={`${term.term_id}-${filterKey}-${chartKey}`}
                option={option}
                height={height}
                onEvents={onEvents}
                notMerge={false}
              />
            </div>
          )}
          <span className="sr-only" aria-live="polite">
            {filteredTerm.expressions[keyboardIndex]?.expression}
          </span>
        </div>
        {/* 차트 위에 떠 있다. 반투명 배경으로 아래 노드와 겹쳐도 아이콘이 읽힌다 */}
        <ZoomControls zoom={zoom} viewChanged={viewChanged} onStep={step} onReset={reset} />
      </div>
    </div>
  );
}
