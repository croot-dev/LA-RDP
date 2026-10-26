"use client";

import { Check, Minus, Pencil } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState, type ReactNode } from "react";

import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { useFormSubmit } from "@/hooks/use-form-submit";
import type { ConnectionRow } from "@/lib/api/connections";
import { useCreateJob } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import {
  DEFAULT_ANALYSIS_PREVIEW,
  MODEL_OPTIONS,
  type AnalysisPreviewOptions,
} from "./analysis-options";
import { ConfidenceLegend } from "./confidence-thresholds";
import { ConnectionSummary } from "./connection-summary";
import type { JobSourceSelection } from "./job-source-selection";
import { WizardFooter, WizardPanel, WizardSection } from "./wizard-section";

export function JobConfirmStep({
  source,
  destination,
  enrichment,
  governance,
  domainExpert,
  analysisPreview = DEFAULT_ANALYSIS_PREVIEW,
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
  const { submitting, error, handleSubmit } = useFormSubmit(async () => {
    if (leaving || createdId.current !== null) return;
    createdId.current = await create.mutateAsync({
      job_name: source.jobName,
      scan_ids: source.scanIds,
      destination_connection_id: destination.connection_id,
      priority: 0,
      // 미리보기 옵션은 전송하지 않는다. DCE가 지원하는 기존 세 플래그만 전달한다.
      parameters: { domain_expert: domainExpert, governance, enrichment },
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
          <div className="@container">
            <ConfirmationSummaryGroup title="추출 신뢰점수">
              <ConfidenceLegend value={analysisPreview.confidenceThresholds} layout="summary" />
            </ConfirmationSummaryGroup>
            <ConfirmationSummaryGroup title="의미분석 설정">
              <ConfirmationSummaryValues
                items={[
                  {
                    label: "의미 보강",
                    value: enrichment ? "사용" : "사용 안 함",
                    enabled: enrichment,
                  },
                  {
                    label: "도메인 지식",
                    value: domainExpert ? "활용" : "활용 안 함",
                    enabled: domainExpert,
                  },
                  {
                    label: "거버넌스",
                    value: governance ? "적용" : "적용 안 함",
                    enabled: governance,
                  },
                ]}
              />
            </ConfirmationSummaryGroup>
            <ConfirmationSummaryGroup title="추가 분석">
              <ConfirmationSummaryValues
                items={[
                  {
                    label: "거버넌스 후보 생성",
                    value: analysisPreview.generateCandidates ? "사용" : "사용 안 함",
                    enabled: analysisPreview.generateCandidates,
                  },
                  {
                    label: "관계 분석 수행",
                    value: analysisPreview.analyzeRelations ? "사용" : "사용 안 함",
                    enabled: analysisPreview.analyzeRelations,
                  },
                ]}
              />
            </ConfirmationSummaryGroup>
            <ConfirmationSummaryGroup title="고급 모델 설정">
              <ConfirmationSummaryValues
                items={MODEL_OPTIONS.map((option) => ({
                  label: option.label,
                  value: analysisPreview.model[option.key] || "모델 기본값",
                  muted: !analysisPreview.model[option.key],
                }))}
              />
            </ConfirmationSummaryGroup>
          </div>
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
              <dd>tar</dd>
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

/** 생성 확인의 작업 정보와 분석 옵션이 같은 제목 단계와 열 정렬을 사용한다. */
function ConfirmationSummaryGroup({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="@min-[44rem]:grid-cols-[8rem_minmax(0,1fr)] grid gap-x-6 gap-y-3 py-4 first:pt-0 last:pb-0">
      <h3 className="text-xs font-medium leading-5">{title}</h3>
      <div className="min-w-0">{children}</div>
    </div>
  );
}

function ConfirmationSummaryValues({
  items,
}: {
  items: { label: string; value: string; enabled?: boolean; muted?: boolean }[];
}) {
  return (
    <dl className="@min-[44rem]:grid-cols-3 grid gap-x-6 gap-y-3 text-xs leading-5">
      {items.map(({ label, value, enabled, muted }) => (
        <div
          key={label}
          className="@min-[44rem]:block flex min-w-0 items-start justify-between gap-3"
        >
          <dt className="text-muted-foreground">{label}</dt>
          <dd
            className={cn(
              "@min-[44rem]:mt-1 flex shrink-0 items-center gap-1.5 font-medium tabular-nums",
              (muted || enabled === false) && "text-muted-foreground",
              enabled && "text-primary",
            )}
          >
            {enabled === undefined ? null : enabled ? (
              <Check aria-hidden="true" className="size-3.5" />
            ) : (
              <Minus aria-hidden="true" className="size-3.5" />
            )}
            {value}
          </dd>
        </div>
      ))}
    </dl>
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
