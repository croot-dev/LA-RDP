import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { TooltipProvider } from "@/components/ui/tooltip";
import type { SemanticModel } from "./model";
import { SemanticView } from "./semantic-view";

describe("semantic section groups", () => {
  it("groups enrichment by section while keeping failure details visible", () => {
    const model: SemanticModel = {
      warnings: [],
      sections: [
        {
          line: 1,
          secId: "sec-1",
          text: "# First\nOriginal content",
          enrichment: "Enriched content",
          success: false,
          error: "Analysis failed",
          domains: [],
          sources: [],
          expansionRatio: null,
        },
      ],
    };
    const html = renderToStaticMarkup(
      createElement(TooltipProvider, null, createElement(SemanticView, { model })),
    );
    expect(html).toContain("[sec-1]");
    // 제목 필드가 없어 원문 첫 줄을 제목으로 쓰지 않음
    expect(html).not.toContain("First");
    expect(html).not.toContain("Original content");
    expect(html).toContain("Enriched content");
    expect(html).toContain("Analysis failed");
    expect(html.match(/aria-expanded="true"/g)).toHaveLength(1);
    expect(html.match(/aria-controls=/g)).toHaveLength(1);
    expect(html).toContain("모두 펼치기");
    expect(html).toContain("모두 접기");
    expect(html).toContain("섹션 목록");
  });
});
