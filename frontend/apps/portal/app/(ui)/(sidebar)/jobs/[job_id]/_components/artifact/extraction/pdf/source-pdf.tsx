"use client";

import { useQuery } from "@tanstack/react-query";
import type { PDFDocumentLoadingTask, PDFDocumentProxy } from "pdfjs-dist";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { ArtifactError } from "@/lib/api/artifacts";
import { runFileUrlQueryOptions, storageFileUrlQueryOptions } from "@/lib/queries/artifacts";
import { extractionInputQueryOptions, extractionTextQueryOptions } from "@/lib/queries/extractions";
import { PanelHeader } from "../../_components/panel-header";
import type { BlockView } from "../model";
import { pageImageCount } from "./image-pages";
import { pdfSourceOf } from "./pdf-source";
import { LazySourcePage, blockPage, type PageSelection } from "./source-page";
import { PdfPageContent, ImagePageContent } from "./source-page-content";

const EMPTY_BLOCKS: readonly BlockView[] = [];

export function SourcePdf({
  jobId,
  runId,
  fileType,
  selectedBlock,
  onSelectBlock,
  blocks,
}: {
  jobId: number;
  runId: string;
  fileType: string | null;
  selectedBlock: BlockView | null;
  onSelectBlock: (id: string) => void;
  blocks: readonly BlockView[];
}) {
  const source = pdfSourceOf(fileType);
  const metadata = useQuery({
    ...extractionTextQueryOptions(jobId, runId, "document.json"),
    enabled: source === "original",
  });
  const metadataPageCount = useMemo(() => pageImageCount(metadata.data), [metadata.data]);
  const input = useQuery({
    ...extractionInputQueryOptions(jobId, runId),
    enabled: source === "original",
  });
  const inputUri = input.data;
  const validOriginalUri =
    typeof inputUri === "string" && /^s3:\/\/[^/]+\/.+\.pdf$/i.test(inputUri);
  const original = useQuery({
    ...storageFileUrlQueryOptions(inputUri ?? ""),
    enabled: source === "original" && validOriginalUri,
  });
  const converted = useQuery({
    ...runFileUrlQueryOptions(jobId, runId, "converted.pdf"),
    enabled: source === "converted",
  });
  // PDF 입력은 페이지 이미지를 우선한다. 변환 PDF가 없는 실행도 기존 이미지 경로를 쓴다.
  const useImages =
    source === "original" ||
    (source === "converted" && converted.error instanceof ArtifactError && converted.error.missing);
  const query = source === "converted" ? converted : original;
  const [document, setDocument] = useState<{ url: string; pdf: PDFDocumentProxy } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [width, setWidth] = useState(0);
  const [showAll, setShowAll] = useState(true);
  const [imageCount, setImageCount] = useState(1);
  const [reload, setReload] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const focusedRef = useRef<string | null>(null);
  const url = query.data?.url;
  const blocksByPage = useMemo(() => {
    const pages = new Map<number, BlockView[]>();
    for (const block of blocks) {
      const page = blockPage(block);
      if (!page) continue;
      const items = pages.get(page) ?? [];
      items.push(block);
      pages.set(page, items);
    }
    return pages;
  }, [blocks]);
  const selectedPage = selectedBlock ? blockPage(selectedBlock) : null;
  const knownImageCount = Math.max(imageCount, selectedPage ?? 1, ...blocksByPage.keys());
  const selection: PageSelection = {
    selectedBlock,
    showAll,
    containerRef,
    focusedRef,
    onSelectBlock,
  };

  useEffect(() => {
    if (!url) return;
    let disposed = false;
    let loadingTask: PDFDocumentLoadingTask | null = null;
    setDocument(null);
    setError(null);
    void (async () => {
      const pdfjs = await import("pdfjs-dist");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL(
        "pdfjs-dist/build/pdf.worker.min.mjs",
        import.meta.url,
      ).toString();
      if (disposed) return;
      loadingTask = pdfjs.getDocument({ url, disableAutoFetch: true, disableStream: true });
      const pdf = await loadingTask.promise;
      if (disposed) return;
      setDocument({ url, pdf });
    })().catch((cause: unknown) => {
      if (!disposed) setError(cause instanceof Error ? cause.message : "PDF를 열 수 없습니다.");
    });
    return () => {
      disposed = true;
      void loadingTask?.destroy();
    };
  }, [url, reload]);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const resize = () => setWidth(Math.max(0, element.clientWidth - 24));
    const observer = new ResizeObserver(resize);
    observer.observe(element);
    resize();
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    focusedRef.current = null;
  }, [selectedBlock?.id]);

  const pdf = document?.url === url ? document?.pdf : null;
  const knownPageCount = pdf?.numPages ?? metadataPageCount;
  const count = useImages ? (knownPageCount ?? knownImageCount) : (pdf?.numPages ?? 0);
  const failure =
    (source === "original" ? input.error?.message : null) ?? query.error?.message ?? error;
  const pdfState = failure ? (
    <div role="status" className="text-status-error space-y-2 p-3 text-sm">
      <p>{failure}</p>
      <Button
        size="xs"
        variant="outline"
        onClick={() => {
          if (error) setReload((value) => value + 1);
          else void (source === "original" && input.isError ? input.refetch() : query.refetch());
        }}
      >
        다시 시도
      </Button>
    </div>
  ) : source === "original" && inputUri && !validOriginalUri ? (
    <p role="status" className="text-muted-foreground p-3 text-sm">
      원본 PDF 경로를 확인할 수 없습니다.
    </p>
  ) : (
    <p role="status" className="text-muted-foreground p-3 text-sm">
      PDF를 불러오는 중입니다.
    </p>
  );

  return (
    <>
      <PanelHeader title="원본">
        <div className="ml-auto flex flex-wrap items-center justify-end gap-3">
          {knownPageCount && (
            <span className="text-muted-foreground text-xs">총 {knownPageCount}페이지</span>
          )}
          <label className="flex cursor-pointer items-center gap-1.5 whitespace-nowrap text-xs">
            <Checkbox checked={showAll} onCheckedChange={(value) => setShowAll(value === true)} />
            전체 Block 표시
          </label>
        </div>
      </PanelHeader>
      <div ref={containerRef} className="bg-muted/30 min-h-0 flex-1 overflow-auto p-3">
        {!useImages && (failure || !count) ? (
          pdfState
        ) : (
          <div className="space-y-4">
            {Array.from({ length: count }, (_, index) => {
              const page = index + 1;
              const pageBlocks = blocksByPage.get(page) ?? EMPTY_BLOCKS;
              return (
                <LazySourcePage
                  key={`${runId}-${page}`}
                  page={page}
                  width={width}
                  selection={selection}
                >
                  {(setRatio) =>
                    pdf && !useImages ? (
                      <PdfPageContent
                        pdf={pdf}
                        page={page}
                        width={width}
                        blocks={pageBlocks}
                        selection={selection}
                        onRatio={setRatio}
                      />
                    ) : (
                      <ImagePageContent
                        jobId={jobId}
                        runId={runId}
                        page={page}
                        blocks={pageBlocks}
                        selection={selection}
                        onRatio={setRatio}
                        onAvailable={() => {
                          if (!knownPageCount) setImageCount((value) => Math.max(value, page + 1));
                        }}
                        fallback={
                          source === "original" ? (
                            pdf && page <= pdf.numPages ? (
                              <PdfPageContent
                                pdf={pdf}
                                page={page}
                                width={width}
                                blocks={pageBlocks}
                                selection={selection}
                                onRatio={setRatio}
                              />
                            ) : (
                              pdfState
                            )
                          ) : undefined
                        }
                      />
                    )
                  }
                </LazySourcePage>
              );
            })}
          </div>
        )}
      </div>
    </>
  );
}
