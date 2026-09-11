"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { StatusBadge } from "@/components/ardp/status-badge";
import { useToast } from "@/components/ardp/toast-provider";
import { Button } from "@/components/ui/button";

import { useFormSubmit } from "@/hooks/use-form-submit";
import { createJob } from "@/lib/api/jobs";
import { useConnectionTypeLabel } from "@/lib/queries/connection-types";
import { useStartJob } from "@/lib/queries/jobs";

import {
  configFromDraft,
  type ConnectionDraft,
} from "../../../connections/_components/connection-form";
import type { JobSourceSelection } from "./job-source-selection";

export function JobConfirmStep({
  source,
  destination,
  onBack,
  onEditSource,
  onRegistered,
}: {
  source: JobSourceSelection;
  destination: ConnectionDraft;
  onBack: () => void;
  onEditSource: () => void;
  onRegistered: () => void;
}) {
  const router = useRouter();
  const { toast } = useToast();
  const labelOfType = useConnectionTypeLabel();
  const start = useStartJob();
  const createdId = useRef<number | null>(null);
  const [created, setCreated] = useState(false);
  const [leaving, setLeaving] = useState(false);
  const { submitting, error, handleSubmit } = useFormSubmit(async () => {
    if (leaving) return;
    if (createdId.current === null) {
      createdId.current = await createJob({
        job_name: source.jobName,
        scan_ids: source.scanIds,
        destination: {
          connection_type: destination.connection_type,
          config: configFromDraft(destination),
          secret: destination.password,
        },
      });
      setCreated(true);
    }
    // 시작 실패 후에는 생성된 Job ID로만 재시도한다.
    await start.mutateAsync(createdId.current);
    setLeaving(true);
    toast({
      type: "success",
      title: "Job을 시작했습니다.",
      description: `Job #${createdId.current}`,
    });
    onRegistered();
    router.push("/jobs");
  });
  const locked = submitting || leaving;
  const total = source.sources.reduce((sum, item) => sum + item.selectedCount, 0);

  return (
    <form
      onSubmit={handleSubmit}
      className="mx-auto max-w-5xl space-y-6"
      aria-label="Job 등록 확인"
    >
      <header className="space-y-2">
        <p className="text-muted-foreground text-xs font-medium">마지막 단계</p>
        <h2 className="text-2xl font-semibold tracking-tight">이 설정으로 Job을 시작할까요?</h2>
        <p className="text-muted-foreground text-sm">수집 대상과 저장 위치를 확인해 주세요.</p>
      </header>

      <section
        aria-label="Job 요약"
        className="bg-card flex flex-col gap-6 rounded-xl border px-6 py-5 sm:flex-row sm:items-center sm:justify-between"
      >
        <div className="min-w-0 space-y-1.5">
          <p className="text-muted-foreground text-xs">Job 이름</p>
          <h3 className="break-words text-lg font-semibold">{source.jobName}</h3>
        </div>
        <dl className="flex shrink-0 gap-8 border-t pt-4 sm:border-l sm:border-t-0 sm:pl-8 sm:pt-0">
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
      </section>

      <div className="grid items-start gap-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <section className="bg-card overflow-hidden rounded-xl border">
          <div className="flex items-center justify-between border-b px-5 py-4">
            <div>
              <h3 className="text-sm font-semibold">Source</h3>
              <p className="text-muted-foreground mt-1 text-xs">수집할 데이터</p>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="xs"
              disabled={locked || created}
              onClick={onEditSource}
            >
              Source 수정
            </Button>
          </div>
          <ul className="divide-y">
            {source.sources.map((item) => (
              <li key={item.scanId} className="flex items-start justify-between gap-4 px-5 py-4">
                <div className="min-w-0 space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="break-words text-sm font-medium">{item.name}</span>
                    <span className="text-muted-foreground bg-muted rounded px-1.5 py-0.5 text-[11px]">
                      {labelOfType(item.connectionType)}
                    </span>
                  </div>
                  <p className="text-muted-foreground break-all font-mono text-xs leading-5">
                    {item.path || "기본 경로"}
                  </p>
                </div>
                <p className="shrink-0 pt-0.5 text-sm font-semibold tabular-nums">
                  {item.selectedCount.toLocaleString()}
                  <span className="text-muted-foreground ml-1 text-xs font-normal">개</span>
                </p>
              </li>
            ))}
          </ul>
          <div className="bg-muted/30 text-muted-foreground flex items-center justify-between border-t px-5 py-3 text-xs">
            <span>선택한 파일 합계</span>
            <span className="text-foreground font-semibold tabular-nums">
              {total.toLocaleString()}개
            </span>
          </div>
        </section>

        <div className="space-y-5">
          <section className="bg-card overflow-hidden rounded-xl border">
            <div className="flex items-center justify-between border-b px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold">Destination</h3>
                <p className="text-muted-foreground mt-1 text-xs">산출물을 저장할 위치</p>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="xs"
                disabled={locked || created}
                onClick={onBack}
              >
                Destination 수정
              </Button>
            </div>
            <div className="space-y-5 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-sm font-medium">
                  {labelOfType(destination.connection_type)}
                </span>
                <StatusBadge tone="success">연결 확인 완료</StatusBadge>
              </div>
              <dl className="grid grid-cols-[6rem_minmax(0,1fr)] gap-x-4 gap-y-3 text-xs leading-5">
                <dt className="text-muted-foreground">Host / Port</dt>
                <dd className="break-all font-mono">
                  {destination.host}:{destination.port}
                </dd>
                <dt className="text-muted-foreground">
                  {destination.connection_type === "postgres" ? "데이터베이스" : "저장 경로"}
                </dt>
                <dd className="break-all font-mono">{destination.path}</dd>
                <dt className="text-muted-foreground">사용자 ID</dt>
                <dd className="break-all">{destination.username}</dd>
              </dl>
            </div>
          </section>
          <section className="bg-card rounded-xl border p-5">
            <h3 className="text-sm font-semibold">패키징</h3>
            <dl className="mt-4 space-y-3 text-xs">
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">원본파일 포함</dt>
                <dd>포함 안 함</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-muted-foreground">압축 형식</dt>
                <dd>tar</dd>
              </div>
            </dl>
          </section>
        </div>
      </div>
      {error ? (
        <div
          role="alert"
          className="border-status-error-border bg-status-error-subtle text-status-error rounded-lg border p-4 text-sm"
        >
          <p className="font-medium">
            {created
              ? "Job은 생성됐지만 시작하지 못했습니다. 시작 재시도로 이어서 진행해 주세요."
              : "Job 등록에 실패했습니다."}
          </p>
          <p className="mt-1">{error}</p>
        </div>
      ) : null}
      <div className="flex flex-wrap items-center justify-end gap-3 border-t pt-5">
        <p className="text-muted-foreground mr-auto text-xs">등록하면 Job이 바로 실행됩니다.</p>
        <Button type="button" variant="outline" onClick={onBack} disabled={locked || created}>
          이전
        </Button>
        <Button type="submit" disabled={locked}>
          {locked ? "처리 중…" : created ? "시작 재시도" : "등록 및 실행"}
        </Button>
      </div>
    </form>
  );
}
