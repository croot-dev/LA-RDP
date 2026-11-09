import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { DocumentSection } from "./document-section";

describe("shared section group", () => {
  it("hides rather than unmounts folded content and links the toggle to its body", () => {
    const html = renderToStaticMarkup(
      createElement(
        DocumentSection,
        {
          title: "Title",
          metadata: "원문 대비 2.3배",
          collapsed: true,
          onToggle: () => {},
        },
        createElement("textarea", { defaultValue: "draft" }),
      ),
    );
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain('hidden=""');
    expect(html).toContain("draft");
    expect(html).toContain("원문 대비 2.3배");
    const id = html.match(/aria-controls="([^"]+)"/)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain(`id="${id}"`);
  });
});
