"use client";

import { useQuery } from "@tanstack/react-query";
import { ChevronDown, ChevronRight, TriangleAlert } from "lucide-react";
import { useCallback, useDeferredValue, useMemo, useRef, useState, type ReactNode } from "react";

import { ConfidenceThresholdControl } from "@/components/ardp/confidence-threshold-control";
import { CopyButton } from "@/components/ardp/copy-button";
import { ErrorRetry } from "@/components/ardp/error-retry";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ButtonGroup } from "@/components/ui/button-group";
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Progress } from "@/components/ui/progress";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/ui/resizable";
import { Skeleton } from "@/components/ui/skeleton";
import { ArtifactError } from "@/lib/api/artifacts";
import type { BlockReview } from "@/lib/api/extractions";
import { DEFAULT_CONFIDENCE_THRESHOLDS } from "@/lib/confidence";
import { DEFAULT_PAGE_SIZE, pageCount } from "@/lib/pagination";
import {
  blockReviewsQueryOptions,
  extractionBlocksQueryOptions,
  extractionTextQueryOptions,
} from "@/lib/queries/extractions";

import { BlockDetail } from "./block-detail";
import { BlockList } from "./block-list";
import { MarkdownPanel, type ScrollRequest } from "./markdown-panel";
import {
  applyConfidenceThresholds,
  buildExtractionModel,
  nextReviewTarget,
  reviewProgress,
  type ExtractionModel,
} from "./model";

/** {@link ExtractionDialog} 의 props. */
export interface ExtractionDialogProps {
  jobId: number;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** 추출 단계 run. 추출 단계에 도달하지 않았으면 `null` */
  runId: string | null;
  inputName: string;
}

/** 산출물 하나의 추출 결과 상세 모달. */
export function ExtractionDialog({
  jobId,
  open,
  onOpenChange,
  runId,
  inputName,
}: ExtractionDialogProps) {
  const content = useRef<HTMLDivElement>(null);
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        ref={content}
        // 패널 손잡이 드래그가 바깥 클릭으로 판정되어 닫히는 문제 방지. react-resizable-panels 가
        // document capture 단계에서 pointerdown 을 먼저 처리해 Radix 의 내부 판정이 누락되기 때문
        onPointerDownOutside={(event) => {
          if (event.target instanceof Node && content.current?.contains(event.target)) {
            event.preventDefault();
          }
        }}
        className="flex h-[92vh] w-[96vw] max-w-none flex-col gap-0 overflow-hidden p-0 sm:max-w-none"
      >
        {open && runId ? (
          <ExtractionContent
            key={jobId + ":" + runId}
            jobId={jobId}
            runId={runId}
            inputName={inputName}
          />
        ) : (
          <DialogHeader className="p-5">
            <DialogTitle>추출 결과 상세</DialogTitle>
            <DialogDescription>
              {inputName} 은 아직 추출 단계에 도달하지 않아 볼 수 있는 결과가 없습니다.
            </DialogDescription>
          </DialogHeader>
        )}
      </DialogContent>
    </Dialog>
  );
}

interface ArtifactState {
  isPending: boolean;
  isError: boolean;
  error: Error | null;
  refetch: () => Promise<unknown>;
}

/** 파일별로 로드해 MD·메타데이터 실패가 블록 조회를 막지 않게 한다. */
function ExtractionContent({
  jobId,
  runId,
  inputName,
}: {
  jobId: number;
  runId: string;
  inputName: string;
}) {
  const markdown = useQuery(extractionTextQueryOptions(jobId, runId, "extracted.md"));
  const document = useQuery(extractionTextQueryOptions(jobId, runId, "document.json"));
  const blocks = useQuery(extractionBlocksQueryOptions(jobId, runId));
  const model = useMemo(
    () =>
      buildExtractionModel({
        run_id: runId,
        input_name: inputName,
        markdown: markdown.data,
        document: document.data,
        blocks: blocks.data,
      }),
    [runId, inputName, markdown.data, document.data, blocks.data],
  );
  return (
    <ExtractionView
      sourceModel={model}
      markdownState={markdown}
      blocksState={blocks}
      metadataState={document}
    />
  );
}

