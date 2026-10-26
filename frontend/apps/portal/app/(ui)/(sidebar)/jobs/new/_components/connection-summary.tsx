"use client";

import { hostPortOf, JsonPopover } from "@/components/ardp/connection-detail";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";

/** 선택한 Connection의 요약. 설정 단계와 최종 확인에서 같은 정보를 보여 준다. */
export function ConnectionSummary({
  name,
  connectionType,
  config,
  selectedCount,
}: {
  name: string;
  connectionType: string;
  config: Record<string, unknown>;
  selectedCount?: number;
}) {
  const labelOfType = useConnectionTypeLabel();
  return (
    <div className="flex items-start justify-between gap-4">
      <div className="min-w-0 space-y-1.5">
        <div className="flex flex-wrap items-center gap-2">
          <span className="break-words text-sm font-medium">{name}</span>
          <span className="text-muted-foreground rounded border px-1.5 py-0.5 text-[11px]">
            {labelOfType(connectionType)}
          </span>
        </div>
        <div className="text-muted-foreground flex flex-wrap items-baseline gap-x-3 gap-y-1 break-all text-xs leading-5">
          <span>{hostPortOf(config) || "—"}</span>
          <JsonPopover label={`${name} 상세 정보`} trigger="상세 보기" value={config} />
        </div>
      </div>
      {selectedCount !== undefined ? (
        <span className="shrink-0 pt-1 text-xs tabular-nums">
          {selectedCount.toLocaleString()}개
        </span>
      ) : null}
    </div>
  );
}
