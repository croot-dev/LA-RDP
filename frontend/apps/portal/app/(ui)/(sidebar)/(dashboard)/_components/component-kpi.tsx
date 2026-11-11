import { Fragment } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** 컴포넌트 하나의 KPI. Data Handler 가 run 기록에서 집계한 값. */
export interface ComponentKpiItem {
  /** 카드 제목. 예: `Orchestrator` */
  name: string;
  /** 제목 아래 보조 표기. 서비스 이름 또는 담당 역할 */
  caption: string;
  /** `unreachable` 이면 지표 대신 조회 실패 표시 */
  health: "ok" | "unreachable";
  /** 표시 순서대로의 지표. 값은 단위까지 붙인 표기 */
  metrics: readonly { label: string; value: string }[];
}

/**
 * 컴포넌트별 KPI 카드 목록.
 *
 * @remarks
 * 조회에 실패한 지표를 0 으로 채우면 정상 상태와 구분 불가. 값 대신 `수집 불가` 표시.
 */
export function ComponentKpi({ items }: { items: readonly ComponentKpiItem[] }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-lg">컴포넌트 KPI</CardTitle>
        <CardDescription>컴포넌트 별 작업 실행 KPI</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        {items.map((item) => (
          <KpiTile key={item.name} item={item} />
        ))}
      </CardContent>
    </Card>
  );
}

function KpiTile({ item }: { item: ComponentKpiItem }) {
  const reachable = item.health === "ok";
  return (
    <article
      aria-label={`${item.name} KPI`}
      className={cn("rounded-lg border p-4", !reachable && "border-status-error-border")}
    >
      <header className="mb-3 flex items-start justify-between gap-2">
        <div className="min-w-0">
          <h3 className="text-[0.9375rem] font-semibold">{item.name}</h3>
          <p className="text-muted-foreground truncate text-xs">{item.caption}</p>
        </div>
        <StatusBadge tone={reachable ? "success" : "error"}>
          {reachable ? "정상" : "수집 불가"}
        </StatusBadge>
      </header>
      {reachable ? (
        <dl className="grid grid-cols-[1fr_auto] gap-x-3 gap-y-1.5 text-[0.8125rem]">
          {item.metrics.map((metric) => (
            <Fragment key={metric.label}>
              <dt className="text-muted-foreground">{metric.label}</dt>
              <dd className="text-right font-semibold tabular-nums">{metric.value}</dd>
            </Fragment>
          ))}
        </dl>
      ) : (
        <p className="text-destructive text-xs">KPI 조회 실패</p>
      )}
    </article>
  );
}
