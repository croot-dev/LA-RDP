import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import type { LineageDocument, LineageRun } from "@/lib/api/lineage";
import { toDocumentView } from "./model";
import { RunDetail } from "./run-detail";

vi.mock("@/components/ardp/copy-button", () => ({ CopyButton: () => null }));

it("shows chain metadata and counts retries after the first attempt", () => {
  const run = {
    run_id: "run-1",
    stage_id: "extract",
    sequence_no: 1,
    component_nm: "ardp-extractor",
    component_version: "0.1.0",
    module_nm: "main",
    run_type: "1-file",
    status: "COMPLETED",
    attempt_seq: 2,
    input_uri: "s3://ardp/input.pdf",
    output_uri: "s3://ardp/output/",
    dispatch_engine_run_id: null,
    requested_at: null,
    completed_at: null,
    status_msg: null,
    lineage_info: null,
  } satisfies LineageRun;
  const document = {
    source_id: "source-1",
    source_path: "/input.pdf",
    source_name: "input.pdf",
    job_connection_id: 1,
    source_hash: null,
    byte_size: null,
    status: "COMPLETED",
    last_stage_id: "extract",
    lineage_coverage: "EXPLICIT",
    chain: [run],
  } satisfies LineageDocument;
  const html = renderToStaticMarkup(
    createElement(RunDetail, { run: toDocumentView(document).runs[0] }),
  );
  expect(html).toContain("재시도 횟수");
  expect(html).toContain("시도 순번");
  expect(html).toContain(">1</span>");
  expect(html).toContain("ardp-extractor");
  expect(html).toContain("0.1.0");
  expect(html).toContain("main");
  expect(html).toContain("s3://ardp/input.pdf");
  expect(html).toContain("s3://ardp/output/");
});
