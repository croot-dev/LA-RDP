import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import { parseJsonLines } from "@/lib/jsonl";
import { semanticEnrichmentQueryOptions } from "@/lib/queries/semantic";
import { SemanticPanel } from "./semantic-panel";

it("groups enrichment by section while keeping failure details visible", () => {
  const client = new QueryClient({ defaultOptions: { queries: { gcTime: Infinity } } });
  client.setQueryData(
    semanticEnrichmentQueryOptions(7, "run-1").queryKey,
    parseJsonLines(
      JSON.stringify({
        sec_id: "sec-1",
        text: "Original content",
        enrichment: "Enriched content",
        success: false,
        error: "Analysis failed",
      }),
    ),
  );
  const html = renderToStaticMarkup(
    createElement(
      QueryClientProvider,
      { client },
      createElement(
        TooltipProvider,
        null,
        createElement(SemanticPanel, {
          jobId: 7,
          runId: "run-1",
          selection: { blockId: null, version: 0, reveal: false },
          onSelectBlock: () => undefined,
          active: true,
        }),
      ),
    ),
  );
  client.clear();
  expect(html).toContain("[sec-1]");
  expect(html).not.toContain("Original content");
  expect(html).toContain("Enriched content");
  expect(html).toContain("Analysis failed");
});
