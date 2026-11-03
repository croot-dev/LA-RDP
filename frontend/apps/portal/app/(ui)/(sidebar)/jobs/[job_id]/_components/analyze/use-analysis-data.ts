"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { analysisQueryOptions, invalidateAnalysis, manifestQueryOptions } from "./data/queries";
import type { AnalysisData, AnalysisDocument, Manifest } from "./data/types";

export const EMPTY_ANALYSIS: AnalysisData = {
  documents: [],
  warnings: [],
  total: 0,
};
interface Update {
  id: string;
  runId: string;
  attempt: number;
  manifest: Manifest | null;
  error: string | null;
}

/** 실행이 바뀐 뒤 도착한 과거 응답이 현재 문서 정보를 덮어쓰지 않게 한다. */
export function applyManifests(
  data: AnalysisData | undefined,
  updates: Update[],
): AnalysisData | undefined {
  if (!data) return data;
  const indexed = new Map(updates.map((update) => [update.id, update]));
  let changed = false;
  const documents = data.documents.map((document) => {
    const update = indexed.get(document.id),
      run = document.semanticRun;
    if (
      !update ||
      run?.run_id !== update.runId ||
      run.attempt_seq !== update.attempt ||
      (document.manifest === update.manifest && document.error === update.error)
    )
      return document;
    changed = true;
    return {
      ...document,
      manifest: update.manifest,
      docId: update.manifest?.docId ?? document.docId,
      error: update.error,
    };
  });
  return changed ? { ...data, documents } : data;
}

export function useAnalysisData(jobId: number, selectedId: string | null, revision: string) {
  const client = useQueryClient();
  const query = useQuery(analysisQueryOptions(jobId));
  const data = query.data ?? EMPTY_ANALYSIS;
  const previousRevision = useRef(revision);
  useEffect(() => {
    if (previousRevision.current === revision) return;
    previousRevision.current = revision;
    void invalidateAnalysis(client, jobId);
  }, [client, jobId, revision]);
  const selected = data.documents.find((document) => document.id === selectedId);
  const run = selected?.semanticRun;
  const manifestPending = Boolean(
    run?.status === "COMPLETED" && !selected?.manifest && !selected?.error,
  );
  const manifest = useQuery({
    ...manifestQueryOptions(jobId, run?.run_id ?? "", run?.attempt_seq ?? 0),
    enabled: manifestPending,
  });
  useEffect(() => {
    if (!selected || !run || (!manifest.isSuccess && !manifest.isError)) return;
    client.setQueryData<AnalysisData>(analysisQueryOptions(jobId).queryKey, (current) =>
      applyManifests(current, [
        {
          id: selected.id,
          runId: run.run_id,
          attempt: run.attempt_seq,
          manifest: manifest.data ?? null,
          error: manifest.error?.message ?? null,
        },
      ]),
    );
  }, [
    selected,
    run,
    manifest.isSuccess,
    manifest.isError,
    manifest.data,
    manifest.error,
    client,
    jobId,
  ]);
  return {
    query,
    data,
    selectedLoading: manifestPending,
  };
}
