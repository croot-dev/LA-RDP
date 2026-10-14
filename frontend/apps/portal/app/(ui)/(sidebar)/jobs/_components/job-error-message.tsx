"use client";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { CopyButton } from "@/components/ardp/copy-button";
import { Button } from "@/components/ui/button";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { JobErrorRow } from "@/lib/api/jobs";

export function ErrorMessage({ row }: { row: JobErrorRow }) {
  const [open, setOpen] = useState(false);
  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <p
        className={
          open ? "whitespace-pre-wrap break-all" : "line-clamp-2 whitespace-pre-wrap break-all"
        }
      >
        {row.error_msg || "오류 메시지가 기록되지 않았습니다."}
      </p>
      <CollapsibleTrigger asChild>
        <Button
          type="button"
          variant="link"
          size="xs"
          className="-ml-2 max-w-full flex-wrap px-0 py-1"
          aria-label={`${row.file_name || row.run_id} 오류 상세 보기`}
        >
          {open ? "접기" : "상세 보기"}
          <ChevronDown className={open ? "rotate-180" : undefined} />
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent className="ml-2 space-y-2 pt-1">
        <div className="group/copy text-muted-foreground flex flex-wrap items-start gap-1">
          <span className="min-w-0 break-all">Run ID: {row.run_id}</span>
          <CopyButton value={row.run_id} label="실패 run 식별자" />
        </div>
      </CollapsibleContent>
    </Collapsible>
  );
}
