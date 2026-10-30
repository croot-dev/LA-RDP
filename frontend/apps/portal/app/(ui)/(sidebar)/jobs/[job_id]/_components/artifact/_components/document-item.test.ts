import type { KeyboardEvent, MouseEvent } from "react";
import { describe, expect, it, vi } from "vitest";
import { DocumentItem, DocumentLabel } from "./document-item";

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

  it.each(["Enter", " "])("selects a focused row with %s without scrolling", (key) => {
    const onSelectItem = vi.fn();
    const preventDefault = vi.fn();
    const row = {};
    const item = DocumentItem({ selected: false, header: "ID", onSelectItem });

    expect(item.props.role).toBe("group");
    expect(item.props.tabIndex).toBe(0);
    item.props.onKeyDown({
      key,
      target: row,
      currentTarget: row,
      defaultPrevented: false,
      preventDefault,
    } as unknown as KeyboardEvent<HTMLDivElement>);

    expect(onSelectItem).toHaveBeenCalledOnce();
    expect(preventDefault).toHaveBeenCalledOnce();
  });

  it("leaves nested controls and unrelated keys to their own handlers", () => {
    const onSelectItem = vi.fn();
    const preventDefault = vi.fn();
    const row = {};
    const item = DocumentItem({ selected: false, header: "ID", onSelectItem });

    for (const [key, target] of [
      ["Enter", {}],
      [" ", {}],
      ["ArrowDown", row],
    ] as const) {
      item.props.onKeyDown({
        key,
        target,
        currentTarget: row,
        defaultPrevented: false,
        preventDefault,
      } as unknown as KeyboardEvent<HTMLDivElement>);
    }

    expect(onSelectItem).not.toHaveBeenCalled();
    expect(preventDefault).not.toHaveBeenCalled();
  });

  it("respects a caller that cancels row selection", () => {
    const onSelectItem = vi.fn();
    const onClick = vi.fn((event: MouseEvent<HTMLDivElement>) => event.preventDefault());
    const onKeyDown = vi.fn((event: KeyboardEvent<HTMLDivElement>) => event.preventDefault());
    const row = {};
    const event = {
      key: "Enter",
      target: row,
      currentTarget: row,
      defaultPrevented: false,
      preventDefault() {
        this.defaultPrevented = true;
      },
    };
    const item = DocumentItem({ selected: false, header: "ID", onSelectItem, onClick, onKeyDown });

    item.props.onClick(event as unknown as MouseEvent<HTMLDivElement>);
    event.defaultPrevented = false;
    item.props.onKeyDown(event as unknown as KeyboardEvent<HTMLDivElement>);

    expect(onClick).toHaveBeenCalledOnce();
    expect(onKeyDown).toHaveBeenCalledOnce();
    expect(onSelectItem).not.toHaveBeenCalled();
  });

  it("keeps the identifier as a selected native button with its own action", () => {
    const onSelect = vi.fn();
    const label = DocumentLabel({
      label: "block-0001",
      tone: "success",
      selected: true,
      onSelect,
      ariaLabel: "block-0001 블록 선택",
    });

    expect(label.type).toBe("button");
    expect(label.props.type).toBe("button");
    expect(label.props["aria-pressed"]).toBe(true);
    expect(label.props["aria-label"]).toBe("block-0001 블록 선택");
    label.props.onClick();
    expect(onSelect).toHaveBeenCalledOnce();
  });
});
