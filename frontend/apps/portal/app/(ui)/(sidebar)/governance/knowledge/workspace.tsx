"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { detailOf } from "@/lib/api/client";

import { useKnowledgeCreate } from "./create-controls";
import { LanceViewer } from "./data-viewer";

import { loadKnowledgeJob } from "./knowledge-api";
import {
  KNOWLEDGE_JOB_STORAGE_KEY as JOB_KEY,
  TERMINAL_JOB_STATUSES as TERMINAL,
  type BuildJob as Job,
} from "./knowledge-model";
import { KnowledgeUploadZone } from "./upload-zone";

export function KnowledgeWorkspace({
  embeddingModel,
  outputUri,
}: {
  embeddingModel: string;
  outputUri: string;
}) {
  const { open: createOpen, setOpen: setCreateOpen } = useKnowledgeCreate();
  const [jobId, setJobId] = useState("");
  const queryClient = useQueryClient();
  const refreshedJob = useRef("");

  useEffect(() => {
    const cachedJob = queryClient
      .getQueryCache()
      .findAll({ queryKey: ["knowledge-build-status"] })
      .filter((query) => {
        const data = query.state.data as Job | undefined;
        return data && !TERMINAL.has(data.status);
      })
      .sort((a, b) => b.state.dataUpdatedAt - a.state.dataUpdatedAt)[0]?.state.data as
      Job | undefined;
    const saved =
      window.localStorage.getItem(JOB_KEY) ??
      window.sessionStorage.getItem(JOB_KEY) ??
      cachedJob?.job_id ??
      "";
    if (saved) window.localStorage.setItem(JOB_KEY, saved);
    setJobId(saved);
  }, [queryClient]);

  const status = useQuery({
    queryKey: ["knowledge-build-status", jobId],
    enabled: Boolean(jobId),
    queryFn: ({ signal }) => loadKnowledgeJob(jobId, signal),
    refetchInterval: (query) =>
      query.state.data && TERMINAL.has(query.state.data.status) ? false : 3000,
    retry: false,
  });

  useEffect(() => {
    if (jobId && status.data?.status === "completed" && refreshedJob.current !== jobId) {
      refreshedJob.current = jobId;
      void queryClient.invalidateQueries({ queryKey: ["knowledge-lance-tables"] });
      void queryClient.invalidateQueries({ queryKey: ["knowledge-lance-rows"] });
    }
  }, [jobId, queryClient, status.data?.status]);

  function started(nextJobId: string) {
    window.localStorage.setItem(JOB_KEY, nextJobId);
    setJobId(nextJobId);
  }

  const job = status.data;
  const live = Boolean(job && !TERMINAL.has(job.status));

  return (
    <KnowledgeUploadZone
      open={createOpen}
      onOpenChange={setCreateOpen}
      activeJobId={jobId}
      outputUri={outputUri}
      embeddingModel={embeddingModel}
      onStarted={started}
    >
      <div className="min-w-0 space-y-4">
        {jobId && (!job || !TERMINAL.has(job.status)) && (
          <section className="bg-card space-y-2 rounded-xl border p-4 text-sm" aria-live="polite">
            <div className="flex items-center justify-between gap-3">
              <h2 className="flex items-center gap-2 font-semibold">
                {live && <Loader2 className="size-4 animate-spin" />}
                지식 생성 · {job ? job.status : "상태 조회 중"}
              </h2>
            </div>
            {job && (
              <p className="text-muted-foreground">
                {job.step ? job.step : "작업 준비 중"}
                {job.progress &&
                  ` · 문서 ${job.progress.documents_done}/${job.progress.documents_total} · 구간 ${job.progress.sections_done}/${job.progress.sections_total}`}
              </p>
            )}
            {status.error && (
              <p role="alert" className="text-destructive">
                상태 조회 실패: {detailOf(status.error)}
              </p>
            )}
            {job?.error?.message && (
              <p role="alert" className="text-destructive">
                {job.error.message}
              </p>
            )}
            <p className="text-muted-foreground text-xs">작업 ID: {jobId}</p>
          </section>
        )}
        <LanceViewer />
      </div>
    </KnowledgeUploadZone>
  );
}
