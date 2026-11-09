import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ArtifactError } from "@/lib/api/artifacts";
import { runFileUrlQueryOptions, storageFileUrlQueryOptions } from "@/lib/queries/artifacts";
import { extractionInputQueryOptions, extractionTextQueryOptions } from "@/lib/queries/extractions";

import { buildExtractionModel } from "../model";
import type { LazySourcePage } from "./source-page";
import type { ImagePageContent } from "./source-page-content";
import { SourcePdf } from "./source-pdf";

const { images } = vi.hoisted(() => ({
  images: [] as ComponentProps<typeof ImagePageContent>[],
}));

vi.mock("./source-page", async (importOriginal) => ({
  ...(await importOriginal<Record<string, unknown>>()),
  LazySourcePage: ({ children }: ComponentProps<typeof LazySourcePage>) => children(vi.fn()),
}));
vi.mock("./source-page-content", () => ({
  ImagePageContent: (props: ComponentProps<typeof ImagePageContent>) => {
    images.push(props);
    return createElement("div", { "data-page-image": props.page });
  },
  PdfPageContent: () => createElement("div", { "data-pdf-canvas": true }),
}));
vi.mock("@/components/ui/checkbox", () => ({ Checkbox: () => null }));

const jobId = 42;
const runId = "extract-run";
const inputUri = "s3://inputs/source.pdf";
const convertedPdfUrl = "/fixtures/converted.pdf";
let client: QueryClient;

beforeEach(() => {
  images.length = 0;
  client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryOnMount: false, gcTime: Infinity } },
  });
});

afterEach(() => client.clear());

function seedMetadata(count: number) {
  client.setQueryData(
    extractionTextQueryOptions(jobId, runId, "document.json").queryKey,
    JSON.stringify({ pages: { count } }),
  );
}

function seedError(queryKey: readonly unknown[], error: Error) {
  client.getQueryCache().build(client, { queryKey }).setState({
    status: "error",
    fetchStatus: "idle",
    error,
  });
}

function renderSource(props: Partial<ComponentProps<typeof SourcePdf>> = {}) {
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(SourcePdf, {
        jobId,
        runId,
        fileType: "pdf",
        selectedBlock: null,
        onSelectBlock: vi.fn(),
        blocks: [],
        ...props,
      }),
    ),
  );
}

describe("PDF page image priority", () => {
  it("uses the document page count even when blocks refer to a later page", () => {
    seedMetadata(2);
    const blocks = buildExtractionModel({
      run_id: runId,
      blocks: [1, 9].map((page) => JSON.stringify({ block_id: `block-${page}`, page })).join("\n"),
    }).blocks;

    const html = renderSource({ blocks, selectedBlock: blocks[1] });

    expect(images.map((image) => image.page)).toEqual([1, 2]);
    expect(images[0].blocks).toEqual([blocks[0]]);
    expect(images[1].blocks).toEqual([]);
    expect(html).toContain("총 2페이지");
    expect(html).not.toContain("data-pdf-canvas");
  });

  it("renders image placeholders while original input and metadata are loading", () => {
    const html = renderSource();

    expect(images).toHaveLength(1);
    expect(images[0].page).toBe(1);
    expect(html).toContain('data-page-image="1"');
    expect(html).not.toContain("PDF를 불러오는 중입니다.");
    expect(renderToStaticMarkup(createElement("div", null, images[0].fallback))).toContain(
      "PDF를 불러오는 중입니다.",
    );
  });

  it("keeps images visible when the original input lookup fails", () => {
    seedMetadata(2);
    seedError(extractionInputQueryOptions(jobId, runId).queryKey, new Error("추출 입력 조회 실패"));

    const html = renderSource();

    expect(images.map((image) => image.page)).toEqual([1, 2]);
    expect(html).not.toContain("추출 입력 조회 실패");
    expect(renderToStaticMarkup(createElement("div", null, images[0].fallback))).toContain(
      "추출 입력 조회 실패",
    );
  });

  it("keeps images visible when the original PDF download lookup fails", () => {
    seedMetadata(2);
    client.setQueryData(extractionInputQueryOptions(jobId, runId).queryKey, inputUri);
    seedError(
      storageFileUrlQueryOptions(inputUri).queryKey,
      new ArtifactError("원본 접근 거부", 403),
    );

    const html = renderSource();

    expect(images.map((image) => image.page)).toEqual([1, 2]);
    expect(html).not.toContain("원본 접근 거부");
    expect(renderToStaticMarkup(createElement("div", null, images[0].fallback))).toContain(
      "원본 접근 거부",
    );
  });

  it("keeps images visible when the original PDF URI is invalid", () => {
    seedMetadata(2);
    client.setQueryData(extractionInputQueryOptions(jobId, runId).queryKey, "/missing/source.pdf");

    const html = renderSource();

    expect(images.map((image) => image.page)).toEqual([1, 2]);
    expect(html).not.toContain("원본 PDF 경로를 확인할 수 없습니다.");
    expect(renderToStaticMarkup(createElement("div", null, images[0].fallback))).toContain(
      "원본 PDF 경로를 확인할 수 없습니다.",
    );
  });

  it("keeps converted formats on the PDF loading path", () => {
    seedMetadata(4);
    client.setQueryData(runFileUrlQueryOptions(jobId, runId, "converted.pdf").queryKey, {
      url: convertedPdfUrl,
      expires_in: 300,
    });

    const html = renderSource({ fileType: "docx" });

    expect(images).toEqual([]);
    expect(html).toContain("PDF를 불러오는 중입니다.");
  });

  it("keeps page image fallback for a confirmed missing converted PDF", () => {
    seedError(
      runFileUrlQueryOptions(jobId, runId, "converted.pdf").queryKey,
      new ArtifactError("그 run 에 없는 파일: converted.pdf", 404, true),
    );

    renderSource({ fileType: "docx" });

    expect(images).toHaveLength(1);
    expect(images[0].page).toBe(1);
    expect(images[0].fallback).toBeUndefined();
  });
});
