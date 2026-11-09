import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement, type ComponentProps } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ArtifactError } from "@/lib/api/artifacts";
import { runFileUrlQueryOptions } from "@/lib/queries/artifacts";

import { pageImageFile } from "./image-pages";
import { ImagePageContent } from "./source-page-content";

const jobId = 42;
const runId = "extract-run";
const imageUrl = (page: number) => `https://files.test/${runId}/${pageImageFile(page)}`;
const fallback = createElement("div", { "data-pdf-fallback": true }, "원본 PDF 페이지");
let client: QueryClient;

beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false, retryOnMount: false, gcTime: Infinity } },
  });
});

afterEach(() => client.clear());

function seedImage(page: number) {
  client.setQueryData(runFileUrlQueryOptions(jobId, runId, pageImageFile(page)).queryKey, {
    url: imageUrl(page),
    expires_in: 300,
  });
}

function seedError(page: number, error: Error) {
  client
    .getQueryCache()
    .build(client, {
      queryKey: runFileUrlQueryOptions(jobId, runId, pageImageFile(page)).queryKey,
    })
    .setState({ status: "error", fetchStatus: "idle", error });
}

function renderPage(page: number, props: Partial<ComponentProps<typeof ImagePageContent>> = {}) {
  return renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(ImagePageContent, {
        jobId,
        runId,
        page,
        blocks: [],
        selection: {
          selectedBlock: null,
          showAll: true,
          containerRef: { current: null },
          focusedRef: { current: null },
          onSelectBlock: vi.fn(),
        },
        onRatio: vi.fn(),
        onAvailable: vi.fn(),
        ...props,
      }),
    ),
  );
}

describe("extracted page image content", () => {
  it("uses an available page image before the PDF fallback", () => {
    seedImage(3);

    const html = renderPage(3, { fallback });

    expect(html).toContain(`src="${imageUrl(3)}"`);
    expect(html).toContain('alt="3 페이지 이미지"');
    expect(html).not.toContain("data-pdf-fallback");
  });

  it("waits for the image lookup before using a PDF fallback", () => {
    const html = renderPage(2, { fallback });

    expect(html).toContain("2 페이지를 불러오는 중입니다");
    expect(html).not.toContain("data-pdf-fallback");
    expect(html).not.toContain("페이지 이미지가 없습니다");
    expect(
      client
        .getQueryCache()
        .getAll()
        .map((query) => query.queryKey),
    ).toEqual([["run-file-url", jobId, runId, "images/page-0002.jpg"]]);
  });

  it("uses the PDF fallback when the image is confirmed missing", () => {
    seedError(2, new ArtifactError("그 run 에 없는 파일: images/page-0002.jpg", 404, true));

    const html = renderPage(2, { fallback });

    expect(html).toContain("data-pdf-fallback");
    expect(html).toContain("원본 PDF 페이지");
    expect(html).not.toContain("페이지 이미지가 없습니다");
    expect(html).not.toContain("다시 시도");
  });

  it("keeps the missing-page notice when no PDF fallback is available", () => {
    seedError(2, new ArtifactError("그 run 에 없는 파일: images/page-0002.jpg", 404, true));

    const html = renderPage(2);

    expect(html).toContain("2 페이지 이미지가 없습니다.");
    expect(html).not.toContain("data-pdf-fallback");
  });

  it.each([
    [403, "페이지 이미지 접근 권한이 없습니다."],
    [404, "모르는 실행입니다."],
    [503, "이미지 저장소에 연결할 수 없습니다."],
  ])(
    "keeps an HTTP %s lookup failure visible instead of treating it as missing",
    (status, message) => {
      seedError(2, new ArtifactError(message, status));

      const html = renderPage(2, { fallback });

      expect(html).toContain(message);
      expect(html).toContain("다시 시도");
      expect(html).not.toContain("페이지 이미지가 없습니다");
      expect(html).not.toContain("data-pdf-fallback");
    },
  );

  it("falls back only for the missing page in the same extraction run", () => {
    seedImage(1);
    seedError(2, new ArtifactError("그 run 에 없는 파일: images/page-0002.jpg", 404, true));
    seedImage(3);

    expect(renderPage(1, { fallback })).toContain(`src="${imageUrl(1)}"`);
    expect(renderPage(2, { fallback })).toContain("data-pdf-fallback");
    expect(renderPage(3, { fallback })).toContain(`src="${imageUrl(3)}"`);
    expect(
      client
        .getQueryCache()
        .getAll()
        .map((query) => query.queryKey),
    ).toEqual([
      ["run-file-url", jobId, runId, "images/page-0001.jpg"],
      ["run-file-url", jobId, runId, "images/page-0002.jpg"],
      ["run-file-url", jobId, runId, "images/page-0003.jpg"],
    ]);
  });
});
