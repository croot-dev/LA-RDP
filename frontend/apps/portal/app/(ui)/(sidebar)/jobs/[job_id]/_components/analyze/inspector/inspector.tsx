"use client";
import type { UseQueryResult } from "@tanstack/react-query";
import { X } from "lucide-react";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { cn } from "@/lib/utils";
import type { MeaningListPage } from "../data/meaning-list";
import type { parseItems } from "../data/parse";
import {
  itemNodeId,
  itemTypeLabel,
  type AnalysisData,
  type AnalysisDocument,
  type GraphEdge,
  type MeaningExploration,
  type MeaningItem,
} from "../data/types";
import { PanelToggle } from "../panel-toggle";
import styles from "../workspace/analysis.module.css";
import { DocumentSummary } from "./document-summary";
import { ItemDetail } from "./item-detail";
import { MeaningList } from "./meaning-list";
import { RelationDetail } from "./relation-detail";
import { Empty } from "./shared";

interface Props {
  jobId: number;
  data: AnalysisData;
  document: AnalysisDocument | null;
  loadingManifest?: boolean;
  items: UseQueryResult<ReturnType<typeof parseItems>>;
  selectedItem: string | null;
  selectedEdge: GraphEdge | null;
  exploration: MeaningExploration | null;
  graphItems: MeaningItem[];
  listing: MeaningListPage;
  onListPage: (page: number) => void;
  onCloseDetail: () => void;
  onFocusItem: (id: string) => void;
  onSelectItem: (id: string) => void;
  onCollapse: () => void;
}

function scopeTitle(scope: MeaningExploration | null) {
  if (scope?.mode === "item") return "연결 항목";
  if (scope?.mode === "search") return "검색 결과";
  if (scope?.mode === "type" && scope.type) return itemTypeLabel(scope.type);
  return "의미 항목";
}

/** 요약·목록을 기본 화면에 함께 두고, 선택 상세만 한 단계로 열고 닫는다. */
export function Inspector(props: Props) {
  const { jobId, document, exploration, items } = props;
  const selected = items.data?.items.find((item) => itemNodeId(item.id) === props.selectedItem);
  const detail =
    document &&
    (selected ? (
      <ItemDetail
        key={selected.id}
        jobId={jobId}
        document={document}
        item={selected}
        items={items.data?.items ?? []}
        relatedItems={props.graphItems}
        focused={exploration?.itemId === selected.id}
        onFocus={props.onFocusItem}
        onSelect={props.onSelectItem}
      />
    ) : props.selectedEdge ? (
      <RelationDetail
        jobId={jobId}
        document={document}
        edge={props.selectedEdge}
        items={items.data?.items ?? []}
        onSelect={props.onSelectItem}
      />
    ) : null);
  const listKey = JSON.stringify([
    exploration?.mode,
    exploration?.type,
    exploration?.query,
    exploration?.itemId,
    exploration?.depth,
  ]);
  const ready = !props.loadingManifest && !(items.isPending && items.isFetching);
  const feedback = (
    <>
      {document?.error && (
        <p role="alert" className="text-destructive text-xs">
          {document.error}
        </p>
      )}
      {(props.loadingManifest || items.isFetching) && <Skeleton className="h-24" />}
      {items.isError && (
        <ErrorRetry
          variant="inline"
          message={items.error.message}
          onRetry={() => void items.refetch()}
        />
      )}
      {Boolean(items.data?.rejected) && (
        <p className="text-destructive text-xs">
          의미 항목 {items.data?.rejected}건을 표시하지 못했습니다.
        </p>
      )}
    </>
  );

  return (
    <aside className={cn(styles.panel, "@container/inspector")} aria-label="Inspector">
      <header className={styles.panelHeader}>
        <h2 className="truncate text-sm font-semibold">
          {detail ? (selected ? "항목 상세" : "관계 상세") : "문서 분석"}
        </h2>
        <div className="flex items-center gap-1">
          {detail && (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  aria-label="상세 닫기"
                  onClick={props.onCloseDetail}
                >
                  <X />
                </Button>
              </TooltipTrigger>
              <TooltipContent>상세 닫기</TooltipContent>
            </Tooltip>
          )}
          <PanelToggle side="right" open onToggle={props.onCollapse} />
        </div>
      </header>
      {/* 상세를 보는 동안 기본 화면을 보존해 요약 펼침 상태와 목록 스크롤이 유지된다. */}
      <div
        key={listKey}
        hidden={Boolean(detail)}
        className={cn(styles.scrollBody, "space-y-4 p-4")}
      >
        {!document ? (
          <Empty>
            {props.data.documents.length ? "문서를 선택해 주세요." : "분석할 문서가 없습니다."}
          </Empty>
        ) : (
          <>
            {feedback}
            {ready && (
              <DocumentSummary
                jobId={jobId}
                document={document}
                items={items.data?.items ?? []}
                onSelectItem={props.onSelectItem}
              >
                <MeaningList
                  title={scopeTitle(exploration)}
                  listing={props.listing}
                  defaultExpanded={exploration?.mode === "search"}
                  loading={items.isFetching}
                  onPage={props.onListPage}
                  onSelect={props.onSelectItem}
                />
              </DocumentSummary>
            )}
          </>
        )}
      </div>
      {detail && (
        <div
          key={props.selectedItem ?? props.selectedEdge?.id}
          className={cn(styles.scrollBody, "space-y-4 p-4")}
        >
          {feedback}
          {detail}
        </div>
      )}
    </aside>
  );
}
