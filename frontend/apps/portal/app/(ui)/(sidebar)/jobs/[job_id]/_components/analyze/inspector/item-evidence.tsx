"use client";
import { useQuery } from "@tanstack/react-query";
import { useMemo } from "react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Skeleton } from "@/components/ui/skeleton";
import { extractionBlocksQueryOptions } from "@/lib/queries/extractions";
import { buildExtractionModel, type BlockView } from "../../artifact/extraction/model";
import { itemSourceRun } from "../data/item-detail";
import type { AnalysisDocument, MeaningItem } from "../data/types";
import { Disclosure } from "./disclosure";
import { Empty, InspectorSection } from "./shared";

export function ItemEvidence({
  jobId,
  document,
  item,
}: {
  jobId: number;
  document: AnalysisDocument;
  item: MeaningItem;
}) {
  const run = itemSourceRun(document);
  const sources = [
    ...new Map(item.sources.map((source) => [`${source.type}:${source.id}`, source])).values(),
  ];
  const blockSources = sources.filter((source) => source.type === "block");
  const blocks = useQuery({
    ...extractionBlocksQueryOptions(jobId, run?.run_id ?? ""),
    enabled: Boolean(run && blockSources.length),
  });
  const model = useMemo(
    () =>
      run && blocks.data ? buildExtractionModel({ run_id: run.run_id, blocks: blocks.data }) : null,
    [run, blocks.data],
  );
  const primary =
    blockSources.find((source) => {
      const block = model?.blockById.get(source.id);
      return block?.text && !block.generated;
    }) ?? blockSources[0];
  const additional = blockSources.filter((source) => source !== primary);

  return (
    <InspectorSection title="원문 근거">
      {!sources.length && <Empty>등록된 근거가 없습니다.</Empty>}
      {blockSources.length > 0 && !run && <Empty>연결된 추출 산출물을 확인할 수 없습니다.</Empty>}
      {run && blockSources.length > 0 && blocks.isPending && <Skeleton className="h-24" />}
      {run && blockSources.length > 0 && blocks.isError && (
        <ErrorRetry
          variant="inline"
          message={blocks.error.message}
          onRetry={() => void blocks.refetch()}
        />
      )}
      {model && primary && (
        <EvidenceBlock source={primary} block={model.blockById.get(primary.id)} />
      )}
      {model && blockSources.length > 1 && (
        <Disclosure title={`원문 근거 ${blockSources.length - 1}개 더 보기`}>
          {additional.map((source) => (
            <EvidenceBlock key={source.id} source={source} block={model.blockById.get(source.id)} />
          ))}
        </Disclosure>
      )}
      {sources
        .filter((source) => source.type !== "block")
        .map((source) => (
          <p
            key={`${source.type}:${source.id}`}
            className="text-muted-foreground break-all text-xs"
          >
            도메인 지식 · {source.id}
          </p>
        ))}
    </InspectorSection>
  );
}

function EvidenceBlock({
  source,
  block,
}: {
  source: MeaningItem["sources"][number];
  block?: BlockView;
}) {
  return (
    <article className="space-y-2 rounded-lg border p-3 text-xs">
      <p className="text-muted-foreground" title={source.id}>
        {block?.location.map((location) => `${location.label} ${location.value}`).join(" · ") ||
          (source.page !== null ? `p. ${source.page}` : "본문")}
        {block?.generated && (
          <span className="ml-2 text-amber-700 dark:text-amber-300">AI 생성 설명</span>
        )}
      </p>
      {block?.text ? (
        <>
          <p className="whitespace-pre-wrap break-words leading-6">
            {block.text.slice(0, 600)}
            {block.text.length > 600 && "…"}
          </p>
          {block.text.length > 600 && (
            <details>
              <summary className="text-primary cursor-pointer">근거 전체 보기</summary>
              <p className="mt-2 whitespace-pre-wrap break-words leading-6">{block.text}</p>
            </details>
          )}
        </>
      ) : (
        <Empty>{block ? "본문 텍스트가 없습니다." : "참조한 본문을 찾을 수 없습니다."}</Empty>
      )}
    </article>
  );
}
