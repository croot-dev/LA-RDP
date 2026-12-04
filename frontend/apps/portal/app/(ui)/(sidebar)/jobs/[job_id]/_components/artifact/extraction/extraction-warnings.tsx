"use client";

import { TriangleAlert } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import type { ExtractionModel } from "./model";

/** 추출 경고 건수와 목록. 경고가 없으면 미표시. */
export function ExtractionWarnings({
  model: { processingWarnings, dataWarnings },
  container,
}: {
  model: ExtractionModel;
  container: HTMLDivElement | null;
}) {
  const count = processingWarnings.length + dataWarnings.length;
  if (count === 0) return null;
  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button type="button" variant="ghost" size="xs" className="text-status-review shrink-0">
          <TriangleAlert aria-hidden="true" />
          경고 {count}건
        </Button>
      </PopoverTrigger>
      <PopoverContent
        container={container ?? undefined}
        align="start"
        aria-label="추출 경고"
        className="max-h-96 w-96 max-w-[calc(100vw-2rem)] space-y-3 overflow-auto text-xs"
      >
        {processingWarnings.length > 0 && (
          <section className="space-y-1">
            <h4 className="font-medium">처리 경고 (문서 단위)</h4>
            <ul className="list-disc space-y-0.5 pl-4">
              {processingWarnings.map((warning, index) => (
                <li key={index}>
                  {warning.page !== null ? `${warning.page}쪽 · ` : ""}
                  {warning.message}
                </li>
              ))}
            </ul>
          </section>
        )}
        {dataWarnings.length > 0 && (
          <section className="space-y-1">
            <h4 className="font-medium">데이터 경고 (산출물 불일치 · 누락)</h4>
            <ul className="list-disc space-y-0.5 pl-4">
              {dataWarnings.map((warning, index) => (
                <li key={index}>{warning.message}</li>
              ))}
            </ul>
          </section>
        )}
      </PopoverContent>
    </Popover>
  );
}
