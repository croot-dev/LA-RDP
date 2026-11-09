"use client";

import { useQuery } from "@tanstack/react-query";
import type { PDFDocumentProxy, PDFPageProxy } from "pdfjs-dist";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "@/components/ui/button";
import { ArtifactError } from "@/lib/api/artifacts";
import { runFileUrlQueryOptions } from "@/lib/queries/artifacts";
import type { BlockView } from "../model";
import { imageBoxStyle, pageImageFile } from "./image-pages";
import { bboxToViewportRect } from "./pdf-bbox";
import { PageBoxes, type PageSelection } from "./source-page";

type PageProps = {
  page: number;
  blocks: readonly BlockView[];
  selection: PageSelection;
  onRatio: (ratio: number) => void;
};
type Viewport = ReturnType<PDFPageProxy["getViewport"]>;

export function PdfPageContent({
  pdf,
  page,
  width,
  blocks,
  selection,
  onRatio,
}: PageProps & {
  pdf: PDFDocumentProxy;
  width: number;
}) {
  const hostRef = useRef<HTMLDivElement>(null);
  const [view, setView] = useState<{ bounds: number[]; viewport: Viewport } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const host = hostRef.current;
    if (!host) return;
    let disposed = false;
    let renderTask: ReturnType<PDFPageProxy["render"]> | null = null;
    let pdfPage: PDFPageProxy | null = null;
    // 렌더마다 별도 캔버스를 사용해 취소 중인 작업과 다음 렌더가 충돌하지 않게 한다.
    const canvas = document.createElement("canvas");
    canvas.className = "block";
    canvas.setAttribute("aria-label", `${page}페이지 PDF`);
    host.appendChild(canvas);
    setView(null);
    setError(null);

    void (async () => {
      pdfPage = await pdf.getPage(page);
      if (disposed) return;
      const original = pdfPage.getViewport({ scale: 1 });
      const viewport = pdfPage.getViewport({ scale: width / original.width });
      onRatio(viewport.height / viewport.width);
      const context = canvas.getContext("2d");
      if (!context) throw new Error("PDF 캔버스를 만들 수 없습니다.");
      const scale = Math.min(
        window.devicePixelRatio || 1,
        2,
        Math.sqrt(16_000_000 / (viewport.width * viewport.height)),
      );
      canvas.width = Math.max(1, Math.floor(viewport.width * scale));
      canvas.height = Math.max(1, Math.floor(viewport.height * scale));
      canvas.style.width = `${viewport.width}px`;
      canvas.style.height = `${viewport.height}px`;
      renderTask = pdfPage.render({
        canvas,
        canvasContext: context,
        viewport,
        transform: [scale, 0, 0, scale, 0, 0],
      });
      await renderTask.promise;
      if (!disposed) setView({ bounds: pdfPage.view, viewport });
    })().catch((cause: unknown) => {
      if (!disposed && !(cause instanceof Error && cause.name === "RenderingCancelledException")) {
        setError(cause instanceof Error ? cause.message : "PDF 페이지를 표시할 수 없습니다.");
      }
    });

    return () => {
      disposed = true;
      renderTask?.cancel();
      canvas.remove();
      const release = () => {
        canvas.width = canvas.height = 0;
        pdfPage?.cleanup();
      };
      if (renderTask) void renderTask.promise.catch(() => {}).then(release);
      else release();
    };
  }, [pdf, page, width, onRatio, retry]);

  return (
    <>
      <div ref={hostRef} />
      {error ? (
        <div
          role="status"
          className="text-destructive absolute inset-0 flex flex-col items-center justify-center gap-2 p-3 text-sm"
        >
          <p>{error}</p>
          <Button size="xs" variant="outline" onClick={() => setRetry((value) => value + 1)}>
            다시 시도
          </Button>
        </div>
      ) : !view ? (
        <p
          role="status"
          className="text-muted-foreground absolute inset-0 flex items-center justify-center text-xs"
        >
          {page} 페이지를 불러오는 중입니다…
        </p>
      ) : (
        <PageBoxes
          blocks={blocks}
          selection={selection}
          styleOf={(bbox) => {
            const rect = bboxToViewportRect(bbox, view.bounds, view.viewport);
            return rect
              ? { left: rect.x, top: rect.y, width: rect.width, height: rect.height }
              : null;
          }}
        />
      )}
    </>
  );
}

export function ImagePageContent({
  jobId,
  runId,
  page,
  blocks,
  selection,
  onRatio,
  onAvailable,
  fallback,
}: PageProps & {
  jobId: number;
  runId: string;
  onAvailable: () => void;
  fallback?: ReactNode;
}) {
  const current = useQuery(runFileUrlQueryOptions(jobId, runId, pageImageFile(page)));
  const [size, setSize] = useState<{ url: string; width: number; height: number } | null>(null);
  const [failedUrl, setFailedUrl] = useState<string | null>(null);
  const [retry, setRetry] = useState(0);
  const url = current.data?.url;
  const missing = current.error instanceof ArtifactError && current.error.missing;
  const imageFailed = !!url && failedUrl === url;
  useEffect(() => {
    if (missing && !fallback) onRatio(0.15);
  }, [missing, fallback, onRatio]);

  if ((missing || imageFailed) && fallback) return fallback;

  if (missing)
    return (
      <p
        role="status"
        className="text-muted-foreground flex h-full items-center justify-center text-xs"
      >
        {page} 페이지 이미지가 없습니다.
      </p>
    );
  if (current.isError || imageFailed)
    return (
      <div
        role="status"
        className="text-destructive flex h-full flex-col items-center justify-center gap-2 p-3 text-sm"
      >
        <p>{current.error?.message ?? "페이지 이미지를 불러올 수 없습니다."}</p>
        <Button
          size="xs"
          variant="outline"
          onClick={() => {
            setFailedUrl(null);
            setRetry((value) => value + 1);
            void current.refetch();
          }}
        >
          다시 시도
        </Button>
      </div>
    );

  return (
    <>
      {url && (
        <>
          {/* eslint-disable-next-line @next/next/no-img-element -- 뷰포트 근처에서만 마운트되는 만료 URL */}
          <img
            key={`${url}-${retry}`}
            src={url}
            alt={`${page} 페이지 이미지`}
            className="block h-auto w-full"
            decoding="async"
            onError={() => setFailedUrl(url)}
            onLoad={(event) => {
              const { naturalWidth, naturalHeight } = event.currentTarget;
              if (!naturalWidth || !naturalHeight) return;
              onRatio(naturalHeight / naturalWidth);
              setSize({ url, width: naturalWidth, height: naturalHeight });
              onAvailable();
            }}
          />
          {size?.url === url && (
            <PageBoxes
              blocks={blocks}
              selection={selection}
              styleOf={(bbox) => imageBoxStyle(bbox, size.width, size.height)}
            />
          )}
        </>
      )}
      {(!url || size?.url !== url) && (
        <p
          role="status"
          className="text-muted-foreground absolute inset-0 flex items-center justify-center text-xs"
        >
          {page} 페이지를 불러오는 중입니다…
        </p>
      )}
    </>
  );
}
