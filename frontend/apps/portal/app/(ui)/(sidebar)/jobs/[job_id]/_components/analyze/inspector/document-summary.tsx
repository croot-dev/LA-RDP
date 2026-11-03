"use client";
import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronUp } from "lucide-react";
import { useState, type ReactNode } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Button } from "@/components/ui/button";
import { formatWhen } from "@/lib/format";
import { itemDomains } from "../data/domains";
import { validationQueryOptions } from "../data/queries";
import { DOMAIN_LABELS, isMeaning, type AnalysisDocument, type MeaningItem } from "../data/types";
import { Disclosure } from "./disclosure";
import { Empty, Field, InspectorSection } from "./shared";
import { ValidationIssues } from "./validation-issues";

interface Props {
  jobId: number;
  document: AnalysisDocument;
  items: MeaningItem[];
  children: ReactNode;
  onSelectItem: (id: string) => void;
}
export function DocumentSummary({ jobId, document, items, children, onSelectItem }: Props) {
  const [summaryOpen, setSummaryOpen] = useState(false);
  const manifest = document.manifest;
  const validation = useQuery(
    validationQueryOptions(jobId, manifest ? (document.semanticRun?.run_id ?? "") : ""),
  );
  const briefs = items.filter((item) => item.type === "brief");
  const domains = itemDomains(items);
  const summary = briefs.map((brief) => brief.text).join("\n\n");
  return (
    <div className="space-y-5">
      {validation.isError && (
        <ErrorRetry
          variant="inline"
          message={validation.error.message}
          onRetry={() => void validation.refetch()}
        />
      )}
      <InspectorSection
        title="요약"
        action={
          summary && (
            <Button
              type="button"
              variant="ghost"
              size="icon-xs"
              aria-expanded={summaryOpen}
              aria-label={summaryOpen ? "요약 접기" : "요약 펼치기"}
              title={summaryOpen ? "요약 접기" : "요약 펼치기"}
              onClick={() => setSummaryOpen((open) => !open)}
            >
              {summaryOpen ? <ChevronUp /> : <ChevronDown />}
            </Button>
          )
        }
      >
        {briefs.length ? (
          <div className="bg-muted/40 rounded-lg p-3 text-xs leading-6">
            <p className={summaryOpen ? "whitespace-pre-wrap" : "line-clamp-3 whitespace-pre-wrap"}>
              {summary}
            </p>
          </div>
        ) : (
          <Empty>문서 요약이 없습니다.</Empty>
        )}
      </InspectorSection>
      {children}
      {validation.data &&
        (validation.data.issues.length > 0 || (validation.data.invalid ?? 0) > 0) && (
          <ValidationIssues
            documentName={document.name}
            validation={validation.data}
            itemIds={new Set(items.filter(isMeaning).map((item) => item.id))}
            onSelectItem={onSelectItem}
          />
        )}
      {domains.length > 0 && (
        <Disclosure title="도메인 분류">
          <dl className="space-y-2">
            {[...new Set(domains.map((domain) => domain.axis))].map((axis) => (
              <div key={axis} className="space-y-1">
                <dt className="text-muted-foreground text-[10px]">{DOMAIN_LABELS[axis] ?? axis}</dt>
                <dd className="flex flex-wrap gap-1.5">
                  {domains
                    .filter((domain) => domain.axis === axis)
                    .map((domain) => (
                      <span
                        key={domain.id}
                        title={domain.code}
                        className="bg-muted rounded px-2 py-1 text-[11px]"
                      >
                        {domain.name}
                      </span>
                    ))}
                </dd>
              </div>
            ))}
          </dl>
        </Disclosure>
      )}
      <Disclosure title="분석 정보">
        <dl className="divide-y">
          <Field label="분석 모델">{manifest?.model ?? "-"}</Field>
          <Field label="요청">{formatWhen(document.semanticRun?.requested_at)}</Field>
          <Field label="시작">{formatWhen(manifest?.startedAt)}</Field>
          <Field label="종료">
            {formatWhen(manifest?.endedAt ?? document.semanticRun?.completed_at)}
          </Field>
          {manifest && <Field label="구간">{manifest.sectionIds.length.toLocaleString()}개</Field>}
        </dl>
      </Disclosure>
    </div>
  );
}
