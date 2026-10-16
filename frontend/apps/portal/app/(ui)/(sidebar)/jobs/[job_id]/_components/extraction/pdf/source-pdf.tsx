"use client";

import { useQuery } from "@tanstack/react-query";
import type { PDFDocumentLoadingTask, PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { runFileUrlQueryOptions, storageFileUrlQueryOptions } from "@/lib/queries/artifacts";
import { extractionInputQueryOptions } from "@/lib/queries/extractions";
import type { BlockView } from "../model";
import { PanelHeader } from "../panel-header";
import { bboxToViewportRect } from "./pdf-bbox";
import { pdfSourceOf } from "./pdf-source";

type Viewport = ReturnType<PDFPageProxy["getViewport"]>;

export function SourcePdf({
  jobId,
  runId,
  fileType,
  selectedBlock,
}: {
  jobId: number;
  runId: string;
  fileType: string | null;
  selectedBlock: BlockView | null;
}) {
  const source = pdfSourceOf(fileType);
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
  const query = source === "converted" ? converted : original;
  const [document, setDocument] = useState<{ url: string; pdf: PDFDocumentProxy } | null>(null);
  const [pageNumber, setPageNumber] = useState(1);
  const [pageView, setPageView] = useState<{
    number: number;
    view: number[];
    viewport: Viewport;
  } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [width, setWidth] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const url = query.data?.url;
  const selectedPage = Number(
    selectedBlock?.location.find((item) => item.label === "페이지")?.value,
  );

  useEffect(() => {
    if (!url) return;
    let disposed = false;
    let loadingTask: PDFDocumentLoadingTask | null = null;
    setDocument(null);
    setPageView(null);
    setError(null);
    void (async () => {
      const pdfjs = await import("pdfjs-dist");
      pdfjs.GlobalWorkerOptions.workerSrc = new URL(
        "pdfjs-dist/build/pdf.worker.min.mjs",
        import.meta.url,
      ).toString();
      if (disposed) return;
      loadingTask = pdfjs.getDocument({ url });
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
  }, [url]);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const observer = new ResizeObserver(() => setWidth(Math.max(0, element.clientWidth - 24)));
    observer.observe(element);
    setWidth(Math.max(0, element.clientWidth - 24));
    return () => observer.disconnect();
  }, [document]);

  useEffect(() => {
    if (!document || document.url !== url) return;
    if (
      Number.isSafeInteger(selectedPage) &&
      selectedPage > 0 &&
      selectedPage <= document.pdf.numPages
    ) {
      setPageNumber(selectedPage);
    }
  }, [document, selectedPage, url]);

  useEffect(() => {
    if (!document || document.url !== url || width <= 0) return;
    const activeDocument = document;
    let disposed = false;
    let renderTask: ReturnType<PDFPageProxy["render"]> | null = null;
    setPageView(null);
    setError(null);
    void (async () => {
      const pdfPage = await activeDocument.pdf.getPage(pageNumber);
      if (disposed) return;
      const originalViewport = pdfPage.getViewport({ scale: 1 });
      const viewport = pdfPage.getViewport({ scale: width / originalViewport.width });
      const canvas = canvasRef.current;
      if (!canvas) return;
      const context = canvas.getContext("2d");
      if (!context) throw new Error("PDF 캔버스를 만들 수 없습니다.");
      const outputScale = window.devicePixelRatio || 1;
      canvas.width = Math.floor(viewport.width * outputScale);
      canvas.height = Math.floor(viewport.height * outputScale);
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;
      renderTask = pdfPage.render({
        canvas,
        canvasContext: context,
        viewport,
        transform: outputScale !== 1 ? [outputScale, 0, 0, outputScale, 0, 0] : undefined,
      });
      await renderTask.promise;
      if (!disposed) setPageView({ number: pageNumber, view: pdfPage.view, viewport });
    })().catch((cause: unknown) => {
      if (!disposed && !(cause instanceof Error && cause.name === "RenderingCancelledException")) {
        setError(cause instanceof Error ? cause.message : "PDF 페이지를 표시할 수 없습니다.");
      }
    });
    return () => {
      disposed = true;
      renderTask?.cancel();
    };
  }, [document, pageNumber, width, url]);

  const pdf = document && document.url === url ? document.pdf : null;
  const bbox =
    selectedPage === pageNumber && pageView?.number === pageNumber && selectedBlock?.bbox
      ? bboxToViewportRect(selectedBlock.bbox, pageView.view, pageView.viewport)
      : null;

  return (
    <>
      <PanelHeader title={source === "converted" ? "변환 PDF" : "원본 PDF"}>
        {pdf ? (
          <div className="ml-auto flex items-center gap-1 text-xs tabular-nums">
            <Button
              type="button"
              size="xs"
              variant="ghost"
              disabled={pageNumber <= 1}
              onClick={() => setPageNumber((current) => current - 1)}
            >
              이전
            </Button>
            <span>
              {pageNumber} / {pdf.numPages}
            </span>
            <Button
              type="button"
              size="xs"
              variant="ghost"
              disabled={pageNumber >= pdf.numPages}
              onClick={() => setPageNumber((current) => current + 1)}
            >
              다음
            </Button>
          </div>
        ) : null}
      </PanelHeader>
      <div ref={containerRef} className="min-h-0 flex-1 overflow-auto p-3">
        {(source === "original" && input.isError) || query.isError || error ? (
          <div role="status" className="text-status-error space-y-2 text-sm">
            <p>
              {(source === "original" ? input.error?.message : null) ??
                query.error?.message ??
                error}
            </p>
            <Button
              type="button"
              size="xs"
              variant="outline"
              onClick={() =>
                void (source === "original" && input.isError ? input.refetch() : query.refetch())
              }
            >
              다시 시도
            </Button>
          </div>
        ) : !source ? (
          <p role="status" className="text-muted-foreground text-sm">
            이 파일 형식의 PDF 미리보기는 제공되지 않습니다.
          </p>
        ) : source === "original" && inputUri && !validOriginalUri ? (
          <p role="status" className="text-muted-foreground text-sm">
            원본 PDF 경로를 확인할 수 없습니다.
          </p>
        ) : !pdf ? (
          <p role="status" className="text-muted-foreground text-sm">
            {source === "converted" ? "변환 PDF" : "원본 PDF"}를 불러오는 중입니다.
          </p>
        ) : null}
        <div
          className={pdf && !error ? "relative" : "hidden"}
          style={
            pageView
              ? { width: pageView.viewport.width, height: pageView.viewport.height }
              : undefined
          }
        >
          <canvas
            key={`${pageNumber}-${width}`}
            ref={canvasRef}
            className="block"
            aria-label={`${pageNumber}페이지 ${source === "converted" ? "변환" : "원본"} PDF`}
          />
          {bbox ? (
            <div
              aria-label={`${selectedBlock?.id} bbox`}
              className="pointer-events-none absolute border-2 border-red-600 bg-red-500/15"
              style={{ left: bbox.x, top: bbox.y, width: bbox.width, height: bbox.height }}
            />
          ) : null}
        </div>
      </div>
    </>
  );
}
