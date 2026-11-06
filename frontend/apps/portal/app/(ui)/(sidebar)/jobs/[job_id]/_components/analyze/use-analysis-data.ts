"use client";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef } from "react";
import { completedRelationRun, documentRelationGraph } from "./data/document-relations";
import { analysisQueryOptions, invalidateAnalysis, relationsQueryOptions } from "./data/queries";
import type { AnalysisData } from "./data/types";

export const EMPTY_ANALYSIS: AnalysisData = {
  documents: [],
  warnings: [],
  total: 0,
};
export function useAnalysisData(jobId: number, revision: string) {
  const client = useQueryClient();
  const query = useQuery(analysisQueryOptions(jobId));
  const data = query.data ?? EMPTY_ANALYSIS;
  const relationRun = useMemo(() => completedRelationRun(data.documents), [data.documents]);
  const relations = useQuery(
    relationsQueryOptions(jobId, relationRun?.run_id ?? "", relationRun?.attempt_seq ?? 0),
  );
  const overview = useMemo(
    () => documentRelationGraph(data.documents, relations.data?.relations ?? []),
    [data.documents, relations.data],
  );
  const hasRelations =
    Boolean(relationRun) && (!relations.isSuccess || overview.relations.length > 0);
  const relationWarnings = [
    ...(relations.data?.rejected
      ? [`관계 ${relations.data.rejected}건을 표시하지 못했습니다.`]
      : []),
    ...(relations.data?.sections
      ? [`구간 단위 관계 ${relations.data.sections}건은 문서 전체 보기에서 제외했습니다.`]
      : []),
    ...(overview.unresolved
      ? [`관계 ${overview.unresolved}건의 문서를 현재 목록에서 찾을 수 없습니다.`]
      : []),
  ];
  const previousRevision = useRef(revision);
  useEffect(() => {
    if (previousRevision.current === revision) return;
    previousRevision.current = revision;
    void invalidateAnalysis(client, jobId);
  }, [client, jobId, revision]);
  return {
    query,
    data,
    hasRelations,
    relations,
    overview,
    relationWarnings,
  };
}
