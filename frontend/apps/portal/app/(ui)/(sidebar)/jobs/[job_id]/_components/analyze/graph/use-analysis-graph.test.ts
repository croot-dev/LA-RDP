import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { LineageRun } from "@/lib/api/lineage";
import { parseItems } from "../data/parse";
import { itemsQueryOptions } from "../data/queries";
import type { AnalysisData, AnalysisDocument } from "../data/types";
import { useAnalysisGraph } from "./use-analysis-graph";

const data: AnalysisData = {
  total: 2,
  warnings: [],
  documents: ["first", "second"].map(
    (id) =>
      ({
        id,
        name: id,
        semanticRun: { run_id: id, status: "COMPLETED" } as LineageRun,
      }) as AnalysisDocument,
  ),
};

function render(client: QueryClient, selectedId: string | null, enabled = true, input = data) {
  function Probe() {
    const model = useAnalysisGraph({
      jobId: 251,
      data: input,
      selectedId,
      enabled,
      request: { query: "Item" },
      listPage: 1,
    });
    return createElement(
      "div",
      { "data-fetching": model.items.isFetching },
      model.listing.items.map((item) => item.text).join(","),
    );
  }
  return renderToStaticMarkup(createElement(QueryClientProvider, { client }, createElement(Probe)));
}

it("enables a selected completed run without a semantic document ID", () => {
  const client = new QueryClient();
  expect(render(client, "first")).toContain('data-fetching="true"');
  expect(render(client, null)).toContain('data-fetching="false"');
  expect(render(client, "first", false)).toContain('data-fetching="false"');
  const running: AnalysisData = {
    ...data,
    documents: data.documents.map((document) => ({
      ...document,
      semanticRun: { ...document.semanticRun!, status: "RUNNING" },
    })),
  };
  expect(render(client, "first", true, running)).toContain('data-fetching="false"');
});

it("switches displayed items with the selected run even when item IDs are reused", () => {
  const client = new QueryClient();
  for (const id of ["first", "second"]) {
    const items = parseItems({
      entries: [
        {
          line: 1,
          value: {
            item_id: "same-item",
            doc_id: `doc-${id}`,
            text: `Item ${id}`,
            type: "claim",
            success: true,
          },
        },
      ],
      errors: [],
      errorCount: 0,
    });
    client.setQueryData(itemsQueryOptions(251, id).queryKey, items);
  }
  expect(render(client, "first")).toContain("Item first");
  const second = render(client, "second");
  expect(second).toContain("Item second");
  expect(second).not.toContain("Item first");
  expect(render(client, null)).not.toContain("Item");
});