function ArtifactPanelState({
  query,
  optional = false,
  children,
}: {
  query: ArtifactState;
  optional?: boolean;
  children: ReactNode;
}) {
  if (query.isPending)
    return (
      <div role="status" className="space-y-3 p-4">
        <p className="text-muted-foreground text-xs">산출물을 불러오는 중입니다.</p>
        <Skeleton className="h-32 w-full" />
      </div>
    );
  if (query.isError) {
    if (optional && query.error instanceof ArtifactError && query.error.missing) {
      return (
        <p className="text-muted-foreground p-4 text-sm">
          이 실행에는 MD 산출물이 없습니다. Blocks에서 추출 내용을 확인해 주세요.
        </p>
      );
    }
    return (
      <div className="p-4">
        <ErrorRetry
          message={query.error?.message ?? "산출물 조회 실패"}
          onRetry={() => void query.refetch()}
        />
      </div>
    );
  }
  return children;
}

function PanelHeader({ title, children }: { title: ReactNode; children?: ReactNode }) {
  return (
    <div className="flex min-h-11 items-center gap-2 border-b px-3 py-2">
      <h3 className="text-sm font-semibold">{title}</h3>
      {children}
    </div>
  );
}

/**
 * MD · Blocks 두 패널과 선택 상태.
 *
 * @remarks
 * 선택은 run · block_id 로 관리. MD 는 선택 블록만 강조하고 문서 전체를 유지. 앞뒤
 * 문맥이 있어야 추출 결과가 맞는지 판단 가능하기 때문.
 */
