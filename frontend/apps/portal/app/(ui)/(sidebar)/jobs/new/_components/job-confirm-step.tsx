"use client";

import { ArrowRight } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { detailGrid, DetailRow, hostPortOf, JsonPopover } from "@/components/ardp/connection-detail";
import { ConnectionInfo } from "@/components/ardp/connection-info";
import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

import { useFormSubmit } from "@/hooks/use-form-submit";
import type { ConnectionRow } from "@/lib/api/connections";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { useCreateJob } from "@/lib/queries/jobs";
import { cn } from "@/lib/utils";

import type { JobSourceSelection } from "./job-source-selection";

export function JobConfirmStep({
  source,
  destination,
  onBack,
  onEditSource,
  onRegistered,
}: {
  source: JobSourceSelection;
  destination: ConnectionRow;
  onBack: () => void;
  onEditSource: () => void;
  onRegistered: () => void;
}) {
  const router = useRouter();
  const { toast } = useToast();
  const labelOfType = useConnectionTypeLabel();
  const create = useCreateJob();
  const createdId = useRef<number | null>(null);
  const [leaving, setLeaving] = useState(false);
  const { submitting, error, handleSubmit } = useFormSubmit(async () => {
    if (leaving || createdId.current !== null) return;
    // 계약이 아직 접속 정보를 통째로 받는다. connection_id 만 받도록 변경 예정이라
    // 화면은 미리 그 값을 보내고, 계약이 바뀌면 나머지 두 필드를 제거한다.
    createdId.current = await create.mutateAsync({
      job_name: source.jobName,
      scan_ids: source.scanIds,
      destination: {
        connection_id: destination.connection_id,
        connection_type: destination.connection_type,
        config: destination.config,
      } as never,
    });
    setLeaving(true);
    toast({
      type: "success",
      title: "Job을 등록했습니다.",
      description: `Job #${createdId.current}`,
    });
    onRegistered();
    router.push("/jobs");
  });
  const locked = submitting || leaving;
  const total = source.sources.reduce((sum, item) => sum + item.selectedCount, 0);

  return (
    <form onSubmit={handleSubmit} className="space-y-6" aria-label="Job 등록 확인">
      <Card>
        <CardContent className="divide-y p-0">
          <section className="space-y-4 p-6">
            <p className="text-muted-foreground text-sm">
              수집 대상과 저장 위치를 확인한 뒤 등록해 주세요.
            </p>
            <div className="flex flex-col gap-5 sm:flex-row sm:items-center sm:justify-between">
              <div className="min-w-0 space-y-1.5">
                <p className="text-muted-foreground text-xs">Job 이름</p>
                <h3 className="break-words text-lg font-semibold">{source.jobName}</h3>
              </div>
              <dl className="flex shrink-0 gap-8">
                <div>
                  <dt className="text-muted-foreground text-xs">Source</dt>
                  <dd className="mt-1 text-2xl font-semibold tabular-nums">
                    {source.sources.length}
                    <span className="text-muted-foreground ml-1 text-xs font-normal">개</span>
                  </dd>
                </div>
                <div>
                  <dt className="text-muted-foreground text-xs">선택한 파일</dt>
                  <dd className="mt-1 text-2xl font-semibold tabular-nums">
                    {total.toLocaleString()}
                    <span className="text-muted-foreground ml-1 text-xs font-normal">개</span>
                  </dd>
                </div>
              </dl>
            </div>
          </section>

          {/* 수집에서 저장으로 가는 흐름. */}
          <section className="grid gap-4 p-6 lg:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)]">
            <div className="space-y-4">
              <SectionHeader
                title="Source"
                description="수집할 데이터"
                action="수정"
                disabled={locked}
                onEdit={onEditSource}
              />
              <ul className="divide-y rounded-lg border">
                {source.sources.map((item) => (
                  <li
                    key={item.scanId}
                    className="flex items-start justify-between gap-4 px-4 py-3"
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="break-words text-sm font-medium">{item.name}</span>
                        <span className="text-muted-foreground bg-muted rounded px-1.5 py-0.5 text-[11px]">
                          {labelOfType(item.connectionType)}
                        </span>
                      </div>
                      <p className="text-muted-foreground flex flex-wrap items-baseline gap-2 break-all text-xs leading-5">
                        {hostPortOf(item.config) || "—"}
                        <JsonPopover
                          label={`${item.name} 상세 정보`}
                          trigger="상세 보기"
                          value={item.config}
                        />
                      </p>
                    </div>
                    <p className="shrink-0 pt-0.5 text-sm font-semibold tabular-nums">
                      {item.selectedCount.toLocaleString()}
                      <span className="text-muted-foreground ml-1 text-xs font-normal">개</span>
                    </p>
                  </li>
                ))}
              </ul>
            </div>

            {/* 좁으면 아래를 가리키며 위아래로 쌓인다. */}
            <ArrowRight
              aria-hidden="true"
              className="text-muted-foreground/50 mx-auto size-6 rotate-90 self-center lg:rotate-0"
            />

            <div className="space-y-4">
              <SectionHeader
                title="Destination"
                description="산출물을 저장할 위치"
                action="수정"
                disabled={locked}
                onEdit={onBack}
              />
              <ConnectionInfo
                connection={destination}
                badge={<StatusBadge tone="success">연결 확인 완료</StatusBadge>}
                jsonClassName="max-h-40"
              />
            </div>
          </section>

          <section className="space-y-4 p-6">
            <SectionHeader title="패키징 설정" />
            <dl className={cn(detailGrid, "rounded-lg border p-4")}>
              <DetailRow label="원본파일" value="포함 안 함" />
              <DetailRow label="압축 형식" value="tar" />
            </dl>
          </section>
        </CardContent>
      </Card>
      {error ? (
        <div
          role="alert"
          className="border-status-error-border bg-status-error-subtle text-status-error rounded-lg border p-4 text-sm"
        >
          <p className="font-medium">Job 등록에 실패했습니다.</p>
          <p className="mt-1">{error}</p>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-end gap-3">
        <Button type="button" variant="outline" onClick={onBack} disabled={locked}>
          이전
        </Button>
        <Button type="submit" disabled={locked}>
          {locked ? "등록 중…" : "등록"}
        </Button>
      </div>
    </form>
  );
}

/** 절 제목과 수정 버튼. 절마다 제목 크기가 갈리지 않도록 한 곳에 둔다. */
function SectionHeader({
  title,
  description,
  action,
  disabled,
  onEdit,
}: {
  title: string;
  /** 제목만으로 무엇인지 알 때는 생략 */
  description?: string;
  /** 수정 버튼 문구. 없으면 버튼을 두지 않는다 */
  action?: string;
  disabled?: boolean;
  onEdit?: () => void;
}) {
  return (
    <header className="flex items-start justify-between gap-3">
      <div>
        <h3 className="text-sm font-semibold">{title}</h3>
        {description ? <p className="text-muted-foreground mt-1 text-xs">{description}</p> : null}
      </div>
      {action ? (
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="shrink-0"
          disabled={disabled}
          onClick={onEdit}
        >
          {action}
        </Button>
      ) : null}
    </header>
  );
}
