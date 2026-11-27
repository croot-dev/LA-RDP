"use client";

import { Pencil } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { useFormSubmit } from "@/hooks/use-form-submit";
import type { ConnectionRow } from "@/lib/api/connections";
import { useCreateJob } from "@/lib/queries/jobs";

import { DEFAULT_ANALYSIS_PREVIEW, type AnalysisPreviewOptions } from "../../_lib/analysis-options";
import { DEFAULT_GD_SCOPE, describeGdScope, gdJobIdsOf, type GdScope } from "../../_lib/gd-scope";
import type { JobSourceSelection } from "../../_lib/job-source-selection";
import { ConnectionSummary } from "../connection-summary";
import { WizardFooter, WizardPanel, WizardSection } from "../wizard-section";

import { AnalysisSummary } from "./analysis-summary";
import { ConfirmationSummaryGroup, ConfirmationSummaryValues } from "./confirmation-summary";

export function JobConfirmStep({
  source,
  destination,
  enrichment,
  governance,
  domainExpert,
  analysisPreview = DEFAULT_ANALYSIS_PREVIEW,
  gdScope = DEFAULT_GD_SCOPE,
  onBack,
  onEditSource,
  onEditAnalysis,
  onRegistered,
}: {
  source: JobSourceSelection;
  destination: ConnectionRow;
  enrichment: boolean;
  governance: boolean;
  domainExpert: boolean;
  analysisPreview?: AnalysisPreviewOptions;
  gdScope?: GdScope;
  onBack: () => void;
  onEditSource: () => void;
  onEditAnalysis: () => void;
  onRegistered: () => void;
}) {
  const router = useRouter();
  const { toast } = useToast();
  const create = useCreateJob();
  const createdId = useRef<number | null>(null);
  const [leaving, setLeaving] = useState(false);
  const effectiveScope: GdScope = enrichment && governance ? gdScope : { kind: "none" };
  const gdJobIds = gdJobIdsOf(effectiveScope);
  const { submitting, error, handleSubmit } = useFormSubmit(async () => {
    if (leaving || createdId.current !== null) return;
    createdId.current = await create.mutateAsync({
      job_name: source.jobName,
      scan_ids: source.scanIds,
      destination_connection_id: destination.connection_id,
      priority: 0,
      parameters: {
        domain_expert: enrichment && domainExpert,
        governance: enrichment && governance,
        enrichment,
        thresholds: {
          green_min: analysisPreview.confidenceThresholds[1],
          yellow_min: analysisPreview.confidenceThresholds[0],
        },
        generate_candidates: analysisPreview.generateCandidates,
        analyze_relations: analysisPreview.analyzeRelations,
        ...(gdJobIds !== undefined ? { gd_job_ids: gdJobIds } : {}),
      },
    });
    setLeaving(true);
    toast({
      type: "success",
      title: "Job을 생성했습니다.",
      description: `Job #${createdId.current}`,
    });
    onRegistered();
    router.push("/jobs");
  });
  const locked = submitting || leaving;
  const total = source.sources.reduce((sum, item) => sum + item.selectedCount, 0);

  return (
    <form onSubmit={handleSubmit} className="space-y-4" aria-label="작업 생성 확인">
      <WizardPanel>
        <WizardSection title="작업 정보">
          <div className="@container">
            <ConfirmationSummaryGroup title="작업 이름">
              <p className="break-words text-sm font-medium leading-5">{source.jobName}</p>
            </ConfirmationSummaryGroup>
            <ConfirmationSummaryGroup title="수집 대상">
              <ConfirmationSummaryValues
                items={[
                  { label: "Source", value: `${source.sources.length.toLocaleString()}개` },
                  { label: "선택한 파일", value: `${total.toLocaleString()}개` },
                ]}
              />
            </ConfirmationSummaryGroup>
          </div>
        </WizardSection>
        <WizardSection
          title="Source 설정"
          action={<EditButton label="Source" disabled={locked} onClick={onEditSource} />}
        >
          <ul className="divide-y">
            {source.sources.map((item) => (
              <li key={item.scanId} className="py-3 first:pt-0 last:pb-0">
                <ConnectionSummary
                  name={item.name}
                  connectionType={item.connectionType}
                  config={item.config}
                  selectedCount={item.selectedCount}
                />
              </li>
            ))}
          </ul>
        </WizardSection>
        <WizardSection
          title="분석 옵션"
          action={<EditButton label="분석 옵션" disabled={locked} onClick={onEditAnalysis} />}
        >
          <AnalysisSummary
            enrichment={enrichment}
            governance={governance}
            domainExpert={domainExpert}
            preview={analysisPreview}
          />
          <p className="text-muted-foreground mt-2 text-sm">
            지식 그룹: {describeGdScope(effectiveScope)}
          </p>
        </WizardSection>
        <WizardSection
          title="Destination 설정"
          action={<EditButton label="Destination" disabled={locked} onClick={onBack} />}
        >
          <ConnectionSummary
            name={destination.name}
            connectionType={destination.connection_type}
            config={destination.config}
          />
        </WizardSection>
        <WizardSection title="패키징 옵션">
          <dl className="flex flex-wrap gap-x-6 gap-y-2 py-1 text-xs">
            <div className="flex gap-2">
              <dt className="text-muted-foreground">원본파일</dt>
              <dd>포함 안 함</dd>
            </div>
            <div className="flex gap-2">
              <dt className="text-muted-foreground">압축 형식</dt>
              <dd>tar.gz</dd>
            </div>
          </dl>
        </WizardSection>
      </WizardPanel>
      {error ? (
        <div
          role="alert"
          className="border-status-error-border bg-status-error-subtle text-status-error rounded-lg border p-4 text-sm"
        >
          <p className="font-medium">작업 생성에 실패했습니다.</p>
          <p className="mt-1">{error}</p>
        </div>
      ) : null}
      <WizardFooter
        onBack={onBack}
        backDisabled={locked}
        submitDisabled={locked}
        submitLabel={locked ? "생성 중…" : "작업 생성"}
      />
    </form>
  );
}

function EditButton({
  label,
  disabled,
  onClick,
}: {
  label: string;
  disabled: boolean;
  onClick: () => void;
}) {
  return (
    <Button
      type="button"
      variant="outline"
      size="sm"
      disabled={disabled}
      onClick={onClick}
      aria-label={`${label} 수정`}
    >
      <Pencil className="size-3.5" />
      수정
    </Button>
  );
}