function ExtractionView({
  sourceModel,
  markdownState,
  blocksState,
  metadataState,
}: {
  sourceModel: ExtractionModel;
  markdownState: ArtifactState;
  blocksState: ArtifactState;
  metadataState: ArtifactState;
}) {
  const [thresholds, setThresholds] = useState(() => ({ ...DEFAULT_CONFIDENCE_THRESHOLDS }));
  const deferredThresholds = useDeferredValue(thresholds);
  const model = useMemo(
    () => applyConfidenceThresholds(sourceModel, deferredThresholds),
    [sourceModel, deferredThresholds],
  );
  const confidenceCounts = useMemo(() => {
    const counts = { green: 0, yellow: 0, red: 0, unknown: 0 };
    for (const block of model.blocks) counts[block.auto.status ?? "unknown"] += 1;
    return counts;
  }, [model]);
  const reviewsQuery = useQuery(blockReviewsQueryOptions(model.runId));
  const reviews = useMemo(
    () => new Map<string, BlockReview>((reviewsQuery.data ?? []).map((r) => [r.block_id, r])),
    [reviewsQuery.data],
  );

  const [reviewMode, setReviewMode] = useState(false);
  const [blockId, setBlockId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(DEFAULT_PAGE_SIZE);
  const [scrollRequest, setScrollRequest] = useState<ScrollRequest | null>(null);
  const [notice, setNotice] = useState("");

  const progress = useMemo(() => reviewProgress(model.blocks, reviews), [model, reviews]);
  const types = useMemo(
    () => [...new Set(model.blocks.flatMap((block) => (block.type ? [block.type] : [])))].sort(),
    [model],
  );
  const selectedBlock = blockId ? (model.blockById.get(blockId) ?? null) : null;
  const listed = useMemo(
    () => (reviewMode ? model.blocks.filter((block) => block.target) : model.blocks),
    [model, reviewMode],
  );

  const currentPage = Math.min(page, pageCount(listed.length, pageSize));

  const selectBlock = useCallback(
    (id: string, options: { scroll: boolean }) => {
      const block = model.blockById.get(id);
      if (!block) return;
      setBlockId(id);
      setNotice("");
      const index = listed.findIndex((item) => item.id === id);
      if (index >= 0) setPage(Math.floor(index / pageSize) + 1);
      if (options.scroll && block.segmentIndex !== null) {
        setScrollRequest({ segmentIndex: block.segmentIndex, key: Date.now() });
      }
    },
    [model, listed, pageSize],
  );

  const onMarkdownBlock = useCallback(
    (id: string) => selectBlock(id, { scroll: false }),
    [selectBlock],
  );

  const goNext = () => {
    const target = nextReviewTarget(model.blocks, reviews, blockId);
    if (target) selectBlock(target.id, { scroll: true });
    else setNotice("남은 검토 대상이 없습니다.");
  };

  const pending = progress.targets - progress.done;
  const warningCount = model.dataWarnings.length + model.processingWarnings.length;

  return (
    <>
      <DialogHeader className="gap-3 border-b px-5 py-4 pr-12">
        <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
          <div className="min-w-0 flex-1 space-y-1">
            <DialogTitle>추출 결과 상세</DialogTitle>
            <DialogDescription asChild>
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                <span className="text-foreground min-w-0 break-all font-medium">
                  {model.documentName}
                </span>
                {model.fileType ? (
                  <Badge variant="outline" className="uppercase">
                    {model.fileType}
                  </Badge>
                ) : null}
                <span className="group/copy flex items-center gap-1">
                  실행 <span className="tabular-nums">{model.runId}</span>
                  <CopyButton value={model.runId} label="추출 실행 식별자" />
                </span>
              </div>
            </DialogDescription>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <ButtonGroup aria-label="표시 범위">
              <Button
                size="sm"
                variant={reviewMode ? "outline" : "secondary"}
                aria-pressed={!reviewMode}
                onClick={() => {
                  setReviewMode(false);
                  setPage(1);
                }}
              >
                전체
              </Button>
              <Button
                size="sm"
                variant={reviewMode ? "secondary" : "outline"}
                aria-pressed={reviewMode}
                onClick={() => {
                  setReviewMode(true);
                  setPage(1);
                }}
              >
                검토 필요 ({progress.targets})
              </Button>
            </ButtonGroup>
            <Button size="sm" onClick={goNext} disabled={pending === 0}>
              다음 검토 대상
              <ChevronRight />
            </Button>
            <dl className="flex gap-5 text-xs">
              <div>
                <dt className="text-muted-foreground">검토 대상</dt>
                <dd className="text-base font-semibold tabular-nums">{progress.targets}개</dd>
              </div>
              <div className="w-40">
                <dt className="text-muted-foreground">사용자 검토</dt>
                <dd className="space-y-1">
                  <span className="text-base font-semibold tabular-nums">
                    {progress.done} / {progress.targets}
                  </span>
                  {progress.held ? (
                    <span className="text-muted-foreground ml-1">보류 {progress.held}</span>
                  ) : null}
                  <Progress
                    value={progress.targets ? (progress.done / progress.targets) * 100 : 0}
                    aria-label="사용자 검토 진행률"
                  />
                </dd>
              </div>
            </dl>
          </div>
        </div>
        <ConfidenceThresholdControl
          value={thresholds}
          counts={confidenceCounts}
          description="AI 생성 내용과 원본의 검토 필요 판정은 임계값과 관계없이 검토 대상에 포함됩니다."
          disabled={blocksState.isPending || blocksState.isError}
          updating={thresholds !== deferredThresholds}
          onChange={(next) => {
            setThresholds(next);
            setPage(1);
            setNotice("");
          }}
        />
        {metadataState.isError ? (
          <ErrorRetry
            variant="inline"
            message={metadataState.error?.message ?? "문서 정보를 불러오지 못했습니다."}
            onRetry={() => void metadataState.refetch()}
          />
        ) : null}
        {notice ? (
          <p role="status" className="text-muted-foreground text-xs">
            {notice}
          </p>
        ) : null}
        {reviewsQuery.isError ? (
          <ErrorRetry
            variant="inline"
            message={`${reviewsQuery.error.message} 사용자 검토 상태를 표시할 수 없습니다.`}
            onRetry={() => void reviewsQuery.refetch()}
          />
        ) : null}
        {warningCount ? <WarningArea model={model} /> : null}
      </DialogHeader>

      <ResizablePanelGroup orientation="horizontal" className="min-h-0 flex-1">
        <ResizablePanel defaultSize="60" minSize="25" className="flex min-w-0 flex-col">
          <PanelHeader title="MD 문서">
            <span className="text-muted-foreground text-xs">추출 결과 · 원본 문서 아님</span>
          </PanelHeader>
          <div className="min-h-0 flex-1 overflow-auto">
            <ArtifactPanelState query={markdownState} optional>
              <MarkdownPanel
                model={model}
                reviews={reviews}
                selectedBlockId={blockId}
                reviewMode={reviewMode}
                scrollRequest={scrollRequest}
                onSelectBlock={onMarkdownBlock}
              />
            </ArtifactPanelState>
          </div>
        </ResizablePanel>
        <ResizableHandle withHandle />
        <ResizablePanel defaultSize="40" minSize="25" className="flex min-w-0 flex-col">
          <ResizablePanelGroup orientation="vertical">
            <ResizablePanel defaultSize="45" minSize="20" className="flex min-h-0 flex-col">
              <PanelHeader title={`Blocks (${listed.length})`} />
              <div className="min-h-0 flex-1 overflow-auto">
                <ArtifactPanelState query={blocksState}>
                  <BlockList
                    blocks={listed}
                    reviews={reviews}
                    selectedBlockId={blockId}
                    page={currentPage}
                    pageSize={pageSize}
                    onPage={setPage}
                    onPageSize={setPageSize}
                    onSelect={(id) => selectBlock(id, { scroll: true })}
                    empty={reviewMode ? "검토 대상 블록이 없습니다." : "블록이 없습니다."}
                  />
                </ArtifactPanelState>
              </div>
            </ResizablePanel>
            <ResizableHandle withHandle />
            <ResizablePanel defaultSize="55" minSize="20" className="flex min-h-0 flex-col">
              <PanelHeader title="블록 상세 정보" />
              <div className="min-h-0 flex-1 overflow-auto">
                {selectedBlock ? (
                  <BlockDetail
                    key={selectedBlock.id}
                    block={selectedBlock}
                    model={model}
                    review={reviews.get(selectedBlock.id)}
                    types={types}
                  />
                ) : (
                  <p className="text-muted-foreground p-4 text-sm">
                    MD 나 목록에서 블록을 선택해 주세요.
                  </p>
                )}
              </div>
            </ResizablePanel>
          </ResizablePanelGroup>
        </ResizablePanel>
      </ResizablePanelGroup>
    </>
  );
}

/**
 * 문서 경고 영역.
 *
 * @remarks
 * 처리 경고는 대응하는 블록이 없을 수 있어 블록 검토와 따로 표시. 블록을 모두 확인해도
 * 해결된 것으로 처리하지 않음.
 */
function WarningArea({ model }: { model: ExtractionModel }) {
  return (
    <Collapsible className="border-status-review-border bg-status-review-subtle/50 rounded-md border text-xs">
      <CollapsibleTrigger className="text-status-review flex w-full items-center gap-1.5 px-3 py-2 text-left font-medium">
        <TriangleAlert aria-hidden="true" className="size-3.5" />
        {model.processingWarnings.length ? (
          <>처리 경고 {model.processingWarnings.length}건 · </>
        ) : null}
        데이터 경고 {model.dataWarnings.length}건
        <ChevronDown aria-hidden="true" className="ml-auto size-3.5" />
      </CollapsibleTrigger>
      <CollapsibleContent className="max-h-48 space-y-3 overflow-auto px-3 pb-3">
        {model.processingWarnings.length ? (
          <section className="space-y-1">
            <h4 className="font-medium">처리 경고 (문서 단위)</h4>
            <ul className="list-disc space-y-0.5 pl-4">
              {model.processingWarnings.map((warning, index) => (
                <li key={index}>
                  {warning.page !== null ? `${warning.page}쪽 · ` : ""}
                  {warning.message}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {model.dataWarnings.length ? (
          <section className="space-y-1">
            <h4 className="font-medium">데이터 경고 (산출물 불일치 · 누락)</h4>
            <ul className="list-disc space-y-0.5 pl-4">
              {model.dataWarnings.map((warning, index) => (
                <li key={index}>{warning.message}</li>
              ))}
            </ul>
          </section>
        ) : null}
      </CollapsibleContent>
    </Collapsible>
  );
}
