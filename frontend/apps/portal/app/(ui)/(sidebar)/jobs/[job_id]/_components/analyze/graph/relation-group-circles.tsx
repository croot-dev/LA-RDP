"use client";

import type { ECharts } from "echarts";
import { useEffect, useRef } from "react";
import { getRuntimeNodePositions, SERIES_ID } from "@/lib/charts/graph-runtime";
import type { RelationGroup } from "../data/types";
import { groupCircle, RELATION_GROUP_COLOR } from "./relation-group-layout";

interface Props {
  chart: ECharts | null;
  groups: RelationGroup[];
}

/** 펼친 연결 묶음의 실제 force 좌표에 맞춰 배경과 표제를 이동한다. */
export function RelationGroupCircles({ chart, groups }: Props) {
  const circles = useRef(new Map<string, SVGCircleElement>());
  const captions = useRef(new Map<string, HTMLSpanElement>());
  useEffect(() => {
    if (!chart || chart.isDisposed()) return;
    const update = () => {
      if (chart.isDisposed()) return;
      const positions = new Map(
        getRuntimeNodePositions(chart).map((point) => [point.id, point.position]),
      );
      for (const group of groups) {
        const circle = circles.current.get(group.id);
        const caption = captions.current.get(group.id);
        if (!circle || !caption) continue;
        const points = group.nodeIds.flatMap((id) => {
          const point = positions.get(id);
          if (!point) return [];
          const pixel = chart.convertToPixel({ seriesId: SERIES_ID }, point);
          return pixel?.length >= 2 && pixel.every(Number.isFinite)
            ? [{ x: pixel[0], y: pixel[1] }]
            : [];
        });
        const bounds = groupCircle(points);
        circle.style.visibility = caption.style.visibility = bounds ? "visible" : "hidden";
        if (!bounds) continue;
        circle.setAttribute("cx", String(bounds.x));
        circle.setAttribute("cy", String(bounds.y));
        circle.setAttribute("r", String(bounds.radius));
        caption.style.left = `${bounds.x}px`;
        caption.style.top = `${bounds.y - bounds.radius - 24}px`;
      }
    };
    chart.on("rendered", update);
    chart.on("graphroam", update);
    chart.on("updated", update);
    update();
    return () => {
      chart.off("rendered", update);
      chart.off("graphroam", update);
      chart.off("updated", update);
    };
  }, [chart, groups]);

  return (
    <>
      <svg className="pointer-events-none absolute inset-0 size-full" aria-hidden="true">
        {groups.map((group) => (
          <circle
            key={group.id}
            ref={(element) => {
              if (element) circles.current.set(group.id, element);
              else circles.current.delete(group.id);
            }}
            fill={RELATION_GROUP_COLOR}
            fillOpacity={0.07}
            style={{ visibility: "hidden" }}
          />
        ))}
      </svg>
      <div className="pointer-events-none absolute inset-0 z-10 overflow-hidden" aria-hidden="true">
        {groups.map((group) => (
          <span
            key={group.id}
            ref={(element) => {
              if (element) captions.current.set(group.id, element);
              else captions.current.delete(group.id);
            }}
            className="bg-background/80 text-muted-foreground absolute -translate-x-1/2 whitespace-nowrap rounded px-2 py-1 text-[11px] backdrop-blur-sm"
            style={{ visibility: "hidden" }}
          >
            {group.label} · {group.nodeIds.length.toLocaleString()}
          </span>
        ))}
      </div>
    </>
  );
}
