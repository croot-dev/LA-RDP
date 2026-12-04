import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { TooltipProvider } from "@/components/ui/tooltip";
import { parseJsonLines } from "@/lib/jsonl";
import {
  extractionBlocksQueryOptions,
  extractionInputQueryOptions,
  extractionTextQueryOptions,
} from "@/lib/queries/extractions";

import { ArtifactWorkspace } from "./artifact-workspace";

vi.mock("@/components/ardp/copy-button", () => ({ CopyButton: () => null }));
vi.mock("./extraction/text/source-text", () => ({
  SourceText: ({ jobId, runId, fileType }: { jobId: number; runId: string; fileType: string }) =>
    createElement(
      "section",
      {
        "aria-label": "text-original",
        "data-job-id": jobId,
        "data-run-id": runId,
        "data-file-type": fileType,
      },
      "원본",
    ),
}));
vi.mock("./extraction/pdf/source-pdf", () => ({
  SourcePdf: ({ fileType }: { fileType: string }) =>
    createElement("section", { "aria-label": "pdf-original", "data-file-type": fileType }, "원본"),
}));

const jobId = 252;
const runId = "8af994a5-ebe5-5033-a613-60f40676d472";
const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

function renderContent(inputName: string, inputUri?: string) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: Infinity } },
  });
  client.setQueryData(
    extractionTextQueryOptions(jobId, runId, "document.json").queryKey,
    JSON.stringify({
      sections: [
        { sec_id: "sec-0003", title: "기록된 제목", block_range: ["block-0001", "block-0001"] },
        { sec_id: "sec-0004", title: null, block_range: ["block-0002", "block-0002"] },
      ],
    }),
  );
  client.setQueryData(
    extractionBlocksQueryOptions(jobId, runId).queryKey,
    parseJsonLines(
      [
        { block_id: "block-0001", type: "paragraph", text: "Extracted issue description" },
        { block_id: "block-0002", type: "paragraph", text: "Follow-up" },
      ]
        .map((block) => JSON.stringify(block))
        .join("\n"),
    ),
  );
  if (inputUri) client.setQueryData(extractionInputQueryOptions(jobId, runId).queryKey, inputUri);
  try {
    return renderToStaticMarkup(
      createElement(
        QueryClientProvider,
        { client },
        createElement(
          TooltipProvider,
          null,
          createElement(ArtifactWorkspace, {
            jobId,
            runId,
            semanticRunId: null,
            inputName,
            view: "extract",
          }),
        ),
      ),
    );
  } finally {
    client.clear();
  }
}

describe("extraction source panel selection", () => {
  it("shows a Markdown original and extracted blocks for an extensionless issue title", () => {
    const html = renderContent(
      "XCAL Mobile Lite - Wifi information does not include 5GHz range",
      "s3://ardp/job/252/3/00ab95d6-8049-57de-bf7a-c34286ed26a9/issue.md",
    );

    expect(html).toContain('aria-label="text-original"');
    expect(html).toContain('data-file-type="md"');
    expect(html).toContain('data-job-id="252"');
    expect(html).toContain(`data-run-id="${runId}"`);
    expect(html).toContain("Extracted issue description");
    expect(html).toContain('data-document-section="sec-0003"');
    expect(html).toContain("[sec-0003] 기록된 제목");
    expect(html).not.toContain('aria-label="pdf-original"');
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ["source.pdf", "pdf-original", "pdf"],
    ["source.md", "text-original", "md"],
  ])("keeps the original panel for %s before input metadata arrives", (name, panel, type) => {
    const html = renderContent(name);

    expect(html).toContain(`aria-label="${panel}"`);
    expect(html).toContain(`data-file-type="${type}"`);
    expect(html).toContain("Extracted issue description");
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
