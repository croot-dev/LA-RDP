import { describe, expect, it, vi } from "vitest";
import { scrollDocumentItem } from "./document-scroll";

function pane(top: number, height: number) {
  const scrollTo = vi.fn();
  const container = {
    querySelector: () => ({ getBoundingClientRect: () => ({ top: 100 + top, height }) }),
    getBoundingClientRect: () => ({ top: 100 }),
    clientTop: 0,
    clientHeight: 400,
    scrollTop: 100,
    scrollTo,
  } as unknown as HTMLElement;
  return { container, scrollTo };
}

describe("document pane scrolling", () => {
  it("does not move a fully visible item", () => {
    const { container, scrollTo } = pane(30, 200);
    scrollDocumentItem(container, "[data-item]");
    expect(scrollTo).not.toHaveBeenCalled();
  });
  it("aligns semantic sections to the pane top", () => {
    const { container, scrollTo } = pane(450, 100);
    scrollDocumentItem(container, "[data-item]");
    expect(scrollTo).toHaveBeenCalledWith({ top: 542, behavior: "instant" });
  });
  it("centers extracted blocks but top-aligns oversized blocks", () => {
    const small = pane(450, 100);
    scrollDocumentItem(small.container, "[data-item]", "center", 16);
    expect(small.scrollTo).toHaveBeenCalledWith({ top: 400, behavior: "instant" });
    const large = pane(450, 500);
    scrollDocumentItem(large.container, "[data-item]", "center", 16);
    expect(large.scrollTo).toHaveBeenCalledWith({ top: 534, behavior: "instant" });
  });
  it("tolerates an absent pane or item during loading", () => {
    expect(() => scrollDocumentItem(null, "[data-item]")).not.toThrow();
    const container = { querySelector: () => null, scrollTo: vi.fn() } as unknown as HTMLElement;
    scrollDocumentItem(container, "[data-item]");
    expect(container.scrollTo).not.toHaveBeenCalled();
  });
});
