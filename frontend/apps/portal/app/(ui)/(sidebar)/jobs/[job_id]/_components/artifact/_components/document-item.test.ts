import type { MouseEvent } from "react";
import { describe, expect, it, vi } from "vitest";
import { DocumentItem } from "./document-item";

describe("document box selection", () => {
  function click(controlLocation: "ancestor" | "inside" | "none", portal = false) {
    const onSelectItem = vi.fn();
    const control = controlLocation === "none" ? null : {};
    const target = { closest: () => control };
    const currentTarget = {
      contains: (node: unknown) =>
        node === target ? !portal : node === control && controlLocation === "inside",
    };
    const item = DocumentItem({ selected: false, header: "ID", onSelectItem });
    item.props.onClick({
      target,
      currentTarget,
      defaultPrevented: false,
    } as unknown as MouseEvent<HTMLDivElement>);
    return onSelectItem;
  }

  it("selects body content even when closest finds the surrounding dialog", () => {
    expect(click("ancestor")).toHaveBeenCalledOnce();
  });

  it("selects ordinary box content", () => {
    expect(click("none")).toHaveBeenCalledOnce();
  });

  it("does not select when an internal control is clicked", () => {
    expect(click("inside")).not.toHaveBeenCalled();
  });

  it("ignores clicks bubbling from a portalled detail popover", () => {
    expect(click("none", true)).not.toHaveBeenCalled();
  });
});
