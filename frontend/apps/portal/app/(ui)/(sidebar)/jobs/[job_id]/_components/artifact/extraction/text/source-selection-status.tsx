"use client";

import { LocateFixed } from "lucide-react";
import type { ReactNode } from "react";
import { Button } from "@/components/ui/button";
import type { SourceTextRange } from "./text-source";

export function SourceSelectionStatus({
  selectedBlockId,
  selected,
  hint,
  onLocate,
  children,
}: {
  selectedBlockId: string | null;
  selected: SourceTextRange | undefined;
  hint: string;
  onLocate: () => void;
  children?: ReactNode;
}) {
  return (
    <div
      className="text-muted-foreground flex min-h-9 shrink-0 flex-wrap items-center gap-2 border-t px-3 py-1 text-xs"
      role="status"
    >
      <span className="min-w-0 flex-1 break-words">
        {selectedBlockId
          ? selected
            ? `${selectedBlockId} · ${selected.startLine + 1}${selected.endLine !== selected.startLine ? `–${selected.endLine + 1}` : ""}줄`
            : `${selectedBlockId} · 원본에서 대응 위치를 찾지 못했습니다.`
          : hint}
      </span>
      {selected && (
        <Button
          type="button"
          variant="ghost"
          size="icon-xs"
          aria-label="선택한 블록의 원본 위치로 이동"
          onClick={onLocate}
        >
          <LocateFixed />
        </Button>
      )}
      {children}
    </div>
  );
}
