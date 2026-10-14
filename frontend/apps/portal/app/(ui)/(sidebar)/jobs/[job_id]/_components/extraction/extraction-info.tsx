"use client";

import { ChevronDown, TriangleAlert } from "lucide-react";
import type { ReactNode } from "react";
import { ConfidenceThresholdControl } from "@/components/ardp/confidence-threshold-control";
import { CopyButton } from "@/components/ardp/copy-button";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Badge } from "@/components/ui/badge";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import type { ConfidenceThresholds } from "@/lib/confidence";
import type { ArtifactState } from "./artifact-panel-state";
import type { AutoStatus, ExtractionModel } from "./model";

interface ExtractionInfoProps {
  model: ExtractionModel;
  thresholds: ConfidenceThresholds;
  counts: Record<AutoStatus | "unknown", number>;
  updating: boolean;
  blocksState: ArtifactState;
  metadataState: ArtifactState;
  onThresholdsChange: (value: ConfidenceThresholds) => void;
  /** 접기 버튼 우측 영역 */
  actions?: ReactNode;
}
export function ExtractionInfo({
  model,
  thresholds,
  counts: confidenceCounts,
  updating,
  blocksState,
  metadataState,
  onThresholdsChange,
  actions,
}: ExtractionInfoProps) {
  const warningCount = model.dataWarnings.length + model.processingWarnings.length;
  return (
    <Collapsible className="bg-primary/[0.03] max-h-[30%] shrink-0 overflow-auto border-b px-3 py-2">
      <div className="flex items-center gap-3 text-xs">
        {/* 복사 버튼이 있어 트리거 밖에 배치 */}
        <div className="flex min-w-0 flex-1 items-center gap-2">
          {model.fileType ? (
            <Badge variant="outline" className="shrink-0 uppercase">
              {model.fileType}
            </Badge>
          ) : null}
          <span className="group/copy text-muted-foreground flex min-w-0 items-center gap-1">
            <span className="shrink-0">실행</span>
            <span className="truncate tabular-nums" title={model.runId}>
              {model.runId}
            </span>
            <CopyButton value={model.runId} label="추출 실행 식별자" />
          </span>
        </div>
        <CollapsibleTrigger className="text-muted-foreground flex shrink-0 items-center gap-1">
          판정 기준{warningCount ? ` · 경고 ${warningCount}` : ""}
          <ChevronDown aria-hidden="true" className="size-3.5" />
        </CollapsibleTrigger>
        {actions}
      </div>
      <CollapsibleContent className="space-y-3 pt-3">
        <ConfidenceThresholdControl
          value={thresholds}
          counts={confidenceCounts}
          disabled={blocksState.isPending || blocksState.isError}
          updating={updating}
          onChange={onThresholdsChange}
        />
        {metadataState.isError ? (
          <ErrorRetry
            variant="inline"
            message={metadataState.error?.message ?? "문서 정보를 불러오지 못했습니다."}
            onRetry={() => void metadataState.refetch()}
          />
        ) : null}
        {warningCount ? <WarningArea model={model} /> : null}
      </CollapsibleContent>
    </Collapsible>
  );
}
function WarningArea({ model }: { model: ExtractionModel }) {
  return (
    <Collapsible className="border-status-review-border bg-status-review-subtle/50 rounded-md border text-xs">
      <CollapsibleTrigger className="text-status-review flex w-full items-center gap-1.5 px-3 py-2 text-left font-medium">
        <TriangleAlert aria-hidden="true" className="size-3.5" />
        {model.processingWarnings.length ? (
          <>처리 경고 {model.processingWarnings.length}건 · </>
        ) : null}
        데이터 경고 {model.dataWarnings.length}건
        <ChevronDown aria-hidden="true" className="ml-auto size-3.5" />
      </CollapsibleTrigger>
      <CollapsibleContent className="max-h-48 space-y-3 overflow-auto px-3 pb-3">
        {model.processingWarnings.length ? (
          <section className="space-y-1">
            <h4 className="font-medium">처리 경고 (문서 단위)</h4>
            <ul className="list-disc space-y-0.5 pl-4">
              {model.processingWarnings.map((warning, index) => (
                <li key={index}>
                  {warning.page !== null ? `${warning.page}쪽 · ` : ""}
                  {warning.message}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {model.dataWarnings.length ? (
          <section className="space-y-1">
            <h4 className="font-medium">데이터 경고 (산출물 불일치 · 누락)</h4>
            <ul className="list-disc space-y-0.5 pl-4">
              {model.dataWarnings.map((warning, index) => (
                <li key={index}>{warning.message}</li>
              ))}
            </ul>
          </section>
        ) : null}
      </CollapsibleContent>
    </Collapsible>
  );
}
