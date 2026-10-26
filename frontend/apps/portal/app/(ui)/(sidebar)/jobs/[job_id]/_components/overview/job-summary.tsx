"use client";

import { Download, Loader2 } from "lucide-react";
import { useState } from "react";

import { detailGrid, DetailRow } from "@/components/ardp/connection-detail";
import { TruncatedFilename } from "@/components/ardp/truncated-filename";
import { Button } from "@/components/ui/button";
import { detailOf } from "@/lib/api/client";
import type { JobOverview } from "@/lib/api/jobs";
import dayjs from "@/lib/dayjs";
import { downloadStorageFile } from "@/lib/download";
import { cn } from "@/lib/utils";

import { format, panel } from "./panel";

/**
 * 실행 옵션을 한 줄로 요약.
 *
 * @remarks
 * 화면에서 설정하는 분석 옵션은 사용 여부로, 나머지는 `키=값` 으로 표시.
 * 다른 옵션의 `true` 는 값 없이 키만 표시.
 * 빈 객체는 호출부가 걸러 항목 자체를 내지 않는다.
 */
function parameterSummary(parameters: Record<string, unknown>): string {
  return Object.entries(parameters)
    .map(([key, value]) => {
      if (key === "domain_expert" && typeof value === "boolean")
        return value ? "도메인 지식 활용" : "도메인 지식 활용 안 함";
      if (key === "enrichment" && typeof value === "boolean")
        return value ? "의미 보강 사용" : "의미 보강 사용 안 함 (원문 사용)";
      if (key === "governance" && typeof value === "boolean")
        return value ? "거버넌스 적용" : "거버넌스 적용 안 함";
      return value === true ? key : `${key}=${String(value)}`;
    })
    .join(" · ");
}

/** 서버의 ISO 시각을 사용자의 현지 시간으로 표시한다. */
function formatJobTime(value: unknown): string {
  if (typeof value !== "string" || value === "") return "—";
  const time = dayjs(value);
  return time.isValid() ? time.format("YYYY. MM. DD HH:mm:ss") : value;
}

/** {@link JobSummary} 의 props. */
export interface JobSummaryProps {
  job: JobOverview;

  /** 상태의 표시 이름. 미수행과 대기를 가르는 판단이 호출부에 있음 */
  statusLabel: string;
}

/** Job 한 건의 식별 정보와 실행 시각. */
export function JobSummary({ job, statusLabel }: JobSummaryProps) {
  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState<string | null>(null);

  const times = {
    createdAt: job.created_at,
    startedAt: job.started_at,
    finishedAt: job.finished_at,
  };

  async function downloadArtifact() {
    if (downloading || !job.package_artifact_uri) return;
    setDownloading(true);
    setDownloadError(null);
    try {
      await downloadStorageFile(job.package_artifact_uri);
    } catch (error) {
      setDownloadError(detailOf(error));
    } finally {
      setDownloading(false);
    }
  }

  return (
    <section className={cn(panel, "flex flex-col gap-3")} aria-label="작업 개요">
      <div className="flex items-baseline justify-between gap-2">
        <h2 className="min-w-0 break-words text-sm font-semibold">작업 개요</h2>
        <span className="text-muted-foreground shrink-0 text-xs">#{job.job_id}</span>
      </div>
      {/*
        항목은 값이 있는 것만 — 실제 응답은 `job.parameters` 가 `{}`, `supersedes_job_id`
        가 `null` 인 경우가 흔해 고정 칸으로 두면 「기본값」·「최초 등록」이 자리만 차지.
        카드 안에 상자를 또 두지 않고 세로 구분선으로만 나눈다.
      */}
      {/* Governance 카드가 옆에 서면서 좁아진 폭 — 3열은 값이 잘린다. */}
      <dl className="grid flex-1 content-start gap-x-6 gap-y-3 sm:grid-cols-2 2xl:grid-cols-3">
        {[
          ["작업 이름", job.title],
          ["상태", statusLabel],
          ["대상 파일", job.file_count == null ? "—" : `${format(job.file_count)}건`],
          ["생성 시간", formatJobTime(times.createdAt)],
          ["실행 시간", formatJobTime(times.startedAt)],
          ["종료 시간", formatJobTime(times.finishedAt)],
          job.supersedes_job_id == null ? null : ["이전 판", `#${job.supersedes_job_id} 대체`],
          Object.keys(job.parameters ?? {}).length === 0
            ? null
            : ["실행 옵션", parameterSummary(job.parameters)],
        ]
          .filter((item): item is [string, string] => item !== null)
          .map(([label, value]) => (
            <div key={label} className="min-w-0 space-y-0.5 border-l pl-3">
              <dt className="text-muted-foreground text-xs">{label}</dt>
              <dd className="min-w-0 break-words text-xs font-medium tabular-nums">{value}</dd>
            </div>
          ))}
      </dl>
      {job.status === "DONE" && (
        <section className="space-y-2 border-t pt-3" aria-label="Job 산출물">
          <h3 className="text-xs font-semibold">Job 산출물</h3>
          <div className="space-y-2">
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
              <h4 className="text-xs font-medium">패키징 옵션</h4>
              <p className="text-muted-foreground text-xs">기본값이 적용되며 변경할 수 없습니다.</p>
            </div>
            <dl className="grid gap-x-6 gap-y-2 sm:grid-cols-2">
              <div className="space-y-0.5">
                <dt className="text-xs font-medium">원본파일 포함</dt>
                <dd className="text-muted-foreground text-xs">수집 원본을 산출물에 포함</dd>
              </div>
              <div className="space-y-0.5">
                <dt className="text-xs font-medium">압축</dt>
                <dd className="text-muted-foreground text-xs">산출물을 tar 패키지로 압축</dd>
              </div>
            </dl>
          </div>
          {job.package_artifact_uri ? (
            <div className="flex items-center gap-2">
              <dl className={cn(detailGrid, "min-w-0 flex-1")}>
                <DetailRow label="결과 파일" value={job.package_artifact_uri} copyable>
                  <TruncatedFilename name={job.package_artifact_uri} />
                </DetailRow>
              </dl>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="shrink-0"
                disabled={downloading}
                onClick={() => void downloadArtifact()}
                aria-label="Job 산출물 다운로드"
              >
                {downloading ? (
                  <Loader2 className="size-3.5 animate-spin" />
                ) : (
                  <Download className="size-3.5" />
                )}
                {downloading ? "준비 중" : "다운로드"}
              </Button>
            </div>
          ) : (
            <dl className={detailGrid}>
              <DetailRow label="결과 파일" value="생성 전" />
            </dl>
          )}
          {downloadError ? (
            <p role="alert" className="text-destructive break-all text-xs">
              {downloadError}
            </p>
          ) : null}
        </section>
      )}
    </section>
  );
}
