import { Search, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import type { MeaningExploration } from "../data/types";

export function MeaningSearch({
  query,
  disabled,
  onQuery,
}: {
  query: string;
  disabled: boolean;
  onQuery: (value: string) => void;
}) {
  return (
    <div className="relative min-w-36 flex-1">
      <Search
        aria-hidden="true"
        className="text-muted-foreground absolute left-2.5 top-2 size-3.5"
      />
      <Input
        value={query}
        disabled={disabled}
        aria-label="문서 전체 의미 항목 검색"
        placeholder="전체 의미 항목 검색"
        className="h-8 pl-8 pr-8 text-xs"
        onChange={(event) => onQuery(event.target.value)}
      />
      {query && (
        <Button
          variant="ghost"
          size="icon-xs"
          className="absolute right-1 top-1"
          aria-label="의미 항목 검색어 지우기"
          onClick={() => onQuery("")}
        >
          <X />
        </Button>
      )}
    </div>
  );
}

export function GraphExpansion({
  exploration,
  disabled,
  onExpand,
}: {
  exploration: MeaningExploration;
  disabled: boolean;
  onExpand: () => void;
}) {
  return (
    <div
      className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-t px-3 py-2"
      aria-label="그래프 탐색 범위"
    >
      <Tooltip>
        <TooltipTrigger asChild>
          <span tabIndex={0} className="text-muted-foreground text-xs tabular-nums">
            {exploration.mode === "search" ? "검색 항목 " : "연결 항목 "}
            {exploration.shown.toLocaleString()} / {exploration.total.toLocaleString()}
          </span>
        </TooltipTrigger>
        <TooltipContent>
          {exploration.mode === "item"
            ? `선택 항목에서 ${exploration.depth}단계 이내의 연결`
            : "현재 그래프의 항목 수 · 나머지는 전체 항목에서 선택해 탐색"}
          {exploration.unconnected > 0 && (
            <p>
              관계 없는 항목 {exploration.unconnected.toLocaleString()}개는 전체 목록·검색에서 확인
            </p>
          )}
        </TooltipContent>
      </Tooltip>
      <div className="flex items-center gap-1">
        {exploration.mode === "item" && exploration.canExpand && (
          <Button variant="outline" size="xs" disabled={disabled} onClick={onExpand}>
            연결 더 보기
          </Button>
        )}
      </div>
    </div>
  );
}
