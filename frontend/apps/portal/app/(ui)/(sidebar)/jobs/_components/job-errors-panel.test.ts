import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { jobErrorsQueryOptions } from "@/lib/queries/jobs";

import { JobErrorsDialog } from "./job-errors-dialog";
import { JobErrorsPanel } from "./job-errors-panel";

function renderPanel(
  items: {
    run_id: string;
    stage_id: string;
    file_name: string;
    error_msg: string;
    retry_count: number;
    completed_at: string | null;
  }[],
) {
  const client = new QueryClient();
  client.setQueryData(jobErrorsQueryOptions(7, { stage_id: "extract" }).queryKey, {
    items,
    total: items.length,
    page: 1,
    size: 10,
    total_pages: 1,
  });
  const markup = renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(JobErrorsPanel, { jobId: 7, initialStageId: "extract" }),
    ),
  );
  client.clear();
  return markup;
}

describe("shared current errors view", () => {
  it("renders canonical error text safely and identifies failures as runs rather than files", () => {
    const markup = renderPanel([
      {
        run_id: "run-a",
        stage_id: "extract",
        file_name: "",
        error_msg: "<script>bad()</script>",
        retry_count: 2,
        completed_at: null,
      },
    ]);
    expect(markup).toContain("&lt;script&gt;bad()&lt;/script&gt;");
    expect(markup).not.toContain("<script>bad()");
    expect(markup).toContain("복수 원본 · 개별 이름 없음");
    expect(markup).toContain("2회");
    expect(markup).toContain("시각 정보 없음");
    expect(markup).toContain("발생시간");
  });

  it("distinguishes an empty filtered result", () => {
    expect(renderPanel([])).toContain("조건에 맞는 현재 오류가 없습니다.");
  });

  it("does not mount the error query panel while the dialog is closed", () => {
    expect(() =>
      renderToStaticMarkup(
        createElement(JobErrorsDialog, {
          jobId: 7,
          jobTitle: "Job",
          open: false,
          onOpenChange: () => undefined,
        }),
      ),
    ).not.toThrow();
  });
});
